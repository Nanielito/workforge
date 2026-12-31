<h1 align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="brand/github/readme-banner-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="brand/github/readme-banner-light.svg">
  <img alt="WorkForge. Forge better workflows. Your work. Your tools. Your agents. Connected."
       src="https://raw.githubusercontent.com/Nanielito/workforge/main/brand/github/readme-banner-light.svg" width="100%">
</picture>
</h1>

<p align="center">
  <a href="https://pypi.org/project/workforge/"><img alt="PyPI version" src="https://img.shields.io/pypi/v/workforge"></a>
  <a href="https://github.com/Nanielito/workforge/actions/workflows/ci.yml"><img alt="CI status" src="https://img.shields.io/github/actions/workflow/status/Nanielito/workforge/ci.yml?branch=main&amp;label=CI"></a>
  <a href="https://github.com/Nanielito/workforge/blob/main/LICENSE"><img alt="License" src="https://img.shields.io/github/license/Nanielito/workforge?label=License"></a>
</p>

<p align="center">
  Open-source CLI and agent skills for turning specifications into tracked, reviewable software engineering workflows.
</p>

<p align="center">
  <a href="#quick-start">Quick Start</a> ·
  <a href="#technical-documentation">Documentation</a> ·
  <a href="https://github.com/Nanielito/workforge/blob/main/docs/agent-skills.md">Agent Skills</a> ·
  <a href="https://github.com/Nanielito/workforge/releases">Releases</a>
</p>

---

## Quick Start

With [uv installed](https://docs.astral.sh/uv/getting-started/installation/),
run these commands from your project directory in a POSIX shell:

```bash
uv tool install workforge
workforge init .workforge --name my-project --provider trello --namespace my-project/planning

cat > .workforge/inbox/requirements.md <<'EOF'
# Project requirements

## Add a contact page

- Draft the contact page copy
- Add a link to the page from the navigation
EOF

workforge preview .workforge/inbox/requirements.md --workspace .workforge
```

`workforge init` and `workforge preview` run locally without provider
credentials. The `--provider trello` flag sets the workspace's default
provider. The preview prints the parsed requirements and tasks, and you can
save them locally with `--save`. Publishing, reading remote items, and
syncing changes require a configured provider connection.

Add the paths printed by `workforge init` to your project's `.gitignore`.

For publication, see [terminal setup](#set-up-from-the-terminal) or use the
[`setup-workforge` skill](https://github.com/Nanielito/workforge/blob/main/docs/agent-skills.md#set-up-with-a-coding-agent)
with a coding agent. The [agent skills guide](https://github.com/Nanielito/workforge/blob/main/docs/agent-skills.md)
covers installation, updates, removal, and each workflow.

## Goals

WorkForge turns raw work inputs into structured planning items, then sends them
to planning providers such as Trello, GitHub Projects, and Jira Cloud.

The core model is provider-neutral so the same requirements can become Trello
cards, GitHub Issues attached to a Project v2, or Jira issues.

- Keep planning automation outside product repositories.
- Support multiple workspaces with their own configuration and environment.
- Preview generated requirements before creating external items.
- Add providers through a small adapter interface.

## Versioning

WorkForge uses semantic versioning.

- Patch releases fix bugs without changing commands or output contracts.
- Minor releases add backward-compatible commands, providers, or output files.
- Major releases may change CLI behavior, provider contracts, or saved output
  formats.

`v1.0.0` is the stable Trello workflow release. The provider-neutral item
terminology and GitHub Projects provider require a major release because they
change saved output and CLI command names.

Releases are created manually from the `Release` GitHub Actions workflow on
`main`. The workflow updates the version and changelog, runs the test suite,
builds and validates the wheel and source distribution, creates the Git tag,
and attaches both distributions to a GitHub Release.

See the [distribution and release guide](https://github.com/Nanielito/workforge/blob/main/docs/distribution.md)
for the release process, public PyPI workflow, and required one-time setup.

### Migrating from v1 to v2

Version 2 uses provider-neutral item terminology. Existing generated output is
not migrated automatically; rename `cards.json` to `items.json` and the
`cards/` context directory to `items/`, or run `workforge discover --save` to
rebuild them from the provider.

The corresponding CLI names changed:

| v1 | v2 |
| --- | --- |
| `card-context --card/-c` | `item-context --item/-i` |
| `comment-card --card/-c` | `comment-item --item/-i` |
| `move-card --card/-c --list/-l` | `move-item --item/-i --status/-s` |

Scripts using the v1 names must be updated before upgrading; v2 does not keep
deprecated aliases.

### Migrating from v2 to v3

Task IDs are optional. Tasks without IDs keep matching by title during
`update`. WorkForge v3 reserves the `[id:` prefix at the start of a Markdown
task title. Before upgrading, reword any titles that use that prefix as
literal text. If those tasks are already synchronized, update them with v2
first and verify their completion state, since v2 matches tasks by title.

To adopt a stable ID, first add it while keeping the existing title unchanged:

```diff
-- Review the privacy notice
+- [id: review-privacy] Review the privacy notice
```

Run `workforge update <requirements.md> --workspace <workspace>` to preview
the change, then repeat with `--execute` to apply it. Completion carries over
when the title matches exactly one old task and one new task, ignoring case.
After that first sync, you can rename or reorder the task while keeping its
ID, for example `- [id: review-privacy] Review the EU privacy notice`.

Once a task has a stable ID, `status` reports it as the task's `id`. Refresh
any task IDs cached by scripts and use the new ID with `complete-task --task`.

## CI

GitHub Actions runs on pull requests and pushes to `main`.

- Ruff checks lint rules and formatting for Python source and tests.
- Mypy checks all tracked WorkForge modules in strict mode targeting Python 3.11.
  Install the `dev` extra for the PyYAML type stubs.
- Tests run on Python 3.11, 3.12, and 3.13.
- The package build is validated with `python -m build`.

To run the same lint, formatting and type checks locally, activate your development environment
and run these commands from the repository root.

```bash
python -m pip install -e ".[dev]"
ruff check src tests
ruff format --check src tests
python -m mypy
```

The Python 3.13 job reports line coverage in the Actions log and job summary.
To reproduce it locally, run these commands from a clean checkout after installing
the development dependencies.

```bash
python -m coverage run --source=src/workforge -m pytest
python -m coverage report -m
```

The report includes modules that tests never import, missing line numbers per
module and the package total. Test failures fail the job. Coverage has no minimum
threshold. Git ignores the local `.coverage` data file.

Use `ruff format src tests` to apply formatting locally. Review the diff before committing.

See [Check GitHub Actions](#check-github-actions) for post-merge CI and release verification.

## Technical documentation

- [Brand System](https://github.com/Nanielito/workforge/blob/main/brand/README.md)
- [Documentation map](https://github.com/Nanielito/workforge/blob/main/docs/README.md)
- [Technical baseline in English](https://github.com/Nanielito/workforge/blob/main/docs/en/README.md)
- [Línea base técnica en español](https://github.com/Nanielito/workforge/blob/main/docs/es/README.md)
- [WorkForge 3.7.0 documentation review](https://github.com/Nanielito/workforge/blob/main/docs/review-3.7.0.md)

Provider references:

- [Trello provider design](https://github.com/Nanielito/workforge/blob/main/docs/trello-provider-design.md)
- [GitHub Projects provider design](https://github.com/Nanielito/workforge/blob/main/docs/github-provider-design.md)
- [Jira Cloud provider design](https://github.com/Nanielito/workforge/blob/main/docs/jira-provider-design.md)

## TLS certificates

WorkForge uses HTTPX with `certifi>=2026.10.19` by default. This minimum
includes the fix for the [October 2026 emSign incident](https://github.com/advisories/GHSA-6q48-6c7w-9gw2).
The async TLS backend also requires `anyio>=4.14.2` for the
[hostname verification fix](https://github.com/advisories/GHSA-82r6-8w77-94w6).
For an existing pip installation, run
`python -m pip install --upgrade "certifi>=2026.10.19" "anyio>=4.14.2"` in the same environment.
For an existing uv tool installation, run
`uv tool install --reinstall --with "certifi>=2026.10.19" --with "anyio>=4.14.2" workforge`.
For on-demand runs, use `uvx --with "certifi>=2026.10.19" --with "anyio>=4.14.2" workforge`.
When using `SSL_CERT_FILE` or `SSL_CERT_DIR`, keep that CA store up to date
because HTTPX uses it in place of the bundled roots.

## CLI usage

### Set up from the terminal

`workforge setup <workspace> --provider <provider> --settings '<json>'`
configures the destination and status mappings locally. See the
[provider destination guide](https://github.com/Nanielito/workforge/blob/main/skills/setup-workforge/references/provider-destinations.md)
for the JSON settings for each provider. Re-running setup fills missing fields
and known scaffold placeholders. Changes to existing values require
`--replace-settings`. Supply only non-secret settings in the JSON.

After setup, run `workforge setup-credentials <workspace>` in your own
terminal. WorkForge prompts with echo disabled for any missing credentials
for the workspace's default provider. The workspace `.env` must be untracked
and ignored by Git. For `.workforge`, add `.workforge/.env` to the project's
`.gitignore` before running the command.

Run `workforge providers test --workspace <workspace>` to check provider
access. For Trello, it reads the destination list and checks that it is open.

Run `workforge guide` for an offline quick-start guide included with the CLI.
It covers setup, preview and creation, and working on saved items.

Use `uvx workforge` to run WorkForge on demand. See the
[distribution guide](https://github.com/Nanielito/workforge/blob/main/docs/distribution.md#choose-how-to-run-workforge)
for installation options and version pinning. Contributors can use
`pip install -e ".[dev]"`.

The examples below use the sample Trello workspace from a WorkForge checkout.

Save preview output next to the workspace:

```bash
workforge preview workspaces/trello-example/inbox/sample-requirements.md --workspace workspaces/trello-example --save
```

Show a publication preview with the destination, titles, tasks, and the
local path a saved execution would write. The dry run keeps its JSON output
unless you pass `--summary`.

```bash
workforge create workspaces/trello-example/inbox/sample-requirements.md --workspace workspaces/trello-example --provider trello --dry-run --summary
```

Create provider items:

```bash
workforge create workspaces/trello-example/inbox/sample-requirements.md --workspace workspaces/trello-example --provider trello --execute
```

Save created provider items:

```bash
workforge create workspaces/trello-example/inbox/sample-requirements.md --workspace workspaces/trello-example --provider trello --execute --save
```

If a later creation fails, `create` exits with status 1, reports the failed
item's position in the input, and prints the confirmed creations and their
provider IDs as JSON. With `--save`, it saves those references to `items.json`
and reports the path. If the usual mapping already exists, the partial mapping
gets a separate output directory. Pass that directory's name to commands such
as `status` to read the partial batch. Confirmed references also include a
GitHub issue that could not be added to its Project or a Trello card whose task
checklist could not be written.

Check the saved references and provider state before creating the remaining
items. A failed request may have created an item in the provider, and retrying
the whole input can duplicate items. A partial mapping can refer to a prerequisite
that has yet to be created. Add its reference to the mapping before using
`resume-dependencies` to reconcile the links.

Preview task-list updates for items matched by requirement title, then apply them:

```bash
workforge update workspaces/trello-example/inbox/sample-requirements.md --workspace workspaces/trello-example
workforge update workspaces/trello-example/inbox/sample-requirements.md --workspace workspaces/trello-example --execute
```

Tasks that keep the same title retain their completion state. Other provider fields are left unchanged.

Keep at most one `## Tasks` section in each GitHub issue. If multiple sections
exist, status, preview-update, complete-task and update --execute report an
error. Merge the lists under one heading in GitHub before retrying. WorkForge
does not patch the ambiguous issue.

For GitHub issues, headings and checkboxes inside backtick or tilde fences
are examples. WorkForge ignores them when reading and completing tasks.
Updates preserve fenced text and place examples from inside the managed
section after its task list. When creation or synchronization needs to append
a Tasks section after an unclosed fence, WorkForge adds a closing line with
the same marker and length first. The local Markdown file stays unchanged.

Discover existing provider items by label and rebuild `items.json`:

```bash
workforge discover workspaces/trello-example/inbox/sample-requirements.md --workspace workspaces/trello-example --provider trello --label shopify --save
```

Without an input file, `discover --save` writes to `output/discovered/items.json`.
Use a single directory name such as `--output-name release-1` to select
`output/release-1/items.json`. Empty names, paths, dot segments, colons,
trailing spaces or dots, and names with a file extension are rejected before
contacting the provider. The output directories cannot be symbolic links.
With an input file, its stem still takes precedence over `--output-name`.

Earlier versions saved both `--output-name a.b` and `--output-name a.c` to
`output/a/items.json`. Existing mappings stay in place. For example,
`workforge status a.b -w .workforge` and `workforge status a -w .workforge`
still read that same file. Check its contents before reusing `--output-name a`.
Use distinct names such as `a-b` and `a-c` for separate discoveries.

If a provider request fails during discovery, WorkForge exits with code 1 and
reports the failure on stderr. It prints no partial JSON and leaves any existing
`items.json` unchanged, even if earlier pages succeeded. Jira treats a missing or
malformed `issues` list as a failure. A valid `{"issues": []}` response with no
further pages or prior results saves an empty list with `--save`.

Trello discovery requires a list of cards with nonblank string `id` and `name`
fields. WorkForge validates every card before filtering. An empty list is valid.

GitHub Project discovery rejects missing or malformed `nodes` and `pageInfo`.
Each page with `hasNextPage: true` must supply a nonblank, unused `endCursor`.
A valid empty result still saves `[]`.

GitHub discovery can also filter by assignee and configured Project status:

```bash
workforge discover --workspace workspaces/github-projects-example --provider github --assignee @me --status todo --save
```

Trello uses the same options for board members and configured logical lists:

```bash
workforge discover --workspace workspaces/trello-example --provider trello --assignee @me --status doing --save
```

Jira uses JQL and accepts logical labels, account IDs or `@me`, and configured
workflow statuses:

```bash
workforge discover --workspace workspaces/jira-example --provider jira --assignee @me --status doing --save
```

After choosing an existing item, assign it to the authenticated provider user:

```bash
workforge claim-item requirements.md --workspace workspaces/my-project --item "Fix login"
```

Use `--assignee <provider-user>` to assign it to someone else. Assignment remains optional when items are created.

Check provider item status from saved `items.json`:

```bash
workforge status workspaces/trello-example/inbox/sample-requirements.md --workspace workspaces/trello-example --save
```

Generate implementation context for an agent:

Add one `Technical reference: <path-or-URL>` line per reference in a requirement.
Both context commands display these locators as written when the requirement
and the saved item have a unique title match, ignoring case. Use paths relative
to the repository the agent will work in, or URLs the agent can access. The
agent resolves the locators. WorkForge does not resolve paths against the
workspace or input file, check that documents exist, or fetch URLs.

```bash
workforge agent-context workspaces/trello-example/inbox/sample-requirements.md --workspace workspaces/trello-example --save
```

Generate implementation context for one item:

```bash
workforge item-context workspaces/trello-example/inbox/sample-requirements.md \
  --workspace workspaces/trello-example \
  --item "Fix UI" \
  --save
```

For a GitHub issue number, omit the source to read the issue directly from the
workspace's configured repository using its `GITHUB_TOKEN`:

```bash
workforge item-context --workspace .workforge --item 61
```

Direct lookup shows issue status and managed tasks. It works without a Project
number or `items.json`. With `--save`, the Markdown goes under
`output/item-context/items/`. Provide a saved source to include local technical
references or update tasks. Jira and Trello still use the source-based form.

Read a GitHub pull request and the checks for its current head commit:

```bash
workforge pr-context --workspace .workforge --pr 95
```

The JSON includes the PR state, draft and merged flags, base and head refs, and
the exact `head_sha` used to look up `checks`. Each check includes its name,
status, and conclusion. An empty `checks` array means GitHub returned no check
runs for that commit. This command reads check runs; commit statuses and merge
requirements are outside its output. It uses the GitHub repository and token
configured in the workspace. For fine-grained tokens, grant Pull requests and
Checks read access. [GitHub pull request API](https://docs.github.com/en/rest/pulls/pulls#get-a-pull-request) · [GitHub check runs API](https://docs.github.com/en/rest/checks/runs#list-check-runs-for-a-git-reference)

Compare an update against live GitHub tasks without changing the issue or writing
workspace output:

```bash
workforge preview-update requirements.md --workspace .workforge --provider github
```

The command reads UTF-8 Markdown, matches requirements to saved items using the
same titles and filename as `update`, and reads the matching GitHub issues. JSON
output contains an `items` array. Each entry contains `repository`,
`project_number`, `current` and `projected` item statuses (including task IDs,
titles, and completion), and `changed`, which compares the actual issue body
with the projected body. On failure it exits nonzero and returns an `error`
object with a `step` and an actionable `message`.

List open pull requests for a branch, then preview a pull request if needed:

```bash
workforge pr-list --workspace .workforge --head feature/example --base main
workforge pr-create --workspace .workforge --head feature/example --base main \
  --title "Example change" --body-file pr.md --draft
```

The preview reads the UTF-8 body file locally. Push the branch before creating
the pull request. Review the preview, then repeat the command with `--execute`
using credentials with Pull requests write access. Omit `--draft` to open a
pull request ready for review. WorkForge reuses an open pull request for the
same head and base. With `--draft`, it reports an error if that pull request
is already ready for review. The command does not push or merge.

Record a local suggestion to review documentation for a saved item:

```bash
workforge record-documentation-impact requirements.md --workspace .workforge \
  --item 48 --document docs/architecture.md --reason "The item contract changed" \
  --provenance "implementation review" --evidence src/models.py
```

`--evidence` is optional. Generate agent or item context again with the same
workspace, input name, and provider to see the suggestion. WorkForge stores
each distinct suggestion as a JSON file under
`output/<input-name>/documentation-impacts/`, keyed to the provider and item
ID. These files are local to the workspace. Back up that directory before
cleaning `output/` if you need to keep the suggestions. To display restored
suggestions, put them back under the same input name and keep or rebuild the
corresponding `items.json`.

For items discovered with `workforge discover --workspace .workforge --save`,
use `discovered` in place of `requirements.md` in both the recording and
context commands. If you used `--output-name`, use that name instead. Select
the same provider you used for discovery. Without a matching source
requirement, generated context can show the recorded suggestions, while the
**Technical References** section is absent.

For `complete-task`, `comment-item`, `move-item` and `claim-item`, check the saved
`items.json` and use an exact item ID if local lookup fails. If WorkForge cannot
confirm an update, check the remote item before retrying to avoid duplicate
changes. WorkForge skips the local refresh and does not retry automatically.

If WorkForge confirms the update but reports an incomplete local refresh,
**do not repeat the update**. The confirmation JSON remains on stdout. Each
`Saved` line identifies a file that was replaced successfully. After resolving
the connection or file access problem, use the original source, workspace and
provider to refresh the files. If `status.json` was saved, run only the second
command.

```bash
workforge status discovered -w .workforge -p github --save
workforge agent-context discovered -w .workforge -p github --save
```

Both commands read remote state without modifying it. Use `--no-save` on the
original mutation to skip the automatic refresh.

Mark a provider checklist task as complete:

```bash
workforge complete-task workspaces/trello-example/inbox/sample-requirements.md \
  --workspace workspaces/trello-example \
  --item "Fix UI" \
  --task "Add explicit customer data disclosure"
```

`--item` accepts an item ID, exact title, or unique title substring. `--task`
accepts a checklist item ID, exact title, or unique title substring. By default,
WorkForge refreshes `status.json` and `agent-context.md` after completing the
task.

Add an implementation comment to a provider item:

```bash
workforge comment-item workspaces/trello-example/inbox/sample-requirements.md \
  --workspace workspaces/trello-example \
  --item "Fix UI" \
  --text "Started implementation from WorkForge agent context."
```

Move a provider item to another list or workflow column:

```bash
workforge move-item workspaces/trello-example/inbox/sample-requirements.md \
  --workspace workspaces/trello-example \
  --item "Fix UI" \
  --status doing
```

For Trello, `--status` accepts a Trello list ID or a configured logical list name.
By default, WorkForge refreshes `status.json` and `agent-context.md` after
commenting or moving an item.

Check provider credentials and workspace configuration:

```bash
workforge providers test --workspace workspaces/trello-example --provider trello
```

### Close a GitHub issue

An **item** is the entire issue, ticket or card. A **task** is a managed
checkbox inside it. Use `complete-task` to check one task and `move-item`
to change project status. Only GitHub currently supports `close-item`.

Use `Closes #61` for automatic closure when a PR completes the work on the
default branch. Use `Refs #61` if verification remains. After manual verification,
preview closure with the exact issue number in your workspace repository.
No saved requirement or project number is needed.

```bash
workforge close-item -w .workforge -p github --item 61 --reason completed --comment "Verified the release manually."
workforge close-item -w .workforge -p github --item 62 --reason not_planned
```

Choose `completed` for finished work or `not_planned` for a dropped requirement.
Review the target URL, requested reason, optional comment and pending tasks.
With explicit approval, repeat the chosen command with `--execute`. Fine-grained
tokens need Issues read access for preview and Issues write access for execution.

JSON includes `item`, the requested `reason` and `comment`, and an `action` of
`preview`, `closed` or `already_closed`. Warnings about incomplete tasks go to
stderr. Closure preserves checkboxes and leaves project changes to automation.
An already closed issue keeps its reason and receives no comment. The comment
is sent after closure. If delivery fails, check the issue before adding the
comment separately.

### Check GitHub Actions

Use `pr-context` for checks on a PR’s head commit. Use `workflow-runs` to
inspect GitHub Actions in the workspace repository, even without a PR.
This read-only command needs **Actions: read** on a fine-grained token.
Add `-p github` if GitHub is not the workspace default.

**After a merge**, use the full SHA that landed on the target branch.
For the current tip of `main` in a checkout of the same repository, run:

```bash
git fetch origin main
workforge workflow-runs -w .workforge --branch main --workflow ci.yml --sha "$(git rev-parse FETCH_HEAD)"
```

If another commit has landed since the merge, pass the original merge SHA
instead. Replace `ci.yml` with your workflow filename or numeric workflow ID.

**For a release**, find the intended run by its SHA and URL, then use its
`id` to check it again. Replace the example ID with the one returned.

```bash
workforge workflow-runs -w .workforge --workflow release.yml
workforge workflow-runs -w .workforge --run-id 123456789
```

Combine any of `--branch`, `--workflow` and `--sha` to narrow the 30 most
recent matching runs. Omit all three for repository-wide results.
`--run-id` takes a single positive integer and excludes those filters.
Both modes print a JSON array with `id`, `workflow`, `branch`, `head_sha`,
`url`, `status` and `conclusion` for each run.

| Result | Interpretation |
| --- | --- |
| `[]` | No matches. Verify the filters and whether the workflow started. |
| `queued` or `in_progress` with `null` conclusion | Check the same run ID again later. |
| `completed` with `success` | This run passed. Verify each expected workflow for the same SHA. |
| `completed` with `failure` or `cancelled` | Open the run’s `url` to investigate. |

Exit code zero means the query succeeded. A missing or inaccessible run ID
raises an error. Check the repository, ID and token permissions.

## Workspace Layout

```txt
<workspace>/
  workforge.yaml
  .env.example
  README.md
  inbox/
  output/
```

`workforge init` creates the workspace README with a concise contributor
workflow for configuring access, previewing requirements, and tracking work.

Workspace `.env` files are intentionally local-only. Commit `.env.example`, not
`.env`.

Environment variables are scoped to the selected workspace at runtime. WorkForge
reads `workspaces/<name>/.env` into an in-memory runtime object and passes those
values to the selected provider. It does not load workspace credentials into the
global process environment, which keeps simultaneous workspace runs isolated.

## Workspace Modes

WorkForge supports two workspace styles.

Shared example workspaces live inside this repository:

```txt
workspaces/trello-example/
workspaces/github-projects-example/
workspaces/jira-example/
```

Project-local workspaces live inside the repository that the agent will modify:

```txt
some-project/
  .workforge/
    workforge.yaml
    .env.example
    inbox/
    output/
```

Project-local workspaces are recommended when generating agent context for an
implementation task because `agent-context.md`, `status.json`, and `items.json`
stay close to the code being changed.

## Jira Cloud

When reading a Jira issue for status, task updates or completion, WorkForge
requires a JSON object with a `fields` object. If either is missing or malformed,
the operation stops before writing task changes.

Create an Atlassian API token and keep the credentials in the selected
workspace's `.env`:

```dotenv
JIRA_EMAIL=you@example.com
JIRA_API_TOKEN=
```

Configure one Jira Cloud project:

```yaml
providers:
  jira:
    site_url: https://example.atlassian.net
    project_key: WF
    issue_type: Task
    labels:
      feature: enhancement
    versions:
      v1: "10000"
    status:
      values:
        todo: To Do
        doing: In Progress
        review: In Review
        done: Done
```

`labels`, `versions`, and status names reference resources that already exist
in Jira. WorkForge does not create or administer Jira projects, boards,
workflows, versions, or labels.

Validate access before creating issues:

```bash
workforge providers test --workspace workspaces/jira-example --provider jira
workforge preview workspaces/jira-example/inbox/sample-requirements.md --workspace workspaces/jira-example
```

Use the same provider-neutral `create`, `status`, `complete-task`,
`comment-item`, `move-item`, and `discover` commands shown above. Jira stores
descriptions, comments, and managed tasks as Atlassian Document Format and
changes statuses through transitions available from the issue's current state.

## Input Format

The initial parser accepts Markdown sections with optional tasks:

```md
## Clarify customer data collection

Source: shopify_review
Priority: high
Milestone: release-2
Labels: compliance, required

Shopify asked us to explain what customer data is collected and why.

- Review current privacy copy
- Add explicit customer data disclosure
- Validate wording against Shopify review requirements
```

Each `##` heading outside a fenced code block starts a provider-neutral requirement.
Use at least three backticks or tildes to open a block, optionally followed by
a language name. Close it on a line of its own with the same character repeated
at least as many times. Either fence may have up to three leading spaces.

WorkForge keeps the fences and their contents in the current description,
including indentation and blank lines. Headings, metadata and task bullets
inside the block stay literal. An unclosed block extends to the end of the
file, so check `workforge preview` if later requirements appear to be missing.

Give a task a stable ID with `- [id: review-privacy] Review the privacy notice`.
IDs are case-sensitive, unique per requirement, and use letters, digits,
hyphens, or underscores (starting with a letter or digit). Keep the ID when
changing the title or task order. The provider checklist stores the ID prefix,
and WorkForge shows the clean title and ID separately in status. Use
`complete-task --task review-privacy` to select the task by ID.

To adopt IDs on existing tasks, add each ID while keeping its title unchanged
and run `update` before renaming. Completion transfers when the old and new
titles match uniquely. Tasks without IDs keep title-based synchronization.

Use `ID: api` on a prerequisite and `Depends_on: api` on the requirement it
blocks. Separate multiple IDs with commas. IDs are case-sensitive and resolve
within the same Markdown file, including references to later sections.
WorkForge rejects duplicate IDs, missing references, self-dependencies, and
cycles. Preview includes the validated references. Creating items with
dependencies requires provider synchronization support. WorkForge creates all
items before linking them, so references can point to later sections.
With `--save`, `items.json` records the Markdown requirement IDs and intended
dependencies alongside the provider item IDs. If linking fails, this file
still lists the created items if the save succeeds. If both linking and saving
fail, WorkForge exits with an error, reports both failures on stderr and prints
the complete item mapping as JSON on stdout. After fixing the local write
problem, save that JSON as `output/<input-stem>/items.json` in the workspace.
Preview the saved links before deciding how to recover. Running `create` again can create duplicates.

```bash
workforge resume-dependencies requirements.md --workspace .workforge
```

The command uses the source name to locate `output/<input-name>/items.json`.
It validates the saved mapping for the selected provider and prints JSON pairs
with `provider`, `item_id`, and `prerequisite_id`. Use `--provider` if creation
used a provider other than the workspace default. The pairs are candidates from
the saved plan. Preview performs no provider requests.

After reviewing the pairs, use the same workspace and provider configuration
that produced the saved items and pass `--execute` to reconcile the links:

```bash
workforge resume-dependencies requirements.md --workspace .workforge --execute
```

Execution adds only dependency links between saved items. Each result includes
`status` (`reconciled` or `failed`), and failed links include an `error` and make
the command exit with status 1. The command leaves `items.json` intact and
continues with the remaining pairs if one fails. Correct the reported error
and rerun the same command to reconcile the plan. Linked pairs are safe to
revisit, including a Trello link whose backlink was the only step left.

GitHub Projects creates native blocked-by relationships on the underlying
issues using the workspace token's Issues write access. Jira Cloud creates
native Blocks links and requires issue linking to be enabled and the Browse
Projects and Link Issues permissions. For customized Jira link types, set
`dependency_link_type` (default `Blocks`) and `dependency_blocked_by` (default
`is blocked by`) under `providers.jira`. Use the exact name and the label
that appears on the blocked issue.

Trello adds a marked link to each prerequisite card in a dedicated
`Dependencies (WorkForge)` checklist and attaches a backlink to the
prerequisite card. Manual entries remain available in `status` and
`complete-task`, including entries in checklists named `Dependencies`.
Older unmarked links are left in place and treated as ordinary entries.
Dependency links do not enforce a block or update completion automatically. Both preview
commands describe this behavior on stderr when targeting Trello.

## Output Files

WorkForge writes ordinary JSON and Markdown output to a temporary file in the
destination directory and replaces the destination only after the write succeeds.
On POSIX, these files are private to the owner (0600), including when replacing
a previously shared file.

Saved output is grouped by input filename under the selected workspace:

```txt
workspaces/<name>/
  inbox/
    shopify-feedback-app-review.md
  output/
    shopify-feedback-app-review/
      preview.json
      items.json
      status.json
      agent-context.md
      items/
        fix-ui-post-install.md
```

`preview.json` contains the provider-neutral requirements parsed from the input.
`items.json` contains the items created by the selected provider, including IDs
and URLs when the provider returns them.
`status.json` contains the live provider status for saved items and tasks.
`agent-context.md` turns that status into implementation-ready context with
pending and completed tasks.
`items/*.md` contains focused implementation context for a single provider item.

For `item-context --save`, check the final `Saved` line for the actual path.
With a saved source, titles such as `API v2` and `API-v2` both produce
`api-v2.md`. The first item keeps that name. If the file belongs to another
provider or ID, or its header cannot identify the owner, WorkForge tries
`api-v2--github-42.md` for GitHub issue 42, then `api-v2--github-42-2.md`,
and so on. Repeated saves reuse a matching context. Direct lookup still
starts at `output/item-context/items/github-42.md` and uses the same safeguards.

## Discovering Existing Items

Project-local workspaces can stay ignored by Git. To rebuild local tracking
files after cloning a project, discover items from the planning provider:

```bash
workforge discover .workforge/inbox/shopify-feedback-app-review.md \
  --workspace .workforge \
  --provider trello \
  --label shopify \
  --save
```

This writes:

```txt
.workforge/output/shopify-feedback-app-review/items.json
```

Then refresh status and agent context:

```bash
workforge status .workforge/inbox/shopify-feedback-app-review.md --workspace .workforge --save
workforge agent-context .workforge/inbox/shopify-feedback-app-review.md --workspace .workforge --save
workforge item-context .workforge/inbox/shopify-feedback-app-review.md --workspace .workforge --item "Fix UI" --save
```

For Trello, `--label` accepts a configured logical label name, a Trello label
ID, or a Trello label name. Logical labels are read from `workforge.yaml`:

```yaml
providers:
  trello:
    list_id: "trello-list-id"
    lists:
      todo: "trello-todo-list-id"
      doing: "trello-doing-list-id"
      done: "trello-done-list-id"
    labels:
      shopify: "trello-label-id"
```

## GitHub Projects

The GitHub provider supports Projects v2 owned by a personal account. It creates
repository Issues, renders requirement tasks as GitHub checkboxes, and adds each
Issue to the configured Project.

```yaml
providers:
  github:
    owner: github-user
    repository: repository-name
    project_number: 1
    labels:
      feature: enhancement
    milestones:
      v2: 1
    status:
      field: Status
      values:
        todo: Todo
        doing: In Progress
        done: Done
```

Store a token with Issues and Projects read/write access in the workspace `.env`:

```dotenv
GITHUB_TOKEN=
```

Verify access without modifying GitHub:

```bash
workforge providers test --workspace .workforge --provider github
```

GitHub labels, milestones, and Status options must already exist. Logical labels,
milestones, and status aliases map through `workforge.yaml`; unmapped requirement
labels are ignored, while an unmapped milestone is rejected. Project workflows
may independently close an Issue when its Status moves to `Done`.

## Trello Labels

Labels in Markdown are logical names. To attach real Trello labels to cards,
map those logical names to Trello label IDs in the workspace config:

```yaml
providers:
  trello:
    list_id: "trello-list-id"
    labels:
      shopify-review: "trello-label-id"
      compliance: "trello-label-id"
```

WorkForge sends mapped labels as `idLabels` when creating Trello cards. Unmapped
labels are ignored by the Trello provider.

WorkForge does not create Trello labels yet. Create or rename labels in Trello
first, then paste their IDs into `workforge.yaml`.

To create a label through the Trello API:

```bash
curl --request POST \
  --url "https://api.trello.com/1/labels?name=shopify-review&color=blue&idBoard=TRELLO_BOARD_ID&key=$TRELLO_API_KEY&token=$TRELLO_API_TOKEN"
```

To rename an existing label:

```bash
curl --request PUT \
  --url "https://api.trello.com/1/labels/TRELLO_LABEL_ID?name=shopify-review&key=$TRELLO_API_KEY&token=$TRELLO_API_TOKEN"
```

To list labels for a board:

```bash
curl "https://api.trello.com/1/boards/TRELLO_BOARD_ID/labels?fields=id,name,color&key=$TRELLO_API_KEY&token=$TRELLO_API_TOKEN"
```

## License

WorkForge is available under the [MIT License](https://github.com/Nanielito/workforge/blob/main/LICENSE).
