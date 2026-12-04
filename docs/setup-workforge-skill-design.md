# WorkForge setup skill design

The `setup-workforge` skill gets an existing project from a clean checkout to a
local WorkForge workspace with verified provider access and a preview. GitHub
Projects, Jira Cloud, and Trello share the same workflow.

Support agents that can load an Agent Skills `SKILL.md`, read project files, and
run local shell commands. The skill uses WorkForge's public CLI for setup and
verification so its workflow can run across compatible agents.

## Installation and compatibility

Ship `skills/setup-workforge/SKILL.md` in the WorkForge repository. Document
installation of that single skill with `npx skills` and manual copying into the
agent's project skill directory. Use `.agents/skills/setup-workforge/` as the
Codex example. The skill can run from either installation.

Reuse the available `workforge` command if its help lists `setup` and
`setup-credentials`. For a missing or incompatible CLI, use the supported isolated
installation or upgrade steps in the [distribution guide](distribution.md).
Document the first supported release once the command ships. If installation
is unavailable, report the missing prerequisite and resume after it is resolved.

## Setup workflow

1. Find the project root and identify any WorkForge workspace already in use.
   Suggest `.workforge` for a new workspace and ask the user to choose when
   there are several plausible workspaces or providers.
2. Collect the destination fields. Suggest the GitHub repository from its Git
   remote when the remote is unambiguous. Confirm the project or list selection
   with the user. Link to the provider guide when the destination needs to be
   created or the user needs help finding identifiers or permissions.
3. Pass the non-secret settings to `workforge setup <workspace> --provider
   <provider> --settings '<json>'`. Reuse `init` for scaffolding and retain the
   existing workspace format. Require explicit approval before passing
   `--replace-settings` to resolve conflicts with existing values.
4. Reuse workspace-local credentials when available. Otherwise, have the user
   run `workforge setup-credentials <workspace>` in their own terminal. Read tokens with echo
   disabled and store them in the workspace `.env`. Accept secret values only
   through that prompt. Keep them out of skill context, CLI arguments, output,
   saved previews, and Git. Verify that the `.env` path is ignored and untracked
   before persisting credentials.
5. Run `workforge providers test` for the chosen provider, then
   `workforge preview` with a sample requirement. Report the workspace path,
   destination, and results. Provider operations in setup are read-only.

## Provider inputs

| Provider | Destination and workflow | Workspace credentials |
| --- | --- | --- |
| GitHub Projects | Repository owner and name, Project number and owner type where needed, and Project status field and values. | `GITHUB_TOKEN` |
| Jira Cloud | Site URL, project key, issue type, and status values. | `JIRA_EMAIL`, `JIRA_API_TOKEN` |
| Trello | Destination list ID and status list IDs. The board helps the user identify the lists. | `TRELLO_API_KEY`, `TRELLO_API_TOKEN` |

Provider guides should explain destination creation, permissions, and identifier
lookup using resources that already exist before WorkForge verifies access.

## Existing workspaces and failures

On a repeated run, retain existing values and fill missing fields or known
template placeholders. Require an explicit request to change an existing
destination, status mapping, or credential. Validate inputs before saving and
replace each local file atomically. If setup stops partway through or the
connection test fails, report the step that failed and keep the workspace
resumable. Report setup as complete only after both checks pass.
Retry setup with the same workspace to fill any missing scaffold files. A
provider check with `ok: false` leaves setup pending. Retry the check before
running preview.

## Verification

- Exercise GitHub Projects, Jira Cloud, and Trello through the CLI with mocked
  HTTP responses. Check that setup uses the intended destination, provider
  verification is read-only, and preview produces a requirement.
- Cover a repeated setup run, missing credentials, invalid input, and a failed
  connection. Assert that existing values are preserved and output excludes
  secrets.
- Install only the skill into a clean project with no WorkForge CLI in Codex
  and one other compatible agent. Confirm
  that the documented flow reaches the preview through the public CLI and the
  user can supply credentials without sharing them with the agent.
