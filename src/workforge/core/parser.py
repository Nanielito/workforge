import re
from collections.abc import Iterable

from workforge.config import WorkspaceConfig
from workforge.core.dependencies import validate_dependency_references
from workforge.core.tasks import split_task_title
from workforge.models import Priority, Requirement, WorkTask

_SectionLine = tuple[str, bool]  # Original text and whether it belongs to a fenced block.

META_PREFIXES = {
    "source": "source",
    "priority": "priority",
    "labels": "labels",
    "namespace": "namespace",
    "milestone": "milestone",
    "technical reference": "technical_reference",
    "id": "requirement_id",
    "depends_on": "depends_on",
}


def parse_markdown_requirements(content: str, config: WorkspaceConfig) -> list[Requirement]:
    sections = _split_h2_sections(content)
    requirements = [_parse_section(title, lines, config) for title, lines in sections]
    validate_dependency_references(requirements)
    return requirements


def fenced_lines(lines: Iterable[str]) -> tuple[set[int], str]:
    """Return literal line indexes including delimiters, and any unclosed marker."""
    fenced = set()
    fence = ""

    for index, line in enumerate(lines):
        literal = bool(fence)
        if match := re.fullmatch(r" {0,3}(`{3,}|~{3,})(.*)", line.rstrip("\r\n")):
            marker, suffix = match.groups()
            if fence:
                if marker.startswith(fence) and not suffix.strip(" \t"):
                    fence = ""
            elif marker.startswith("~") or "`" not in suffix:
                fence = marker
                literal = True

        if literal:
            fenced.add(index)
    return fenced, fence


def _split_h2_sections(content: str) -> list[tuple[str, list[_SectionLine]]]:
    sections: list[tuple[str, list[_SectionLine]]] = []
    current_title: str | None = None
    current_lines: list[_SectionLine] = []
    lines = content.splitlines()
    fenced, _ = fenced_lines(lines)
    for index, line in enumerate(lines):
        literal = index in fenced
        if not literal and line.startswith("## "):
            if current_title:
                sections.append((current_title, current_lines))
            current_title = line.removeprefix("## ").strip()
            current_lines = []
        elif current_title:
            current_lines.append((line, literal))

    if current_title:
        sections.append((current_title, current_lines))

    return sections


def _parse_section(title: str, lines: Iterable[_SectionLine], config: WorkspaceConfig) -> Requirement:
    metadata: dict[str, str] = {}
    description_lines: list[str] = []
    tasks: list[WorkTask] = []
    task_ids: set[str] = set()
    references: list[str] = []

    for line, literal in lines:
        if literal:
            description_lines.append(line)
            continue
        stripped = line.strip()
        if not stripped:
            continue

        key, value = _parse_metadata_line(stripped)
        if key == "technical_reference":
            if not value:
                raise ValueError(f"Empty technical reference in requirement: {title}")
            if value not in references:
                references.append(value)
            continue
        if key:
            if key in {"requirement_id", "depends_on"} and key in metadata:
                raise ValueError(f"Repeated dependency metadata in requirement: {title}")
            metadata[key] = value
            continue

        if stripped.startswith("- "):
            text = stripped.removeprefix("- ").strip()
            task_id, task_title = split_task_title(text)
            if text.startswith("[id:") and task_id is None:
                raise ValueError(f"Invalid task ID syntax in requirement: {title}")
            if task_id is not None:
                if task_id in task_ids:
                    raise ValueError(f"Duplicate task ID {task_id} in requirement: {title}")
                task_ids.add(task_id)
            tasks.append(WorkTask(title=task_title, id=task_id))
            continue

        description_lines.append(stripped)

    labels = _split_csv(metadata.get("labels", ""))
    priority = metadata.get("priority", "medium")
    requirement_id = metadata.get("requirement_id")
    if requirement_id is not None and (not requirement_id or "," in requirement_id):
        raise ValueError(f"Invalid requirement ID in: {title}")

    return Requirement(
        title=title,
        description="\n".join(description_lines),
        source=metadata.get("source", config.defaults.source),
        namespace=metadata.get("namespace", config.defaults.namespace),
        priority=_normalize_priority(priority),
        milestone=metadata.get("milestone"),
        labels=labels,
        tasks=tasks,
        technical_references=references,
        requirement_id=requirement_id,
        depends_on=list(dict.fromkeys(_split_csv(metadata.get("depends_on", "")))),
    )


def _parse_metadata_line(line: str) -> tuple[str | None, str]:
    if ":" not in line:
        return None, ""

    raw_key, raw_value = line.split(":", 1)
    key = raw_key.strip().lower()
    if key not in META_PREFIXES:
        return None, ""

    return META_PREFIXES[key], raw_value.strip()


def _split_csv(value: str) -> list[str]:
    return [part.strip() for part in value.split(",") if part.strip()]


def _normalize_priority(value: str) -> Priority:
    normalized = value.strip().lower()
    if normalized in {"low", "medium", "high", "urgent"}:
        return normalized  # type: ignore[return-value]
    return "medium"
