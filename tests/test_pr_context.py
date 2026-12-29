import asyncio
import json
from pathlib import Path

import httpx
import pytest
from typer.testing import CliRunner

from workforge.cli import app
from workforge.providers.github import GitHubProvider

SHA = "a" * 40
PULL_PATH = "/repos/owner/sample/pulls/95"
CHECKS_PATH = f"/repos/owner/sample/commits/{SHA}/check-runs"
PULL = {
    "number": 95,
    "html_url": "https://github.com/owner/sample/pull/95",
    "state": "open",
    "draft": False,
    "merged": False,
    "base": {"ref": "main"},
    "head": {"ref": "feature/example", "sha": SHA},
}


@pytest.mark.parametrize("base", [None, "main"])
def test_list_open_pull_requests_filters_by_branch(base: str | None) -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        params = {"state": "open", "head": "owner:feature/example", "per_page": "100", "page": "1"}
        if base is not None:
            params["base"] = base
        assert request.method == "GET"
        assert request.url.host == "api.github.com"
        assert request.url.path == "/repos/owner/sample/pulls"
        assert dict(request.url.params) == params
        return httpx.Response(200, json=[PULL])

    provider = GitHubProvider(
        {"owner": "owner", "repository": "sample"},
        {"GITHUB_TOKEN": "workspace-example-token"},
        transport=httpx.MockTransport(respond),
    )
    pulls = asyncio.run(provider.list_open_pull_requests("feature/example", base))
    assert [pull.model_dump() for pull in pulls] == [
        {"number": 95, "url": PULL["html_url"], "head_ref": "feature/example", "base_ref": "main"}
    ]


@pytest.fixture
def workspace(tmp_path: Path, monkeypatch) -> Path:
    (tmp_path / "workforge.yaml").write_text(
        "name: checks\ndefault_provider: github\nproviders:\n  github:\n    owner: owner\n    repository: sample\n"
    )
    (tmp_path / ".env").write_text("GITHUB_TOKEN=workspace-example-token\n")
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setenv("GITHUB_TOKEN", "process-example-token")
    return tmp_path


@pytest.mark.parametrize(
    "base, target_branches",
    [
        (None, ["main", "release"]),
        ("main", ["main"]),
        ("missing", []),
    ],
)
def test_pr_list_outputs_matching_pull_requests(workspace: Path, monkeypatch, base, target_branches) -> None:
    pages = []
    pulls = [
        PULL | {"number": number, "html_url": f"https://github.com/owner/sample/pull/{number}", "base": {"ref": target}}
        for number, target in enumerate(target_branches, start=95)
    ]

    def respond(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/repos/owner/sample/pulls"
        assert request.url.params["head"] == "owner:feature/example"
        assert request.url.params.get("base") == base
        page = int(request.url.params["page"])
        pages.append(page)
        headers = {}
        if page < len(pulls):
            headers["Link"] = '<https://api.github.com/repos/owner/sample/pulls?page=2>; rel="next"'
        return httpx.Response(200, json=pulls[page - 1 : page], headers=headers)

    monkeypatch.setattr(
        "workforge.providers.registry.build_provider",
        lambda name, config, env: GitHubProvider(config, env, transport=httpx.MockTransport(respond)),
    )
    args = ["pr-list", "-w", str(workspace), "--head", "feature/example"]
    if base is not None:
        args.extend(["--base", base])
    result = CliRunner().invoke(app, args)

    assert result.exit_code == 0, result.output
    assert pages == ([1, 2] if len(pulls) == 2 else [1])
    assert json.loads(result.stdout) == [
        {
            "number": number,
            "url": f"https://github.com/owner/sample/pull/{number}",
            "head_ref": "feature/example",
            "base_ref": target,
        }
        for number, target in enumerate(target_branches, start=95)
    ]


@pytest.mark.parametrize(
    ("status", "message"),
    [
        (403, "GitHub pull request lookup failed (HTTP 403)."),
        (200, "GitHub returned invalid pull request data."),
    ],
)
def test_pr_list_reports_safe_errors(workspace: Path, monkeypatch, status: int, message: str) -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json={"message": "private response detail"})

    monkeypatch.setattr(
        "workforge.providers.registry.build_provider",
        lambda name, config, env: GitHubProvider(config, env, transport=httpx.MockTransport(respond)),
    )
    result = CliRunner().invoke(app, ["pr-list", "-w", str(workspace), "--head", "feature/example"])

    assert result.exit_code != 0
    assert message in result.output
    assert "private response detail" not in result.output
    assert "workspace-example-token" not in result.output


@pytest.mark.parametrize("draft", [False, True])
@pytest.mark.parametrize(
    ("mode", "expected_methods", "error_status"),
    [
        ("preview", [], None),
        ("create", ["GET", "POST"], None),
        ("existing", ["GET"], None),
        ("existing-ready", ["GET"], None),
        ("race", ["GET", "POST", "GET"], None),
        ("invalid", ["GET", "POST", "GET"], 422),
        ("forbidden", ["GET", "POST"], 403),
    ],
)
def test_pr_create_uses_workspace_and_requires_execute(
    workspace: Path,
    monkeypatch,
    mode: str,
    expected_methods: list[str],
    error_status: int | None,
    draft: bool,
) -> None:
    body = "## Summary\n\nDescribe the change.\n"
    body_file = workspace / "pull-request.md"
    body_file.write_text(body, encoding="utf-8")
    payload = {"head": "feature/example", "base": "main", "title": "Example change", "body": body}
    if draft:
        payload["draft"] = True
    methods = []

    def respond(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "api.github.com"
        assert request.url.path == "/repos/owner/sample/pulls"
        assert request.headers["Authorization"] == "Bearer workspace-example-token"
        methods.append(request.method)
        if request.method == "GET":
            assert request.url.params["head"] == "owner:feature/example"
            assert request.url.params["base"] == "main"
            found = mode in ("existing", "existing-ready") or (mode == "race" and "POST" in methods)
            return httpx.Response(200, json=[PULL | {"draft": draft and mode != "existing-ready"}] if found else [])
        assert request.method == "POST"
        assert json.loads(request.content) == payload
        if mode in ("race", "invalid", "forbidden"):
            return httpx.Response(403 if mode == "forbidden" else 422, json={"message": "private response detail"})
        return httpx.Response(201, json=PULL | {"draft": draft})

    monkeypatch.setattr(
        "workforge.providers.registry.build_provider",
        lambda name, config, env: GitHubProvider(config, env, transport=httpx.MockTransport(respond)),
    )
    args = [
        "pr-create",
        "-w",
        str(workspace),
        "--head",
        payload["head"],
        "--base",
        payload["base"],
        "--title",
        payload["title"],
        "--body-file",
        str(body_file),
    ]
    if mode != "preview":
        args.append("--execute")
    if draft:
        args.append("--draft")
    result = CliRunner().invoke(app, args)
    assert methods == expected_methods
    if error_status is not None:
        assert result.exit_code != 0
        assert f"GitHub pull request creation failed (HTTP {error_status})" in result.output
        assert "private response detail" not in result.output
        assert "workspace-example-token" not in result.output
        return
    if draft and mode == "existing-ready":
        assert result.exit_code != 0
        assert "Pull request #95 already exists and is ready for review." in result.output
        return
    assert result.exit_code == 0, result.output
    output = json.loads(result.stdout)
    if mode != "preview":
        assert output == {
            "number": 95,
            "url": PULL["html_url"],
            "head_ref": payload["head"],
            "base_ref": payload["base"],
        }
    else:
        assert output == {
            "repository": "owner/sample",
            "head_ref": payload["head"],
            "base_ref": payload["base"],
            "title": payload["title"],
            "body": body,
        } | ({"draft": True} if draft else {})


def test_pr_context_reads_paginated_checks_for_the_merged_pr_head_sha(workspace: Path, monkeypatch) -> None:
    requests = []

    def respond(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.host == "api.github.com"
        assert request.headers["Authorization"] == "Bearer workspace-example-token"
        path, page = request.url.path, request.url.params.get("page")
        requests.append((path, page))
        if path == PULL_PATH:
            return httpx.Response(
                200,
                json=PULL
                | {
                    "state": "closed",
                    "merged": True,
                    "merge_commit_sha": "b" * 40,
                },
            )
        assert path == CHECKS_PATH
        assert request.url.params["per_page"] == "100"
        if page == "1":
            return httpx.Response(
                200,
                json={
                    "check_runs": [
                        {"name": "Tests", "status": "completed", "conclusion": "success"},
                        {"name": "Lint", "status": "completed", "conclusion": "failure"},
                    ]
                },
                headers={"Link": f'<https://api.github.com{path}?page=2&per_page=100>; rel="next"'},
            )
        assert page == "2"
        return httpx.Response(200, json={"check_runs": [{"name": "Build", "status": "queued", "conclusion": None}]})

    monkeypatch.setattr(
        "workforge.providers.registry.build_provider",
        lambda name, config, env: GitHubProvider(config, env, transport=httpx.MockTransport(respond)),
    )
    result = CliRunner().invoke(app, ["pr-context", "-w", str(workspace), "--pr", "95"])

    assert result.exit_code == 0, result.output
    assert requests == [(PULL_PATH, None), (CHECKS_PATH, "1"), (CHECKS_PATH, "2")]
    assert json.loads(result.stdout) == {
        "number": 95,
        "url": PULL["html_url"],
        "state": "closed",
        "draft": False,
        "merged": True,
        "base_ref": "main",
        "head_ref": "feature/example",
        "head_sha": SHA,
        "checks": [
            {"name": "Tests", "status": "completed", "conclusion": "success"},
            {"name": "Lint", "status": "completed", "conclusion": "failure"},
            {"name": "Build", "status": "queued", "conclusion": None},
        ],
    }
    assert not (workspace / "output").exists()


@pytest.mark.parametrize(
    ("status", "payload", "message"),
    [
        (200, {"check_runs": []}, None),
        (403, {"message": "workspace-example-token"}, "HTTP 403"),
        (200, {"check_runs": {}}, "invalid check runs data"),
    ],
)
def test_pr_context_preserves_empty_checks_and_reports_safe_errors(
    workspace: Path, monkeypatch, status: int, payload: dict, message: str | None
) -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        if request.url.path == PULL_PATH:
            return httpx.Response(200, json=PULL)
        assert request.url.path == CHECKS_PATH
        return httpx.Response(status, json=payload)

    monkeypatch.setattr(
        "workforge.providers.registry.build_provider",
        lambda name, config, env: GitHubProvider(config, env, transport=httpx.MockTransport(respond)),
    )
    result = CliRunner().invoke(app, ["pr-context", "-w", str(workspace), "--pr", "95"])

    if message is None:
        assert result.exit_code == 0, result.output
        assert json.loads(result.stdout)["checks"] == []
    else:
        assert result.exit_code == 2
        assert message in result.stderr
        assert "workspace-example-token" not in result.output
        assert result.stdout == ""


def test_pr_context_validates_head_sha_before_querying_checks(workspace: Path, monkeypatch) -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        assert request.url.path == PULL_PATH
        return httpx.Response(200, json=PULL | {"head": {"ref": "feature/example", "sha": "main"}})

    monkeypatch.setattr(
        "workforge.providers.registry.build_provider",
        lambda name, config, env: GitHubProvider(config, env, transport=httpx.MockTransport(respond)),
    )
    result = CliRunner().invoke(app, ["pr-context", "-w", str(workspace), "--pr", "95"])

    assert result.exit_code == 2
    assert "invalid pull request data" in result.stderr


@pytest.mark.parametrize("provider", ["jira", "trello"])
def test_pr_context_rejects_unsupported_providers(workspace: Path, provider: str) -> None:
    result = CliRunner().invoke(app, ["pr-context", "-w", str(workspace), "--pr", "95", "-p", provider])

    assert result.exit_code == 2
    assert f"{provider} does not support pull request context" in result.stderr


@pytest.mark.parametrize(
    "args,path,params",
    [
        ([], "runs", {"per_page": "30"}),
        (
            ["--workflow", "ci.yml", "--branch", "main", "--sha", SHA],
            "workflows/ci.yml/runs",
            {"per_page": "30", "branch": "main", "head_sha": SHA},
        ),
        (["--run-id", "42"], "runs/42", {}),
    ],
)
def test_workflow_runs(workspace, monkeypatch, args, path, params):
    url = "https://github.com/owner/sample/actions/runs/42"
    run = {
        "id": 42,
        "name": "CI",
        "head_branch": "main",
        "head_sha": SHA,
        "html_url": url,
        "status": "in_progress",
        "conclusion": None,
    }

    def respond(request):
        assert request.method == "GET"
        assert request.url.path == f"/repos/owner/sample/actions/{path}"
        assert dict(request.url.params) == params
        return httpx.Response(200, json=run if path == "runs/42" else {"workflow_runs": [run]})

    monkeypatch.setattr(
        "workforge.providers.registry.build_provider",
        lambda name, config, env: GitHubProvider(config, env, transport=httpx.MockTransport(respond)),
    )
    result = CliRunner().invoke(app, ["workflow-runs", "-w", str(workspace), *args])
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout) == [
        {
            "id": 42,
            "workflow": "CI",
            "branch": "main",
            "head_sha": SHA,
            "url": url,
            "status": "in_progress",
            "conclusion": None,
        }
    ]


@pytest.mark.parametrize("outcomes", [[], ["success", "failure", "cancelled"]])
def test_workflow_outcomes(workspace, monkeypatch, outcomes):
    runs = [
        {
            "id": i,
            "name": "CI",
            "head_branch": "main",
            "head_sha": SHA,
            "html_url": f"https://github.com/owner/sample/actions/runs/{i}",
            "status": "completed",
            "conclusion": outcome,
        }
        for i, outcome in enumerate(outcomes, 1)
    ]
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"workflow_runs": runs}))
    monkeypatch.setattr(
        "workforge.providers.registry.build_provider",
        lambda name, config, env: GitHubProvider(config, env, transport=transport),
    )
    result = CliRunner().invoke(app, ["workflow-runs", "-w", str(workspace)])
    assert result.exit_code == 0
    assert [(run["status"], run["conclusion"]) for run in json.loads(result.stdout)] == [
        ("completed", outcome) for outcome in outcomes
    ]


@pytest.mark.parametrize("status,message", [(403, "Actions read access"), (404, "HTTP 404"), (200, "invalid workflow")])
def test_workflow_errors(workspace, monkeypatch, status, message):
    def respond(request):
        return httpx.Response(status, json={"message": "workspace-example-token"})

    monkeypatch.setattr(
        "workforge.providers.registry.build_provider",
        lambda name, config, env: GitHubProvider(config, env, transport=httpx.MockTransport(respond)),
    )
    result = CliRunner().invoke(app, ["workflow-runs", "-w", str(workspace), "--run-id", "42"])
    assert result.exit_code == 2
    assert message in result.stderr
    assert "workspace-example-token" not in result.output


@pytest.mark.parametrize(
    "args",
    [
        ["--run-id", "42", "--branch", "main"],
        ["--workflow", "../ci.yml"],
        ["--sha", "bad"],
        ["-p", "trello"],
        ["-p", "jira"],
    ],
)
def test_workflow_invalid_options(workspace, args):
    result = CliRunner().invoke(app, ["workflow-runs", "-w", str(workspace), *args])
    assert result.exit_code == 2
    if "-p" in args:
        assert "does not support workflow runs" in result.stderr


def test_pr_context_reports_invalid_workspace_without_echoing_yaml(workspace: Path) -> None:
    (workspace / "workforge.yaml").write_text("name: [invalid-input")
    result = CliRunner().invoke(app, ["pr-context", "-w", str(workspace), "--pr", "95"])

    assert result.exit_code == 2
    assert "Could not load the workspace provider" in result.stderr
    assert "invalid-input" not in result.stderr
    assert not result.stdout
