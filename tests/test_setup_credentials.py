import os
from pathlib import Path
from subprocess import run

import pytest
from typer.testing import CliRunner

from workforge.cli import app
from workforge.config import load_workspace


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    run(["git", "init", "-q", str(tmp_path)], check=True)
    workspace = tmp_path / ".workforge"
    result = CliRunner().invoke(app, ["init", str(workspace), "--provider", "jira"])
    assert result.exit_code == 0, result.output
    return workspace


def test_setup_credentials_prompts_only_for_missing_values(workspace: Path, monkeypatch) -> None:
    (workspace.parent / ".gitignore").write_text(".workforge/.env\n")
    path = workspace / ".env"
    original = b"# keep this comment\r\nJIRA_EMAIL=local@example.test\r\n"
    path.write_bytes(original)
    secret = 'example-token-\\-"-#'
    calls = []

    def prompt(key: str) -> str:
        calls.append(key)
        return secret

    monkeypatch.setattr("workforge.cli._prompt_credential", prompt)
    args = ["setup-credentials", str(workspace)]
    first = CliRunner().invoke(app, args)
    assert first.exit_code == 0, first.output
    assert secret not in first.output
    assert load_workspace(workspace).env == {"JIRA_EMAIL": "local@example.test", "JIRA_API_TOKEN": secret}
    updated = path.read_bytes()
    assert updated.startswith(original)
    if os.name == "posix":
        assert path.stat().st_mode & 0o777 == 0o600

    second = CliRunner().invoke(app, args)
    assert second.exit_code == 0, second.output
    assert calls == ["JIRA_API_TOKEN"]
    assert path.read_bytes() == updated


@pytest.mark.parametrize("tracked", [False, True])
def test_setup_credentials_refuses_an_unignored_or_tracked_env(workspace: Path, tracked: bool) -> None:
    path = workspace / ".env"
    path.write_text("# original\n")
    if tracked:
        run(["git", "-C", str(workspace), "add", "-f", ".env"], check=True)
        (workspace.parent / ".gitignore").write_text(".workforge/.env\n")

    result = CliRunner().invoke(app, ["setup-credentials", str(workspace)])
    assert result.exit_code == 1
    assert "untracked, Git-ignored" in result.output
    assert path.read_text() == "# original\n"


def test_setup_credentials_cancellation_leaves_no_partial_values(workspace: Path, monkeypatch) -> None:
    (workspace.parent / ".gitignore").write_text(".workforge/.env\n")

    def prompt(key: str) -> str:
        if key == "JIRA_EMAIL":
            return "local@example.test"
        raise EOFError

    monkeypatch.setattr("workforge.cli._prompt_credential", prompt)
    result = CliRunner().invoke(app, ["setup-credentials", str(workspace)])
    assert result.exit_code == 1
    assert "cancelled" in result.output
    assert not (workspace / ".env").exists()


def test_setup_credentials_refuses_noninteractive_input(workspace: Path) -> None:
    (workspace.parent / ".gitignore").write_text(".workforge/.env\n")
    result = CliRunner().invoke(app, ["setup-credentials", str(workspace)], input="example-token\n")

    assert result.exit_code == 1
    assert "interactive terminal" in result.output
    assert "example-token" not in result.output
    assert not (workspace / ".env").exists()
