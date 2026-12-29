# Provider responsibility review for #177

Reviewed WorkForge at `e662a544d9663ca4aa711b206330e7e8f87ef386`. This review
covers the [CLI](../src/workforge/cli.py), [provider contract](../src/workforge/providers/base.py)
and adapters. It changes no production behavior.

## Caller and test map

`providers test` calls `check` and prints a `ProviderCheck`. The CLI uses
`create_requirement` results to save `CreatedItem` references and link dependencies.
Only a confirmed item can be recovered from a partial `CreationError`.
`resume-dependencies` retries `add_dependency` without recreating items.
`status`, `agent-context` and source-based `item-context` read `ItemStatus`
through `get_item_status`. Mutations return updated status. Test names below
refer to the linked files. HTTP tests use mock transports. Pure mapping tests
exercise transformations independently of the network.

### [GitHub](../src/workforge/providers/github.py) · [adapter tests](../tests/test_github_provider.py)

- **Create and link.** REST creates the issue. GraphQL adds it to Project v2.
  The adapter retains the issue reference when insertion fails. Dependency
  requests resolve the numeric prerequisite ID and check existing links across
  pages. Rejections become `DependencyError`. See
  `test_create_requirement_reports_issue_when_project_insertion_fails` and
  `test_add_dependency_skips_existing_link_on_a_later_page`.
- **Read and edit.** REST issue bodies supply managed checkboxes. `update`
  rewrites the section and `complete-task` targets one checkbox. `comment-item`
  and `claim-item` use REST. `move-item` resolves a configured Project status
  through GraphQL. See `test_complete_task_updates_only_the_selected_managed_checkbox`
  and `test_move_item_updates_project_status_from_configured_alias`.
- **GitHub-specific calls.** Direct lookup and close map issue data to status
  and closure results. PR and workflow commands map REST responses to summaries,
  checks and runs. The CLI translates `ItemLookupError` to parameter errors.
  [Direct lookup and closure tests](../tests/test_direct_item_context.py) check
  redaction and preview safety. [PR tests](../tests/test_pr_context.py) exercise
  pagination, head SHA validation and duplicate PR handling.
  [Preview tests](../tests/test_preview_update.py) check read-only comparison.

### [Jira](../src/workforge/providers/jira.py) · [adapter tests](../tests/test_jira_provider.py)

- **Create and link.** REST v3 receives project, issue type, ADF description
  and configured mappings. The issue key becomes the saved ID and browse URL
  component. Link type and direction are resolved separately. See
  `test_create_requirement_creates_issue_with_adf_and_mappings` and
  `test_add_dependency_resolves_link_type_and_direction`.
- **Read and edit.** Managed ADF nodes supply task status. Updates retain
  unmanaged content. Comments use ADF, moves resolve transitions and claims
  resolve account IDs. See `test_complete_task_updates_only_selected_managed_task`,
  `test_move_item_resolves_alias_to_transition_destination` and
  `test_sync_adf_tasks_preserves_completion_and_unmanaged_content`.
- **Failures.** Configuration checks precede requests. Jira sanitizes error
  details through `_safe_message`. Creation request failures can surface as
  `RuntimeError` without a confirmed item. See
  `test_check_includes_jira_error_details_and_redacts_credentials`.

### [Trello](../src/workforge/providers/trello.py) · [adapter tests](../tests/test_trello_provider.py)

- **Create and link.** A card can exist before checklist creation fails.
  `CreationError` carries that card for recovery. Dependencies use a checklist
  and backlink attachment. A failed step becomes a safe `DependencyError`.
  See `test_dependency_retry_preserves_checklists_and_attachments` and the
  [CLI partial creation tests](../tests/test_cli_output.py).
- **Read and edit.** Card data and checklist entries produce item and task IDs.
  Updates replace the managed checklist while retaining completion. Assignment
  resolves a member. See `test_update_requirement_tasks_replaces_managed_checklist_and_preserves_completion`
  and `test_claim_item_assigns_authenticated_member`. Configuration checks
  reject malformed credentials before I/O, covered by
  `test_malformed_credentials_are_rejected_before_reads_and_writes`.

### Discovery and recovery across adapters

`discover_items` returns references after GitHub Project cursor pagination,
Jira JQL page tokens or Trello board filtering. Their adapter suites exercise
repository and label filtering, combined JQL filters and member/list resolution.
GitHub and Trello can propagate HTTPX failures. Jira wraps request failures.
The [CLI tests](../tests/test_cli_output.py) cover all three through
`test_discover_reports_safe_failure_without_replacing_items`, including
a rejected second Jira page. [Recovery tests](../tests/test_resume_dependencies.py)
exercise retries after a partially successful batch.

## Decision and follow-up

**Fix the GitHub fenced-example bug before moving code.** Reproduced locally
without HTTP. Use this input with `parse_markdown_requirements` and pass the
single requirement to `_build_issue_body`.

~~~~md
## Real
```md
## Tasks
- [ ] Example
```
- Actual
~~~~

The parser returns only `Actual`. Reading the rendered body through
`_task_statuses_from_issue_body` returns both `Example` and `Actual`.
Calling `_sync_tasks_in_issue_body` with that same requirement drops the closing
fence and writes `Actual` twice. The example heading starts a managed section
in both scanners. A real update could therefore replace user-authored text.
No live issue was modified to reproduce this.

**One extraction candidate.** After a separate regression fix, move the pure
issue-body functions at [github.py lines 959–1040](../src/workforge/providers/github.py#L959)
and `_TASK_PATTERN` into a GitHub-specific Markdown module. Creation renders
the body, status reads it, completion edits one line, and comparison and update
both call the same synchronization function. These functions take strings and
domain objects and require no HTTP client. Keep request validation, credentials,
GraphQL and REST operations in the adapter. Keep task identity matching in
[core/tasks.py](../src/workforge/core/tasks.py). Jira ADF and Trello checklists
have different storage and recovery rules. A common task writer would obscure
those differences.

### Acceptance checks for separate implementation work

1. **Regression fix.** Cover both fence characters and a real Tasks section
   following an example. Status must expose only real tasks. Completing a real
   task must preserve the example byte for byte. Updating twice must retain
   one managed section outside the fence. Also test a fenced example with
   no managed tasks. Decide how to handle an unclosed example before appending
   a managed section, since appended Markdown could remain inside the fence.
2. **Extraction.** Compare rendered bodies before and after the move against
   the corrected baseline. Preserve trailing newlines, unmanaged sections,
   logical and positional IDs, completion through rename and reorder, and
   ambiguous or missing reference errors. Update private helper imports in
   the GitHub tests. Keep `PlanningProvider`, CLI options and saved JSON stable.
3. **Transport and CLI.** Use mock responses to verify preview reads only,
   projected tasks match the subsequent update, unchanged bodies avoid a
   redundant write where currently supported, and only the intended issue is
   patched. Recheck credential redaction and partial recovery. Run the focused
   suite below, then Ruff, full pytest and the package build before handoff.

## Evidence

203 tests passed on the reviewed revision with this Bash or Zsh command.

```bash
rtk pytest tests/test_{github,jira,trello}_provider.py \
  tests/test_{pr_context,direct_item_context,preview_update,cli_output,resume_dependencies,agent_context}.py
```
