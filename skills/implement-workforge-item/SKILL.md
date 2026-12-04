---
name: implement-workforge-item
description: Implement one task of a tracked WorkForge item and hand off the evidence for review. Use when the user provides or identifies an item, its WorkForge workspace, and the repository to change.
---

# Implement a tracked WorkForge item

1. Confirm the target repository, workspace, and item if any are ambiguous. Reuse the saved item reference. Run `workforge item-context <source> --workspace <workspace> --item <item>` with the same provider used to save the item. Use the requirements file or the saved discovery output name as `<source>`. If the reference is missing, ask for it or use narrowly filtered discovery when the destination is clear. Stop on a closed item or a missing technical decision.
2. Select the requested pending task. If none was named, take the first actionable task whose prerequisites are met. Read its technical references, the relevant entry point, and the nearest tests. If the task is blocked by a dependency, missing acceptance criteria, or a decision that changes scope, report the blocker before editing. Follow repository instructions and check the initial Git status so you can preserve existing changes.
3. Make the smallest complete change for that task and run its focused check. Record the acceptance criterion, the change, and the command or manual result that verifies it. Run any additional checks required by the repository before handoff. Leave failing or unverified tasks open.
4. Treat item context as read-only and keep workspace credentials out of agent context. Use `claim-item` or `move-item` when repository rules require it and the user has authorized those operations. Only after a task passes its checks and the user authorizes its completion update, run `workforge complete-task <source> --workspace <workspace> --item <item> --task <task>`. Reuse the task ID from item context. Keep the item open and follow the repository's PR policy.
5. Return a conventional PR title and a paste-ready Markdown PR body. Use `## Summary` for the change and its criterion, `## Verification` for checks and results, and `## Risks` for caveats and pending tasks. End the body with the item reference. List Git commands separately. Include only task files in `git add` and flag mixed edits that need selective staging. Stage, commit, push, or open a PR only when authorized.
