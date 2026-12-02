from typing import Any

from workforge.providers.base import PlanningProvider
from workforge.providers.github import GitHubProvider
from workforge.providers.jira import JiraProvider
from workforge.providers.trello import TrelloProvider


_PROVIDERS = {"trello": TrelloProvider, "github": GitHubProvider, "jira": JiraProvider}


def dependency_preview_note(name: str) -> str | None:
    provider = _PROVIDERS.get(name)
    return provider.dependency_preview_note if provider else None

def build_provider(name: str, config: dict[str, Any], env: dict[str, str] | None = None) -> PlanningProvider:
    provider = _PROVIDERS.get(name)
    if provider is None:
        raise ValueError(f"Unknown provider: {name}")
    return provider(config, env or {})
