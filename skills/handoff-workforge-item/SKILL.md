---
name: handoff-workforge-item
description: Write a local handoff for one unfinished WorkForge task or pending post-merge follow-up so another developer or agent can resume it. Use when pausing or transferring work in progress.
---

# Hand off a WorkForge task

1. Confirm the item, task, workspace, and repository or worktree. Reuse matching item context, or read it with `workforge item-context <source> --workspace <workspace> --item <item>`. For a GitHub issue number without a saved source, use direct item lookup if available. Read only the relevant criterion, Git status, scoped diff, and available verification evidence.
2. Write a short note with the item URL or ID, task ID and criterion, branch or worktree, current HEAD, and relevant uncommitted files. Preserve the delegated context packet: allowed scope, technical references, starting revision, base commit and scoped diff fingerprint when applicable, required checks, write restrictions, and expected evidence. Summarize what changed and what remains. Record checks already run with their results and the revision or working state they cover. If that state cannot be matched reliably, label the checks as prior evidence to confirm before relying on them. List pending or failed checks separately.
   For a delivery paused around merge, include the original source, workspace and provider, PR URL, target branch, PR head and integrated SHA if known. Separate PR checks from merge CI and include pending run IDs. Record the last verified issue state, any confirmed mutation, which local files were refreshed and why a worktree remains. Give the next safe check so a new session can resume without replaying writes.
3. State any unresolved decision or dependency and the next concrete action. Use the requested local path or a new Markdown file under the workspace's `output/handoffs/` directory. Preserve existing notes and edits. Keep credential values and raw logs out of the note.
4. Give the receiver the note path and the item and task IDs. Ask them to confirm the current revision and working changes before relying on earlier checks. Leave provider state, branches, and existing work unchanged.
