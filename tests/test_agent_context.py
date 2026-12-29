from pathlib import Path

import httpx
import pytest
from typer.testing import CliRunner

from workforge.cli import (
    _build_agent_context,
    _build_item_context,
    _find_created_item,
    _find_created_item_by_title,
    _find_item_status,
    _load_created_items,
    _load_documentation_impacts,
    _load_technical_references,
    app,
)
from workforge.config import WorkspaceConfig, WorkspaceRuntime
from workforge.models import CreatedItem, ItemStatus, TaskStatus
from workforge.output import item_context_path, slugify
from workforge.providers.trello import TrelloProvider


def test_context_commands_reload_impacts_and_skip_ambiguous_references(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "workforge.yaml").write_text("name: test\n")
    source = tmp_path / "requirements.md"
    source.write_text(
        "## Ambiguous\nTechnical reference: docs/ambiguous.md\n## AMBIGUOUS\n## Legacy\n- Existing task\n"
    )
    output = tmp_path / "output" / source.stem
    output.mkdir(parents=True)
    (output / "items.json").write_text(
        '[{"provider":"trello","id":"1","title":"Ambiguous"},{"provider":"trello","id":"2","title":"Legacy"}]'
    )

    def respond(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        parts = request.url.path.split("/")
        assert parts[1:3] == ["1", "cards"]
        assert parts[3] in {"1", "2"}
        if parts[4:] == ["checklists"]:
            return httpx.Response(200, json=[])
        assert not parts[4:]
        return httpx.Response(200, json={"id": parts[3]})

    def build_provider(name, config, env):
        assert name == "trello"
        return TrelloProvider(
            {"list_id": "test-list"},
            {"TRELLO_API_KEY": "test-key", "TRELLO_API_TOKEN": "test-token"},
            transport=httpx.MockTransport(respond),
        )

    def unexpected_provider(*args):
        pytest.fail("Recording a local suggestion must not construct a provider")

    options = [str(source), "--workspace", str(tmp_path)]
    runner = CliRunner()
    monkeypatch.setattr("workforge.cli.build_provider", unexpected_provider)
    result = runner.invoke(
        app,
        [
            "record-documentation-impact",
            *options,
            "--item",
            "1",
            "--document",
            "docs/review.md",
            "--reason",
            "Check the contract",
            "--provenance",
            "test review",
        ],
    )
    assert result.exit_code == 0, result.exception

    monkeypatch.setattr("workforge.cli.build_provider", build_provider)
    unsaved = runner.invoke(app, ["agent-context", *options])
    assert unsaved.exit_code == 0, unsaved.output
    assert not (output / "agent-context.md").exists()
    result = runner.invoke(app, ["agent-context", *options, "--save"])
    assert result.exit_code == 0, result.exception
    path = output / "agent-context.md"
    context = path.read_text()
    assert context.endswith("\n") and not context.endswith("\n\n")
    assert unsaved.stdout == context + "\n"
    assert result.stdout == f"{unsaved.stdout}Saved {path}\n"
    assert not unsaved.stderr and not result.stderr
    assert "docs/review.md" in context
    assert "Technical References" not in context
    assert "## Legacy" in context

    for item, expected in [("1", True), ("2", False)]:
        result = runner.invoke(app, ["item-context", *options, "--item", item])
        assert result.exit_code == 0, result.exception
        assert ("docs/review.md" in result.stdout) is expected
        assert "Technical References" not in result.stdout


def test_record_documentation_impact_is_local_and_scoped(tmp_path: Path) -> None:
    source = Path("discovered")
    (tmp_path / "workforge.yaml").write_text("name: test\n")
    output = tmp_path / "output" / source.stem
    output.mkdir(parents=True)
    (output / "items.json").write_text('[{"provider":"trello","id":"1","title":"Item"}]')
    command = [
        "record-documentation-impact",
        str(source),
        "--workspace",
        str(tmp_path),
        "--item",
        "1",
        "--document",
        "docs/adr.md",
        "--reason",
        "Contract changed",
        "--provenance",
        "review agent",
        "--evidence",
        "src/models.py",
    ]
    runner = CliRunner()
    for _ in range(2):
        result = runner.invoke(app, command)
        assert result.exit_code == 0, result.exception

    impacts = _load_documentation_impacts(tmp_path, source)
    assert len(impacts) == 1
    status = ItemStatus(provider="trello", id="1", title="Item")
    other = ItemStatus(provider="github", id="1", title="Other")
    assert "docs/adr.md — Contract changed (Source: review agent) Evidence: src/models.py" in (
        _build_agent_context([status, other], impacts=impacts)
    )
    assert "docs/adr.md" in _build_item_context(status, impacts=impacts)
    assert "docs/adr.md" not in _build_item_context(other, impacts=impacts)


def test_context_uses_saved_title_to_match_references(tmp_path: Path) -> None:
    runtime = WorkspaceRuntime(path=tmp_path, config=WorkspaceConfig(name="test"))
    source = tmp_path / "requirements.md"
    output = tmp_path / "output" / "requirements"
    output.mkdir(parents=True)
    (output / "items.json").write_text('[{"provider":"trello","id":"1","title":"Original title"}]')
    source.write_text("## Original title\nTechnical reference: docs/adr.md\n")
    status = ItemStatus(provider="trello", id="1", title="Renamed remotely")

    references = _load_technical_references(runtime, source, None)
    assert "- docs/adr.md" in _build_agent_context([status], references)
    assert "- docs/adr.md" in _build_item_context(status, references[status.id])
    source.write_text(source.read_text() + "\n## ORIGINAL TITLE\n")
    assert _load_technical_references(runtime, source, None) == {}
    assert _load_technical_references(runtime, tmp_path / "discovered", None) == {}


def test_load_created_items_filters_by_provider(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    output_dir = workspace / "output" / "requirements"
    output_dir.mkdir(parents=True)
    (output_dir / "items.json").write_text(
        """
[
  {
    "provider": "provider-a",
    "id": "item-1",
    "url": "https://provider-a.example/items/1",
    "title": "Fix UI"
  },
  {
    "provider": "provider-b",
    "id": "item-2",
    "url": "https://provider-b.example/items/2",
    "title": "Fix UI"
  }
]
"""
    )

    items = _load_created_items(workspace, workspace / "inbox" / "requirements.md", "provider-a")

    assert len(items) == 1
    assert items[0].id == "item-1"
    assert items[0].title == "Fix UI"


def test_build_agent_context_groups_pending_and_completed_tasks() -> None:
    context = _build_agent_context(
        [
            ItemStatus(
                provider="test-provider",
                id="item-1",
                url="https://provider.example/items/1",
                title="Fix UI",
                tasks=[
                    TaskStatus(title="Add status panel", done=False),
                    TaskStatus(title="Remove empty template", done=True),
                ],
            )
        ]
    )

    assert "# WorkForge Agent Context" in context
    assert "## Fix UI" in context
    assert "Progress: 1/2 tasks complete" in context
    assert "### Pending Tasks\n\n- Add status panel" in context
    assert "### Completed Tasks\n\n- Remove empty template" in context


def test_find_created_item_matches_by_id_exact_title_or_unique_partial() -> None:
    items = [
        CreatedItem(provider="test-provider", id="item-1", title="Fix UI"),
        CreatedItem(provider="test-provider", id="item-2", title="Deploy app"),
    ]

    assert _find_created_item(items, "item-1").title == "Fix UI"
    assert _find_created_item(items, "Fix UI").id == "item-1"
    assert _find_created_item(items, "Deploy").id == "item-2"


def test_find_created_item_rejects_ambiguous_partial_matches() -> None:
    items = [
        CreatedItem(provider="test-provider", id="item-1", title="Fix UI"),
        CreatedItem(provider="test-provider", id="item-2", title="Fix template"),
    ]

    with pytest.raises(ValueError, match="Multiple items matched"):
        _find_created_item(items, "Fix")


def test_find_created_item_by_title_does_not_use_partial_matches() -> None:
    items = [CreatedItem(provider="provider-a", id="item-1", title="Fix UI")]

    with pytest.raises(ValueError, match="Item title not found: Fix"):
        _find_created_item_by_title(items, "Fix")


def test_find_item_status_matches_by_id_exact_title_or_unique_partial() -> None:
    statuses = [
        ItemStatus(provider="test-provider", id="item-1", title="Fix UI"),
        ItemStatus(provider="test-provider", id="item-2", title="Deploy app"),
    ]

    assert _find_item_status(statuses, "item-1").title == "Fix UI"
    assert _find_item_status(statuses, "Fix UI").id == "item-1"
    assert _find_item_status(statuses, "Deploy").id == "item-2"


def test_build_item_context_focuses_on_one_item() -> None:
    context = _build_item_context(
        ItemStatus(
            provider="test-provider",
            id="item-1",
            url="https://provider.example/items/1",
            title="Fix UI",
            tasks=[
                TaskStatus(id="task-1", title="Add status panel", done=False),
                TaskStatus(id="task-2", title="Remove empty template", done=True),
            ],
        )
    )

    assert context.startswith("# Fix UI")
    assert "Progress: 1/2 tasks complete" in context
    assert "## Implementation Focus" in context
    assert "- Add status panel (`task-1`)" in context
    assert "- Remove empty template (`task-2`)" in context
    assert '--item "item-1"' in context


def test_slugify_and_item_context_path() -> None:
    status = ItemStatus(provider="test-provider", id="item-1", title="Improve post-install UI")

    assert slugify(status.title) == "improve-post-install-ui"
    assert item_context_path(Path("workspace"), Path("inbox/product-review.md"), status) == Path(
        "workspace/output/product-review/items/improve-post-install-ui.md"
    )


@pytest.mark.parametrize("order", [("1", "2"), ("2", "1")])
def test_item_context_saves_colliding_titles_separately(tmp_path: Path, monkeypatch, order) -> None:
    (tmp_path / "workforge.yaml").write_text("name: demo\n")
    items = {
        "1": ItemStatus(provider="trello", id="1", title="API v2"),
        "2": ItemStatus(provider="trello", id="2", title="API-v2"),
    }

    async def statuses(*args):
        return list(items.values())

    monkeypatch.setattr("workforge.cli._load_item_statuses", statuses)
    directory = tmp_path / "output/demo/items"

    def save(item_id: str, expected: Path) -> None:
        result = CliRunner().invoke(app, ["item-context", "demo", "-w", str(tmp_path), "-i", item_id, "--save"])
        assert result.exit_code == 0, result.output
        assert result.stdout.rstrip().endswith(f"Saved {expected}")
        assert expected.read_text() == _build_item_context(items[item_id])

    first, second = order
    primary = directory / "api-v2.md"
    alternate = directory / f"api-v2--trello-{second}.md"
    save(first, primary)
    save(second, alternate)
    items[second].closed = True
    save(second, alternate)
    assert primary.read_text() == _build_item_context(items[first])
    items[first].closed = True
    save(first, primary)
    assert alternate.read_text() == _build_item_context(items[second])


def test_item_context_preserves_unknown_files_and_other_providers(tmp_path: Path, monkeypatch) -> None:
    (tmp_path / "workforge.yaml").write_text("name: demo\n")
    directory = tmp_path / "output/demo/items"
    directory.mkdir(parents=True)
    primary = directory / "api.md"
    primary.write_text("Personal notes\n\nProvider: trello\nItem ID: 1\n")
    alternate = directory / "api--trello-1.md"
    other = _build_item_context(ItemStatus(provider="github", id="1", title="API"))
    alternate.write_text(other)
    item = ItemStatus(provider="trello", id="1", title="API")

    async def statuses(*args):
        return [item]

    monkeypatch.setattr("workforge.cli._load_item_statuses", statuses)
    expected = directory / "api--trello-1-2.md"
    for closed in (False, True):
        item.closed = closed
        result = CliRunner().invoke(app, ["item-context", "demo", "-w", str(tmp_path), "-i", "1", "--save"])
        assert result.exit_code == 0, result.output
        assert result.stdout.rstrip().endswith(f"Saved {expected}")
        assert expected.read_text() == _build_item_context(item)
    assert primary.read_text() == "Personal notes\n\nProvider: trello\nItem ID: 1\n"
    assert alternate.read_text() == other
