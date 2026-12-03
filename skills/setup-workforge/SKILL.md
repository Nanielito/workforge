---
name: setup-workforge
description: Prepare or resume a local WorkForge workspace for GitHub Projects, Jira Cloud, or Trello. Use when setting up WorkForge, checking provider access, or preparing a first ticket preview.
---

# Set up WorkForge

1. Locate the project root and any existing `workforge.yaml`. Reuse the user's workspace or suggest `.workforge` for a new one. Confirm the intended provider and destination if ambiguous. Use an unambiguous GitHub remote to suggest the repository.
2. Check `workforge --help` for the workspace setup command. If the CLI is missing, use `uv tool install workforge` or `pipx install workforge` where available. If the installed CLI is too old, use the installer that manages it to upgrade. Check help again. If the setup command is unavailable, report that the installed release cannot complete automated setup.
3. Use the [provider destination guide](references/provider-destinations.md) if the destination needs to be created or the user needs help finding its settings. Pass the confirmed non-secret values to the workspace setup command using its documented options. Reuse existing settings and request confirmation before replacing any of them.
4. Reuse existing workspace credentials. When credentials are missing, direct the user to the CLI's hidden credential prompt in their own terminal. Never ask them to paste credentials into chat, pass them as arguments, or read their `.env` into context.
5. Run `workforge providers test --workspace <workspace> --provider <provider>` and report the check's actual result. Run `workforge preview <requirements.md> --workspace <workspace>` using a requirement from the workspace or a temporary sample. Report the workspace, destination, and preview. Keep provider operations read-only.
