---
name: requirements-from-docs
description: Draft WorkForge requirements from documented behavior that is missing or unverified. Use when asked to compare a technical document or section with repository code and tests, then preview actionable requirements.
---

# Draft requirements from technical documentation

1. Start with the requested document or section and workspace. Read only that scope and follow references needed to interpret it. Use `.workforge` when it is the project's configured workspace. Ask for a choice when the source or workspace is ambiguous.
2. Search for the entry point and tests for each documented guarantee. Open helpers only as needed to establish actual behavior, then move on once the evidence supports a conclusion. Cite the source and evidence. Propose implementation work when behavior differs and verification work when behavior exists but evidence is missing. If manual verification was allowed and its result is unavailable, report that uncertainty. Keep inconclusive or contradictory requirements in the review report with their references.
3. Write a new Markdown draft in the workspace inbox, or use the output path the user requested. Use one `##` heading per requirement, a `Technical reference: <repository-relative-path-or-URL>` per source, a paragraph explaining expected behavior and observed evidence, and `- ` tasks with observable acceptance checks. Use a section anchor when it helps locate the source. Preserve the source's scope, conditions, exceptions, and failure behavior. Avoid prescribing new public interfaces, exit codes, or output fields unless the source requires them. Keep candidate solutions out of the acceptance checks when several could satisfy the same criterion.
4. Run `workforge preview <draft.md> --workspace <workspace>` once for the complete draft. Check the parsed titles, technical references, and tasks. Repeat preview only after correcting the draft. If WorkForge or the workspace is unavailable, report that preview is pending and point to `setup-workforge` if it is installed. Previews create no provider items.
5. Report the draft and preview status, the evidence behind each proposed requirement, and any questions that need a decision. When there are no actionable findings, report what you checked without creating an empty draft.
