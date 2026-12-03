import json
from pathlib import Path

import httpx
import pytest
import yaml
from typer.testing import CliRunner

from workforge.cli import app
from workforge.config import load_workspace
from workforge.providers.registry import build_provider


STATES = {"todo": "Todo", "doing": "In Progress", "done": "Done"}
SETTINGS = {
    "github": {
        "owner": "octocat",
        "repository": "example",
        "project_number": 7,
        "status": {"field": "Status", "values": STATES},
    },
    "jira": {
        "site_url": "https://example.atlassian.net",
        "project_key": "WF",
        "issue_type": "Task",
        "status": {"values": STATES},
    },
    "trello": {"list_id": "Todo", "lists": STATES},
}


@pytest.mark.parametrize("provider", SETTINGS)
def test_setup_configures_provider_from_init_and_repeats_without_changes(tmp_path: Path, provider: str) -> None:
    runner = CliRunner()
    workspace = tmp_path / ".workforge"
    assert runner.invoke(app, ["init", str(workspace), "--provider", provider]).exit_code == 0
    env = workspace / ".env"
    env.write_text("EXISTING_SETTING=local\n")
    args = ["setup", str(workspace), "--provider", provider, "--settings", json.dumps(SETTINGS[provider])]

    result = runner.invoke(app, args)
    assert result.exit_code == 0, result.output
    config = load_workspace(workspace).config
    assert config.default_provider == provider
    assert config.providers[provider] | SETTINGS[provider] == config.providers[provider]
    path = workspace / "workforge.yaml"
    previous = path.read_text() + "# Preserve comments on repeated setup.\n"
    path.write_text(previous)

    assert runner.invoke(app, args).exit_code == 0
    assert path.read_text() == previous
    assert env.read_text() == "EXISTING_SETTING=local\n"


def test_setup_requires_explicit_replacement_and_preserves_unrelated_settings(tmp_path: Path) -> None:
    runner = CliRunner()
    args = ["setup", str(tmp_path), "--provider", "github", "--settings"]
    assert runner.invoke(app, [*args, json.dumps(SETTINGS["github"])]).exit_code == 0
    path = tmp_path / "workforge.yaml"
    previous = path.read_text().replace("labels: {}", "labels: {bug: Bug}")
    path.write_text(previous)
    changed = json.dumps(SETTINGS["github"] | {"repository": "another"})

    result = runner.invoke(app, [*args, changed])
    assert result.exit_code == 1
    assert "--replace-settings" in result.output
    assert path.read_text() == previous
    assert runner.invoke(app, [*args, changed, "--replace-settings"]).exit_code == 0
    settings = load_workspace(tmp_path).config.providers["github"]
    assert settings["repository"] == "another"
    assert settings["labels"] == {"bug": "Bug"}


@pytest.mark.parametrize(
    ("provider", "partial", "destination_field", "other_destination"),
    [
        ("github", {"owner": "octocat", "project_number": 7}, "project_number", 8),
        ("jira", {"site_url": "https://example.atlassian.net", "project_key": "WF"}, "project_key", "OTHER"),
        ("trello", {"list_id": "Todo"}, "list_id", "Another list"),
    ],
)
def test_setup_resumes_partial_scaffold_without_replacing_values(
    tmp_path: Path, provider: str, partial: dict, destination_field: str, other_destination: int | str
) -> None:
    runner = CliRunner()
    workspace = tmp_path / ".workforge"
    assert runner.invoke(app, ["init", str(workspace), "--provider", provider]).exit_code == 0
    path = workspace / "workforge.yaml"
    raw = yaml.safe_load(path.read_text())
    raw["providers"][provider].update(partial, labels={"bug": "Bug"})
    path.write_text(yaml.safe_dump(raw))
    previous = path.read_text()
    args = ["setup", str(workspace), "--provider", provider, "--settings"]
    conflicting = SETTINGS[provider] | {destination_field: other_destination}

    result = runner.invoke(app, [*args, json.dumps(conflicting)])
    assert result.exit_code == 1
    assert "--replace-settings" in result.output
    assert path.read_text() == previous

    result = runner.invoke(app, [*args, json.dumps(SETTINGS[provider])])
    assert result.exit_code == 0, result.output
    assert load_workspace(workspace).config.providers[provider] == raw["providers"][provider] | SETTINGS[provider]


def test_invalid_setup_settings_do_not_create_workspace_or_echo_values(tmp_path: Path) -> None:
    workspace = tmp_path / ".workforge"
    settings = json.dumps(SETTINGS["github"] | {"token": "example-hidden-value"})
    result = CliRunner().invoke(app, ["setup", str(workspace), "-p", "github", "--settings", settings])

    assert result.exit_code == 1
    assert "Invalid provider settings" in result.output
    assert "example-hidden-value" not in result.output
    assert not workspace.exists()


@pytest.mark.parametrize("provider", SETTINGS)
def test_setup_checks_access_then_previews_without_provider_writes(tmp_path: Path, provider: str, monkeypatch) -> None:
    runner = CliRunner()
    workspace = tmp_path / ".workforge"
    assert runner.invoke(app, ["setup", str(workspace), "-p", provider, "--settings", json.dumps(SETTINGS[provider])]).exit_code == 0
    credentials, responses = {
        "github": (
            "GITHUB_TOKEN=example-token\n",
            {("POST", "/graphql"): {"data": {"user": {
                "repository": {"nameWithOwner": "octocat/example"}, "projectV2": {"title": "Example"},
            }}}},
        ),
        "jira": (
            "JIRA_EMAIL=user@example.test\nJIRA_API_TOKEN=example-token\n",
            {("GET", "/rest/api/3/myself"): {"displayName": "Example"}, ("GET", "/rest/api/3/project/WF"): {"key": "WF"}},
        ),
        "trello": (
            "TRELLO_API_KEY=example-key\nTRELLO_API_TOKEN=example-token\n",
            {("GET", "/1/lists/Todo"): {"closed": False}},
        ),
    }[provider]
    (workspace / ".env").write_text(credentials)
    requests = []

    def respond(request: httpx.Request) -> httpx.Response:
        target = (request.method, request.url.path)
        requests.append(target)
        if provider == "github":
            payload = json.loads(request.content)
            assert "mutation" not in payload["query"]
            assert payload["variables"] == {"owner": "octocat", "repository": "example", "project": 7}
        return httpx.Response(200, json=responses[target])

    def build_mocked_provider(name, config, env):
        adapter = build_provider(name, config, env)
        adapter.transport = httpx.MockTransport(respond)
        return adapter

    monkeypatch.setattr("workforge.cli.build_provider", build_mocked_provider)
    check = runner.invoke(app, ["providers", "test", "-w", str(workspace)])
    assert check.exit_code == 0, check.output
    assert json.loads(check.output)["ok"] is True
    assert "example-token" not in check.output
    requirement = workspace / "inbox" / "example.md"
    requirement.write_text("## Example requirement\n\nVerify provider setup.\n\n- Preview a ticket\n")
    preview = runner.invoke(app, ["preview", str(requirement), "-w", str(workspace)])
    assert preview.exit_code == 0, preview.output
    assert json.loads(preview.output)[0]["title"] == "Example requirement"
    assert requests == list(responses)
