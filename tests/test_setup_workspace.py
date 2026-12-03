import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from workforge.cli import app
from workforge.config import load_workspace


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


def test_invalid_setup_settings_do_not_create_workspace_or_echo_values(tmp_path: Path) -> None:
    workspace = tmp_path / ".workforge"
    settings = json.dumps(SETTINGS["github"] | {"token": "example-hidden-value"})
    result = CliRunner().invoke(app, ["setup", str(workspace), "-p", "github", "--settings", settings])

    assert result.exit_code == 1
    assert "Invalid provider settings" in result.output
    assert "example-hidden-value" not in result.output
    assert not workspace.exists()
