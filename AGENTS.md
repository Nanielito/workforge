# WorkForge Agent Guide

## Project overview

WorkForge is a Python CLI that parses Markdown requirements into provider-neutral planning items and synchronizes them with planning systems such as Trello, GitHub Projects, and Jira.

The project prioritizes:

- provider-neutral domain models;
- isolated, project-specific workspace configuration and credentials;
- safe previews before external writes;
- small provider adapters with consistent behavior;
- backward-compatible CLI and saved-output contracts within a major version.

Python 3.11 is the minimum supported version. The package uses Typer for the CLI, Pydantic for models and configuration, HTTPX for provider requests, PyYAML for workspace files, and pytest for tests.

## Repository map

- `src/workforge/cli.py`: Typer commands and application orchestration.
- `src/workforge/models.py`: provider-neutral domain and status models.
- `src/workforge/config.py`: workspace configuration and isolated `.env` loading.
- `src/workforge/core/parser.py`: Markdown-to-requirement parsing.
- `src/workforge/providers/base.py`: provider contract.
- `src/workforge/providers/registry.py`: provider construction.
- `src/workforge/providers/{trello,github,jira}.py`: provider-specific API logic.
- `tests/`: behavior-focused unit tests, including mocked HTTP provider tests.
- `workspaces/*-example/`: committed examples only; generated output and real credentials remain local.
- `docs/`: provider designs and other decisions that need more detail than the README.
- `.github/workflows/`: CI and manual SemVer release automation.

The main flow is:

1. `load_workspace` reads `workforge.yaml` and a workspace-local `.env` without mutating the process environment.
2. `parse_markdown_requirements` produces provider-neutral `Requirement` models.
3. `build_provider` selects a `PlanningProvider` adapter.
4. CLI orchestration calls the adapter and optionally saves provider-neutral JSON or Markdown context under the workspace output directory.

## Working rules

- Read the relevant implementation, callers, tests, and local diff before editing.
- Preserve unrelated and pre-existing working-tree changes. Never discard, overwrite, stage, or commit them.
- Make the smallest complete change. Reuse existing patterns and dependencies; do not add speculative abstractions or dependencies.
- Keep provider-specific concepts inside provider modules. Shared models, parser output, CLI terminology, and saved formats must remain provider-neutral.
- Extend `PlanningProvider` and `build_provider` together when adding a provider capability, then cover every concrete provider as required by the contract.
- Keep CLI commands thin: parsing/configuration, provider selection, orchestration, output, and persistence belong there; provider API details do not.
- Preserve async provider methods and inject `httpx.MockTransport` in tests. Tests must not call live external services.
- Validate configuration before network requests and turn provider failures into useful, secret-safe errors.
- Never expose tokens, credentials, authorization headers, or `.env` contents in output, exceptions, fixtures, logs, or commits.
- Do not mutate external planning systems unless the user explicitly authorizes it. Prefer preview, provider checks, and mocked tests while developing.
- WorkForge dogfoods its GitHub provider: create this repository's tracking issues through the `workspaces/workforge` workspace and WorkForge CLI, previewing first and using `--execute` only when the user explicitly authorizes the external write. Use `gh` or the GitHub UI only when that workflow cannot perform the requested operation.
- When the user authorizes work on a tracked issue, claim it with `workforge claim-item ... --assignee @me` and move it to `doing` before implementation. This applies to existing issues and issues created for a new requirement.
- Treat the issue's managed tasks as the implementation checklist. Complete each task through `workforge complete-task` as soon as its behavior is implemented and its relevant check passes; leave unfinished or unverified tasks open and report them at handoff.
- If implementation changes the checklist scope, update the workspace requirement and synchronize it through WorkForge before continuing task tracking.
- Do not close a tracked issue or move it to `done` when implementation finishes. Leave it in `doing` while the pull request is open. Use `Closes #N` for automatic closure when a PR completes the work on the default branch. Use `Refs #N` when verification remains.
- After manual verification or dismissal, preview `workforge close-item -w workspaces/workforge -p github --item <number> --reason <completed|not_planned>`. Review the target and unchecked tasks. Only add `--execute` with explicit authorization to close. Leave unverified tasks unchecked and project transitions to automation.
- Keep workspace secrets in `.env`, commit only `.env.example`, and preserve workspace isolation by passing the runtime environment explicitly.
- For tracked WorkForge implementation work, use the implementation, handoff, and review skills as the default workflow. Apply `ponytail full` unless the user explicitly overrides it. A delegated worker must receive a compact context packet containing the item and task, acceptance criterion, technical entry points, starting revision, scoped diff identity when there are pre-existing changes, required checks, write restrictions, and expected evidence; do not rely on inherited conversation context.
- Treat CLI names, options, JSON fields, output paths, provider contracts, and workspace configuration as public interfaces. Breaking changes require explicit approval and a major release plan.
- Update README examples or design docs when user-facing commands, configuration, provider behavior, or output contracts change.
- Do not manually edit release versions or generated changelog entries as part of ordinary feature work; the release workflow owns them.

## Python development standards

- Follow PEP 8 with a project line length of 120 characters. Use descriptive English names, grouped imports, and Python 3.11 syntax such as `list[str]` and `Path | None`. Preserve literal output and fixtures when wrapping would change their meaning.
- Annotate public parameters and return values. Keep unstructured provider payloads near the adapter boundary. Validate external data before relying on its shape and reuse domain models for shared behavior.
- Give each function one clear responsibility. Prefer straightforward functions and early returns. Introduce a class for shared state or an established interface. Extract duplication when real callers share behavior and failure semantics.
- Keep Typer options and presentation in the CLI. Pass workspace configuration and environment explicitly. Keep preview paths free of external writes and preserve the order of validation, remote operations, and local saves.
- Catch specific exceptions where recovery is possible. At a batch boundary, preserve confirmed remote results even if local persistence fails. Report safe recovery steps without raw provider responses or credentials.
- Document non-obvious contracts and side effects in docstrings. Use comments to explain constraints that the code cannot express.
- For a refactor, identify affected callers and verify existing behavior before and after extraction. Cover provider selection, output streams, saved files, and failure paths where applicable. Separate mechanical formatting from behavior changes.

Use Ruff for formatting and linting. The rules in `pyproject.toml` allow Typer's
`Argument` and `Option` declarations as parameter defaults. Keep B008 enabled
for other function calls. Run `python -m mypy` with the strict Python 3.11 scope
in `pyproject.toml` covering shared models, the provider contract, core modules,
output helpers, GitHub Markdown helpers and the GitHub, Jira and Trello adapters.

## Tests and verification

For routine test runs, use `rtk pytest` if RTK is installed and the development virtual environment is active. Use `python -m pytest` when you need the full output or RTK is unavailable.

Install the development environment with:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
```

For a focused change, run the smallest relevant test first:

```bash
python -m pytest tests/test_<area>.py
```

Before handing off a completed code change, run the full local CI equivalent:

```bash
ruff check src tests
ruff format --check src tests
python -m mypy
python -m pytest
python -m build
```

To reproduce the Python 3.13 CI coverage report, run
`python -m coverage run --source=src/workforge -m pytest` followed by
`python -m coverage report -m` from a clean checkout. Keep coverage data local.

Add or update tests for every behavior change and regression fix. Prefer observable behavior over implementation-detail assertions. Provider tests should assert request paths and payloads, success mapping, configuration validation, error handling, and secret redaction where relevant.

If a required check cannot run, state exactly which check was skipped and why. Do not claim verification that was not performed.

## Git and commits

- Use Conventional Commits: `<type>(<optional-scope>): <imperative summary>`.
- Allowed common types are `feat`, `fix`, `refactor`, `test`, `docs`, `chore`, `build`, `ci`, and `perf`.
- Keep the subject concise, lowercase after the colon, and free of a trailing period.
- Use a scope when it adds useful precision, such as `github`, `trello`, `jira`, `cli`, `parser`, or `workspace`.
- Mark breaking changes with `!` and explain them in a `BREAKING CHANGE:` footer.
- Keep commits atomic: one coherent change plus its tests and documentation.
- Do not create a commit, push, or open a PR unless the user asks. Before committing, inspect the staged diff and ensure it contains only intended files.
- Inspect local changes with `git status --short --branch`, `git diff`, and `git diff --cached`. Use `git log --oneline` for history and `git diff <base>...<head>` for the changes a branch introduces since its merge base.
- Read GitHub issues with `workforge item-context --workspace workspaces/workforge --provider github --item <issue-number>`. Read a PR and its head commit checks with `workforge pr-context --workspace workspaces/workforge --provider github --pr <pr-number>`.
- Verify post-merge CI with `workforge workflow-runs -w workspaces/workforge -p github --branch main --workflow ci.yml --sha <full-merge-sha>`. For releases, use `--workflow release.yml` and recheck the matching run with `--run-id <id>` alone. Confirm the expected SHA and a completed, successful conclusion for each required run.
- Find open PRs with `workforge pr-list --workspace workspaces/workforge --provider github --head <branch>`. Add `--base <target>` to filter by target branch.
- Preview a PR with `workforge pr-create --workspace workspaces/workforge --provider github --head <branch> --base <target> --title "<title>" --body-file <path>`. After the user authorizes creation, rerun the same command with `--execute`. WorkForge returns an existing open PR for the same head and base when it finds one.
- Use the GitHub REST API as a fallback for operations WorkForge does not support. Load credentials from `workspaces/workforge` and keep the token out of command arguments and output. Do not use `gh pr create`.

Examples:

```text
feat(jira): create issues from requirements
fix(cli): preserve workspace output on provider failure
docs: document provider configuration
feat(cli)!: rename card commands to item commands
```

## Checkouts, worktrees, and stacked PRs

- Use the current checkout for one task at a time when switching branches can preserve existing local changes and the checkout is available for the task.
- Use a separate worktree when tasks need to run in parallel, a branch must stay checked out for review, or switching branches would interfere with unfinished local changes. Use `git worktree list` to identify existing worktrees before creating another.
- Stack PRs when a change depends on an unmerged branch and benefits from separate review. Open the dependent PR against that branch, then check its diff against the new base after the prerequisite merges. Use `main` as the base for independent changes. Stacked PRs can share a checkout when worked on sequentially.
- Reassess temporary worktrees after opening a PR. Remove one once it is no longer needed, typically after the PR is merged or abandoned. Check its status for uncommitted and untracked files, confirm any commits worth keeping are reachable from a retained branch, and use `git worktree remove <path>` without force. Confirm ownership and obtain authorization before removing a worktree that another person or task may still need.

## Pull request handoff

Always provide a ready-to-paste PR title and summary when handing off a completed change, even if no PR is created.

Use a Conventional Commit-style PR title and this body:

```markdown
## Summary

- <what changed>
- <why it changed>

## Verification

- `<command>`
- <manual check, or `Not run (reason)`>

## Risks

- <compatibility, migration, external side-effect, or operational risk>
- None identified

Closes #<issue-number>
```

Use `Refs` for partial work or pending verification. Omit the issue line for untracked work. Mention user-visible CLI/configuration/output changes, deferred work, and breaking or migration implications. Keep the summary factual; never claim tests passed unless they were run successfully.

## Definition of done

A change is complete only when the requested behavior is implemented, relevant tests cover it, applicable tests pass, documentation is updated when needed, no secrets or unrelated changes are included, and the handoff contains the changed files, verification results, and PR-ready summary.
