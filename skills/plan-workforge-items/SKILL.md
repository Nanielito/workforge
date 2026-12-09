---
name: plan-workforge-items
description: Plan parallel work for a specific set of WorkForge items. Use when the user wants to see which tickets can start, which prerequisites block them, and where separate worktrees could help.
---

# Plan parallel WorkForge work

1. Use the requested item set and workspace. For a requirements file, run `workforge preview <source> --workspace <workspace>` once and read the requirement IDs and declared dependencies. For a saved plan, read its `items.json` to map requirement IDs to provider IDs. A discovery-only list may have no dependency data. If the saved plan and requirements disagree, ask which represents the intended work.
2. Reuse supplied completion evidence. If current status is needed and a saved source is available, use `workforge status <source> --workspace <workspace>` with the same provider used to save the items. Do not infer completion from a checked task alone. Confirm that a prerequisite was delivered under the project's completion rules. Treat missing links, ambiguous IDs, and unresolved completion as uncertain.
3. Group pending items as ready, blocked, or uncertain. Use delivered items as prerequisite evidence. For each blocked item, name its unfinished prerequisites. For each uncertain item, state what evidence is missing. Describe readiness from a draft as conditional on publication and any missing status checks.
4. Suggest separate worktrees for ready items that can advance independently. For each, name the intended workspace and requirements or discovery source, using an absolute path for any workspace or source in another checkout. Flag missing generated mappings and known shared files, decisions, or contracts as coordination points. Keep dependency facts separate from possible conflicts and stop when the plan is actionable. This skill produces a plan. Leave provider items, assignments, branches, and worktrees unchanged.
