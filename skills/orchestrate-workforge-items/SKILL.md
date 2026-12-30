---
name: orchestrate-workforge-items
description: Coordinate execution and resume delivery for a user-selected set of tracked WorkForge items, sequentially or with authorized workers. Use plan-workforge-items for planning alone.
---

# Coordinate tracked delivery

## Establish readiness

Use plan-workforge-items with the selected workspace, provider and source.
Match requirement IDs to output/<source-stem>/items.json, read declared dependencies
and refresh live status and item-context. Resolve discrepancies before assigning
affected work. Record each ready task, each blocked item and its unfinished
prerequisite, and each uncertain item and its missing evidence. Only release a
dependency when the project's delivery criteria hold at the verified revision.

Separately compare write paths and shared contracts. Serialize conflicting
changes and refresh the next assignment against the integrated result.
Without approved delegation, execute one ready assignment at a time in the
coordinator session using implement-workforge-item. Apply the same evidence
gates after each assignment. Stop when only blocked or uncertain work remains.

## Assign and verify

The coordinator owns claims, transitions, checklist updates, external writes
and shared workspace saves. Follow project rules and existing approvals before
each action. Keep interactive confirmations enabled. Report item, current
action, blockers and decisions in short updates. Never pass credentials,
environment files or raw provider logs to workers.

For delegated execution, confirm the selected items and permission to launch.
Use isolated checkouts for concurrent edits. For Orca load [the local execution guide](references/orca.md).
Give each worker this self-contained assignment, filling every field:

- Ponytail full unless overridden. Item and task IDs, criterion, source and
  relevant excerpts, technical references and entry points.
- Checkout, branch, starting HEAD, existing scoped changes (base and fingerprint
  including new files), allowed files and excluded changes.
- Implement only this task. Stop and ask on scope drift or a baseline mismatch.
  No tracker changes, shared saves, commits, pushes or other external writes.
- Run the focused and repository-required commands listed here. Return changed
  paths, final SHA or scoped fingerprint, criterion evidence, commands and
  outcomes, skipped checks, blockers and risks.

Inspect the actual diff including untracked files and match results to that
state. Reject scope drift, stale evidence and missing or failed required checks.
Keep affected tasks open and dependents blocked. Request corrections and
recheck affected evidence. Complete verified tasks through WorkForge as
authorized. Replan from live evidence before releasing further work.

## Approve each delivery

As soon as an item passes verification, show its issue, branch, target,
changed files, checks and risks. Ask what to do with that item using
selectable options when available: commit, push and open a PR together,
commit and push only, commit only, review the diff first, or defer.
Keep other ready deliveries moving. A single decision can cover explicitly
named items. Reuse existing approval for unchanged scope and targets.

The coordinator checks the verified fingerprint, stages only approved files
and inspects the staged diff before committing. Stop at the authorized step.
For an approved PR, check for an existing one, preview through WorkForge
and verify the head, base and issue reference before execution. Record each
confirmed SHA, push and PR link in the handoff. Merge requires separate
authorization.

## Resume and deliver

Use handoff-workforge-item for each pause. Include assignment, execution IDs,
checkout, evidence, confirmed writes, pending approvals and next safe read.
On resume reconcile live execution, Git and tracker state first. Continue an
existing assignment, skip confirmed writes and resolve ambiguous outcomes
before retrying. Repair missing local saves separately.

Use review-workforge-item on the pinned range or PR, then implement-workforge-item
for post-merge follow-up. Record elapsed time, interventions, conflicts,
repeated checks and available token counts from the start. After delivery use
retrospect-workforge-delivery to recommend keeping or revising the workflow.
Compare only equivalent sequential runs and label unavailable metrics unknown.
