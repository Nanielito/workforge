---
name: review-workforge-item
description: Review a specific Git diff against one tracked WorkForge item's tasks and technical references. Use when the user wants findings and criterion-level verification evidence for a change.
---

# Review a tracked WorkForge item

1. Resolve the item, workspace, and Git range. Confirm that the refs resolve and the committed diff is nonempty. Reuse supplied context if it matches. Prefer `workforge item-context <source> --workspace <workspace> --item <item>` with a known saved source so it includes local technical references. For an exact GitHub issue number without a source, run `workforge item-context --workspace <workspace> --provider github --item <number>`. If the installed CLI or provider requires a source, ask for the saved source. Request any technical evidence needed for criteria that direct lookup cannot establish.
2. Use one review pass. Inspect the changed files and the technical sections needed for the selected criteria, using files from the reviewed Git head. A completed checklist entry is status, so look for evidence in the diff, tests, or supplied manual results. Run a focused check only when it adds evidence and the checkout matches the reviewed revision. Treat unrelated criteria as outside the review scope.
3. Lead with actionable findings, most serious first. Cite the file and line, the affected criterion, and the consequence. Then list the criteria in scope with their evidence and verification status. State which checks you ran and which evidence came from existing reports. Flag unresolved, unavailable, or manual checks explicitly.
4. Keep the review read-only by default. Leave the repository, provider checklist, and PR unchanged. Publish findings or change tracked status only with explicit authorization.
