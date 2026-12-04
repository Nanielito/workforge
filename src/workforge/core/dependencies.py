import json
from graphlib import CycleError, TopologicalSorter
from pathlib import Path
from typing import Annotated, TypeVar

from pydantic import Field

from workforge.models import CreatedItem, Requirement


NonBlank = Annotated[str, Field(pattern=r"\S")]


class SavedDependencyItem(CreatedItem):
    id: NonBlank
    requirement_id: NonBlank | None = None
    depends_on: list[NonBlank] = Field(default_factory=list)


DependencyItem = TypeVar("DependencyItem", Requirement, SavedDependencyItem)


def validate_dependency_references(items: list[DependencyItem]) -> dict[str, DependencyItem]:
    by_ref: dict[str, DependencyItem] = {}
    for item in items:
        ref = item.requirement_id
        if ref is None:
            continue
        if ref in by_ref:
            raise ValueError(f"Duplicate requirement ID: {ref}")
        by_ref[ref] = item

    for item in items:
        for ref in item.depends_on:
            if ref == item.requirement_id:
                raise ValueError(f"{item.title} cannot depend on itself")
            if ref not in by_ref:
                raise ValueError(f"{item.title} depends on unknown requirement ID: {ref}")

    try:
        TopologicalSorter({ref: item.depends_on for ref, item in by_ref.items()}).prepare()
    except CycleError as error:
        raise ValueError(f"Dependency cycle: {' -> '.join(error.args[1])}") from None
    return by_ref


def load_dependency_pairs(path: Path, provider: str) -> list[tuple[SavedDependencyItem, SavedDependencyItem]]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, list) or any(
            not isinstance(row, dict) or not isinstance(row.get("provider"), str) for row in raw
        ):
            raise ValueError
        items = [SavedDependencyItem.model_validate(row) for row in raw if row["provider"] == provider]
    except ValueError:
        raise ValueError("Invalid saved dependency data in items.json.") from None

    if not items:
        raise ValueError(f"No saved items for provider {provider}.")
    if len({item.id for item in items}) != len(items):
        raise ValueError("Duplicate provider item ID in items.json.")
    by_ref = validate_dependency_references(items)
    return [(item, by_ref[ref]) for item in items for ref in dict.fromkeys(item.depends_on)]
