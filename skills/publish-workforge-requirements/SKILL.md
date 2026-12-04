---
name: publish-workforge-requirements
description: Preview a WorkForge requirements draft and publish approved items to the configured provider. Use when the user wants to review or publish a specific requirements file.
---

# Publish WorkForge requirements

1. Identify the draft, workspace, and provider destination. Use the selected provider or the workspace default. Read only the non-secret settings needed to identify the destination. Check `<workspace>/output/<draft-stem>/items.json` for saved references. If items already exist, the output cannot be read, or an earlier attempt may have partly succeeded, report the available references and stop for reconciliation.
2. Run `workforge create <draft> --workspace <workspace> --provider <provider> --dry-run`. Identify the destination, requirements, tasks, and technical references in the parsed result. If the preview fails or is empty, report it and stop.
3. Proceed only with explicit approval of this draft and destination after the user has seen the preview. If approval is missing, ask and wait. If declined, stop. For partial approval, offer a separate draft for the approved scope and preview it before seeking approval. Recheck the draft and destination before executing. If either changed since approval, preview again and ask for fresh approval.
4. After approval, run `workforge create <draft> --workspace <workspace> --provider <provider> --execute --save` once. Report the resulting item IDs or links and the location of the saved references. If the command fails, report any saved IDs and the failed step. Stop before retrying creation so that items already created can be reconciled.
