# WorkForge agent skills

## Set up with a coding agent

The [`setup-workforge` skill](../skills/setup-workforge/SKILL.md) guides a coding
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
[`skills/setup-workforge`](../skills/setup-workforge) directory into your agent's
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
existing project or global scope, from the matching release tag. It also lists
skills from that tag that are missing in the selected scope and offers to
install the ones you choose. If an installation or refresh fails, the agent
reports how to retry it at the same tag. Running
`uv tool upgrade workforge` or `pipx upgrade workforge` directly upgrades the CLI
only.

## Uninstall WorkForge skills

For guided removal, install the [`uninstall-workforge` skill](../skills/uninstall-workforge/SKILL.md)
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
[CLI distribution guide](distribution.md#choose-how-to-run-workforge)

Both removal steps leave workspaces and provider items in place. Keep your
workspace if you want to retain its configuration, requirements, or saved
item references. If you decide to delete a workspace, back up anything you
want to keep first. Revoke any credential dedicated to that workspace in the
provider's settings if you no longer need it.

## Scaffold project documentation

Install the [`scaffold-project-docs` skill](../skills/scaffold-project-docs/SKILL.md)
with `npx skills add nanielito/workforge --skill scaffold-project-docs -a codex`.
Give the agent your source material, destination, desired format, and requested
languages with one base language. Use the [WorkForge baseline](README.md) as a
starting format for a new project. The skill writes Markdown editions and
indexes with consistent IDs and flags unresolved decisions before implementation.

## Draft requirements from technical documentation

Install the [`requirements-from-docs` skill](../skills/requirements-from-docs/SKILL.md)
from the project you want to review:

```bash
npx skills add nanielito/workforge --skill requirements-from-docs -a codex
```

Ask your agent to review a technical document or section against the code and
tests. It drafts missing implementation or verification work with source
references and acceptance checks, then runs `workforge preview`. Questions
about ambiguous or conflicting requirements stay in the review report.

## Publish an approved requirements draft

Install the [`publish-workforge-requirements` skill](../skills/publish-workforge-requirements/SKILL.md)
with `npx skills add nanielito/workforge --skill publish-workforge-requirements -a codex`.
Give the agent the draft and workspace. It shows what would be created and where,
then waits for approval before publishing and saving item references.

## Triage a backlog

Install the [`triage-workforge-items` skill](../skills/triage-workforge-items/SKILL.md)
with `npx skills add nanielito/workforge --skill triage-workforge-items -a codex`.
Give the agent a list of items or a workspace with a label, assignee, or status
filter. It reports likely duplicates, clarification questions, and items ready
for planning while leaving the tracker unchanged.

## Plan parallel work

Install the [`plan-workforge-items` skill](../skills/plan-workforge-items/SKILL.md)
with `npx skills add nanielito/workforge --skill plan-workforge-items -a codex`.
Give the agent a requirements file or saved item set and its workspace.
It explains which items can start, which are waiting on prerequisites, and
where independent work could use separate worktrees.

## Coordinate delivery

Install [orchestrate-workforge-items](../skills/orchestrate-workforge-items/SKILL.md)
with `npx skills add nanielito/workforge --skill orchestrate-workforge-items -a codex`.
Keep the planning, implementation, handoff, review and retrospective skills available.

> Use $orchestrate-workforge-items for A through D in the saved release.md
> source in workspaces/demo. Run sequentially. Ask before starting workers.

For example, suppose the saved mapping links A–D to open items 11–14. Live
evidence shows A and B ready, C awaiting delivery of A, and D referring to
an unmapped prerequisite X. Run A then B, or authorize separate workers for
A and B using the [Orca guide](../skills/orchestrate-workforge-items/references/orca.md).
If both change the same output contract, serialize them even in worker mode.
In either mode a failed A check leaves C blocked. After verified delivery of A,
reassess C. D still needs evidence for X.

As each item passes verification, the coordinator summarizes changes and
checks, then offers to commit, push and open a PR, stop after commit or push,
show the diff first, or defer. You can authorize several named items together.
Merge requires separate approval.

## Implement a tracked item

Install the [`implement-workforge-item` skill](../skills/implement-workforge-item/SKILL.md)
to work on a single tracked task:

```bash
npx skills add nanielito/workforge --skill implement-workforge-item -a codex
```

Give your agent the item ID and workspace. Include a source requirement or
discovery name for local technical references and task updates. With a CLI that
supports direct GitHub lookup, an exact issue number is enough to read the tasks.
The skill prepares a small change and records its verification for a PR.
On GitHub, use `Closes #<number>` when the PR completes the issue and targets
the default branch. Use `Refs #<number>` when the issue should remain open.
After a merge, the skill verifies CI for the integrated commit and checks the
live issue. Leave `Refs` in published PRs. If an issue remains open after
verification or dismissal, preview [issue closure](../README.md#close-a-github-issue)
with WorkForge and obtain explicit authorization before using `--execute`.

After closure, refresh `status.json` and `agent-context.md` from the original
saved source. Check whether the temporary worktree is still needed. Cleanup
requires authorization and preserves branches and unfinished work.

For a new worktree, provide the versioned requirement and the workspace that
holds its saved item mapping. An absolute workspace path can point to a
separate checkout when the generated output is missing locally. The handoff
also reports tracker status and any outstanding documentation review.

## Hand off a task in progress

Install the [`handoff-workforge-item` skill](../skills/handoff-workforge-item/SKILL.md)
with `npx skills add nanielito/workforge --skill handoff-workforge-item -a codex`.
Give the agent the item and task, the workspace, and the results of any checks
already run. It records the worktree, revision, evidence, and next action in
a local Markdown note for the next developer or agent. If a session ends
around a merge, the note separates PR checks from merge CI and lists confirmed
changes, pending local refreshes and any remaining cleanup.

## Review a tracked change

Install the [`review-workforge-item` skill](../skills/review-workforge-item/SKILL.md)
with `npx skills add nanielito/workforge --skill review-workforge-item -a codex`.
Give the agent the item ID, workspace, and either a Git range or GitHub PR
number. For a PR, the skill reads `workforge pr-context` to review its exact
head commit and report GitHub checks separately from local tests. Include a
saved source for local technical references, or use an exact GitHub issue
number with direct lookup.

## Delegate implementation and review

Give the implementer one tracked item, its acceptance criteria, the relevant
entry points, and the required checks. Give the reviewer the scoped diff and
implementation handoff in a separate session. The implementation workflow
carries a compact context packet into each delegated task: Ponytail full unless
explicitly overridden, item and task identity, acceptance criterion, bounded
files, starting revision, base commit and scoped diff fingerprint when
applicable, checks, write restrictions, and the evidence format. Do not rely on
the worker inheriting the parent conversation. Start with targeted reads and bounded
command output. Limit each command to the relevant files and lines before
running it. Expand the search when a criterion needs more evidence.

Follow the repository's RTK guidance for routine checks when RTK is available.
Use the original command for full diagnostics, exact output, or when RTK is
unavailable. In the handoff, record the commands and results with the checked
commit or, for unstaged changes, the base commit and a fingerprint of the scoped
diff including any new task files.

The reviewer matches the revision or diff before reusing evidence, independently
checks the acceptance criteria, and repeats a focused test when it adds evidence.
On a follow-up pass, review the correction and any criteria it could affect.
Reuse a passing full-suite result for the same verified diff when repository
policy permits. Repository-required checks and publication approvals still apply.

When measuring, compare the same task, starting revision, model, and required
checks. Record input tokens, the cached portion, and output tokens for each
session when the runtime exposes them. Record commands and repeated checks
separately. Use those counts as workflow evidence when token metrics are
unavailable.

## Check specification coverage

Install the [`workforge-coverage` skill](../skills/workforge-coverage/SKILL.md)
with `npx skills add nanielito/workforge --skill workforge-coverage -a codex`.
Give the agent one spec section and any relevant WorkForge items or review evidence.
The report maps each criterion to its tickets, verification evidence, and remaining
checks. Ask for a local follow-up requirement when there is a concrete gap.

## Run a delivery retrospective

Install the [`retrospect-workforge-delivery` skill](../skills/retrospect-workforge-delivery/SKILL.md)
with `npx skills add nanielito/workforge --skill retrospect-workforge-delivery -a codex`.
Give the facilitator a completed ticket or PR and the evidence you want it to
review. It records what to keep, separates observations from hypotheses, and
previews any concrete follow-up requirements locally.
For a GitHub PR, it can use `workforge pr-context` to confirm merge status and
report the checks for the PR head revision when that evidence is missing.

For separate evidence after a merge, query the exact target-branch commit
with [`workforge workflow-runs`](../README.md#check-github-actions). Record
its SHA and run URL separately from the PR head checks.

## Verify a published release

Install the [`verify-workforge-release` skill](../skills/verify-workforge-release/SKILL.md)
with `npx skills add nanielito/workforge --skill verify-workforge-release -a codex`.
Give the agent the exact version and any changes you expect to see. It checks
the tag, compares GitHub and PyPI artifacts, and runs a pinned CLI smoke check
in a temporary environment.
