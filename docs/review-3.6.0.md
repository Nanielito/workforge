# WorkForge 3.6.0 documentation review

For the outcome of the follow-up issues, see the [3.7.0 review](review-3.7.0.md).

This review compares the published repository documentation with tag `v3.6.0`
(`805b785`). Evidence comes from source and local tests. Provider permissions
and production workflows require separate live verification.

## Follow-up issues

- [#147 — Report successful items when a later creation fails](https://github.com/Nanielito/workforge/issues/147)
- [#148 — Verify credential safety for ordinary Trello write failures](https://github.com/Nanielito/workforge/issues/148)

## Coverage

| Area | Evidence | Remaining work |
| --- | --- | --- |
| Workspace setup (RF-001–003, RF-042) | [Setup tests](../tests/test_setup_workspace.py) exercise configuration and recovery. [Credential tests](../tests/test_setup_credentials.py) exercise local prompts and storage. | Use `setup` for Jira destination settings. `init --provider jira` generates credential keys and an empty Jira settings map. |
| Markdown, task identity and previews (RF-010–012, RF-020–022, RF-035–037) | [Parser](../tests/test_parser.py), [CLI output](../tests/test_cli_output.py) and provider tests cover references, dependencies, task IDs and synchronization. | Check actual provider permissions before publishing. |
| Discovery, status and delivery (RF-030–034, RF-038) | [Agent context](../tests/test_agent_context.py), [direct issue lookup](../tests/test_direct_item_context.py) and [pull request tests](../tests/test_pr_context.py) cover local context and GitHub delivery paths. | Collection-based commands still depend on saved item references. Direct issue lookup is GitHub-specific. |
| Credentials and errors (RF-023–024, RF-043–044, RNF-003, RNF-007) | [Trello tests](../tests/test_trello_provider.py) verify destination access, sanitized check failures and dependency errors. The adapter sends credentials in an authorization header. | Ordinary Trello write failure coverage is narrower than check and dependency coverage. |
| Partial creation and recovery (RF-045, RNF-004) | [Dependency recovery tests](../tests/test_resume_dependencies.py) cover failure during linking and reconciliation from saved IDs. | If a later item fails during creation, earlier items can exist remotely while `items.json` has no record of them. This occurs before the dependency recovery path. |
| Compatibility and distribution (RNF-001–002, RNF-005–006) | [Migration guidance](../README.md#migrating-from-v2-to-v3), [distribution guide](distribution.md) and [release workflow](../.github/workflows/release.yml) describe the supported interfaces and validation. | Use the release verification workflow to establish evidence for published artifacts. |
| Contributor and agent guidance | The [README](../README.md), [bundled guide](../src/workforge/guide.md) and [skills guide](agent-skills.md) cover installation, entry points and the delivery workflow. | Actual agent execution and installation from published artifacts were outside this review. |
