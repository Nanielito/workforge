import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from workforge.cli import app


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
