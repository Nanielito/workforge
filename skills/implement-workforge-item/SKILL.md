---
name: implement-workforge-item
description: Implement one task of a tracked WorkForge item and hand off the evidence for review. Use when the user provides or identifies an item, its WorkForge workspace, and the repository to change.
---

# Implement a tracked WorkForge item

1. Confirm the repository, workspace, and item if any are ambiguous. With a requirements file or saved discovery name, run `workforge item-context <source> --workspace <workspace> --item <item>` using the same provider that saved it. Otherwise, for an exact GitHub issue number, run `workforge item-context --workspace <workspace> --provider github --item <number>`. If the installed CLI requires a source or the provider needs one, ask for it or use narrowly filtered discovery when the destination is clear. Stop on a closed item or a missing technical decision.
2. Select the requested pending task. If none was named, take the first actionable task whose prerequisites are met. Read its technical references, the relevant entry point, and the nearest tests. If the task is blocked by a dependency, missing acceptance criteria, or a decision that changes scope, report the blocker before editing. Follow repository instructions and check the initial Git status so you can preserve existing changes.
3. Make the smallest complete change for that task and run its focused check. Record the acceptance criterion, the change, and the command or manual result that verifies it. Run any additional checks required by the repository before handoff. Leave failing or unverified tasks open.
4. Treat item context as read-only and keep credentials out of agent context. Direct lookup gives live tasks, while local technical references and provider updates require a saved source. Obtain it before editing if the task needs those references or repository rules require an authorized `claim-item` or `move-item` first. After a task passes its checks and the user authorizes its completion update, run `workforge complete-task <source> --workspace <workspace> --item <item> --task <task>` using the task ID from item context. Keep the item open and follow the repository's PR policy.
5. Create or switch to a work branch, stage, commit, push, and open a PR only to the extent the user authorizes those actions. One instruction can authorize several steps. Stage only task changes and inspect the staged diff before committing. If opening a PR is authorized, use an available GitHub interface with the necessary access. If opening a PR is manual, provide the title and body below.

## Handoff template

- **Git commands** — Give the commands the user still needs to run. List exact task paths in `git add -- <paths>` and provide a ready-to-run `git commit -m "<conventional commit message>"`. For a file with unrelated edits, specify selective staging. Report any actions already performed.
- **PR title** — Give a Conventional Commit-style title in the requested language.
- **PR body** — Give paste-ready Markdown in the requested language. Use the following structure, translating section headings where appropriate.

```markdown
## Summary

- <what changed and the task criterion it satisfies>

## Verification

- <check and observed result, or skipped check and reason>

## Risks

- <caveats and pending tasks, or none identified>

<item reference>
```

For GitHub, use `Refs #<number>` when the issue should stay open, including partial PRs into a feature branch. Use `Closes #<number>` when the PR completes the issue and should close it on merge into the repository's default branch. For other providers, use the item link or ID.

Before handing off, check that the commands cover only the intended changes, verification matches the checks actually run, and the PR reference matches the target branch and intended issue status.
