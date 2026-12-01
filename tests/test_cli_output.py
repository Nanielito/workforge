import json
from pathlib import Path

from typer.testing import CliRunner

from workforge.cli import _output_dir_for, _output_ref_for, _save_output, app


def test_dependency_preview_and_create_guard(tmp_path: Path) -> None:
    (tmp_path / "workforge.yaml").write_text("name: dependencies\n")
    source = tmp_path / "requirements.md"
    source.write_text("## Frontend\nDepends_on: api\n## API\nID: api\n")
    runner = CliRunner()
    args = [str(source), "-w", str(tmp_path)]

    preview = runner.invoke(app, ["preview", *args, "--save"])
    assert preview.exit_code == 0, preview.output
    saved = json.loads((tmp_path / "output/requirements/preview.json").read_text())
    assert saved[0]["depends_on"] == ["api"]
    assert saved[1]["requirement_id"] == "api"

    create = runner.invoke(app, ["create", *args, "--execute"])
    assert create.exit_code == 2
    assert "Dependencies are preview-only" in create.output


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
