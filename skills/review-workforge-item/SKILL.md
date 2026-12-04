---
name: review-workforge-item
description: Review a specific Git diff against one tracked WorkForge item's tasks and technical references. Use when the user wants findings and criterion-level verification evidence for a change.
---

# Review a tracked WorkForge item

1. Resolve the requested item, workspace, source requirement or saved discovery name, and Git range. Ask for the missing identifiers when the review target is ambiguous. Confirm the Git refs resolve and the committed diff is nonempty. Use `workforge item-context <source> --workspace <workspace> --item <item>` with the provider used to save the reference. Reuse supplied context if it matches the target item and review scope.
2. Use one review pass. Inspect the changed files and the technical sections needed for the selected criteria, using files from the reviewed Git head. A completed checklist entry is status, so look for evidence in the diff, tests, or supplied manual results. Run a focused check only when it adds evidence and the checkout matches the reviewed revision. Treat unrelated criteria as outside the review scope.
3. Lead with actionable findings, most serious first. Cite the file and line, the affected criterion, and the consequence. Then list the criteria in scope with their evidence and verification status. State which checks you ran and which evidence came from existing reports. Flag unresolved, unavailable, or manual checks explicitly.
4. Keep the review read-only by default. Leave the repository, provider checklist, and PR unchanged. Publish findings or change tracked status only with explicit authorization.
