# Local Orca pilot

Load the installed orchestration skill and follow its executable selection.
Use that executable wherever ORCA appears. Read `ORCA skills get orchestration`
once for this session. Load its placement-and-remote and parallel-start
references for child worktrees and grouped starts. Follow the installed
guide if syntax changes.

Select two independent ready items with the user. Confirm authorization for
both local workers. Check existing worktrees and assignments first. Prepare
one private spec file per assignment using the parent skill's packet. Include
the installed guide's placement line when required. Require the worker to
verify its branch and HEAD before editing and follow its dispatch preamble.

Use the parallel-start recipe with one command per item, distinct names
and spec paths, and the user-selected agent or current local agent:

```text
ORCA orchestration worker-start --environment local --spec-file <packet> --worktree new-child --name <name> --agent <agent>
```

Record Run, Task and Dispatch IDs against each WorkForge task and checkout.
Follow receipt instructions and end the turn for Orca to wake you. Keep
interactive prompts visible. Workers use ask and end their turn. Answer
within delegated authority, consulting the user first for new decisions.
Use `ORCA orchestration reply --id <message_id> --body '<answer>'`.

Treat worker_done as execution evidence. Never wire a check-dependent start
to automatic Task success. For example, A reports succeeded with pytest exit
1. Keep A unchecked and C undispatched. B can continue. Send a correction
to A's dispatch using the guide's send procedure. Inspect the corrected diff
and passing checks, then confirm WorkForge delivery requirements before C.

On resume run both reads for the recorded IDs:

```text
ORCA orchestration task-list --environment local --run <run_id>
ORCA orchestration dispatch-show --environment local --task <task_id>
```

If A is active and B's checklist update is confirmed by live item-context,
wait for A and skip B's update even if a local save failed. Refresh only
missing evidence. If IDs are missing, reconcile worker-list and checkout
state before acting. For failedStage or lost workers use recovery-and-cleanup.
Silence cannot establish exit. Preserve request IDs and spec files and follow
CLI recovery instructions without issuing a fresh start on uncertainty.
