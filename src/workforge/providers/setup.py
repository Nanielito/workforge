from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

NonEmpty = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, strict=True)]

SETUP_CREDENTIALS = {
    "github": ("GITHUB_TOKEN",),
    "jira": ("JIRA_EMAIL", "JIRA_API_TOKEN"),
    "trello": ("TRELLO_API_KEY", "TRELLO_API_TOKEN"),
}


class SetupSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class WorkflowValues(SetupSettings):
    todo: NonEmpty
    doing: NonEmpty
    done: NonEmpty


class JiraStatus(SetupSettings):
    values: WorkflowValues


class GitHubStatus(JiraStatus):
    field: NonEmpty


class GitHubSettings(SetupSettings):
    owner: NonEmpty
    repository: NonEmpty
    project_number: Annotated[int, Field(gt=0)]
    status: GitHubStatus


class JiraSettings(SetupSettings):
    site_url: Annotated[str, StringConstraints(pattern=r"^https://[A-Za-z0-9.-]+/?$")]
    project_key: NonEmpty
    issue_type: NonEmpty
    status: JiraStatus


class TrelloSettings(SetupSettings):
    list_id: NonEmpty
    lists: WorkflowValues


def parse_setup_settings(provider: str, settings: str) -> dict[str, Any]:
    schemas: dict[str, type[SetupSettings]] = {"github": GitHubSettings, "jira": JiraSettings, "trello": TrelloSettings}
    schema = schemas.get(provider)
    if schema is None:
        raise ValueError("Setup supports github, jira, and trello.")
    try:
        return schema.model_validate_json(settings).model_dump()
    except ValidationError:
        raise ValueError(
            "Invalid provider settings. Check the setup settings documented for the selected provider."
        ) from None
