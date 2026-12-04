---
name: setup-workforge
description: Prepare or resume a local WorkForge workspace for GitHub Projects, Jira Cloud, or Trello. Use when setting up WorkForge, checking provider access, or preparing a first ticket preview.
---

# Set up WorkForge

1. Start with the workspace and provider named by the user. Otherwise check `.workforge/workforge.yaml` before looking for alternatives. Reuse matching settings and ask only for missing choices. If no workspace exists, suggest `.workforge`. An unambiguous GitHub remote can suggest the repository.
2. For verification of an existing workspace, go directly to the provider check when `workforge` is on `PATH`. Before writing new settings, use `workforge --help` to check for `setup` and `setup-credentials`. If the CLI is missing, use `uv tool install --python '>=3.11' workforge` or `pipx install --python <compatible-python> workforge`, using Python 3.11 or newer. Upgrade with the existing installer if a required command is unavailable.
   If uv succeeds and `workforge` is still off `PATH`, locate it with `uv tool dir --bin` and use that executable for setup and the credential prompt. If the required commands remain unavailable, report that setup is blocked.
3. If the workspace already has the requested settings, skip the setup write. Otherwise open the [provider destination guide](references/provider-destinations.md) for the selected provider and JSON shape. Before writing, ask the user to confirm the specific GitHub Project, Jira project, or Trello list unless they already explicitly confirmed it. Wait for their response before running `workforge setup <workspace> --provider <provider> --settings '<json>'`. Use `--replace-settings` only after the user confirms the specific changes.
4. Check that the workspace `.env` is untracked and ignored by Git. If needed, add the workspace-specific `.env` entry to the project's `.gitignore`. Run `workforge providers test --workspace <workspace> --provider <provider>` and inspect the JSON `ok` result. If credentials are missing, ask the user to run `workforge setup-credentials <workspace>` in their own terminal. Repeat the provider check only after a relevant change or an explicit retry request. Keep credentials out of chat, command arguments, and agent context.
5. Once the provider check succeeds, run `workforge preview <requirements.md> --workspace <workspace>` using a requirement from the workspace or a temporary sample. Report the workspace, destination, and preview. If verification fails, report the failure and leave setup pending. Keep provider operations read-only.
