---
name: workforge-coverage
description: Audit one technical specification section against WorkForge items and delivery evidence. Use to find verified, partially verified, and unverified criteria across tracked changes.
---

# Check specification coverage

1. Identify the requested spec section and the revision or release being assessed. If unspecified, use the repository's current HEAD and state the SHA. Extract the observable criteria from that section, preserving required providers, scenarios, and variants.
2. Start with supplied or saved WorkForge context and review reports. Match items by technical references or explicit links to the criteria. Read only the context needed to resolve a match. For a known item with a saved source, use `workforge item-context <source> --workspace <workspace> --item <item>` when current tracking context is needed. Exact GitHub issue numbers support lookup without a source. If context is unavailable, report the missing link.
3. Reuse criterion-level reviews, targeted test results, or recorded manual checks when they identify the verified behavior and revision. Verify that the evidence applies to the target revision. If the SHA differs, check whether the relevant behavior and its checks still match before reusing it. Treat issue closure, checked tasks, test definitions alone, and generic green CI as tracking or supporting context. Run a focused check only if asked and the checkout matches the target revision.
4. Return one row per criterion with **Criterion**, **Tracked items**, **Evidence and revision**, **Coverage**, and **Remaining check**. Cite spec anchors and concrete evidence paths or links. Use **Verified** when evidence covers every required variant, **Partial** when evidence covers only some, and **Unverified** when no applicable evidence is available. Name the exact gap or unavailable evidence. Record known behavior failures as gaps with the observed result.
5. Leave provider and Git state untouched. If requested, draft a local WorkForge Markdown requirement for a concrete gap, referencing the spec and listing observable follow-up tasks. For a missing check, scope the draft to verifying the behavior. Validate the draft with `workforge preview <draft> --workspace <workspace>` if available.
