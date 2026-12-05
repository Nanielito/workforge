# WorkForge

[![PyPI version](https://img.shields.io/pypi/v/workforge)](https://pypi.org/project/workforge/)

WorkForge turns raw work inputs into structured planning items, then sends them
to planning providers such as Trello, GitHub Projects, and Jira Cloud.

The core model is provider-neutral so the same requirements can become Trello
cards, GitHub Issues attached to a Project v2, or Jira issues.

## Goals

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

- Tests run on Python 3.11, 3.12, and 3.13.
- The package build is validated with `python -m build`.

## Technical documentation

- [Documentation map](https://github.com/Nanielito/workforge/blob/main/docs/README.md)
- [Technical baseline in English](https://github.com/Nanielito/workforge/blob/main/docs/en/README.md)
- [Línea base técnica en español](https://github.com/Nanielito/workforge/blob/main/docs/es/README.md)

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

## Quick Start

### Set up with a coding agent

The [`setup-workforge` skill](skills/setup-workforge/SKILL.md) guides a coding
agent through configuring GitHub Projects, Jira Cloud, or Trello. The agent
needs to support Agent Skills and be able to run local shell commands.

To install just this skill, run the following from the project where you want
to use WorkForge. The [skills installer](https://github.com/vercel-labs/skills#install-a-skill)
requires Node.js 22.20 or later.

```bash
npx skills add nanielito/workforge --skill setup-workforge -a codex
```

For another supported agent, replace `codex` with its installer target or omit
`-a codex` to choose interactively. To install without Node.js, copy the entire
[`skills/setup-workforge`](skills/setup-workforge) directory into your agent's
project skills directory. For Codex, the resulting entry point is
`.agents/skills/setup-workforge/SKILL.md`. For Claude Code, use
`.claude/skills/setup-workforge/SKILL.md`. Keep `references/` alongside it so
the agent can open the provider setup guide.

Ask your agent to set up WorkForge for the project and name your provider. In
Codex, you can invoke `$setup-workforge` explicitly. The skill checks for a
compatible CLI when you invoke it. Installing the CLI requires Python 3.11 or
newer.

To update an existing installation, ask `$setup-workforge` to update WorkForge
and its skills. The agent upgrades the CLI with the original installer and
refreshes the WorkForge skills already installed for that agent, in their
existing project or global scope, from the matching release tag. If a skill
refresh fails, the agent reports how to retry it at the same tag. Running
`uv tool upgrade workforge` or `pipx upgrade workforge` directly upgrades the CLI
only.

### Uninstall WorkForge skills

For guided removal, install the [`uninstall-workforge` skill](skills/uninstall-workforge/SKILL.md)
with `npx skills add nanielito/workforge --skill uninstall-workforge -a codex`.
Give the agent the project or global scope and whether to include the CLI.
It inventories the installation and waits for approval before removing anything.

If you installed the skills with `npx skills`, run this from the project's root
to remove the skills installed from the WorkForge repository:

```bash
npx skills remove nanielito/workforge
```

Use `npx skills remove setup-workforge` to remove just that skill. Add
`--global` if you installed the skills globally. For a manual installation,
remove only the WorkForge skill folders you copied into the agent's skills
directory, such as `.agents/skills/setup-workforge/` for Codex. Repeat for
each project or agent where you installed a copy.
[Installer removal options](https://github.com/vercel-labs/skills/blob/main/docs/commands.md#skills-remove)

The CLI is a separate installation. If you also want to remove it, run
`uv tool uninstall workforge` or `pipx uninstall workforge`, depending on
how you installed it. If you ran WorkForge only through `uvx`, there is no
persistent CLI installation to remove.
[CLI distribution guide](docs/distribution.md#choose-how-to-run-workforge)

Both removal steps leave workspaces and provider items in place. Keep your
workspace if you want to retain its configuration, requirements, or saved
item references. If you decide to delete a workspace, back up anything you
want to keep first. Revoke any credential dedicated to that workspace in the
provider's settings if you no longer need it.

### Draft requirements from technical documentation

Install the [`requirements-from-docs` skill](skills/requirements-from-docs/SKILL.md)
from the project you want to review:

```bash
npx skills add nanielito/workforge --skill requirements-from-docs -a codex
```

Ask your agent to review a technical document or section against the code and
tests. It drafts missing implementation or verification work with source
references and acceptance checks, then runs `workforge preview`. Questions
about ambiguous or conflicting requirements stay in the review report.

### Publish an approved requirements draft

Install the [`publish-workforge-requirements` skill](skills/publish-workforge-requirements/SKILL.md)
with `npx skills add nanielito/workforge --skill publish-workforge-requirements -a codex`.
Give the agent the draft and workspace. It shows what would be created and where,
then waits for approval before publishing and saving item references.

### Plan parallel work

Install the [`plan-workforge-items` skill](skills/plan-workforge-items/SKILL.md)
with `npx skills add nanielito/workforge --skill plan-workforge-items -a codex`.
Give the agent a requirements file or saved item set and its workspace.
It explains which items can start, which are waiting on prerequisites, and
where independent work could use separate worktrees.

### Implement a tracked item

Install the [`implement-workforge-item` skill](skills/implement-workforge-item/SKILL.md)
to work on a single tracked task:

```bash
npx skills add nanielito/workforge --skill implement-workforge-item -a codex
```

Give your agent the item ID and workspace. Include a source requirement or
discovery name for local technical references and task updates. With a CLI that
supports direct GitHub lookup, an exact issue number is enough to read the tasks.
The skill prepares a small change and records its verification for a PR.

### Hand off a task in progress

Install the [`handoff-workforge-item` skill](skills/handoff-workforge-item/SKILL.md)
with `npx skills add nanielito/workforge --skill handoff-workforge-item -a codex`.
Give the agent the item and task, the workspace, and the results of any checks
already run. It records the worktree, revision, evidence, and next action in
a local Markdown note for the next developer or agent.

### Review a tracked change

Install the [`review-workforge-item` skill](skills/review-workforge-item/SKILL.md)
with `npx skills add nanielito/workforge --skill review-workforge-item -a codex`.
Give the agent the item ID, workspace, and either a Git range or GitHub PR
number. For a PR, the skill reads `workforge pr-context` to review its exact
head commit and report GitHub checks separately from local tests. Include a
saved source for local technical references, or use an exact GitHub issue
number with direct lookup.

### Check specification coverage

Install the [`workforge-coverage` skill](skills/workforge-coverage/SKILL.md)
with `npx skills add nanielito/workforge --skill workforge-coverage -a codex`.
Give the agent one spec section and any relevant WorkForge items or review evidence.
The report maps each criterion to its tickets, verification evidence, and remaining
checks. Ask for a local follow-up requirement when there is a concrete gap.

### Run a delivery retrospective

Install the [`retrospect-workforge-delivery` skill](skills/retrospect-workforge-delivery/SKILL.md)
with `npx skills add nanielito/workforge --skill retrospect-workforge-delivery -a codex`.
Give the facilitator a completed ticket or PR and the evidence you want it to
review. It records what to keep, separates observations from hypotheses, and
previews any concrete follow-up requirements locally.

### Set up from the terminal

`workforge setup <workspace> --provider <provider> --settings '<json>'`
configures the destination and status mappings locally. See the
[provider destination guide](skills/setup-workforge/references/provider-destinations.md)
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

`uvx` is included with `uv`. If it is not available yet, install `uv` using the
[official installation guide](https://docs.astral.sh/uv/getting-started/installation/),
which covers macOS, Linux, Windows, and common package managers.

Run WorkForge on demand without installing a permanent command:

```bash
uvx workforge --help
```

Prefix each WorkForge command with `uvx`; the examples below omit that prefix
for readability. Alternatively, install it persistently with
`uv tool install workforge`. See the
[distribution guide](https://github.com/Nanielito/workforge/blob/main/docs/distribution.md#choose-how-to-run-workforge)
for temporary, persistent, and version-pinned usage. Contributors should
continue to use `pip install -e ".[dev]"`.

Create a project-local workspace:

```bash
workforge init .workforge --name my-project --provider trello --namespace my-project/shopify
```

Then add the printed entries to the host project's `.gitignore`:

```gitignore
.workforge/.env
.workforge/output/
```

Preview requirements from a workspace inbox file:

```bash
workforge preview workspaces/trello-example/inbox/sample-requirements.md --workspace workspaces/trello-example
```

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

Preview task-list updates for items matched by requirement title, then apply them:

```bash
workforge update workspaces/trello-example/inbox/sample-requirements.md --workspace workspaces/trello-example
workforge update workspaces/trello-example/inbox/sample-requirements.md --workspace workspaces/trello-example --execute
```

Tasks that keep the same title retain their completion state. Other provider fields are left unchanged.

Discover existing provider items by label and rebuild `items.json`:

```bash
workforge discover workspaces/trello-example/inbox/sample-requirements.md --workspace workspaces/trello-example --provider trello --label shopify --save
```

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

Each `##` section becomes one provider-neutral requirement.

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
still lists the created items. Preview the saved links before deciding how to
recover. Running `create` again can create duplicates.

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
