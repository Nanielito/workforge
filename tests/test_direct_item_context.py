import json
from pathlib import Path

import httpx
import pytest
from typer.testing import CliRunner

from workforge.cli import app
from workforge.providers.github import GitHubProvider


@pytest.fixture
def github_workspace(tmp_path: Path, monkeypatch) -> Path:
    (tmp_path / "workforge.yaml").write_text(
        "name: direct\ndefault_provider: github\nproviders:\n  github:\n    owner: owner\n    repository: sample\n"
    )
    (tmp_path / ".env").write_text("GITHUB_TOKEN=workspace-example-token\n")
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setenv("GITHUB_TOKEN", "different-process-token")
    return tmp_path


def test_item_context_reads_one_github_issue_without_saved_items(github_workspace: Path, monkeypatch) -> None:
    calls = []

    def respond(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, str(request.url)))
        assert request.headers["Authorization"] == "Bearer workspace-example-token"
        return httpx.Response(
            200,
            json={
                "number": 61,
                "title": "Resume dependencies",
                "state": "open",
                "html_url": "https://github.com/owner/sample/issues/61",
                "body": "## Tasks\n\n- [x] Validate mapping\n- [ ] Recover links\n",
            },
        )

    monkeypatch.setattr(
        "workforge.cli.build_provider",
        lambda name, settings, env: GitHubProvider(settings, env, transport=httpx.MockTransport(respond)),
    )
    result = CliRunner().invoke(app, ["item-context", "-w", str(github_workspace), "--item", "61", "--save"])

    assert result.exit_code == 0, result.output
    assert calls == [("GET", "https://api.github.com/repos/owner/sample/issues/61")]
    assert "Progress: 1/2 tasks complete" in result.stdout
    assert "Recover links" in result.stdout
    assert "Technical References" not in result.stdout
    assert "Completion Command" not in result.stdout
    saved = list((github_workspace / "output/item-context/items").iterdir())
    assert [path.name for path in saved] == ["github-61.md"]
    assert result.stdout.rstrip().endswith(f"Saved {saved[0]}")
    assert "Resume dependencies" in saved[0].read_text()
    assert not list(github_workspace.rglob("items.json"))


@pytest.mark.parametrize(
    ("issue_number", "status_code", "payload", "message"),
    [
        ("0", None, {}, "positive GitHub issue number"),
        ("61", 404, {"message": "workspace-example-token"}, "HTTP 404"),
        ("61", 200, {"number": 61, "pull_request": {}}, "refers to a pull request"),
        ("61", 200, {"number": 62}, "invalid issue response"),
    ],
)
def test_direct_item_context_rejects_invalid_targets_and_redacts_provider_errors(
    github_workspace: Path, monkeypatch, issue_number, status_code, payload, message
) -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        assert status_code is not None, "Invalid issue numbers should not send a request"
        return httpx.Response(status_code, json=payload)

    monkeypatch.setattr(
        "workforge.cli.build_provider",
        lambda name, settings, env: GitHubProvider(settings, env, transport=httpx.MockTransport(respond)),
    )
    result = CliRunner().invoke(app, ["item-context", "-w", str(github_workspace), "--item", issue_number])

    assert result.exit_code == 2, result.output
    assert message in result.stderr
    assert "workspace-example-token" not in result.output
    assert not (github_workspace / "output").exists()


@pytest.mark.parametrize("provider", ["jira", "trello"])
def test_direct_item_context_requires_a_saved_source_for_other_providers(github_workspace: Path, provider: str) -> None:
    result = CliRunner().invoke(app, ["item-context", "-w", str(github_workspace), "--item", "61", "-p", provider])

    assert result.exit_code == 2, result.output
    assert f"{provider} requires a saved source" in result.stderr


@pytest.fixture
def close_issue(github_workspace, monkeypatch):
    def invoke(*args, state="open", fail=None):
        calls = []
        issue = {
            "number": 61,
            "title": "Verify release",
            "state": state,
            "html_url": "https://github.com/owner/sample/issues/61",
            "body": "## Tasks\n- [x] Build\n- [ ] Publish",
        }

        def respond(request):
            method = request.method
            path = "/repos/owner/sample/issues/61"
            assert request.url.path == (path + "/comments" if method == "POST" else path)
            data = json.loads(request.content) if request.content else None
            calls.append((method, data))
            if method == fail:
                return httpx.Response(403, json={"message": "workspace-example-token"})
            if method == "PATCH":
                return httpx.Response(200, json=issue | data)
            return httpx.Response(200, json=issue)

        monkeypatch.setattr(
            "workforge.providers.registry.build_provider",
            lambda name, settings, env: GitHubProvider(settings, env, transport=httpx.MockTransport(respond)),
        )
        result = CliRunner().invoke(app, ["close-item", "-w", str(github_workspace), "--item", "61", *args])
        return result, calls

    return invoke


@pytest.mark.parametrize("args", [[], ["--reason", "invalid"], ["--reason", "completed", "--comment", " "]])
def test_close_requires_reason_and_nonblank_comment(close_issue, args):
    result, calls = close_issue(*args, "--execute")
    assert result.exit_code == 2
    assert calls == []


@pytest.mark.parametrize("provider", ["trello", "jira"])
def test_close_unsupported_provider(github_workspace, provider):
    result = CliRunner().invoke(
        app,
        [
            "close-item",
            "-w",
            str(github_workspace),
            "-p",
            provider,
            "--item",
            "61",
            "--reason",
            "completed",
            "--execute",
        ],
    )
    assert result.exit_code == 2
    assert "does not support item closure" in result.stderr


def test_close_preview(close_issue):
    result, calls = close_issue("--reason", "completed", "--comment", "Verified")
    assert result.exit_code == 0
    assert calls == [("GET", None)]
    data = json.loads(result.stdout)
    assert data["action"] == "preview"
    assert data["item"]["url"] == "https://github.com/owner/sample/issues/61"
    assert data["reason"] == "completed" and data["comment"] == "Verified"
    assert "1 incomplete task" in result.stderr


@pytest.mark.parametrize("reason,comment", [("completed", "Verified"), ("not_planned", None)])
def test_close_preserves_tasks(close_issue, reason, comment):
    args = ["--comment", comment] if comment else []
    result, calls = close_issue("--reason", reason, "--execute", *args)
    expected = [("GET", None), ("PATCH", {"state": "closed", "state_reason": reason})]
    if comment:
        expected.append(("POST", {"body": comment}))
    assert result.exit_code == 0
    assert calls == expected
    data = json.loads(result.stdout)
    assert data["action"] == "closed" and data["item"]["closed"]
    assert [task["done"] for task in data["item"]["tasks"]] == [True, False]


def test_close_already_closed(close_issue):
    result, calls = close_issue("--reason", "completed", "--comment", "Verified", "--execute", state="closed")
    assert result.exit_code == 0
    assert json.loads(result.stdout)["action"] == "already_closed"
    assert calls == [("GET", None)]


@pytest.mark.parametrize(
    "method,message",
    [
        ("GET", "HTTP 403"),
        ("PATCH", "Issues write access"),
        ("POST", "Issue closed"),
    ],
)
def test_close_safe_errors(close_issue, method, message):
    result, calls = close_issue("--reason", "completed", "--comment", "Verified", "--execute", fail=method)
    assert result.exit_code == 2
    assert calls[-1][0] == method
    assert message in result.stderr
    assert "workspace-example-token" not in result.output
