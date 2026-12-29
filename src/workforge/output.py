import json
import re
import unicodedata
from pathlib import Path
from tempfile import NamedTemporaryFile, mkdtemp
from typing import Any

from workforge.config import write_local_file
from workforge.models import ItemStatus


def output_dir_for(workspace_path: Path, input_file: Path) -> Path:
    return workspace_path / "output" / input_file.stem


def item_context_path(workspace_path: Path, input_file: Path, status: ItemStatus) -> Path:
    return output_dir_for(workspace_path, input_file) / "items" / f"{slugify(status.title)}.md"


def slugify(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value.casefold())
    normalized = "".join(character for character in normalized if not unicodedata.combining(character))
    normalized = re.sub(r"[^a-z0-9]+", "-", normalized)
    normalized = normalized.strip("-")
    return normalized or "item"


def save_text(workspace_path: Path, input_file: Path, filename: str, payload: str) -> Path:
    output_dir = output_dir_for(workspace_path, input_file)
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / filename
    write_local_file(output_path, payload)
    return output_path


def save_json(workspace_path: Path, input_file: Path, filename: str, payload: Any) -> Path:
    return save_text(workspace_path, input_file, filename, json.dumps(payload, indent=2) + "\n")


def save_partial_creation(workspace: Path, input_file: Path, items: list[dict[str, Any]]) -> Path:
    output_dir = output_dir_for(workspace, input_file)
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / "items.json"
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=output_dir, delete=False) as temporary:
        temporary_path = Path(temporary.name)
        try:
            temporary.write(json.dumps(items, indent=2) + "\n")
            temporary.close()
            # Publish the complete map without replacing an existing batch.
            try:
                path.hardlink_to(temporary_path)
            except OSError:
                prefix = f"{slugify(output_dir.name)[:80]}-partial-"
                recovery_dir = Path(mkdtemp(prefix=prefix, dir=output_dir.parent))
                path = recovery_dir / "items.json"
                temporary_path.replace(path)
        finally:
            temporary_path.unlink(missing_ok=True)
    return path


def save_item_context(path: Path, status: ItemStatus, payload: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    candidate = path
    suffix = slugify(f"{status.provider}-{status.id}")
    attempt = 1
    while True:
        try:
            with candidate.open("x", encoding="utf-8") as stream:
                stream.write(payload)
            break
        except FileExistsError:
            if _matches_context(candidate, status):
                write_local_file(candidate, payload)
                break
            number = "" if attempt == 1 else f"-{attempt}"
            candidate = path.with_name(f"{path.stem}--{suffix}{number}.md")
            attempt += 1
    return candidate


def _matches_context(path: Path, status: ItemStatus) -> bool:
    if path.is_symlink() or not path.is_file():
        return False
    try:
        with path.open(encoding="utf-8") as stream:
            return (
                stream.readline().startswith("# ")
                and stream.readline() == "\n"
                and stream.readline() == f"Provider: {status.provider}\n"
                and stream.readline() == f"Item ID: {status.id}\n"
            )
    except (OSError, UnicodeError):
        return False
