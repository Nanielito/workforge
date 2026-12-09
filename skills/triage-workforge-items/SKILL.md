---
name: triage-workforge-items
description: Triage a bounded WorkForge backlog for likely duplicates, unclear acceptance criteria, and items ready for planning.
---

# Triage a backlog

1. Start with the supplied items or saved WorkForge context. If discovery is needed, use `workforge discover --workspace <workspace>` with the requested provider and at least one applicable filter (`--label`, `--assignee`, or `--status`). If there is neither an item set nor a usable filter, ask for scope before querying.
2. Fetch more context only when it could change a recommendation. For an exact GitHub issue number, use `workforge item-context --workspace <workspace> --provider github --item <id>`. When a saved source is needed, use the provider that saved it. Use source-based `item-context` for a single-item source or run `workforge agent-context <source> --workspace <workspace>` once for a bounded multi-item source, since a source-based lookup reads the whole mapping. If needed, save bounded discovery once with `--save --output-name <unique-name>` and use that name as the source. If context remains unavailable, report what is missing.
3. Compare the requested outcome, affected behavior, and acceptance criteria. Flag likely duplicates when the items ask for substantially the same outcome and checks. Similar wording alone is insufficient. Flag uncertain overlaps for human review and say what evidence would resolve them. Treat an item as ready for planning when the expected behavior and how to verify it are clear. Planning readiness does not establish dependency readiness.
4. Return one recommendation per item with its ID or link, concrete evidence, and the next action. For likely duplicates, cite the counterpart and the overlapping criteria. For unclear items, give the specific question that would make the item actionable. Keep provider state unchanged.
