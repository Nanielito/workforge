---
name: requirements-from-docs
description: Draft WorkForge requirements from documented behavior that is missing or unverified. Use when asked to compare a technical document or section with repository code and tests, then preview actionable requirements.
---

# Draft requirements from technical documentation

1. Locate the requested document or section and the project's WorkForge workspace. Ask for a choice if the source or workspace is ambiguous. Review the current document plus any referenced decisions needed to interpret the selected scope.
2. Trace each relevant guarantee through the public entry point and any helpers that implement it. Cite the source section and the code, tests, or manual verification you found. Propose implementation work when behavior differs. Propose verification work when the behavior exists but the available evidence leaves a documented guarantee unverified. If the document permits manual verification and its result is unavailable, report that uncertainty. If existing evidence covers the guarantee, omit it. Keep inconclusive or contradictory requirements in the review report with their references.
3. Write a new Markdown draft in the workspace inbox, or use the output path the user requested. Use one `##` heading per requirement, a `Technical reference: <repository-relative-path-or-URL>` per source, a paragraph explaining expected behavior and observed evidence, and `- ` tasks with observable acceptance checks. Use a section anchor when it helps locate the source. Preserve the source's scope, conditions, exceptions, and failure behavior. Avoid prescribing new public interfaces, exit codes, or output fields unless the source requires them. Keep candidate solutions out of the acceptance checks when several could satisfy the same criterion.
4. Run `workforge preview <draft.md> --workspace <workspace>` and inspect the parsed requirements for the intended titles, technical references, and tasks. If WorkForge or the workspace is unavailable, report that preview is pending and point to `setup-workforge` if it is installed. Use preview only. This workflow creates no provider items.
5. Report the draft and preview status, the evidence behind each proposed requirement, and any questions that need a decision. When there are no actionable findings, report what you checked without creating an empty draft.
