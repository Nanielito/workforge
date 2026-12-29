import json
from pathlib import Path

import httpx
import pytest
from typer.testing import CliRunner

from workforge.cli import app
from workforge.providers.github import GitHubProvider

FRONTEND = {"provider": "github", "id": "11", "title": "Frontend", "depends_on": ["api"]}
API = {"provider": "github", "id": "12", "title": "API", "requirement_id": "api"}
COMMAND = ["resume-dependencies", "requirements.md"]


@pytest.fixture
def saved_items(tmp_path: Path, monkeypatch) -> Path:
    def unexpected_provider(*args):
        pytest.fail("Dependency preview must not construct a provider")

    monkeypatch.setattr("workforge.cli.build_provider", unexpected_provider)
    (tmp_path / "workforge.yaml").write_text("name: preview\ndefault_provider: trello\n")
    saved = tmp_path / "output/requirements/items.json"
    saved.parent.mkdir(parents=True)
    return saved


def test_dependency_preview_uses_saved_ids_and_preserves_saved_output(saved_items: Path, tmp_path: Path) -> None:
    legacy = {"provider": "github", "id": "13", "title": "Unlinked legacy item"}
    other_provider = API | {"provider": "trello", "id": "card"}
    original = json.dumps([FRONTEND, other_provider, legacy, API])
    saved_items.write_text(original)

    result = CliRunner().invoke(app, [*COMMAND, "-w", str(tmp_path), "-p", "github"])

    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout) == [{"provider": "github", "item_id": "11", "prerequisite_id": "12"}]
    assert saved_items.read_text() == original
    assert list(saved_items.parent.iterdir()) == [saved_items]


@pytest.mark.parametrize(
    ("items", "message"),
    [
        ([FRONTEND], "depends on unknown requirement ID: api"),
        ([FRONTEND, API | {"provider": "trello"}], "depends on unknown requirement ID: api"),
        ([FRONTEND, API, API | {"id": "13"}], "Duplicate requirement ID: api"),
        ([FRONTEND, API | {"id": "11"}], "Duplicate provider item ID"),
        ([API | {"depends_on": ["api"]}], "cannot depend on itself"),
        ([FRONTEND | {"requirement_id": "frontend"}, API | {"depends_on": ["frontend"]}], "Dependency cycle"),
        ([FRONTEND | {"id": " "}, API], "Invalid saved dependency data"),
        ([FRONTEND | {"depends_on": "api"}, API], "Invalid saved dependency data"),
        ({"provider": "github"}, "Invalid saved dependency data"),
        ([API | {"provider": "trello"}], "No saved items for provider github"),
    ],
)
def test_dependency_preview_rejects_invalid_mappings(saved_items: Path, tmp_path: Path, items, message: str) -> None:
    original = json.dumps(items)
    saved_items.write_text(original)

    result = CliRunner().invoke(app, [*COMMAND, "-w", str(tmp_path), "-p", "github"])

    assert result.exit_code != 0
    assert message in result.stderr
    assert result.stdout == ""
    assert saved_items.read_text() == original


def test_dependency_preview_uses_workspace_default_and_accepts_legacy_output(saved_items: Path, tmp_path: Path) -> None:
    saved_items.write_text(json.dumps([{"provider": "trello", "id": "card", "title": "Legacy"}]))

    result = CliRunner().invoke(app, [*COMMAND, "-w", str(tmp_path)])

    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout) == []


def test_dependency_recovery_retries_partial_failure_without_recreating_items(
    saved_items: Path, tmp_path: Path, monkeypatch
) -> None:
    original = json.dumps(
        [FRONTEND, API, FRONTEND | {"id": "13", "title": "Mobile"}, FRONTEND | {"id": "14", "title": "Docs"}]
    )
    saved_items.write_text(original)
    (tmp_path / "workforge.yaml").write_text(
        "name: recovery\ndefault_provider: github\nproviders:\n  github:\n    owner: owner\n"
        "    repository: workforge\n    project_number: 1\n"
    )
    (tmp_path / ".env").write_text("GITHUB_TOKEN=example-token\n")
    linked = set()
    writes = []

    def respond(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer example-token"
        path = request.url.path
        if request.method == "GET" and path == "/repos/owner/workforge/issues/12":
            return httpx.Response(200, json={"id": 4321})
        assert path.endswith("/dependencies/blocked_by")
        item_id = path.split("/")[-3]
        if request.method == "GET":
            links = [{"id": 4321}] if item_id in linked else []
            return httpx.Response(200, json=links)
        assert request.method == "POST" and json.loads(request.content) == {"issue_id": 4321}
        assert item_id not in linked
        writes.append(item_id)
        if item_id == "13" and writes.count("13") == 1:
            return httpx.Response(503, json={"message": "example-token"})
        linked.add(item_id)
        return httpx.Response(201, json={"id": 4321})

    def build_mocked_provider(name, config, env):
        assert name == "github"
        return GitHubProvider(config, env, transport=httpx.MockTransport(respond))

    monkeypatch.setattr("workforge.cli.build_provider", build_mocked_provider)
    args = [*COMMAND, "-w", str(tmp_path), "--execute"]
    first = CliRunner().invoke(app, args)

    assert first.exit_code == 1, first.output
    results = json.loads(first.stdout)
    assert [(row["item_id"], row["status"]) for row in results] == [
        ("11", "reconciled"),
        ("13", "failed"),
        ("14", "reconciled"),
    ]
    assert results[1]["prerequisite_id"] == "12"
    assert "HTTP 503" in results[1]["error"] and "example-token" not in first.output
    assert "rerun this command with --execute" in first.stderr
    assert saved_items.read_text() == original

    for _ in range(2):
        retry = CliRunner().invoke(app, args)
        assert retry.exit_code == 0, retry.output
        assert all(row["status"] == "reconciled" for row in json.loads(retry.stdout))

    assert writes == ["11", "13", "14", "13"]
    assert linked == {"11", "13", "14"}
    assert saved_items.read_text() == original


def test_dependency_recovery_validates_the_entire_plan_before_connecting(saved_items: Path, tmp_path: Path) -> None:
    saved_items.write_text(json.dumps([FRONTEND, API, FRONTEND | {"id": "13", "depends_on": ["missing"]}]))

    result = CliRunner().invoke(app, [*COMMAND, "-w", str(tmp_path), "-p", "github", "--execute"])

    assert result.exit_code == 2
    assert "depends on unknown requirement ID: missing" in result.stderr
    assert result.stdout == ""
