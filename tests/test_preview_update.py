import json

import httpx
import pytest
from typer.testing import CliRunner

from workforge.cli import app
from workforge.providers.github import GitHubProvider


@pytest.mark.parametrize("mode", ["unchanged", "changed", "forbidden", "malformed", "unmatched"])
def test_preview_update_is_read_only_and_returns_json(tmp_path, monkeypatch, mode):
    (tmp_path / "workforge.yaml").write_text(
        "name: sample\ndefault_provider: github\nproviders:\n"
        "  github: {owner: example, repository: studio, project_number: 5}\n"
    )
    (tmp_path / ".env").write_text("GITHUB_TOKEN=fixture-value\n")
    source = tmp_path / "Área de revisión.md"
    title = "Different title" if mode == "unmatched" else "Example"
    extra = "- [id: new] Nueva tarea\n" if mode == "changed" else ""
    source.write_text(f"## {title}\n- [id: initial] Revisión\n{extra}", encoding="utf-8")
    mapping = tmp_path / "output" / source.stem / "items.json"
    mapping.parent.mkdir(parents=True)
    mapping.write_text(json.dumps([{"provider": "github", "id": "63", "title": "Example"}]))
    before = (source.read_bytes(), mapping.read_bytes())
    requests = []

    def respond(request):
        requests.append(request.method)
        assert request.method == "GET"
        assert request.url.path == "/repos/example/studio/issues/63"
        if mode == "malformed":
            return httpx.Response(200, json=["Private response fixture-value"])
        if mode == "forbidden":
            return httpx.Response(403, json={"message": "Private response fixture-value"})
        return httpx.Response(
            200,
            json={
                "number": 63,
                "title": "Example",
                "state": "closed",
                "body": "## Tasks\n\n- [x] [id: initial] Revisión",
            },
        )

    monkeypatch.setattr(
        "workforge.cli.build_provider",
        lambda name, config, env: GitHubProvider(config, env, transport=httpx.MockTransport(respond)),
    )
    result = CliRunner().invoke(app, ["preview-update", str(source), "-w", str(tmp_path)])
    payload = json.loads(result.stdout)
    assert requests == ([] if mode == "unmatched" else ["GET"])
    assert (source.read_bytes(), mapping.read_bytes()) == before
    assert list(mapping.parent.iterdir()) == [mapping]
    if mode in {"forbidden", "malformed", "unmatched"}:
        assert result.exit_code == 1
        assert payload["error"]["step"] == ("resolve" if mode == "unmatched" else "read")
        assert "Private response" not in result.output
        assert "fixture-value" not in result.output
        return

    assert result.exit_code == 0, result.output
    (comparison,) = payload["items"]
    assert comparison["repository"] == "example/studio"
    assert comparison["project_number"] == 5
    assert comparison["current"]["id"] == "63"
    assert comparison["current"]["closed"]
    tasks = [{"id": "initial", "title": "Revisión", "done": True}]
    assert comparison["current"]["tasks"] == tasks
    assert comparison["changed"] == (mode == "changed")
    if mode == "changed":
        tasks.append({"id": "new", "title": "Nueva tarea", "done": False})
    assert comparison["projected"]["tasks"] == tasks


@pytest.mark.parametrize("fence", ["```", "~~~"])
def test_preview_matches_fenced_issue_update_and_retry(tmp_path, monkeypatch, fence) -> None:
    (tmp_path / "workforge.yaml").write_text("name: demo\ndefault_provider: github\n")
    source = tmp_path / "demo.md"
    source.write_text("## Demo\n- Actual\n- Added\n")
    mapping = tmp_path / "output/demo/items.json"
    mapping.parent.mkdir(parents=True)
    mapping.write_text('[{"provider":"github","id":"63","title":"Demo"}]')
    example = f"{fence}md\n## Tasks\n- [x] Added\n{fence}\n\n"
    original = example + "## Tasks\n\n- [x] Actual"
    issue = {"number": 63, "title": "Demo", "state": "open", "body": original}
    methods = []

    def respond(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/repos/example/studio/issues/63"
        methods.append(request.method)
        if request.method == "PATCH":
            payload = json.loads(request.content)
            assert payload == {"body": original + "\n- [ ] Added"}
            issue.update(payload)
        return httpx.Response(200, json=issue)

    provider = GitHubProvider(
        {"owner": "example", "repository": "studio", "project_number": 5},
        {"GITHUB_TOKEN": "example"},
        transport=httpx.MockTransport(respond),
    )
    monkeypatch.setattr("workforge.cli.build_provider", lambda *args: provider)
    runner = CliRunner()
    args = [str(source), "-w", str(tmp_path)]
    preview = runner.invoke(app, ["preview-update", *args])
    assert preview.exit_code == 0, preview.output
    assert methods == ["GET"]
    (comparison,) = json.loads(preview.stdout)["items"]
    assert comparison["changed"]
    for _ in range(2):
        result = runner.invoke(app, ["update", *args, "--execute", "--no-save"])
        assert result.exit_code == 0, result.output
        assert json.loads(result.stdout) == [comparison["projected"]]
    assert methods == ["GET", "GET", "PATCH", "GET"]


@pytest.mark.parametrize("command", ["status", "preview-update", "complete-task", "update"])
@pytest.mark.parametrize("separator", ["", "## Notes\nPrivate notes\n"])
def test_ambiguous_task_sections_are_read_only(tmp_path, monkeypatch, command, separator):
    (tmp_path / "workforge.yaml").write_text("name: demo\ndefault_provider: github\n")
    source = tmp_path / "demo.md"
    source.write_text("## Demo\n- Second\n")
    mapping = tmp_path / "output/demo/items.json"
    mapping.parent.mkdir(parents=True)
    mapping.write_text('[{"provider":"github","id":"63","title":"Demo"}]')
    body = f"## Tasks\n- [ ] First\n{separator}## Tasks\n- [ ] Second"
    methods = []

    def respond(request):
        methods.append(request.method)
        return httpx.Response(200, json={"number": 63, "title": "Demo", "state": "open", "body": body})

    provider = GitHubProvider(
        {"owner": "example", "repository": "studio", "project_number": 5},
        {"GITHUB_TOKEN": "example"},
        transport=httpx.MockTransport(respond),
    )
    monkeypatch.setattr("workforge.cli.build_provider", lambda *args: provider)
    args = [command, str(source), "-w", str(tmp_path)]
    if command == "complete-task":
        args.extend(["--item", "63", "--task", "First"])
    if command == "update":
        args.append("--execute")
    result = CliRunner().invoke(app, args)
    assert methods == ["GET"]
    assert result.exit_code != 0
    assert "Private notes" not in result.output
    if command == "preview-update":
        error = json.loads(result.stdout)["error"]
        assert error["step"] == "read"
        assert "Merge" in error["message"]
    else:
        assert "Merge" in result.stderr
        assert not result.stdout
    assert list(mapping.parent.iterdir()) == [mapping]
