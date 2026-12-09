---
name: retrospect-workforge-delivery
description: Facilitate a retrospective for one completed WorkForge delivery. Use when the user wants to learn from a finished ticket or PR and preview concrete follow-up requirements.
---

# Facilitate a WorkForge retrospective

1. Identify the completed delivery and its evidence. Use the item context, PR, test results, and observations the user supplied. Open only sources that establish what happened or support a possible follow-up. Ask if the delivery is ambiguous. Use one facilitator pass and keep provider access read-only.
   For a specific GitHub PR, reuse supplied PR evidence. If merge state or verification evidence is missing, run `workforge pr-context --workspace <workspace> --provider github --pr <number>` once with the workspace configured for that repository. Report three separate fields: **Merge state** (from `merged`), **PR head SHA** (from `head_sha`), and **Checks at PR head**. Report an empty list as no checks returned and a lookup error as unavailable evidence. A missing check result alone cannot establish a process gap. Report merge-commit verification only with separate evidence for that commit.
2. Report what to keep and what to improve. Tie each point to a source or observed event. Label explanations that lack evidence as hypotheses and leave unmeasured costs, time, or token usage as unknown.
3. Turn only actionable improvements into requirements. Check the relevant open items for an existing match, using a supplied list or a narrowly filtered WorkForge lookup. Cite existing work instead of duplicating it. If you cannot verify existing work, report that limit. Give each proposed requirement a `##` heading, a `Technical reference: <path-or-URL>` line, and `- ` tasks with observable success checks.
4. If there are new follow-ups, write a new local requirements draft in the workspace inbox or at the requested path. Run `workforge preview <draft.md> --workspace <workspace>` once and check that the parsed references and tasks match the proposals. Report the draft and preview status. If there are no new follow-ups, report what was learned without writing an empty file. Use `publish-workforge-requirements` separately when the user wants to approve publication.
