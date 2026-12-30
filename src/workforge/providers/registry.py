import re
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from workforge.config import load_workspace
from workforge.providers.base import PlanningProvider
from workforge.providers.github import GitHubProvider
from workforge.providers.jira import JiraProvider
from workforge.providers.trello import TrelloProvider

_PROVIDERS: dict[str, type[TrelloProvider | GitHubProvider | JiraProvider]] = {
    "trello": TrelloProvider,
    "github": GitHubProvider,
    "jira": JiraProvider,
}


def dependency_preview_note(name: str) -> str | None:
    provider = _PROVIDERS.get(name)
    return provider.dependency_preview_note if provider else None


def describe_destination(name: str, config: dict[str, Any]) -> str:
    match name:
        case "github":
            owner = config.get("owner")
            repo = config.get("repository")
            project = config.get("project_number")
            if _destination_parts(owner, repo) and type(project) is int and project > 0:
                return f"GitHub repository {owner}/{repo}, Project v2 #{project}"
        case "jira":
            project = config.get("project_key")
            site_url = config.get("site_url")
            if _destination_parts(project) and isinstance(site_url, str):
                try:
                    site = urlsplit(site_url)
                    port = site.port
                except ValueError:
                    raise ValueError("Invalid Jira destination URL.") from None
                if site.scheme == "https" and site.hostname:
                    host = site.hostname
                    if port is not None:
                        host = f"{host}:{port}"
                    return f"Jira project {project} on {host}"
        case "trello":
            list_id = config.get("list_id")
            if _destination_parts(list_id):
                return f"Trello list {list_id}"
        case _:
            raise ValueError("Unknown provider.")
    raise ValueError(f"Configure the {name} destination before previewing publication.")


def _destination_parts(*values: Any) -> bool:
    return all(isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_.-]+", value) for value in values)


def build_provider(name: str, config: dict[str, Any], env: dict[str, str] | None = None) -> PlanningProvider:
    provider = _PROVIDERS.get(name)
    if provider is None:
        raise ValueError(f"Unknown provider: {name}")
    return provider(config, env or {})


def load_workspace_provider(workspace: Path, provider: str | None) -> PlanningProvider:
    runtime = load_workspace(workspace)
    name = provider or runtime.config.default_provider
    return build_provider(name, runtime.config.providers.get(name, {}), runtime.env)
