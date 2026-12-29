import asyncio
import json
import re
import sys
import unicodedata
import warnings
from getpass import GetPassWarning, getpass
from hashlib import sha256
from importlib.resources import files
from pathlib import Path
from tempfile import NamedTemporaryFile, mkdtemp
from typing import Any

import httpx
import typer
import yaml

from workforge.config import (
    WorkspaceRuntime,
    load_workspace,
    load_workspace_config,
    save_setup_config,
    write_local_file,
)
from workforge.core.dependencies import SavedDependencyItem, load_dependency_pairs
from workforge.core.parser import parse_markdown_requirements
from workforge.credentials import CredentialSetupError, save_missing_credentials
from workforge.models import CreatedItem, DocumentationImpact, ItemStatus, Requirement
from workforge.providers.base import CreationError, DependencyError, ItemLookupError
from workforge.providers.registry import (
    build_provider,
    dependency_preview_note,
    describe_destination,
    load_workspace_provider,
)
from workforge.providers.setup import SETUP_CREDENTIALS, parse_setup_settings

app = typer.Typer(no_args_is_help=True, help="Manage planning items. Run 'workforge guide' for example workflows.")
providers_app = typer.Typer(no_args_is_help=True, help="Inspect provider configuration and access.")
app.add_typer(providers_app, name="providers")


@app.command(help="Print the bundled workflow guide as Markdown.")
def guide() -> None:
    typer.echo(files("workforge").joinpath("guide.md").read_text(encoding="utf-8"), nl=False)


@app.command(help="Set up a local WorkForge workspace.")
def init(
    workspace: Path = typer.Argument(Path(".workforge"), help="Workspace directory to create."),
    name: str | None = typer.Option(None, "--name", "-n", help="Workspace name. Defaults to the directory name."),
    provider: str = typer.Option("trello", "--provider", "-p", help="Default planning provider."),
    namespace: str | None = typer.Option(None, "--namespace", help="Default requirement namespace."),
    force: bool = typer.Option(False, "--force", help="Overwrite existing WorkForge scaffold files."),
    print_gitignore: bool = typer.Option(
        True,
        "--print-gitignore/--no-print-gitignore",
        help="Print recommended .gitignore entries for project-local workspaces.",
    ),
) -> None:
    created = _init_workspace(workspace, name, provider, namespace, force)
    for path in created:
        typer.echo(f"Created {path}")

    if print_gitignore:
        typer.echo("")
        typer.echo("Recommended .gitignore entries:")
        typer.echo(_project_workspace_gitignore_block(workspace))


@app.command(help="Configure the local destination and status mappings for a provider.")
def setup(
    workspace: Path = typer.Argument(Path(".workforge"), help="Workspace directory to configure."),
    provider: str = typer.Option(..., "--provider", "-p", help="github, jira, or trello."),
    settings: str = typer.Option(..., "--settings", help="Non-secret provider settings as a JSON object."),
    replace_settings: bool = typer.Option(False, "--replace-settings", help="Replace conflicting provider settings."),
) -> None:
    try:
        provider_settings = parse_setup_settings(provider, settings)
        name = workspace.name.removeprefix(".") or "workspace"
        template = yaml.safe_load(_workspace_config_template(name, provider, name))
        save_setup_config(workspace / "workforge.yaml", template, provider, provider_settings, replace_settings)
        _init_workspace(workspace, name, provider, None, False)
    except (OSError, ValueError, yaml.YAMLError) as error:
        typer.echo(str(error) if type(error) is ValueError else "Could not configure the workspace.", err=True)
        raise typer.Exit(1) from None
    typer.echo(f"Configured {provider} in {workspace}")


@app.command(help="Prompt for missing credentials for the workspace's default provider.")
def setup_credentials(
    workspace: Path = typer.Argument(Path(".workforge"), help="Configured workspace directory."),
) -> None:
    try:
        saved = save_missing_credentials(workspace, _prompt_credential)
    except CredentialSetupError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from None
    except (EOFError, KeyboardInterrupt):
        typer.echo("Credential entry cancelled.", err=True)
        raise typer.Exit(1) from None
    except (OSError, ValueError, yaml.YAMLError):
        typer.echo("Could not read the workspace or save its credentials.", err=True)
        raise typer.Exit(1) from None
    typer.echo("Saved missing credentials locally." if saved else "Workspace credentials are already present.")


def _prompt_credential(key: str) -> str:
    if not sys.stdin.isatty():
        raise CredentialSetupError("Run workforge setup-credentials in your own interactive terminal.")
    with warnings.catch_warnings():
        warnings.simplefilter("error", GetPassWarning)
        try:
            return getpass(f"{key}: ")
        except GetPassWarning:
            raise CredentialSetupError("Could not disable terminal echo. No credentials were saved.") from None


@app.command(help="Parse and validate Markdown without contacting the provider.")
def preview(
    input_file: Path,
    workspace: Path = typer.Option(..., "--workspace", "-w"),
    save: bool = typer.Option(
        False, "--save", help="Save preview output under workspace output/<input-name>/preview.json."
    ),
) -> None:
    runtime = load_workspace(workspace)
    requirements = _parse_requirements(input_file, runtime)
    _preview_requirements(input_file, runtime, requirements, runtime.config.default_provider, save)


def _preview_requirements(
    input_file: Path,
    runtime: WorkspaceRuntime,
    requirements: list[Requirement],
    provider_name: str,
    save: bool,
    *,
    summary: bool = False,
) -> None:
    if any(item.depends_on for item in requirements) and (note := dependency_preview_note(provider_name)):
        typer.echo(note, err=True)
    output = [item.model_dump() for item in requirements]
    if summary:
        try:
            destination = describe_destination(provider_name, runtime.config.providers.get(provider_name, {}))
        except ValueError as error:
            raise typer.BadParameter(str(error), param_hint="--provider") from None
        items_path = _output_dir_for(runtime.path, input_file) / "items.json"
        typer.echo(f"Destination: {destination}")
        typer.echo(f"Local output with --execute --save: {items_path}")
        if not requirements:
            typer.echo("No requirements to publish.")
        for requirement in requirements:
            typer.echo(f"\n## {requirement.title}")
            for task in requirement.tasks:
                typer.echo(f"- [{'x' if task.done else ' '}] {task.title}")
            for reference in requirement.technical_references:
                typer.echo(f"Technical reference: {reference}")
    else:
        _echo_json(output)
    if save:
        _save_output(runtime.path, input_file, "preview.json", output)


@app.command(help="Preview requirements or create items in the provider.")
def create(
    input_file: Path,
    workspace: Path = typer.Option(..., "--workspace", "-w"),
    provider: str | None = typer.Option(None, "--provider", "-p"),
    dry_run: bool = typer.Option(False, "--dry-run"),
    execute: bool = typer.Option(
        False, "--execute", help="Create external provider items even when workspace dry_run is true."
    ),
    save: bool = typer.Option(False, "--save", help="Save output under workspace output/<input-name>/."),
    summary: bool = typer.Option(False, "--summary", help="Show a publication summary with --dry-run."),
) -> None:
    if summary and (not dry_run or execute):
        raise typer.BadParameter("Use --dry-run without --execute.", param_hint="--summary")
    asyncio.run(_create(input_file, workspace, provider, dry_run, execute, save, summary=summary))


@app.command(help="Preview or synchronize tasks on existing items.")
def update(
    input_file: Path,
    workspace: Path = typer.Option(..., "--workspace", "-w"),
    provider: str | None = typer.Option(None, "--provider", "-p"),
    execute: bool = typer.Option(False, "--execute", help="Update task lists in the external provider."),
    save: bool = typer.Option(
        True, "--save/--no-save", help="Refresh status.json and agent-context.md after updating."
    ),
) -> None:
    asyncio.run(_update(input_file, workspace, provider, execute, save))


@app.command(help="Preview or reconcile dependency links between saved provider items.")
def resume_dependencies(
    source: Path = typer.Argument(..., help="Original requirements path or saved output name."),
    workspace: Path = typer.Option(..., "--workspace", "-w"),
    provider: str | None = typer.Option(None, "--provider", "-p", help="Defaults to the workspace provider."),
    execute: bool = typer.Option(False, "--execute", help="Reconcile links in the provider without creating items."),
) -> None:
    try:
        config = load_workspace_config(workspace)
        selected_provider = provider or config.default_provider
        pairs = load_dependency_pairs(_output_dir_for(workspace, source) / "items.json", selected_provider)
    except FileNotFoundError as error:
        raise typer.BadParameter(f"Required file not found: {error.filename or error}") from None
    except (OSError, yaml.YAMLError):
        raise typer.BadParameter("Could not read the workspace or its saved items.") from None
    except ValueError as error:
        message = str(error) if type(error) is ValueError else "Invalid workspace configuration."
        raise typer.BadParameter(message) from None
    preview = [
        {"provider": selected_provider, "item_id": item.id, "prerequisite_id": prerequisite.id}
        for item, prerequisite in pairs
    ]
    if not execute or not pairs:
        _echo_json(preview)
        return
    asyncio.run(_resume_dependencies(workspace, selected_provider, pairs, preview))


async def _resume_dependencies(
    workspace: Path,
    provider_name: str,
    pairs: list[tuple[SavedDependencyItem, SavedDependencyItem]],
    results: list[dict[str, str]],
) -> None:
    try:
        runtime = load_workspace(workspace)
        provider = build_provider(provider_name, runtime.config.providers.get(provider_name, {}), runtime.env)
    except (OSError, ValueError, yaml.YAMLError):
        raise typer.BadParameter("Could not load the workspace provider for dependency recovery.") from None
    if not provider.supports_dependencies:
        raise typer.BadParameter(f"{provider_name} does not support dependency synchronization.")

    failed = False
    for (item, prerequisite), result in zip(pairs, results, strict=False):
        try:
            await provider.add_dependency(item, prerequisite)
        except Exception as error:
            failed = True
            result["status"] = "failed"
            result["error"] = (
                str(error) if isinstance(error, DependencyError) else "Provider could not reconcile this link."
            )
        else:
            result["status"] = "reconciled"

    _echo_json(results)
    if failed:
        typer.echo(
            "Some dependency links failed. After correcting the errors, rerun this command with --execute.", err=True
        )
        raise typer.Exit(1)


@app.command(help="Find existing provider items and optionally save their references.")
def discover(
    input_file: Path | None = typer.Argument(
        None,
        help="Optional input file used to choose output/<input-name>/items.json.",
    ),
    workspace: Path = typer.Option(..., "--workspace", "-w"),
    provider: str | None = typer.Option(None, "--provider", "-p"),
    label: str | None = typer.Option(None, "--label", "-l", help="Provider label name or ID used to filter items."),
    assignee: str | None = typer.Option(
        None, "--assignee", "-a", help="Provider username or @me used to filter items."
    ),
    status: str | None = typer.Option(
        None, "--status", "-s", help="Provider status name or configured alias used to filter items."
    ),
    output_name: str = typer.Option(
        "discovered",
        "--output-name",
        help="Output directory name when INPUT_FILE is omitted.",
    ),
    save: bool = typer.Option(False, "--save", help="Save discovered items as items.json."),
) -> None:
    asyncio.run(_discover(input_file, workspace, provider, label, assignee, status, output_name, save))


@app.command("preview-update", help="Compare saved GitHub tasks with a proposed update without writing.")
def preview_update(
    input_file: Path,
    workspace: Path = typer.Option(..., "--workspace", "-w"),
    provider: str | None = typer.Option(None, "--provider", "-p"),
) -> None:
    try:
        runtime = load_workspace(workspace)
        selected = provider or runtime.config.default_provider
        adapter = build_provider(selected, runtime.config.providers.get(selected, {}), runtime.env)
    except (OSError, ValueError, TypeError, yaml.YAMLError):
        _task_comparison_error("workspace", "Check workforge.yaml and select a configured workspace.")

    try:
        requirements = parse_markdown_requirements(input_file.read_text(encoding="utf-8"), runtime.config)
    except (OSError, ValueError):
        _task_comparison_error(
            "markdown", "Check that the requirements file is readable UTF-8 and valid WorkForge Markdown."
        )

    try:
        matches = _match_task_updates(input_file, runtime, selected, requirements)
    except (OSError, ValueError, TypeError, AttributeError):
        _task_comparison_error(
            "resolve", "Check the saved items for this filename and match each requirement by title."
        )

    try:
        _echo_json({"items": asyncio.run(_compare_task_updates(adapter, matches))})
    except ItemLookupError as error:
        _task_comparison_error("read", str(error))


def _task_comparison_error(step: str, message: str) -> None:
    _echo_json({"error": {"step": step, "message": message}})
    raise typer.Exit(1)


async def _compare_task_updates(adapter, matches):
    return [(await adapter.compare_task_update(item, requirement)).model_dump() for item, requirement in matches]


@app.command(help="Read live status for saved items.")
def status(
    input_file: Path,
    workspace: Path = typer.Option(..., "--workspace", "-w"),
    provider: str | None = typer.Option(None, "--provider", "-p"),
    save: bool = typer.Option(
        False, "--save", help="Save status output under workspace output/<input-name>/status.json."
    ),
) -> None:
    asyncio.run(_status(input_file, workspace, provider, save))


@app.command("agent-context", help="Summarize saved items and their live task status for an agent.")
def agent_context(
    input_file: Path,
    workspace: Path = typer.Option(..., "--workspace", "-w"),
    provider: str | None = typer.Option(None, "--provider", "-p"),
    save: bool = typer.Option(
        False, "--save", help="Save agent context under workspace output/<input-name>/agent-context.md."
    ),
) -> None:
    asyncio.run(_agent_context(input_file, workspace, provider, save))


@app.command("item-context", help="Read focused context for a saved item or a GitHub issue number.")
def item_context(
    input_file: Path | None = typer.Argument(None, help="Source requirement or saved output name."),
    workspace: Path = typer.Option(..., "--workspace", "-w"),
    item: str = typer.Option(..., "--item", "-i", help="Item title, item ID, or unique title substring."),
    provider: str | None = typer.Option(None, "--provider", "-p"),
    save: bool = typer.Option(False, "--save", help="Save focused context under the workspace output directory."),
) -> None:
    asyncio.run(_item_context(input_file, workspace, item, provider, save))


@app.command(help="Read a GitHub pull request and the checks for its head commit.")
def pr_context(
    workspace: Path = typer.Option(..., "--workspace", "-w"),
    pr: str = typer.Option(..., "--pr", help="Exact GitHub pull request number."),
    provider: str | None = typer.Option(None, "--provider", "-p"),
) -> None:
    try:
        adapter = load_workspace_provider(workspace, provider)
        context = asyncio.run(adapter.get_pull_request_context(pr))
    except ItemLookupError as error:
        raise typer.BadParameter(str(error)) from None
    except (OSError, ValueError, yaml.YAMLError):
        raise typer.BadParameter("Could not load the workspace provider for pull request context.") from None
    _echo_json(context.model_dump())


@app.command(help="List up to 30 recent workflow runs or look up one run by ID.")
def workflow_runs(
    workspace: Path = typer.Option(..., "--workspace", "-w"),
    provider: str | None = typer.Option(None, "--provider", "-p"),
    branch: str | None = typer.Option(None, "--branch"),
    workflow: str | None = typer.Option(None, "--workflow", help="Workflow filename or numeric ID."),
    sha: str | None = typer.Option(None, "--sha", help="Full commit SHA."),
    run_id: int | None = typer.Option(None, "--run-id", help="Exact run ID. Use without filters."),
) -> None:
    try:
        adapter = load_workspace_provider(workspace, provider)
        runs = asyncio.run(adapter.workflow_runs(branch=branch, workflow=workflow, sha=sha, run_id=run_id))
    except ItemLookupError as error:
        raise typer.BadParameter(str(error)) from None
    except (OSError, ValueError, yaml.YAMLError):
        raise typer.BadParameter("Could not load the workspace provider for workflow runs.") from None
    _echo_json([run.model_dump() for run in runs])


@app.command(help="List open pull requests for a branch in the workspace repository.")
def pr_list(
    workspace: Path = typer.Option(..., "--workspace", "-w"),
    head: str = typer.Option(..., "--head", help="Source branch in the configured repository owner's namespace."),
    base: str | None = typer.Option(None, "--base", help="Optional target branch."),
    provider: str | None = typer.Option(None, "--provider", "-p"),
) -> None:
    try:
        adapter = load_workspace_provider(workspace, provider)
        pulls = asyncio.run(adapter.list_open_pull_requests(head, base))
    except ItemLookupError as error:
        raise typer.BadParameter(str(error)) from None
    except (OSError, ValueError, yaml.YAMLError):
        raise typer.BadParameter("Could not load the workspace provider for pull request discovery.") from None
    _echo_json([pull.model_dump() for pull in pulls])


@app.command(help="Preview or explicitly create a pull request in the workspace repository.")
def pr_create(
    workspace: Path = typer.Option(..., "--workspace", "-w"),
    head: str = typer.Option(..., "--head"),
    base: str = typer.Option(..., "--base"),
    title: str = typer.Option(..., "--title"),
    body_file: Path = typer.Option(..., "--body-file", exists=True, dir_okay=False, readable=True),
    provider: str | None = typer.Option(None, "--provider", "-p"),
    draft: bool = typer.Option(False, "--draft", help="Preview or create the pull request as a draft."),
    execute: bool = typer.Option(False, "--execute", help="Create the pull request in GitHub."),
) -> None:
    try:
        body = body_file.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        raise typer.BadParameter("Could not read the pull request body as UTF-8.", param_hint="--body-file") from None
    try:
        adapter = load_workspace_provider(workspace, provider)
        pull = asyncio.run(adapter.create_pull_request(head, base, title, body, draft=draft, execute=execute))
    except ItemLookupError as error:
        raise typer.BadParameter(str(error)) from None
    except (OSError, ValueError, yaml.YAMLError):
        raise typer.BadParameter("Could not load the workspace provider for pull request creation.") from None
    _echo_json(pull.model_dump(exclude_defaults=True))


@app.command("record-documentation-impact")
def record_documentation_impact(
    input_file: Path,
    workspace: Path = typer.Option(..., "--workspace", "-w"),
    item: str = typer.Option(..., "--item", "-i"),
    document: str = typer.Option(..., "--document"),
    reason: str = typer.Option(..., "--reason"),
    provenance: str = typer.Option(..., "--provenance"),
    evidence: str | None = typer.Option(None, "--evidence"),
    provider: str | None = typer.Option(None, "--provider", "-p"),
) -> None:
    """Record a local suggestion to review a document."""
    if not all(value.strip() for value in (document, reason, provenance)):
        raise typer.BadParameter("Document, reason, and provenance must be non-empty.")
    runtime = load_workspace(workspace)
    selected = provider or runtime.config.default_provider
    target = _find_created_item(_load_created_items(runtime.path, input_file, selected), item)
    impact = DocumentationImpact(
        provider=target.provider,
        item_id=target.id,
        document=document.strip(),
        reason=reason.strip(),
        provenance=provenance.strip(),
        evidence=(evidence or "").strip() or None,
    )
    directory = _impact_directory(runtime.path, input_file)
    directory.mkdir(parents=True, exist_ok=True)
    payload = impact.model_dump_json()
    path = directory / (sha256(payload.encode()).hexdigest() + ".json")
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=directory, delete=False) as temporary:
        temp_path = Path(temporary.name)
        try:
            temporary.write(payload + "\n")
            temporary.close()
            temp_path.replace(path)
        finally:
            temp_path.unlink(missing_ok=True)
    typer.echo(impact.model_dump_json(indent=2))


@app.command("complete-task", help="Mark a task complete in the provider.")
def complete_task(
    input_file: Path,
    workspace: Path = typer.Option(..., "--workspace", "-w"),
    item: str = typer.Option(..., "--item", "-i", help="Item title, item ID, or unique title substring."),
    task: str = typer.Option(..., "--task", "-t", help="Task title, task ID, or unique title substring."),
    provider: str | None = typer.Option(None, "--provider", "-p"),
    save: bool = typer.Option(
        True, "--save/--no-save", help="Refresh status.json and agent-context.md after completion."
    ),
) -> None:
    asyncio.run(_complete_task(input_file, workspace, item, task, provider, save))


@app.command(help="Preview closing an item by exact ID, or close it with --execute.")
def close_item(
    workspace: Path = typer.Option(..., "--workspace", "-w"),
    item: str = typer.Option(..., "--item", "-i", help="Exact item ID."),
    reason: str = typer.Option(..., "--reason", help="completed or not_planned"),
    comment: str | None = typer.Option(None, "--comment", help="Comment to post after closing."),
    provider: str | None = typer.Option(None, "--provider", "-p"),
    execute: bool = typer.Option(False, "--execute", help="Close the item and post any supplied comment."),
) -> None:
    try:
        adapter = load_workspace_provider(workspace, provider)
        result = asyncio.run(adapter.close_item(item, reason, comment=comment, execute=execute))
    except ItemLookupError as error:
        raise typer.BadParameter(str(error)) from None
    except (OSError, ValueError, yaml.YAMLError):
        raise typer.BadParameter("Could not load the workspace provider for item closure.") from None
    pending = len(result.item.tasks) - result.item.completed_tasks
    if pending:
        typer.echo(f"Warning: {pending} incomplete task(s) will remain unchecked.", err=True)
    _echo_json(result.model_dump())


@app.command("comment-item", help="Post a comment on a provider item.")
def comment_item(
    input_file: Path,
    workspace: Path = typer.Option(..., "--workspace", "-w"),
    item: str = typer.Option(..., "--item", "-i", help="Item title, item ID, or unique title substring."),
    text: str = typer.Option(..., "--text", "-t", help="Comment text to add to the item."),
    provider: str | None = typer.Option(None, "--provider", "-p"),
    save: bool = typer.Option(
        True, "--save/--no-save", help="Refresh status.json and agent-context.md after commenting."
    ),
) -> None:
    asyncio.run(_comment_item(input_file, workspace, item, text, provider, save))


@app.command("move-item", help="Change an item's status in the provider.")
def move_item(
    input_file: Path,
    workspace: Path = typer.Option(..., "--workspace", "-w"),
    item: str = typer.Option(..., "--item", "-i", help="Item title, item ID, or unique title substring."),
    status: str = typer.Option(..., "--status", "-s", help="Destination status name or configured alias."),
    provider: str | None = typer.Option(None, "--provider", "-p"),
    save: bool = typer.Option(True, "--save/--no-save", help="Refresh status.json and agent-context.md after moving."),
) -> None:
    asyncio.run(_move_item(input_file, workspace, item, status, provider, save))


@app.command("claim-item", help="Assign an item in the provider.")
def claim_item(
    input_file: Path,
    workspace: Path = typer.Option(..., "--workspace", "-w"),
    item: str = typer.Option(..., "--item", "-i", help="Item title, item ID, or unique title substring."),
    assignee: str = typer.Option("@me", "--assignee", "-a", help="Provider username or @me."),
    provider: str | None = typer.Option(None, "--provider", "-p"),
    save: bool = typer.Option(
        True, "--save/--no-save", help="Refresh status.json and agent-context.md after assignment."
    ),
) -> None:
    asyncio.run(_claim_item(input_file, workspace, item, assignee, provider, save))


@providers_app.command("test", help="Check provider configuration and access where supported.")
def test_provider(
    workspace: Path = typer.Option(..., "--workspace", "-w"),
    provider: str | None = typer.Option(None, "--provider", "-p"),
) -> None:
    asyncio.run(_test_provider(workspace, provider))


async def _create(
    input_file: Path,
    workspace: Path,
    provider_name: str | None,
    dry_run: bool,
    execute: bool,
    save: bool,
    *,
    summary: bool = False,
) -> None:
    runtime = load_workspace(workspace)
    config = runtime.config
    requirements = _parse_requirements(input_file, runtime)
    selected_provider = provider_name or config.default_provider

    if dry_run or (config.defaults.dry_run and not execute):
        _preview_requirements(input_file, runtime, requirements, selected_provider, save, summary=summary)
        return

    provider_config = config.providers.get(selected_provider, {})
    provider = build_provider(selected_provider, provider_config, runtime.env)
    if any(item.depends_on for item in requirements) and not provider.supports_dependencies:
        raise typer.BadParameter(f"{selected_provider} does not support dependency synchronization.")

    items = []
    by_ref = {}
    created = []
    for position, requirement in enumerate(requirements, start=1):
        try:
            item = await provider.create_requirement(requirement)
        except Exception as error:
            detail = "Check provider state before retrying."
            if isinstance(error, CreationError):
                detail = str(error)
                if error.item is not None:
                    created.append(_created_item_reference(requirement, error.item))
            typer.echo(f"Creating item {position} of {len(requirements)} failed. {detail}", err=True)
            if created:
                _echo_json(created)
                if save:
                    try:
                        path = _save_partial_creation(runtime.path, input_file, created)
                    except OSError:
                        typer.echo(
                            "Could not save partial items locally. Keep the item references printed above.", err=True
                        )
                    else:
                        typer.echo(f"Saved {path}", err=True)
            raise typer.Exit(1) from None
        items.append(item)
        if requirement.requirement_id is not None:
            by_ref[requirement.requirement_id] = item
        created.append(_created_item_reference(requirement, item))

    for requirement, item in zip(requirements, items, strict=False):
        for ref in requirement.depends_on:
            prerequisite = by_ref[ref]
            try:
                await provider.add_dependency(item, prerequisite)
            except Exception as error:
                if save:
                    try:
                        _save_output(runtime.path, input_file, "items.json", created)
                    except OSError:
                        _echo_json(created)
                        typer.echo("Could not save items.json. Keep the JSON printed to stdout.", err=True)
                else:
                    _echo_json(created)
                typer.echo(
                    f"Items were created, but linking {item.id} to prerequisite {prerequisite.id} failed."
                    + (f" {error}" if isinstance(error, DependencyError) else ""),
                    err=True,
                )
                raise typer.Exit(1) from None
    _echo_json(created)
    if save:
        _save_output(runtime.path, input_file, "items.json", created)


def _created_item_reference(requirement: Requirement, item: CreatedItem) -> dict[str, Any]:
    result = item.model_dump()
    if requirement.requirement_id is not None:
        result["requirement_id"] = requirement.requirement_id
    if requirement.depends_on:
        result["depends_on"] = requirement.depends_on
    return result


async def _update(
    input_file: Path,
    workspace: Path,
    provider_name: str | None,
    execute: bool,
    save: bool,
) -> None:
    runtime = load_workspace(workspace)
    selected_provider = provider_name or runtime.config.default_provider
    requirements = _parse_requirements(input_file, runtime)
    matches = _match_task_updates(input_file, runtime, selected_provider, requirements)

    if not execute:
        _echo_json([_task_update_preview(item, requirement) for item, requirement in matches])
        return

    provider_config = runtime.config.providers.get(selected_provider, {})
    provider = build_provider(selected_provider, provider_config, runtime.env)
    statuses = [await provider.update_requirement_tasks(item, requirement) for item, requirement in matches]
    _echo_json([status.model_dump() for status in statuses])
    if save:
        await _refresh_saved_context(runtime, input_file, provider_name)


def _match_task_updates(
    input_file: Path,
    runtime: WorkspaceRuntime,
    provider_name: str,
    requirements: list[Requirement],
) -> list[tuple[CreatedItem, Requirement]]:
    items = _load_created_items(runtime.path, input_file, provider_name)
    return [(_find_created_item_by_title(items, requirement.title), requirement) for requirement in requirements]


def _parse_requirements(input_file: Path, runtime: WorkspaceRuntime) -> list[Requirement]:
    try:
        return parse_markdown_requirements(input_file.read_text(), runtime.config)
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from None


def _task_update_preview(item: CreatedItem, requirement: Requirement) -> dict[str, Any]:
    return {
        "provider": item.provider,
        "id": item.id,
        "title": requirement.title,
        "tasks": [task.model_dump() for task in requirement.tasks],
    }


async def _test_provider(workspace: Path, provider_name: str | None) -> None:
    runtime = load_workspace(workspace)
    config = runtime.config
    selected_provider = provider_name or config.default_provider
    provider_config = config.providers.get(selected_provider, {})
    provider = build_provider(selected_provider, provider_config, runtime.env)
    result = await provider.check()
    typer.echo(result.model_dump_json(indent=2))


async def _discover(
    input_file: Path | None,
    workspace: Path,
    provider_name: str | None,
    label: str | None,
    assignee: str | None,
    status: str | None,
    output_name: str,
    save: bool,
) -> None:
    runtime = load_workspace(workspace)
    selected_provider = provider_name or runtime.config.default_provider
    provider_config = runtime.config.providers.get(selected_provider, {})
    provider = build_provider(selected_provider, provider_config, runtime.env)
    try:
        items = await provider.discover_items(label, assignee, status)
    except (httpx.HTTPError, RuntimeError, ValueError):
        typer.echo("Discovery failed. Check your connection, workspace configuration and provider access.", err=True)
        raise typer.Exit(1) from None

    discovered = [item.model_dump() for item in items]
    _echo_json(discovered)

    if save:
        _save_output(runtime.path, _output_ref_for(input_file, output_name), "items.json", discovered)


async def _status(input_file: Path, workspace: Path, provider_name: str | None, save: bool) -> None:
    runtime = load_workspace(workspace)
    statuses = await _load_item_statuses(runtime, input_file, provider_name)
    output = [status.model_dump() for status in statuses]
    _echo_json(output)
    if save:
        _save_output(runtime.path, input_file, "status.json", output)


async def _agent_context(input_file: Path, workspace: Path, provider_name: str | None, save: bool) -> None:
    runtime = load_workspace(workspace)
    statuses = await _load_item_statuses(runtime, input_file, provider_name)
    output = _build_agent_context(
        statuses,
        _load_technical_references(runtime, input_file, provider_name),
        _load_documentation_impacts(runtime.path, input_file),
    )
    typer.echo(output)
    if save:
        _save_text_output(runtime.path, input_file, "agent-context.md", output)


async def _item_context(
    input_file: Path | None,
    workspace: Path,
    item_ref: str,
    provider_name: str | None,
    save: bool,
) -> None:
    runtime = load_workspace(workspace)
    if input_file is None:
        selected_provider = provider_name or runtime.config.default_provider
        try:
            provider = build_provider(
                selected_provider, runtime.config.providers.get(selected_provider, {}), runtime.env
            )
            status = await provider.get_item_status_by_id(item_ref)
        except (ItemLookupError, ValueError) as error:
            raise typer.BadParameter(str(error)) from None
        output = _build_item_context(status, has_source=False)
        typer.echo(output)
        if save:
            path = workspace / "output/item-context/items" / f"{status.provider}-{status.id}.md"
            _save_item_context(path, status, output)
        return

    statuses = await _load_item_statuses(runtime, input_file, provider_name)
    status = _find_item_status(statuses, item_ref)
    references = _load_technical_references(runtime, input_file, provider_name)
    output = _build_item_context(
        status, references.get(status.id, []), _load_documentation_impacts(runtime.path, input_file)
    )
    typer.echo(output)
    if save:
        output_path = _item_context_path(runtime.path, input_file, status)
        _save_item_context(output_path, status, output)


async def _complete_task(
    input_file: Path,
    workspace: Path,
    item_ref: str,
    task_ref: str,
    provider_name: str | None,
    save: bool,
) -> None:
    runtime = load_workspace(workspace)
    selected_provider = provider_name or runtime.config.default_provider
    provider_config = runtime.config.providers.get(selected_provider, {})
    provider = build_provider(selected_provider, provider_config, runtime.env)
    created_items = _load_created_items(runtime.path, input_file, selected_provider)
    item = _find_created_item(created_items, item_ref)
    updated_status = await provider.complete_task(item, task_ref)

    _echo_json(updated_status.model_dump())

    if save:
        await _refresh_saved_context(runtime, input_file, provider_name)


async def _comment_item(
    input_file: Path,
    workspace: Path,
    item_ref: str,
    text: str,
    provider_name: str | None,
    save: bool,
) -> None:
    runtime = load_workspace(workspace)
    selected_provider = provider_name or runtime.config.default_provider
    provider_config = runtime.config.providers.get(selected_provider, {})
    provider = build_provider(selected_provider, provider_config, runtime.env)
    created_items = _load_created_items(runtime.path, input_file, selected_provider)
    item = _find_created_item(created_items, item_ref)
    updated_status = await provider.comment_item(item, text)

    _echo_json(updated_status.model_dump())

    if save:
        await _refresh_saved_context(runtime, input_file, provider_name)


async def _move_item(
    input_file: Path,
    workspace: Path,
    item_ref: str,
    status_ref: str,
    provider_name: str | None,
    save: bool,
) -> None:
    runtime = load_workspace(workspace)
    selected_provider = provider_name or runtime.config.default_provider
    provider_config = runtime.config.providers.get(selected_provider, {})
    provider = build_provider(selected_provider, provider_config, runtime.env)
    created_items = _load_created_items(runtime.path, input_file, selected_provider)
    item = _find_created_item(created_items, item_ref)
    updated_status = await provider.move_item(item, status_ref)

    _echo_json(updated_status.model_dump())

    if save:
        await _refresh_saved_context(runtime, input_file, provider_name)


async def _claim_item(
    input_file: Path,
    workspace: Path,
    item_ref: str,
    assignee_ref: str,
    provider_name: str | None,
    save: bool,
) -> None:
    runtime = load_workspace(workspace)
    selected_provider = provider_name or runtime.config.default_provider
    provider_config = runtime.config.providers.get(selected_provider, {})
    provider = build_provider(selected_provider, provider_config, runtime.env)
    item = _find_created_item(_load_created_items(runtime.path, input_file, selected_provider), item_ref)
    updated_status = await provider.claim_item(item, assignee_ref)

    _echo_json(updated_status.model_dump())
    if save:
        await _refresh_saved_context(runtime, input_file, provider_name)


async def _refresh_saved_context(
    runtime: WorkspaceRuntime,
    input_file: Path,
    provider_name: str | None,
) -> None:
    statuses = await _load_item_statuses(runtime, input_file, provider_name)
    status_output = [status.model_dump() for status in statuses]
    _save_output(runtime.path, input_file, "status.json", status_output)
    references = _load_technical_references(runtime, input_file, provider_name)
    impacts = _load_documentation_impacts(runtime.path, input_file)
    _save_text_output(runtime.path, input_file, "agent-context.md", _build_agent_context(statuses, references, impacts))


async def _load_item_statuses(
    runtime: WorkspaceRuntime,
    input_file: Path,
    provider_name: str | None,
) -> list[ItemStatus]:
    selected_provider = provider_name or runtime.config.default_provider
    provider_config = runtime.config.providers.get(selected_provider, {})
    provider = build_provider(selected_provider, provider_config, runtime.env)
    created_items = _load_created_items(runtime.path, input_file, selected_provider)
    return [await provider.get_item_status(item) for item in created_items]


def _load_created_items(workspace_path: Path, input_file: Path, provider_name: str) -> list[CreatedItem]:
    items_path = _output_dir_for(workspace_path, input_file) / "items.json"
    if not items_path.exists():
        raise FileNotFoundError(f"Created items output not found: {items_path}")

    raw_items = json.loads(items_path.read_text())
    return [CreatedItem.model_validate(item) for item in raw_items if item.get("provider") == provider_name]


def _find_created_item(items: list[CreatedItem], item_ref: str) -> CreatedItem:
    exact_matches = [item for item in items if item.id == item_ref or item.title.casefold() == item_ref.casefold()]
    if len(exact_matches) == 1:
        return exact_matches[0]
    if len(exact_matches) > 1:
        raise ValueError(f"Multiple items matched exactly: {item_ref}")

    partial_matches = [item for item in items if item_ref.casefold() in item.title.casefold()]
    if len(partial_matches) == 1:
        return partial_matches[0]
    if len(partial_matches) > 1:
        titles = ", ".join(item.title for item in partial_matches)
        raise ValueError(f"Multiple items matched '{item_ref}': {titles}")

    raise ValueError(f"Item not found: {item_ref}")


def _find_created_item_by_title(items: list[CreatedItem], title: str) -> CreatedItem:
    matches = [item for item in items if item.title.casefold() == title.casefold()]
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        raise ValueError(f"Multiple items matched title: {title}")
    raise ValueError(f"Item title not found: {title}")


def _find_item_status(statuses: list[ItemStatus], item_ref: str) -> ItemStatus:
    exact_matches = [
        status for status in statuses if status.id == item_ref or status.title.casefold() == item_ref.casefold()
    ]
    if len(exact_matches) == 1:
        return exact_matches[0]
    if len(exact_matches) > 1:
        raise ValueError(f"Multiple items matched exactly: {item_ref}")

    partial_matches = [status for status in statuses if item_ref.casefold() in status.title.casefold()]
    if len(partial_matches) == 1:
        return partial_matches[0]
    if len(partial_matches) > 1:
        titles = ", ".join(status.title for status in partial_matches)
        raise ValueError(f"Multiple items matched '{item_ref}': {titles}")

    raise ValueError(f"Item not found: {item_ref}")


def _load_technical_references(
    runtime: WorkspaceRuntime, input_file: Path, provider_name: str | None
) -> dict[str, list[str]]:
    if not input_file.is_file():
        return {}
    requirements = parse_markdown_requirements(input_file.read_text(), runtime.config)
    if not any(requirement.technical_references for requirement in requirements):
        return {}
    items = _load_created_items(runtime.path, input_file, provider_name or runtime.config.default_provider)
    by_title: dict[str, list[Requirement]] = {}
    for requirement in requirements:
        by_title.setdefault(requirement.title.casefold(), []).append(requirement)
    references = {}
    for item in items:
        matches = by_title.get(item.title.casefold(), [])
        if len(matches) == 1 and sum(other.title.casefold() == item.title.casefold() for other in items) == 1:
            references[item.id] = matches[0].technical_references
    return references


def _reference_lines(heading: str, references: list[str]) -> list[str]:
    if not references:
        return []
    return [heading, "", *(f"- {reference}" for reference in references), ""]


def _impact_directory(workspace: Path, input_file: Path) -> Path:
    return _output_dir_for(workspace, input_file) / "documentation-impacts"


def _load_documentation_impacts(workspace: Path, input_file: Path) -> list[DocumentationImpact]:
    return [
        DocumentationImpact.model_validate_json(path.read_text(encoding="utf-8"))
        for path in sorted(_impact_directory(workspace, input_file).glob("*.json"))
    ]


def _impact_lines(heading: str, status: ItemStatus, impacts: list[DocumentationImpact]) -> list[str]:
    entries = []
    for impact in impacts:
        if (impact.provider, impact.item_id) != (status.provider, status.id):
            continue
        entry = f"- {impact.document} — {impact.reason} (Source: {impact.provenance})"
        if impact.evidence:
            entry += f" Evidence: {impact.evidence}"
        entries.append(entry)
    return [heading, "", *entries, ""] if entries else []


def _build_agent_context(
    statuses: list[ItemStatus],
    references: dict[str, list[str]] | None = None,
    impacts: list[DocumentationImpact] | None = None,
) -> str:
    lines = ["# WorkForge Agent Context", ""]

    for status in statuses:
        total_tasks = len(status.tasks)
        pending_tasks = [task for task in status.tasks if not task.done]
        completed_tasks = [task for task in status.tasks if task.done]
        lines.extend(
            [
                f"## {status.title}",
                "",
                f"Provider: {status.provider}",
                f"Item ID: {status.id}",
                f"URL: {status.url or ''}",
                f"Item closed: {status.closed}",
                f"Progress: {len(completed_tasks)}/{total_tasks} tasks complete",
                "",
                *_reference_lines("### Technical References", (references or {}).get(status.id, [])),
                *_impact_lines("### Suggested Documentation Impacts", status, impacts or []),
                "### Pending Tasks",
                "",
            ]
        )

        if pending_tasks:
            lines.extend(f"- {task.title}" for task in pending_tasks)
        else:
            lines.append("- None")

        lines.extend(["", "### Completed Tasks", ""])
        if completed_tasks:
            lines.extend(f"- {task.title}" for task in completed_tasks)
        else:
            lines.append("- None")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def _build_item_context(
    status: ItemStatus,
    references: list[str] | None = None,
    impacts: list[DocumentationImpact] | None = None,
    *,
    has_source: bool = True,
) -> str:
    total_tasks = len(status.tasks)
    pending_tasks = [task for task in status.tasks if not task.done]
    completed_tasks = [task for task in status.tasks if task.done]
    lines = [
        f"# {status.title}",
        "",
        f"Provider: {status.provider}",
        f"Item ID: {status.id}",
        f"URL: {status.url or ''}",
        f"Item closed: {status.closed}",
        f"Progress: {len(completed_tasks)}/{total_tasks} tasks complete",
        "",
        *_reference_lines("## Technical References", references or []),
        *_impact_lines("## Suggested Documentation Impacts", status, impacts or []),
        "## Implementation Focus",
        "",
        "Work only on this item unless the implementation requires a small supporting change.",
        "Prefer completing one pending task at a time, then run the relevant checks before marking it done.",
        "",
        "## Pending Tasks",
        "",
    ]

    if pending_tasks:
        lines.extend(_format_task_line(task) for task in pending_tasks)
    else:
        lines.append("- None")

    lines.extend(["", "## Completed Tasks", ""])
    if completed_tasks:
        lines.extend(_format_task_line(task) for task in completed_tasks)
    else:
        lines.append("- None")

    if not has_source:
        lines.extend(
            ["", "## Local Source", "", "Use a saved source to include local technical references and update tasks."]
        )
        return "\n".join(lines).rstrip() + "\n"

    lines.extend(
        [
            "",
            "## Completion Command",
            "",
            "After implementing and verifying a task, mark it complete with:",
            "",
            "```bash",
            "workforge complete-task <input-file> --workspace <workspace> "
            f'--item "{status.id}" --task "<task-id-or-title>"',
            "```",
        ]
    )

    return "\n".join(lines).rstrip() + "\n"


def _format_task_line(task: Any) -> str:
    suffix = f" (`{task.id}`)" if task.id else ""
    return f"- {task.title}{suffix}"


def _output_dir_for(workspace_path: Path, input_file: Path) -> Path:
    return workspace_path / "output" / input_file.stem


def _item_context_path(workspace_path: Path, input_file: Path, status: ItemStatus) -> Path:
    return _output_dir_for(workspace_path, input_file) / "items" / f"{_slugify(status.title)}.md"


def _slugify(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value.casefold())
    normalized = "".join(character for character in normalized if not unicodedata.combining(character))
    normalized = re.sub(r"[^a-z0-9]+", "-", normalized)
    normalized = normalized.strip("-")
    return normalized or "item"


def _output_ref_for(input_file: Path | None, output_name: str) -> Path:
    return input_file or Path(output_name)


def _init_workspace(
    workspace_path: Path,
    name: str | None,
    provider: str,
    namespace: str | None,
    force: bool,
) -> list[Path]:
    workspace_name = name or workspace_path.name.removeprefix(".") or "workspace"
    default_namespace = namespace or workspace_name
    created: list[Path] = []

    for directory in [workspace_path, workspace_path / "inbox", workspace_path / "output"]:
        directory.mkdir(parents=True, exist_ok=True)

    files = {
        workspace_path / "workforge.yaml": _workspace_config_template(workspace_name, provider, default_namespace),
        workspace_path / ".env.example": _env_example_template(provider),
        workspace_path / "README.md": _workspace_readme_template(),
        workspace_path / "output" / ".gitkeep": "",
    }

    for path, content in files.items():
        if path.exists() and not force:
            continue

        write_local_file(path, content)
        created.append(path)

    return created


def _workspace_config_template(name: str, provider: str, namespace: str) -> str:
    provider_config: dict[str, Any]
    if provider == "trello":
        provider_config = {
            "list_id": "replace-with-trello-list-id",
            "lists": {
                "todo": "replace-with-trello-todo-list-id",
                "doing": "replace-with-trello-doing-list-id",
                "done": "replace-with-trello-done-list-id",
            },
            "labels": {},
        }
    elif provider == "github":
        provider_config = {
            "owner": "replace-with-github-owner",
            "repository": "replace-with-repository",
            "project_number": 1,
            "labels": {},
            "milestones": {},
            "status": {
                "field": "Status",
                "values": {
                    "todo": "Todo",
                    "doing": "In Progress",
                    "done": "Done",
                },
            },
        }
    else:
        provider_config = {}

    payload = {
        "name": name,
        "default_provider": provider,
        "providers": {
            provider: provider_config,
        },
        "defaults": {
            "source": "manual",
            "namespace": namespace,
            "dry_run": True,
        },
    }
    return yaml.safe_dump(payload, sort_keys=False)


def _env_example_template(provider: str) -> str:
    return "".join(f"{key}=\n" for key in SETUP_CREDENTIALS.get(provider, ()))


def _workspace_readme_template() -> str:
    return """# WorkForge workspace

This directory contains the planning workspace for this repository. Requirements
live in `inbox/`; generated provider state and agent context live in `output/`.

## Contributor workflow

1. Copy `.env.example` to `.env` and add your provider credentials.
2. Validate access with `uvx workforge providers test --workspace .workforge`.

Run WorkForge through `uvx workforge` so contributors use an isolated CLI
without installing it into the project.

### Start from a requirement

Create `inbox/<requirement>.md` with one `## Title` section per planning item,
optional metadata such as `Labels: docs`, a description, and `- Task` lines.
Then preview it before any external write:

`uvx workforge preview .workforge/inbox/<requirement>.md --workspace .workforge`

After approval, create and save the provider items:

`uvx workforge create .workforge/inbox/<requirement>.md --workspace .workforge --execute --save`

### Continue existing items

Discover existing provider items into the default `discovered` output:

`uvx workforge discover --workspace .workforge --save`

Claim the selected item and move it into progress:

`uvx workforge claim-item discovered --workspace .workforge --item <id> --assignee @me`

`uvx workforge move-item discovered --workspace .workforge --item <id> --status doing`

Continue using `discovered` with `status` and `complete-task` to keep the issue
checklist synchronized.

Never commit `.env` or `output/`. See the repository's contributor and agent
guides for its development, validation, and pull request rules. See the
[WorkForge README](https://github.com/Nanielito/workforge#quick-start) for `uv`
installation, provider configuration, and the complete command reference.
"""


def _project_workspace_gitignore_block(workspace_path: Path) -> str:
    workspace_ref = workspace_path.name if workspace_path.is_absolute() else workspace_path.as_posix().rstrip("/")
    return f"{workspace_ref}/.env\n{workspace_ref}/output/\n"


def _save_partial_creation(workspace: Path, input_file: Path, items: list[dict[str, Any]]) -> Path:
    output_dir = _output_dir_for(workspace, input_file)
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / "items.json"
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=output_dir, delete=False) as temporary:
        temporary_path = Path(temporary.name)
        try:
            temporary.write(json.dumps(items, indent=2) + "\n")
            temporary.close()
            # Publish the complete map without replacing an existing batch.
            try:
                path.hardlink_to(temporary_path)
            except OSError:
                prefix = f"{_slugify(output_dir.name)[:80]}-partial-"
                recovery_dir = Path(mkdtemp(prefix=prefix, dir=output_dir.parent))
                path = recovery_dir / "items.json"
                temporary_path.replace(path)
        finally:
            temporary_path.unlink(missing_ok=True)
    return path


def _save_output(workspace_path: Path, input_file: Path, filename: str, payload: Any) -> Path:
    output_dir = _output_dir_for(workspace_path, input_file)
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / filename
    output_path.write_text(json.dumps(payload, indent=2) + "\n")
    typer.echo(f"Saved {output_path}")
    return output_path


def _save_text_output(workspace_path: Path, input_file: Path, filename: str, payload: str) -> Path:
    output_dir = _output_dir_for(workspace_path, input_file)
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / filename
    output_path.write_text(payload)
    typer.echo(f"Saved {output_path}")
    return output_path


def _save_item_context(path: Path, status: ItemStatus, payload: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    candidate = path
    suffix = _slugify(f"{status.provider}-{status.id}")
    attempt = 1
    while True:
        try:
            with candidate.open("x", encoding="utf-8") as stream:
                stream.write(payload)
            break
        except FileExistsError:
            if _matches_context(candidate, status):
                write_local_file(candidate, payload)
                break
            number = "" if attempt == 1 else f"-{attempt}"
            candidate = path.with_name(f"{path.stem}--{suffix}{number}.md")
            attempt += 1
    typer.echo(f"Saved {candidate}")


def _matches_context(path: Path, status: ItemStatus) -> bool:
    if path.is_symlink() or not path.is_file():
        return False
    try:
        with path.open(encoding="utf-8") as stream:
            return (
                stream.readline().startswith("# ")
                and stream.readline() == "\n"
                and stream.readline() == f"Provider: {status.provider}\n"
                and stream.readline() == f"Item ID: {status.id}\n"
            )
    except (OSError, UnicodeError):
        return False


def _echo_json(payload: Any) -> None:
    typer.echo(json.dumps(payload, indent=2))
