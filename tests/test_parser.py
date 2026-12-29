import pytest

from workforge.config import WorkspaceConfig
from workforge.core.parser import parse_markdown_requirements


def test_task_ids_are_optional_and_unique_per_requirement() -> None:
    config = WorkspaceConfig(name="test")
    first, second = parse_markdown_requirements(
        "## A\n- [id: review] Review\n- Legacy\n## B\n- [id: review] Other",
        config,
    )
    assert first.model_dump()["tasks"] == [
        {"id": "review", "title": "Review", "done": False},
        {"title": "Legacy", "done": False},
    ]
    assert second.tasks[0].id == "review"
    with pytest.raises(ValueError, match="Duplicate task ID"):
        parse_markdown_requirements("## A\n- [id: review] One\n- [id: review] Two", config)


def test_dependencies_resolve_forward_references() -> None:
    first, second, legacy = parse_markdown_requirements(
        "## Frontend\nID: ui\nDepends_on: api, schema\n## Backend\nID: api\n## Schema\nID: schema\n",
        WorkspaceConfig(name="parser-test"),
    )
    assert first.model_dump()["depends_on"] == ["api", "schema"]
    assert second.model_dump()["requirement_id"] == "api"
    assert "depends_on" not in legacy.model_dump()
    assert (
        "requirement_id"
        not in parse_markdown_requirements("## Legacy", WorkspaceConfig(name="parser-test"))[0].model_dump()
    )


@pytest.mark.parametrize(
    ("markdown", "error"),
    [
        ("## A\nID: a\n## B\nID: a", "Duplicate requirement ID"),
        ("## A\nDepends_on: missing", "unknown requirement ID"),
        ("## A\nID: a\nDepends_on: a", "cannot depend on itself"),
        ("## A\nID: a\nDepends_on: b\n## B\nID: b\nDepends_on: a", "Dependency cycle"),
    ],
)
def test_rejects_invalid_dependencies(markdown: str, error: str) -> None:
    with pytest.raises(ValueError, match=error):
        parse_markdown_requirements(markdown, WorkspaceConfig(name="parser-test"))


def test_technical_references_serialize_only_when_present() -> None:
    requirements = parse_markdown_requirements(
        "## With references\n"
        "Technical reference: docs/adr.md\n"
        "Technical reference: https://example.com/contract\n"
        "Technical reference: docs/adr.md\n"
        "- Implement\n"
        "## Without references\n",
        WorkspaceConfig(name="parser-test"),
    )
    assert requirements[0].model_dump()["technical_references"] == [
        "docs/adr.md",
        "https://example.com/contract",
    ]
    assert [task.title for task in requirements[0].tasks] == ["Implement"]
    assert "technical_references" not in requirements[1].model_dump()


def test_parse_markdown_requirements() -> None:
    config = WorkspaceConfig(
        name="parser-test",
        default_provider="irrelevant-to-parser",
        defaults={
            "source": "manual",
            "namespace": "tests/parser",
        },
    )
    content = """\
# Requirements

## Add audit history

Source: product_review
Priority: high
Milestone: release-2
Labels: reporting, required

Record important changes so operators can review them later.

- Define the events to record
- Add the history view
- Validate retention behavior

## Use workspace defaults

This requirement intentionally omits metadata.
"""

    requirements = parse_markdown_requirements(content, config)

    assert len(requirements) == 2
    assert requirements[0].title == "Add audit history"
    assert requirements[0].source == "product_review"
    assert requirements[0].priority == "high"
    assert requirements[0].milestone == "release-2"
    assert requirements[0].labels == ["reporting", "required"]
    assert len(requirements[0].tasks) == 3
    assert requirements[1].source == "manual"
    assert requirements[1].namespace == "tests/parser"


@pytest.mark.parametrize("marker", ["`", "~"])
def test_fenced_examples_are_literal_description_text(marker: str) -> None:
    fence = marker * 4
    example = (
        f"  {fence}md\n## Example\nID: ignore\nPriority: urgent\n- Example task\n\n"
        f"    indented\n{marker * 3}\n{fence} text\nDepends_on: missing\n{fence}{marker}"
    )
    first, second = parse_markdown_requirements(
        f"## First\nPriority: low\nBefore\n{example}\nAfter\nID: real\n- Real task\n## Second",
        WorkspaceConfig(name="test"),
    )
    assert (first.title, second.title) == ("First", "Second")
    assert first.description == f"Before\n{example}\nAfter"
    assert first.priority == "low"
    assert first.requirement_id == "real"
    assert [task.title for task in first.tasks] == ["Real task"]


def test_unclosed_fence_keeps_the_rest_of_the_file_literal() -> None:
    example = "```md\n~~~\n## Example\n- Example task"
    (item,) = parse_markdown_requirements(
        f"~~~\n## Preamble example\n~~~\n## Real\n{example}", WorkspaceConfig(name="test")
    )
    assert item.title == "Real"
    assert item.description == example
    assert not item.tasks
