import errno
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from unittest.mock import Mock, call

import httpx
import pytest
from rich.text import Text
from typer.testing import CliRunner

from workforge.cli import _output_ref_for, app
from workforge.models import CreatedItem, ItemStatus
from workforge.output import output_dir_for, save_json
from workforge.providers.base import DependencyError, PlanningProvider
from workforge.providers.github import GitHubProvider
from workforge.providers.jira import JiraProvider
from workforge.providers.trello import TrelloProvider


def test_guide_is_discoverable_and_runs_without_a_workspace(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    runner = CliRunner()
    help_result = runner.invoke(app, ["--help"])
    assert help_result.exit_code == 0
    assert "workforge guide" in help_result.stdout
    assert "Print the bundled workflow guide" in help_result.stdout

    result = runner.invoke(app, ["guide"])
    assert result.exit_code == 0, result.output
    assert result.stdout.startswith("# WorkForge CLI guide\n")
    assert "workforge complete-task discovered" in result.stdout
    assert "With `dry_run: false`" in result.stdout
    assert not result.stderr


def test_trello_dependency_preview_keeps_json_provider_neutral(tmp_path: Path) -> None:
    (tmp_path / "workforge.yaml").write_text("name: dependencies\n")
    source = tmp_path / "requirements.md"
    source.write_text("## Frontend\nDepends_on: api\n## API\nID: api\n")
    runner = CliRunner()
    args = [str(source), "-w", str(tmp_path)]

    preview = runner.invoke(app, ["preview", *args, "--save"])
    assert preview.exit_code == 0, preview.output
    assert "do not enforce a block" in preview.stderr
    saved = json.loads((tmp_path / "output/requirements/preview.json").read_text())
    assert saved[0]["depends_on"] == ["api"]
    assert saved[1]["requirement_id"] == "api"

    create = runner.invoke(app, ["create", *args, "--dry-run", "--provider", "trello"])
    assert create.exit_code == 0, create.output
    assert "card backlinks" in create.stderr
    assert json.loads(create.stdout) == saved
    github = runner.invoke(app, ["create", *args, "--dry-run", "--provider", "github"])
    assert github.exit_code == 0
    assert not github.stderr


@pytest.mark.parametrize(
    ("provider", "settings", "destination"),
    [
        (
            "github",
            {"owner": "example", "repository": "demo", "project_number": 2},
            "GitHub repository example/demo, Project v2 #2",
        ),
        (
            "jira",
            {"site_url": "https://user:site-secret@example.atlassian.net:8443", "project_key": "DEMO"},
            "Jira project DEMO on example.atlassian.net:8443",
        ),
        ("trello", {"list_id": "demo-list"}, "Trello list demo-list"),
    ],
)
def test_create_dry_run_summary_describes_publication(tmp_path, monkeypatch, provider, settings, destination) -> None:
    config = {
        "name": "demo",
        "default_provider": "trello",
        "providers": {provider: settings},
        "defaults": {"dry_run": False},
    }
    (tmp_path / "workforge.yaml").write_text(json.dumps(config))
    source = tmp_path / "requirements.md"
    source.write_text("## Local demo\nTechnical reference: README.md\n- Write a quickstart\n")

    def unexpected_provider(*args):
        pytest.fail("A summary should not build the provider")

    monkeypatch.setattr("workforge.cli.build_provider", unexpected_provider)
    result = CliRunner().invoke(
        app, ["create", str(source), "-w", str(tmp_path), "--provider", provider, "--dry-run", "--summary"]
    )

    assert result.exit_code == 0, result.output
    assert f"Destination: {destination}" in result.stdout
    assert f"Local output with --execute --save: {tmp_path / 'output/requirements/items.json'}" in result.stdout
    assert "## Local demo\n- [ ] Write a quickstart\nTechnical reference: README.md" in result.stdout
    assert "site-secret" not in result.output
    assert not (tmp_path / "output").exists()


@pytest.mark.parametrize("extra_flags", [[], ["--dry-run", "--execute"]])
def test_create_summary_requires_dry_run_without_execute(extra_flags) -> None:
    result = CliRunner().invoke(app, ["create", "requirements.md", "-w", ".", "--summary", *extra_flags])

    assert result.exit_code == 2
    assert "Use --dry-run without --execute." in Text.from_ansi(result.stderr).plain


@pytest.mark.parametrize(
    ("link_error", "save_fails"),
    [
        (None, False),
        (RuntimeError("sensitive provider response"), False),
        (DependencyError("Check Issues write access."), False),
        (RuntimeError("sensitive provider response"), True),
    ],
)
def test_create_links_dependencies_after_creating_items(tmp_path, monkeypatch, link_error, save_fails) -> None:
    (tmp_path / "workforge.yaml").write_text("name: dependencies\n")
    source = tmp_path / "requirements.md"
    source.write_text("## Frontend\nDepends_on: api\n## API\nID: api\n## Legacy\n")
    if save_fails:
        (tmp_path / "output").touch()
    calls = []

    class Provider:
        supports_dependencies = True

        async def create_requirement(self, requirement):
            calls.append(requirement.title)
            return CreatedItem(provider="fake", id=str(len(calls)), title=requirement.title)

        async def add_dependency(self, item, prerequisite):
            calls.append((item.id, prerequisite.id))
            if link_error:
                raise link_error

    monkeypatch.setattr("workforge.cli.build_provider", lambda *args: Provider())
    result = CliRunner().invoke(app, ["create", str(source), "-w", str(tmp_path), "--execute", "--save"])
    assert calls == ["Frontend", "API", "Legacy", ("1", "2")]
    assert result.exit_code == int(link_error is not None), result.output
    if link_error:
        assert "linking 1 to prerequisite 2 failed" in result.stderr
        assert "sensitive provider response" not in result.output
    if isinstance(link_error, DependencyError):
        assert str(link_error) in result.output
    if save_fails:
        assert "Could not save items.json" in result.stderr
        saved = json.loads(result.stdout)
    else:
        saved = json.loads((tmp_path / "output/requirements/items.json").read_text())
    assert [item["id"] for item in saved] == ["1", "2", "3"]
    assert saved[0]["depends_on"] == ["api"]
    assert saved[1]["requirement_id"] == "api"
    assert saved[2] == {"provider": "fake", "id": "3", "url": None, "title": "Legacy"}


@pytest.mark.parametrize(
    ("failure_position", "save_mode"),
    [(1, "save"), (2, "no-save"), (2, "save"), (2, "existing"), (2, "no-hard-links"), (2, "unwritable")],
)
def test_create_reports_partial_batch_and_saves_recoverable_items(
    tmp_path, monkeypatch, failure_position, save_mode
) -> None:
    (tmp_path / "workforge.yaml").write_text("name: demo\ndefault_provider: jira\n")
    source = tmp_path / "release.plan.md"
    source.write_text("## Frontend\nID: web\nDepends_on: api\n## API\nID: api\n## Legacy\n")
    output = tmp_path / "output"
    items_path = output / "release.plan/items.json"
    previous = '[{"provider": "jira", "id": "WF-27", "title": "Previous batch"}]\n'
    if save_mode == "existing":
        items_path.parent.mkdir(parents=True)
        items_path.write_text(previous)
    if save_mode == "unwritable":
        output.write_text("This file prevents saving output.")
    if save_mode == "no-hard-links":

        def reject_hard_link(*args):
            raise OSError(errno.EOPNOTSUPP, "Hard links unavailable")

        monkeypatch.setattr(Path, "hardlink_to", reject_hard_link)
    submitted = []
    auth = []

    def respond(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            assert request.url.path == "/rest/api/3/issue/WF-12"
            return httpx.Response(200, json={"key": "WF-12", "fields": {"summary": "Frontend"}})
        assert (request.method, request.url.path) == ("POST", "/rest/api/3/issue")
        submitted.append(json.loads(request.content)["fields"]["summary"])
        if len(submitted) == failure_position:
            auth.append(request.headers["Authorization"])
            return httpx.Response(403, json={"errorMessages": [f"Authorization: {auth[-1]} synthetic-api-token"]})
        return httpx.Response(201, json={"key": "WF-12"})

    provider = JiraProvider(
        {"site_url": "https://example.atlassian.net", "project_key": "WF", "issue_type": "Task"},
        {"JIRA_EMAIL": "user@example.com", "JIRA_API_TOKEN": "synthetic-api-token"},
        transport=httpx.MockTransport(respond),
    )
    monkeypatch.setattr("workforge.cli.build_provider", lambda *args: provider)
    runner = CliRunner()
    flags = [] if save_mode == "no-save" else ["--save"]
    result = runner.invoke(app, ["create", str(source), "-w", str(tmp_path), "--execute", *flags])
    assert submitted == ["Frontend", "API"][:failure_position]
    assert result.exit_code == 1, result.output
    assert f"Creating item {failure_position} of 3 failed." in result.stderr
    assert "synthetic-api-token" not in result.output
    assert "Authorization" not in result.output
    assert auth[0] not in result.output

    if failure_position == 1:
        assert not result.stdout
        assert not output.exists()
        return

    created = json.loads(result.stdout)
    assert created == [
        {
            "provider": "jira",
            "id": "WF-12",
            "url": "https://example.atlassian.net/browse/WF-12",
            "title": "Frontend",
            "requirement_id": "web",
            "depends_on": ["api"],
        }
    ]
    if save_mode == "no-save":
        assert not output.exists()
        return
    if save_mode == "unwritable":
        assert "Could not save partial items locally." in result.stderr
        return
    if save_mode == "existing":
        assert items_path.read_text() == previous
    if save_mode in {"existing", "no-hard-links"}:
        (items_path,) = output.glob("release-plan-partial-*/items.json")
        saved_source = items_path.parent.name
    else:
        saved_source = str(source)
    assert json.loads(items_path.read_text()) == created
    assert f"Saved {items_path}" in result.stderr

    status = runner.invoke(app, ["status", saved_source, "-w", str(tmp_path)])
    assert status.exit_code == 0, status.output
    assert [item["id"] for item in json.loads(status.stdout)] == ["WF-12"]


def test_create_saves_github_issue_when_adding_it_to_project_fails(tmp_path, monkeypatch) -> None:
    (tmp_path / "workforge.yaml").write_text("name: demo\ndefault_provider: github\n")
    source = tmp_path / "requirements.md"
    source.write_text("## First issue\nID: first\n## Second issue\n")
    url = "https://github.com/owner/workforge/issues/12"
    paths = []

    def respond(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        payload = json.loads(request.content)
        if request.url.path == "/repos/owner/workforge/issues":
            assert payload["title"] == "First issue"
            return httpx.Response(201, json={"number": 12, "node_id": "issue-node", "html_url": url})
        assert request.url.path == "/graphql"
        if "addProjectV2ItemById" in payload["query"]:
            return httpx.Response(200, json={"errors": [{"message": request.headers["Authorization"]}]})
        return httpx.Response(200, json={"data": {"user": {"projectV2": {"id": "project-node"}}}})

    provider = GitHubProvider(
        {"owner": "owner", "repository": "workforge", "project_number": 1},
        {"GITHUB_TOKEN": "synthetic-project-token"},
        transport=httpx.MockTransport(respond),
    )
    monkeypatch.setattr("workforge.cli.build_provider", lambda *args: provider)
    result = CliRunner().invoke(app, ["create", str(source), "-w", str(tmp_path), "--execute", "--save"])

    assert paths == ["/graphql", "/repos/owner/workforge/issues", "/graphql"]
    assert result.exit_code == 1, result.output
    assert (
        f"Creating item 1 of 2 failed. Issue created at {url}, but adding it to GitHub Project v2 failed."
        in result.stderr
    )
    assert "synthetic-project-token" not in result.output
    created = [{"provider": "github", "id": "12", "url": url, "title": "First issue", "requirement_id": "first"}]
    assert json.loads(result.stdout) == created
    assert json.loads((tmp_path / "output/requirements/items.json").read_text()) == created


@pytest.mark.parametrize(
    "failure_path",
    ["/1/cards", "/1/cards/card-12/checklists", "/1/checklists/tasks-12/checkItems"],
)
def test_create_saves_trello_card_when_writing_its_tasks_fails(tmp_path, monkeypatch, failure_path) -> None:
    (tmp_path / "workforge.yaml").write_text("name: demo\ndefault_provider: trello\n")
    source = tmp_path / "requirements.md"
    source.write_text("## First card\nID: first\n- Write tests\n## Second card\n")
    url = "https://trello.com/c/card-12"
    paths = []

    def respond(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        path = request.url.path
        paths.append(path)
        if path == "/1/cards":
            assert json.loads(request.content)["name"] == "First card"
            if path == failure_path:
                return httpx.Response(
                    403,
                    text=(
                        'Authorization: OAuth oauth_consumer_key="synthetic-card-key", '
                        'oauth_token="synthetic-card-token"'
                    ),
                )
            return httpx.Response(201, json={"id": "card-12", "shortUrl": url})
        if path == failure_path:
            return httpx.Response(
                403,
                text=(
                    'Authorization: OAuth oauth_consumer_key="synthetic-card-key", oauth_token="synthetic-card-token"'
                ),
            )
        assert path == "/1/cards/card-12/checklists"
        return httpx.Response(201, json={"id": "tasks-12"})

    provider = TrelloProvider(
        {"list_id": "list-1"},
        {"TRELLO_API_KEY": "synthetic-card-key", "TRELLO_API_TOKEN": "synthetic-card-token"},
        transport=httpx.MockTransport(respond),
    )
    monkeypatch.setattr("workforge.cli.build_provider", lambda *args: provider)
    result = CliRunner().invoke(app, ["create", str(source), "-w", str(tmp_path), "--execute", "--save"])

    expected_paths = {
        "/1/cards": ["/1/cards"],
        "/1/cards/card-12/checklists": ["/1/cards", failure_path],
        "/1/checklists/tasks-12/checkItems": ["/1/cards", "/1/cards/card-12/checklists", failure_path],
    }
    assert paths == expected_paths[failure_path]
    assert result.exit_code == 1, result.output
    expected_detail = (
        "Check provider state before retrying."
        if failure_path == "/1/cards"
        else "Trello card created, but writing its task checklist failed."
    )
    assert f"Creating item 1 of 2 failed. {expected_detail}" in result.stderr
    assert "synthetic-card-key" not in result.output
    assert "synthetic-card-token" not in result.output
    assert "Authorization: OAuth" not in result.output
    if failure_path == "/1/cards":
        assert not result.stdout
        assert not (tmp_path / "output").exists()
        return
    created = [{"provider": "trello", "id": "card-12", "url": url, "title": "First card", "requirement_id": "first"}]
    assert json.loads(result.stdout) == created
    assert json.loads((tmp_path / "output/requirements/items.json").read_text()) == created


@pytest.mark.parametrize(
    ("provider", "credential_name"),
    [("github", "GITHUB_TOKEN"), ("jira", "JIRA_API_TOKEN"), ("trello", "TRELLO_API_TOKEN")],
)
def test_create_reports_missing_provider_configuration(tmp_path, monkeypatch, provider, credential_name) -> None:
    (tmp_path / "workforge.yaml").write_text(f"name: demo\ndefault_provider: {provider}\n")
    source = tmp_path / "requirements.md"
    source.write_text("## First item\n")
    monkeypatch.delenv(credential_name, raising=False)

    result = CliRunner().invoke(app, ["create", str(source), "-w", str(tmp_path), "--execute", "--save"])

    assert result.exit_code == 1, result.output
    assert "Missing configuration:" in result.stderr
    assert credential_name in result.stderr
    assert not result.stdout
    assert not (tmp_path / "output").exists()


def test_output_dir_for_uses_input_stem_under_workspace_output() -> None:
    output_dir = output_dir_for(
        Path("workspaces/sample-project"),
        Path("workspaces/sample-project/inbox/release-requirements.md"),
    )

    assert output_dir == Path("workspaces/sample-project/output/release-requirements")


def test_output_ref_for_uses_input_file_or_output_name() -> None:
    input_file = Path("inbox/release-requirements.md")

    assert _output_ref_for(input_file, "discovered") == input_file
    assert _output_ref_for(None, "discovered") == Path("discovered")


def test_save_output_writes_json_file(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    input_file = workspace / "inbox" / "requirements.md"
    payload = [{"title": "Fix UI"}]

    output_path = save_json(workspace, input_file, "items.json", payload)

    assert output_path == workspace / "output" / "requirements" / "items.json"
    assert output_path.read_text() == '[\n  {\n    "title": "Fix UI"\n  }\n]\n'


@pytest.mark.parametrize(
    ("adapter", "config", "env"),
    [
        (GitHubProvider, {"owner": "demo", "repository": "sample", "project_number": 1}, {"GITHUB_TOKEN": "example"}),
        (TrelloProvider, {"list_id": "list"}, {"TRELLO_API_KEY": "example", "TRELLO_API_TOKEN": "example"}),
        (
            JiraProvider,
            {"site_url": "https://jira.example.org", "project_key": "DEMO", "issue_type": "Task"},
            {"JIRA_EMAIL": "user@example.org", "JIRA_API_TOKEN": "example"},
        ),
    ],
    ids=["github", "trello", "jira"],
)
@pytest.mark.parametrize("failure", ["connection", "timeout", "rejected"])
def test_discover_reports_safe_failure_without_replacing_items(tmp_path, monkeypatch, adapter, config, env, failure):
    (tmp_path / "workforge.yaml").write_text("name: discovery\n")
    mapping = tmp_path / "output/discovered/items.json"
    mapping.parent.mkdir(parents=True)
    original = '[{"id":"previous"}]\n'
    mapping.write_text(original)
    requests = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(request.url.path)
        if failure == "connection":
            raise httpx.ConnectError("private request details", request=request)
        if failure == "timeout":
            raise httpx.ReadTimeout("private request details", request=request)
        if adapter is JiraProvider and len(requests) == 1:
            return httpx.Response(200, json={"issues": [{"key": "DEMO-1"}], "nextPageToken": "more"})
        return httpx.Response(403, json={"errorMessages": ["private request details"]})

    provider = adapter(config, env, transport=httpx.MockTransport(respond))
    monkeypatch.setattr("workforge.cli.build_provider", lambda *args: provider)
    result = CliRunner().invoke(app, ["discover", "-w", str(tmp_path), "-p", provider.name, "--save"])

    assert len(requests) == (2 if adapter is JiraProvider and failure == "rejected" else 1)
    assert mapping.read_text() == original
    assert isinstance(result.exception, SystemExit)
    assert result.exit_code == 1
    assert not result.stdout
    assert result.stderr == "Discovery failed. Check your connection, workspace configuration and provider access.\n"


@pytest.mark.parametrize("save", [False, True])
def test_preview_output_matches_saved_json(tmp_path: Path, save: bool) -> None:
    (tmp_path / "workforge.yaml").write_text("name: demo\n")
    source = tmp_path / "release.md"
    source.write_text("## Fix UI\n- Review\n")
    args = ["preview", str(source), "-w", str(tmp_path)]
    if save:
        args.append("--save")
    result = CliRunner().invoke(app, args)

    assert result.exit_code == 0, result.output
    assert not result.stderr
    path = tmp_path / "output/release/preview.json"
    if save:
        content = path.read_text()
        assert result.stdout == f"{content}Saved {path}\n"
    else:
        assert not (tmp_path / "output").exists()
        content = result.stdout
    assert content == json.dumps(json.loads(content), indent=2) + "\n"


def _run_jira_discovery(tmp_path, monkeypatch, pages):
    (tmp_path / "workforge.yaml").write_text("name: discovery\n")
    mapping = tmp_path / "output/discovered/items.json"
    mapping.parent.mkdir(parents=True)
    mapping.write_bytes(b"previous\n")
    provider = JiraProvider(
        {"site_url": "https://jira.example.org", "project_key": "DEMO", "issue_type": "Task"},
        {"JIRA_EMAIL": "user@example.org", "JIRA_API_TOKEN": "example"},
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json=pages.pop(0))),
    )
    monkeypatch.setattr("workforge.cli.build_provider", lambda *args: provider)
    result = CliRunner().invoke(app, ["discover", "-w", str(tmp_path), "-p", "jira", "--save"])

    assert not pages
    return result, mapping


def test_jira_discovery_saves_valid_empty_result(tmp_path, monkeypatch):
    result, mapping = _run_jira_discovery(tmp_path, monkeypatch, [{"issues": []}])

    assert result.exit_code == 0
    assert json.loads(result.stdout.splitlines()[0]) == []
    assert json.loads(mapping.read_text()) == []


@pytest.mark.parametrize(
    "page",
    [
        {},
        [],
        {"issues": {}},
        {"issues": None},
        {"issues": [None]},
        {"issues": [{}]},
        {"issues": [{"key": " "}]},
        {"issues": [{"key": "DEMO-2", "fields": None}]},
        {"issues": [{"key": "DEMO-2", "fields": {"summary": ["private"]}}]},
        {"issues": [], "nextPageToken": False},
    ],
)
@pytest.mark.parametrize("later", [False, True])
def test_jira_discovery_rejects_invalid_page(tmp_path, monkeypatch, page, later):
    pages = [{"issues": [{"key": "DEMO-1"}], "nextPageToken": "more"}] if later else []
    pages.append(page)
    result, mapping = _run_jira_discovery(tmp_path, monkeypatch, pages)

    assert result.exit_code == 1
    assert not result.stdout
    assert result.stderr == "Discovery failed. Check your connection, workspace configuration and provider access.\n"
    assert mapping.read_bytes() == b"previous\n"


@pytest.mark.parametrize(("command", "filename"), [("status", "status.json"), ("agent-context", "agent-context.md")])
@pytest.mark.parametrize("failure", ["write", "replace", None])
def test_atomic_output(tmp_path, monkeypatch, command, filename, failure):
    (tmp_path / "workforge.yaml").write_text("name: demo\n")
    path = tmp_path / "output/demo" / filename
    item = ItemStatus(provider="trello", id="1", title="Revisión")

    async def statuses(*args):
        return [item]

    monkeypatch.setattr("workforge.cli._load_item_statuses", statuses)
    runner = CliRunner()
    args = [command, "demo", "-w", str(tmp_path), "--save"]
    first = runner.invoke(app, args)
    assert first.exit_code == 0, first.exception
    original = path.read_bytes()
    assert original.endswith(b"\n") and not original.endswith(b"\n\n")
    if command == "agent-context":
        assert "Revisión" in original.decode("utf-8")
    if os.name == "posix":
        assert path.stat().st_mode & 0o777 == 0o600

    def interrupted_file(**kwargs):
        stream = NamedTemporaryFile(**kwargs)

        def interrupt(content):
            stream.file.write(content[:2])
            raise OSError("write interrupted")

        stream.write = interrupt
        return stream

    def fail_replace(source, target):
        raise OSError("replace failed")

    if failure == "write":
        monkeypatch.setattr("workforge.config.NamedTemporaryFile", interrupted_file)
    elif failure == "replace":
        monkeypatch.setattr(Path, "replace", fail_replace)

    item.title = "Updated"
    result = runner.invoke(app, args)
    assert list(path.parent.iterdir()) == [path]
    if failure:
        assert result.exit_code != 0
        assert isinstance(result.exception, OSError)
        assert "Saved " not in result.output
        assert path.read_bytes() == original
    else:
        assert result.exit_code == 0, result.exception
        assert result.stdout.endswith(f"Saved {path}\n")
        assert b"Updated" in path.read_bytes()
        if os.name == "posix":
            assert path.stat().st_mode & 0o777 == 0o600


@pytest.mark.parametrize(
    "name", ["", " ", ".", "..", "../x", "x/y", "x/", "/x", r"x\y", r"C:\x", "C:x", "a.b", "a.c", "a."]
)
def test_discover_rejects_unsafe_names_before_provider(tmp_path, monkeypatch, name):
    config = tmp_path / "workforge.yaml"
    config.write_text("name: demo\n")
    monkeypatch.setattr("workforge.cli.build_provider", lambda *args: pytest.fail("unexpected provider"))
    result = CliRunner().invoke(app, ["discover", "-w", str(tmp_path), "--output-name", name, "--save"])
    assert result.exit_code == 2
    assert "--output-name" in Text.from_ansi(result.stderr).plain
    assert list(tmp_path.iterdir()) == [config]


@pytest.mark.parametrize("link", ["output", "output/discovered"])
def test_discover_rejects_linked_output_directory(tmp_path, monkeypatch, link):
    (tmp_path / "workforge.yaml").write_text("name: demo\n")
    directory = tmp_path / link
    directory.parent.mkdir(exist_ok=True)
    directory.symlink_to(tmp_path, target_is_directory=True)
    monkeypatch.setattr("workforge.cli.build_provider", lambda *args: pytest.fail("unexpected provider"))
    result = CliRunner().invoke(app, ["discover", "-w", str(tmp_path), "--save"])
    assert result.exit_code == 2
    assert not (tmp_path / "items.json").exists()


@pytest.mark.parametrize(
    ("args", "directory"),
    [
        ([], "discovered"),
        (["--output-name", "release-1"], "release-1"),
        (["inbox/a.b.md", "--output-name", "ignored"], "a.b"),
    ],
)
def test_discover_mapping_destination(tmp_path, monkeypatch, args, directory):
    (tmp_path / "workforge.yaml").write_text("name: demo\n")

    class Provider:
        async def discover_items(self, *args):
            return []

    monkeypatch.setattr("workforge.cli.build_provider", lambda *args: Provider())
    result = CliRunner().invoke(app, ["discover", *args, "-w", str(tmp_path), "--save"])
    assert result.exit_code == 0, result.exception
    assert (tmp_path / "output" / directory / "items.json").read_text() == "[]\n"


@pytest.mark.parametrize("source", ["a.b", "a"])
def test_status_reads_legacy_dotted_discovery_name(tmp_path, monkeypatch, source):
    (tmp_path / "workforge.yaml").write_text("name: demo\n")
    directory = tmp_path / "output/a"
    directory.mkdir(parents=True)
    (directory / "items.json").write_text('[{"provider":"trello","id":"1","title":"Legacy"}]')

    class Provider:
        async def get_item_status(self, item):
            return ItemStatus(provider=item.provider, id=item.id, title=item.title)

    monkeypatch.setattr("workforge.cli.build_provider", lambda *args: Provider())
    result = CliRunner().invoke(app, ["status", source, "-w", str(tmp_path), "-p", "trello"])
    assert result.exit_code == 0, result.exception
    assert json.loads(result.stdout)[0]["title"] == "Legacy"


@pytest.mark.parametrize(
    ("command", "option", "value"),
    [
        ("complete-task", "--task", "task-2"),
        ("comment-item", "--text", "Ready for review"),
        ("move-item", "--status", "doing"),
        ("claim-item", "--assignee", "reviewer"),
    ],
)
@pytest.mark.parametrize(
    "scenario",
    [
        "default",
        "explicit",
        "no-save",
        "missing",
        "ambiguous",
        "absent",
        "invalid-json",
        "invalid-shape",
        "invalid-entry",
        "invalid-item",
        "provider-error",
        "rejected",
        "lost",
        "refresh-error",
        "status-error",
        "save-error",
    ],
)
def test_saved_item_mutation(tmp_path, monkeypatch, command, option, value, scenario):
    (tmp_path / "workforge.yaml").write_text(
        "name: demo\ndefault_provider: github\nproviders:\n  github: {owner: demo}\n  trello: {list_id: todo}\n"
    )
    name = "trello" if scenario == "explicit" else "github"
    target = CreatedItem(provider=name, id="2", title="Fix API")
    other = CreatedItem(provider=name, id="1", title="Fix UI")
    unrelated = target.model_copy(update={"provider": "github" if name == "trello" else "trello"})
    directory = tmp_path / "output/demo"
    directory.mkdir(parents=True)
    mapping = directory / "items.json"
    original = json.dumps([item.model_dump() for item in [unrelated, other, target]])
    original = {
        "absent": None,
        "invalid-json": "private",
        "invalid-shape": "{}",
        "invalid-entry": "[null]",
        "invalid-item": '[{"provider":"github","title":"private"}]',
    }.get(scenario, original)
    if original is not None:
        mapping.write_text(original)
    status = directory / "status.json"
    context = directory / "agent-context.md"
    status.write_text("[]\n")
    context.write_text("Previous\n")

    provider = Mock(spec=PlanningProvider)

    def build_provider(selected, config, env):
        assert selected == name
        assert config == ({"owner": "demo"} if name == "github" else {"list_id": "todo"})
        return provider

    monkeypatch.setattr("workforge.cli.build_provider", build_provider)
    method = command.replace("-", "_")
    operation = getattr(provider, method)
    confirmed = ItemStatus(provider=name, id="2", title="Confirmed")
    refreshed = [ItemStatus(provider=name, id="1", title="Fix UI"), confirmed.model_copy(update={"title": "Updated"})]
    operation.return_value = confirmed
    provider.get_item_status.side_effect = refreshed
    if scenario == "provider-error":
        operation.side_effect = RuntimeError("private provider response")
    if scenario == "rejected":
        request = httpx.Request("POST", "https://example.org/private")
        operation.side_effect = httpx.HTTPStatusError(
            "private rejection", request=request, response=httpx.Response(403, text="private")
        )
    if scenario == "lost":
        operation.side_effect = httpx.ReadTimeout("private request details")
    if scenario == "refresh-error":
        provider.get_item_status.side_effect = RuntimeError("refresh failed")
    if scenario in {"status-error", "save-error"}:
        replace = Path.replace
        failed_path = status if scenario == "status-error" else context

        def fail_replace(source, destination):
            if destination == failed_path:
                raise OSError("private write details")
            return replace(source, destination)

        monkeypatch.setattr(Path, "replace", fail_replace)

    ref = {"missing": "unknown", "ambiguous": "Fix"}.get(scenario, "2")
    args = [command, "demo", "-w", str(tmp_path), "--item", ref]
    if scenario == "explicit":
        args.extend(["--provider", name])
    if scenario == "no-save":
        args.append("--no-save")
    if command == "claim-item" and scenario == "default":
        value = "@me"
    else:
        args.extend([option, value])
    result = CliRunner().invoke(app, args)

    assert (mapping.read_text() if mapping.exists() else None) == original
    success = scenario in {"default", "explicit", "no-save"}
    assert result.exit_code == (0 if success else 1)
    if scenario in {"missing", "ambiguous", "absent", "invalid-json", "invalid-shape", "invalid-entry", "invalid-item"}:
        assert isinstance(result.exception, SystemExit)
        if scenario in {"missing", "ambiguous"}:
            assert result.stderr == "No unique item matched. Check --item and use an exact item ID.\n"
        else:
            assert result.stderr == "Cannot read items.json. Check the saved source and mapping.\n"
        assert provider.mock_calls == []
    else:
        operation.assert_awaited_once_with(target, value)
        if scenario in {"provider-error", "rejected", "lost"}:
            assert isinstance(result.exception, SystemExit)
            assert result.stderr == "Update not confirmed. Check the remote item before retrying.\n"
        elif scenario not in {"refresh-error", "status-error", "save-error"}:
            assert not result.stderr

    mutation = getattr(call, method)(target, value)
    confirmed_json = json.dumps(confirmed.model_dump(), indent=2) + "\n"
    if scenario in {"refresh-error", "status-error", "save-error"}:
        assert isinstance(result.exception, SystemExit)
        status_saved = scenario == "save-error"
        recovery = ["agent-context"] if status_saved else ["status", "agent-context"]
        commands = " then ".join(f"{cmd} --save" for cmd in recovery)
        assert result.stderr == (
            "Update confirmed. Local refresh incomplete. Do not repeat the update. "
            f"Run {commands} with the same source, workspace and provider.\n"
        )
        assert result.stdout == confirmed_json + (f"Saved {status}\n" if status_saved else "")
        assert context.read_bytes() == b"Previous\n"
        if status_saved:
            assert json.loads(status.read_text()) == [item.model_dump() for item in refreshed]
        else:
            assert status.read_bytes() == b"[]\n"
        reads = [call.get_item_status(other), call.get_item_status(target)]
        initial_reads = reads[:1] if scenario == "refresh-error" else reads
        assert provider.mock_calls == [mutation, *initial_reads]

        if scenario != "refresh-error":
            monkeypatch.setattr(Path, "replace", replace)
        for cmd in recovery:
            provider.get_item_status.side_effect = refreshed
            recovered = CliRunner().invoke(app, [cmd, "demo", "-w", str(tmp_path), "-p", name, "--save"])
            assert recovered.exit_code == 0, recovered.exception
        assert provider.mock_calls == [mutation, *initial_reads, *(reads * len(recovery))]
        assert json.loads(status.read_text()) == [item.model_dump() for item in refreshed]
        assert "## Updated\n\nProvider: github\nItem ID: 2" in context.read_text()
        return

    if scenario not in {"default", "explicit"}:
        if scenario in {"provider-error", "rejected", "lost", "no-save"}:
            assert provider.mock_calls == [mutation]
        assert result.stdout == (confirmed_json if scenario == "no-save" else "")
        assert status.read_text() == "[]\n"
        assert context.read_text() == "Previous\n"
        return

    assert provider.mock_calls == [mutation, call.get_item_status(other), call.get_item_status(target)]
    assert json.loads(status.read_text()) == [item.model_dump() for item in refreshed]
    stdout = confirmed_json + f"Saved {status}\n"
    assert result.stdout == stdout + f"Saved {context}\n"
    markdown = context.read_text()
    assert markdown.startswith("# WorkForge Agent Context\n")
    assert "## Fix UI" in markdown
    assert f"## Updated\n\nProvider: {name}\nItem ID: 2" in markdown


@pytest.mark.parametrize("later", [False, True])
@pytest.mark.parametrize("existing", [False, True])
@pytest.mark.parametrize(
    "page",
    [
        {"pageInfo": {"hasNextPage": False}},
        {"nodes": {}, "pageInfo": {"hasNextPage": False}},
        {"nodes": ["private"], "pageInfo": {"hasNextPage": False}},
        {"nodes": []},
        {"nodes": [], "pageInfo": []},
        {"nodes": [], "pageInfo": {}},
        {"nodes": [], "pageInfo": {"hasNextPage": 0}},
        {"nodes": [], "pageInfo": {"hasNextPage": True}},
        {"nodes": [], "pageInfo": {"hasNextPage": True, "endCursor": " "}},
        {"nodes": [], "pageInfo": {"hasNextPage": True, "endCursor": 1}},
    ],
)
def test_github_discovery_rejects_invalid_page(tmp_path, monkeypatch, page, later, existing):
    (tmp_path / "workforge.yaml").write_text("name: discovery\n")
    mapping = tmp_path / "output/discovered/items.json"
    if existing:
        mapping.parent.mkdir(parents=True)
        mapping.write_bytes(b"[]\r\n")

    issue = {"number": 1, "title": "private", "state": "OPEN", "repository": {"nameWithOwner": "demo/sample"}}
    first = {"nodes": [{"content": issue}], "pageInfo": {"hasNextPage": True, "endCursor": "next"}}
    pages = iter([first, page] if later else [page])

    def respond(request: httpx.Request) -> httpx.Response:
        page_data = next(pages, None)
        assert page_data is not None
        items = {"detail": "private", **page_data}
        return httpx.Response(200, json={"data": {"user": {"projectV2": {"items": items}}}})

    provider = GitHubProvider(
        {"owner": "demo", "repository": "sample", "project_number": 1},
        {"GITHUB_TOKEN": "example"},
        transport=httpx.MockTransport(respond),
    )
    monkeypatch.setattr("workforge.cli.build_provider", lambda *args: provider)
    result = CliRunner().invoke(app, ["discover", "-w", str(tmp_path), "-p", "github", "--save"])
    assert result.exit_code == 1
    assert not result.stdout
    assert result.stderr == "Discovery failed. Check your connection, workspace configuration and provider access.\n"
    if existing:
        assert mapping.read_bytes() == b"[]\r\n"
    else:
        assert not mapping.exists()


def _run_trello_discovery(tmp_path, monkeypatch, cards):
    (tmp_path / "workforge.yaml").write_text("name: discovery\n")

    def respond(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/1/lists/list":
            return httpx.Response(200, json={"idBoard": "board"})
        assert request.url.path == "/1/boards/board/cards"
        return httpx.Response(200, content=json.dumps(cards))

    provider = TrelloProvider(
        {"list_id": "list"},
        {"TRELLO_API_KEY": "example-key", "TRELLO_API_TOKEN": "example-token"},
        transport=httpx.MockTransport(respond),
    )
    monkeypatch.setattr("workforge.cli.build_provider", lambda *args: provider)
    return CliRunner().invoke(app, ["discover", "-w", str(tmp_path), "-p", "trello", "--save"])


@pytest.mark.parametrize("existing", [False, True])
@pytest.mark.parametrize(
    "cards",
    [
        {},
        None,
        [None],
        ["private"],
        [{"id": " ", "name": "private"}],
        [{"id": "1", "name": 42}],
        [{"id": "1", "name": "private"}, {"name": "missing id"}],
        [{"id": "1", "name": "private"}, {"id": "2", "closed": True}],
    ],
)
def test_trello_discovery_rejects_invalid_cards(tmp_path, monkeypatch, cards, existing):
    mapping = tmp_path / "output/discovered/items.json"
    if existing:
        mapping.parent.mkdir(parents=True)
        mapping.write_bytes(b'[{"id":"previous"}]\n')

    result = _run_trello_discovery(tmp_path, monkeypatch, cards)
    assert result.exit_code == 1
    assert not result.stdout
    assert result.stderr == "Discovery failed. Check your connection, workspace configuration and provider access.\n"
    if existing:
        assert mapping.read_bytes() == b'[{"id":"previous"}]\n'
    else:
        assert not mapping.exists()


def test_trello_discovery_saves_valid_empty_result(tmp_path, monkeypatch):
    result = _run_trello_discovery(tmp_path, monkeypatch, [])
    assert result.exit_code == 0
    assert json.loads(result.stdout.splitlines()[0]) == []
    assert json.loads((tmp_path / "output/discovered/items.json").read_text()) == []
