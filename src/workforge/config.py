from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

import yaml
from dotenv import dotenv_values
from pydantic import BaseModel, Field


class WorkspaceDefaults(BaseModel):
    source: str = "manual"
    namespace: str = "default"
    dry_run: bool = True


class WorkspaceConfig(BaseModel):
    name: str
    default_provider: str = "trello"
    providers: dict[str, dict[str, Any]] = Field(default_factory=dict)
    defaults: WorkspaceDefaults = Field(default_factory=WorkspaceDefaults)


class WorkspaceRuntime(BaseModel):
    path: Path
    config: WorkspaceConfig
    env: dict[str, str] = Field(default_factory=dict)


def save_setup_config(
    path: Path, template: dict[str, Any], provider: str, settings: dict[str, Any], replace: bool
) -> None:
    existing = path.exists()
    raw = yaml.safe_load(path.read_text()) if existing else template
    config = WorkspaceConfig.model_validate(raw)
    original = yaml.safe_dump(raw, sort_keys=False) if existing else None
    if existing and config.default_provider != provider and not replace:
        raise ValueError("The workspace uses a different default provider. Use --replace-settings to change it.")

    providers = raw.setdefault("providers", {})
    current = providers.get(provider, {})
    scaffold = template["providers"][provider]
    # A complete init template has defaults alongside its destination placeholders.
    allow_replace = replace or not existing or current == scaffold
    _merge_setup_settings(current, settings, scaffold, allow_replace)
    providers[provider] = current
    raw["default_provider"] = provider
    WorkspaceConfig.model_validate(raw)
    updated = yaml.safe_dump(raw, sort_keys=False)
    if updated == original:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    write_local_file(path, updated)


def write_local_file(path: Path, content: str) -> None:
    with NamedTemporaryFile(mode="w", encoding="utf-8", newline="", dir=path.parent, delete=False) as temporary:
        temporary_path = Path(temporary.name)
        try:
            temporary.write(content)
            temporary.close()
            temporary_path.replace(path)
        finally:
            temporary_path.unlink(missing_ok=True)


def _merge_setup_settings(
    current: dict[str, Any], settings: dict[str, Any], scaffold: dict[str, Any], replace: bool
) -> None:
    for key, value in settings.items():
        previous = current.get(key)
        default = scaffold.get(key)
        is_placeholder = isinstance(default, str) and default.startswith("replace-with-") and previous == default
        if isinstance(previous, dict) and isinstance(value, dict):
            _merge_setup_settings(previous, value, default if isinstance(default, dict) else {}, replace)
        elif previous in (None, "", value) or is_placeholder or replace:
            current[key] = value
        else:
            raise ValueError(f"Setup would change an existing value for {key}. Use --replace-settings to allow it.")


def load_workspace_config(workspace_path: Path) -> WorkspaceConfig:
    config_path = workspace_path / "workforge.yaml"
    if not config_path.exists():
        raise FileNotFoundError(f"Workspace config not found: {config_path}")

    raw_config = yaml.safe_load(config_path.read_text()) or {}
    return WorkspaceConfig.model_validate(raw_config)


def load_workspace(workspace_path: Path) -> WorkspaceRuntime:
    config = load_workspace_config(workspace_path)
    env_path = workspace_path / ".env"
    env = (
        {key: value for key, value in dotenv_values(env_path).items() if value is not None} if env_path.exists() else {}
    )
    return WorkspaceRuntime(
        path=workspace_path,
        config=config,
        env=env,
    )
