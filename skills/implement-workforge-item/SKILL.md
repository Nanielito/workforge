---
name: implement-workforge-item
description: Implement one task of a tracked WorkForge item and hand off the evidence for review. Use for implementation or post-merge follow-up on a tracked item, including GitHub issue closure, local context refresh and temporary worktree cleanup.
---

# Implement a tracked WorkForge item

For a merged PR or resumed post-merge work, start at **After a GitHub merge**. A closed issue can still need a local refresh. Skip branch creation and implementation for follow-up work.

1. Confirm the repository, workspace, and item if any are ambiguous. Resolve the source using the checks below. With a saved mapping, run `workforge item-context <source> --workspace <workspace> --item <item>` using the provider that saved it. Without a mapping, read an exact GitHub issue number with `workforge item-context --workspace <workspace> --provider github --item <number>`. If the CLI or provider requires a source, obtain it before proceeding. Stop on a closed item or a missing technical decision.
   - Before editing, check the intended workspace configuration and the saved mapping at `output/<source-stem>/items.json`. A fresh worktree may have the versioned requirement but lack generated output. Keep the versioned requirement as the technical source. If the workspace or mapping lives in another checkout explicitly identified for the task, use its absolute path for `--workspace`, and pass the requirement from the working checkout by absolute path when necessary.
   - If an authorized update needs a mapping and only an exact GitHub issue number is available, use `workforge discover --workspace <workspace> --provider github --output-name <unique-name> --save` with known label or status filters when available. Include unassigned items if ownership is unknown. Use the saved discovery name for mutations only after verifying the exact issue number and repository in its `items.json`. If discovery cannot find the issue in the configured Project, request the correct saved source before updating it.
2. Select the requested pending task. If none was named, take the first actionable task whose prerequisites are met. Read its technical references, the relevant entry point, and the nearest tests. If the task is blocked by a dependency, missing acceptance criteria, or a decision that changes scope, report the blocker before editing. Follow repository instructions and check the initial Git status so you can preserve existing changes.
   Before the first implementation edit, reuse the intended local task branch or create one from the appropriate base following repository naming rules. Authorization to implement the tracked issue covers this local branch step. Keep unrelated changes with their current work and use a separate worktree if switching would carry or disturb them. Verify that the intended task branch is checked out before editing. If Git permissions prevent preparing that branch, report the blocker and stop before editing.
   If delegating any part of the task, pass this context packet to the worker instead of assuming the parent conversation is inherited:
   - `Ponytail full` is active unless the user explicitly overrides it;
   - the WorkForge item, task ID, acceptance criterion, and technical references;
   - bounded entry points and files that may be changed;
   - the starting `HEAD`; when pre-existing changes are in scope, the base commit and fingerprint of the scoped diff;
   - focused and required verification commands, using RTK for routine checks when available;
   - no commit, push, provider mutation, or other external write unless explicitly authorized;
   - a concise response containing changed files, checks and results, revision or diff identity, unresolved work, and risks.
3. Make the smallest complete change for that task and run its focused check. Record the acceptance criterion, the change, and the command or manual result that verifies it. Run any additional checks required by the repository before handoff. Leave failing or unverified tasks open.
   Follow the repository's documented RTK guidance for routine verification. Run the original command if no guidance applies, RTK is unavailable, or full output is needed. Record the command actually run and its result in the handoff.
   If an investigation yields evidence that supports or changes a technical decision, draft a concise issue comment covering what you tested, what you observed, the decision it supports, and what remains open. Cite safe evidence references when available. Routine checks without a decision to document belong in the verification record. Keep task completion in the managed checklist.
   Publish the comment only with explicit authorization and a verified saved source for the target item, using `workforge comment-item <source> --workspace <workspace> --provider <provider> --item <id> --text <comment>`. Otherwise include the draft in the handoff. If published, report that outcome in the handoff.
   If a change to public behavior leaves a specific document to review and a saved mapping exists, record the local suggestion with `workforge record-documentation-impact <source> --workspace <workspace> --item <item> --document <path> --reason <reason> --provenance <task-or-change-ref> --evidence <changed-path-or-link>`. Include any outstanding review in the handoff.
4. Treat item context as read-only and keep credentials out of agent context. Direct lookup gives live tasks, while local technical references and managed task updates require a saved source. Obtain it before editing if the task needs those references or repository rules require an authorized `claim-item` or `move-item` first. After a task passes its checks and the user authorizes its completion update, run `workforge complete-task <source> --workspace <workspace> --item <item> --task <task>` using the task ID from item context. For implementation changes, keep the item open and follow the repository's PR policy.
   After manual verification, a completed investigation or dismissal, preview `workforge close-item --workspace <workspace> --provider github --item <number> --reason <reason>` using the exact GitHub issue number. This command needs no saved source. Use `completed` for verified work or `not_planned` for dropped work. Include an optional authorized `--comment` only if it has not already been posted. Review the URL and pending tasks. Add `--execute` only with explicit closure authorization. Verify the final state with `item-context`. Leave unverified tasks unchecked and report any comment failure separately. If a delivered implementation differs from the desired behavior, propose a separate linked requirement for the correction.
5. Stage, commit, push, and open a PR only to the extent the user authorizes those actions. One instruction can authorize several steps. Stage only task changes and inspect the staged diff before committing. If opening a PR is authorized, use an available GitHub interface with the necessary access. If opening a PR is manual, provide the title and body below.

## After a GitHub merge

Run the steps within the requested scope. Reuse verified evidence for the same revision. When resuming, check live state before repeating any action.

1. Confirm the repository, issue, PR and target branch. Use `workforge pr-context -w <workspace> -p github --pr <pr>` to check `merged`, `base_ref`, `head_sha` and PR checks. A closed PR may be unmerged. For a partial or stacked PR, keep the issue open until the full change reaches the default branch.
2. Fetch the target branch and fast-forward its checkout when safe. Preserve local edits. Identify the exact integrated commit from Git history or the merged PR metadata, including squash merges. A later branch tip may belong to another change. Check required CI separately with `workforge workflow-runs -w <workspace> -p github --branch <base> --workflow <workflow> --sha <full-merge-sha>`. Recheck a pending run with `--run-id <id>` alone instead of filters. Require the matching SHA and completed, successful results. Report missing, failed or pending evidence and leave affected tasks open.
3. Read live state with `workforge item-context -w <workspace> -p github --item <number>`. Follow implementation step 4 for authorized task updates. Leave published PR text intact, including `Refs`. If verified work remains open, use the `close-item` preview and authorization rules in implementation step 4. Never infer closure permission from a merge or a PR request. Skip closure if already closed. Leave project transitions to automation.
4. After confirmed closure, refresh the original saved source when available. Run `workforge status <source> -w <workspace> -p <provider> --save` then `workforge agent-context <source> -w <workspace> -p <provider> --save`. Verify the matching item in both files against live status and task counts. Report stale or unavailable files. Retry only the failed or outstanding reads and saves, never the confirmed mutation.
5. Reassess the task checkout with `git worktree list` and `git -C <path> status --short --branch`. Confirm ownership and integration. Check that a retained branch contains the worktree HEAD with `git branch --contains <sha>`. Check for dependent work, untracked files and valuable ignored output. Keep the primary checkout and any dirty, shared, locked or still-needed worktree. If cleanup is authorized, remove only the unused clean temporary checkout from another checkout with `git worktree remove <path>`. Never force removal or delete branches. If removal fails, preserve the checkout and report why. Verify the remaining worktrees.
6. Report merge and CI evidence, live issue state, saved context and cleanup outcome. Record outstanding steps for handoff if pausing. Skip the PR template for an already merged change.

## Handoff template

- **Tracker status** — Report the task outcome, whether its checklist entry was updated, remaining tasks, and the last observed item status. If unavailable, say so. Follow repository policy and authorization for transitions.
- **Git commands** — Give the commands the user still needs to run. List exact task paths in `git add -- <paths>` and provide a ready-to-run `git commit -m "<conventional commit message>"`. For a file with unrelated edits, specify selective staging. Report any actions already performed.
- **PR title** — Give a Conventional Commit-style title in English unless the user requests another PR language.
- **PR body** — Return the complete paste-ready PR body inside a fenced Markdown block. Use English unless the user requests another PR language, and keep the surrounding handoff in the conversation language.

```markdown
## Summary

- <what changed and the task criterion it satisfies>

## Verification

- <check and observed result, or skipped check and reason>

## Risks

- <caveats and pending tasks, or none identified>

<item reference>
```

For GitHub, use `Refs #<number>` when the issue should stay open, including pending manual verification and partial PRs into a feature branch. Use `Closes #<number>` when the PR completes the issue and should close it on merge into the repository's default branch. For other providers, use the item link or ID.

Before handing off, check that the commands cover only the intended changes, verification matches the checks actually run, and the PR reference matches the target branch and intended issue status.
