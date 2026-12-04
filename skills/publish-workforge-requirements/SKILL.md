---
name: publish-workforge-requirements
description: Preview a WorkForge requirements draft and publish approved items to the configured provider. Use when the user wants to review or publish a specific requirements file.
---

# Publish WorkForge requirements

1. Identify the draft, workspace, and provider destination. Use the selected provider or the workspace default. Read only the non-secret settings needed to identify the destination. Check `<workspace>/output/<draft-stem>/items.json` for saved references. If items already exist, the output cannot be read, or an earlier attempt may have partly succeeded, report the available references and stop for reconciliation.
2. Run `workforge create <draft> --workspace <workspace> --provider <provider> --dry-run --summary`. Present the destination, item titles, tasks, technical references, and local output path. If the installed CLI lacks `--summary`, assemble the same preview from the JSON dry run, the destination settings, and the `items.json` path above. If the preview fails or is empty, report it and stop.
3. Recheck the draft and destination before executing. If either changed since the preview, show a fresh preview and obtain approval for it. If the user has already explicitly approved the displayed draft and destination, proceed. Otherwise, after showing the preview, use the agent's approval prompt if it lets the user authorize the exact publication command in step 4. If that prompt is unavailable, ask for an explicit yes in chat and wait. Any additional execution permission required by the environment is separate from the decision to publish.
4. Run `workforge create <draft> --workspace <workspace> --provider <provider> --execute --save` once after approval, or submit it through the exact-command approval prompt. If approval is declined or cancelled before execution, preserve the draft, report its path, and explain that publication can resume by previewing the same draft and approving it. For partial approval, preview a separate draft with the approved scope before seeking approval to publish it.
5. Report the resulting item IDs or links and the path to the saved references. If execution fails, report any saved IDs and the failed step. Reconcile what was created before any retry.
