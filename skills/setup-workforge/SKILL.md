---
name: setup-workforge
description: Prepare or resume a local WorkForge workspace for GitHub Projects, Jira Cloud, or Trello. Use when setting up WorkForge, checking provider access, or preparing a first ticket preview.
---

# Set up WorkForge

1. Locate the project root and any existing `workforge.yaml`. Reuse the user's workspace or suggest `.workforge` for a new one. Ask which provider to use if ambiguous. Use an unambiguous GitHub remote to suggest the repository.
2. Check `workforge --help` for `setup` and `setup-credentials`. If the CLI is missing, use `uv tool install --python '>=3.11' workforge` or `pipx install --python <compatible-python> workforge`, using an installed Python 3.11 or newer for pipx. If the CLI is too old, use the installer that manages it to upgrade. Check help again. If either command is unavailable, report that the installed release cannot complete automated setup.
   If uv succeeds and `workforge` is still off `PATH`, locate it with `uv tool dir --bin` and use the installed executable directly. Give the user that path for the credential prompt too.
3. Use the [provider destination guide](references/provider-destinations.md) for destination creation and the JSON settings shape. Before writing workspace settings, ask the user to confirm the specific GitHub Project, Jira project, or Trello destination list unless they already explicitly confirmed it. Ask even if there is only one candidate or it is already configured. Wait for their response before running `workforge setup <workspace> --provider <provider> --settings '<json>'`. Use `--replace-settings` only after the user confirms the specific changes.
4. Check that the workspace `.env` is untracked and ignored by Git. If needed, add the workspace-specific `.env` entry to the project's `.gitignore`. Run `workforge providers test --workspace <workspace> --provider <provider>` and inspect the JSON `ok` result. If it reports missing credentials, ask the user to run `workforge setup-credentials <workspace>` in their own terminal, then repeat the provider check once they confirm. Keep credentials out of chat, command arguments, and agent context.
5. Once the provider check succeeds, run `workforge preview <requirements.md> --workspace <workspace>` using a requirement from the workspace or a temporary sample. Report the workspace, destination, and preview. If verification fails, report the failure and leave setup pending. Keep provider operations read-only.
