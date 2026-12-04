---
name: review-workforge-item
description: Review a Git range or GitHub pull request against one tracked WorkForge item's tasks and technical references. Use for findings and criterion-level verification evidence.
---

# Review a tracked WorkForge item

1. Resolve the target Git range and workspace. For a GitHub PR number, run `workforge pr-context --workspace <workspace> --provider github --pr <number>` once. Pin the review to its `head_sha`. Use the merge base of that SHA and the workspace repository's base ref. If an explicit range was also supplied, verify that its head matches the PR SHA. If the PR context command is unavailable, ask for an explicit range and report PR checks as unavailable. If a required commit or base ref is missing or the heads disagree, report the mismatch and ask for the correct refs before reviewing. Verify the diff is nonempty.
2. Resolve the item and reuse supplied context if it matches. Prefer `workforge item-context <source> --workspace <workspace> --item <item>` with a known saved source for local technical references. For an exact GitHub issue number without a source, run `workforge item-context --workspace <workspace> --provider github --item <number>`. Ask for the saved source if the CLI or provider requires it. Request any technical evidence needed for criteria that direct lookup cannot establish.
3. Use one review pass. Inspect the changed files and the technical sections needed for the selected criteria at the reviewed Git head. A completed checklist entry is status, so look for evidence in the diff, tests, or supplied manual results. Run a focused check only when it adds evidence and the checkout matches the reviewed revision. Keep unrelated criteria outside the review scope.
4. Lead with actionable findings, most serious first. Cite the file and line, the affected criterion, and the consequence. List the criteria in scope with their evidence and verification status. Report the reviewed SHA, GitHub check runs for that SHA, and any local tests separately. An empty check list means no check runs were returned. Flag unresolved or manual checks.
5. Keep the review read-only by default. Read only the non-secret workspace settings you need and keep `.env` contents out of context. Leave the repository, provider checklist, and PR unchanged. Publish findings or change tracked status only with explicit authorization.
