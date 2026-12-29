from collections.abc import Callable
from io import StringIO
from pathlib import Path
from subprocess import DEVNULL, run

from dotenv import dotenv_values

from workforge.config import load_workspace_config, write_local_file
from workforge.providers.setup import SETUP_CREDENTIALS


class CredentialSetupError(ValueError):
    pass


def save_missing_credentials(workspace: Path, prompt: Callable[[str], str]) -> bool:
    provider = load_workspace_config(workspace).default_provider
    if provider not in SETUP_CREDENTIALS:
        raise CredentialSetupError("Credential setup supports github, jira, and trello.")

    path = workspace / ".env"
    _require_ignored_env(path)
    original = path.read_bytes().decode("utf-8") if path.exists() else ""
    existing = dotenv_values(stream=StringIO(original))
    entries = []
    for key in SETUP_CREDENTIALS[provider]:
        if existing.get(key):
            continue
        value = prompt(key)
        if not value.strip() or not value.isprintable() or "${" in value:
            raise CredentialSetupError(f"Enter a non-empty, literal value for {key}.")
        escaped = value.replace("\\", "\\\\").replace('"', '\\"')
        entries.append(f'{key}="{escaped}"\n')

    if not entries:
        return False
    _require_ignored_env(path)
    if (path.read_bytes().decode("utf-8") if path.exists() else "") != original:
        raise CredentialSetupError("The workspace .env changed during setup. Run the command again.")

    separator = "\n" if original and not original.endswith("\n") else ""
    write_local_file(path, original + separator + "".join(entries))
    return True


def _require_ignored_env(path: Path) -> None:
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise CredentialSetupError("The workspace .env must be a regular file.")
    if (
        run(
            ["git", "-C", str(path.parent), "check-ignore", "--quiet", "--", path.name],
            stdout=DEVNULL,
            stderr=DEVNULL,
            check=False,
        ).returncode
        != 0
    ):
        raise CredentialSetupError("Use an untracked, Git-ignored workspace .env file before entering credentials.")
