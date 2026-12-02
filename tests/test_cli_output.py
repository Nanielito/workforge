import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from workforge.cli import _output_dir_for, _output_ref_for, _save_output, app
from workforge.models import CreatedItem
from workforge.providers.base import DependencyError


def test_guide_is_discoverable_and_runs_without_a_workspace(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    runner = CliRunner()
    help_result = runner.invoke(app, ["--help"])
    assert help_result.exit_code == 0
    assert "workforge guide" in help_result.stdout
    assert "Print the bundled workflow guide" in help_result.stdout

    result = runner.invoke(app, ["guide"])
    assert result.exit_code == 0, result.output
    assert result.stdout.startswith("# WorkForge CLI guide\n")
    assert "workforge complete-task discovered" in result.stdout
    assert "With `dry_run: false`" in result.stdout
    assert not result.stderr


def test_trello_dependency_preview_keeps_json_provider_neutral(tmp_path: Path) -> None:
    (tmp_path / "workforge.yaml").write_text("name: dependencies\n")
    source = tmp_path / "requirements.md"
    source.write_text("## Frontend\nDepends_on: api\n## API\nID: api\n")
    runner = CliRunner()
    args = [str(source), "-w", str(tmp_path)]

    preview = runner.invoke(app, ["preview", *args, "--save"])
    assert preview.exit_code == 0, preview.output
    assert "do not enforce a block" in preview.stderr
    saved = json.loads((tmp_path / "output/requirements/preview.json").read_text())
    assert saved[0]["depends_on"] == ["api"]
    assert saved[1]["requirement_id"] == "api"

    create = runner.invoke(app, ["create", *args, "--dry-run", "--provider", "trello"])
    assert create.exit_code == 0, create.output
    assert "card backlinks" in create.stderr
    assert json.loads(create.stdout) == saved
    github = runner.invoke(app, ["create", *args, "--dry-run", "--provider", "github"])
    assert github.exit_code == 0
    assert not github.stderr


@pytest.mark.parametrize("link_error", [None, RuntimeError("sensitive provider response"), DependencyError("Check Issues write access.")])
def test_create_links_dependencies_after_creating_items(tmp_path, monkeypatch, link_error) -> None:
    (tmp_path / "workforge.yaml").write_text("name: dependencies\n")
    source = tmp_path / "requirements.md"
    source.write_text("## Frontend\nDepends_on: api\n## API\nID: api\n## Legacy\n")
    calls = []

    class Provider:
        supports_dependencies = True

        async def create_requirement(self, requirement):
            calls.append(requirement.title)
            return CreatedItem(provider="fake", id=str(len(calls)), title=requirement.title)

        async def add_dependency(self, item, prerequisite):
            calls.append((item.id, prerequisite.id))
            if link_error:
                raise link_error

    monkeypatch.setattr("workforge.cli.build_provider", lambda *args: Provider())
    result = CliRunner().invoke(app, ["create", str(source), "-w", str(tmp_path), "--execute", "--save"])
    assert calls == ["Frontend", "API", "Legacy", ("1", "2")]
    assert result.exit_code == int(link_error is not None), result.output
    if link_error:
        assert "linking 1 to prerequisite 2 failed" in result.output
        assert "sensitive provider response" not in result.output
    if isinstance(link_error, DependencyError):
        assert str(link_error) in result.output
    saved = json.loads((tmp_path / "output/requirements/items.json").read_text())
    assert saved[0]["depends_on"] == ["api"]
    assert saved[1]["requirement_id"] == "api"
    assert saved[2] == {"provider": "fake", "id": "3", "url": None, "title": "Legacy"}


def test_output_dir_for_uses_input_stem_under_workspace_output() -> None:
    output_dir = _output_dir_for(
        Path("workspaces/sample-project"),
        Path("workspaces/sample-project/inbox/release-requirements.md"),
    )

    assert output_dir == Path("workspaces/sample-project/output/release-requirements")


def test_output_ref_for_uses_input_file_or_output_name() -> None:
    input_file = Path("inbox/release-requirements.md")

    assert _output_ref_for(input_file, "discovered") == input_file
    assert _output_ref_for(None, "discovered") == Path("discovered")


def test_save_output_writes_json_file(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    input_file = workspace / "inbox" / "requirements.md"
    payload = [{"title": "Fix UI"}]

    output_path = _save_output(workspace, input_file, "items.json", payload)

    assert output_path == workspace / "output" / "requirements" / "items.json"
    assert output_path.read_text() == '[\n  {\n    "title": "Fix UI"\n  }\n]\n'
