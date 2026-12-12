# WorkForge 3.7.0 documentation review

This review covers tag `v3.7.0` (`dcb390f`) and follows the
[3.6.0 review](review-3.6.0.md).

| Area | Coverage in 3.7.0 | Remaining evidence or limit |
| --- | --- | --- |
| Partial creation (RF-045, [#147](https://github.com/Nanielito/workforge/issues/147)) | Verified locally. [CLI tests](../tests/test_cli_output.py) cover confirmed IDs, recovery mappings, existing output protection, local save failure and partial GitHub and Trello writes. | An ambiguous provider failure still requires checking remote state before retrying. |
| Trello credentials (RF-024, [#148](https://github.com/Nanielito/workforge/issues/148)) | Verified locally with mocked failures during card creation and checklist writes. [Provider tests](../tests/test_trello_provider.py) check exceptions and logs. | Results apply to the creation paths covered by the issue. |
| Draft pull requests (RF-046) | Verified locally. [PR tests](../tests/test_pr_context.py) cover preview, explicit creation and existing PR behavior. The [README](../README.md#cli-usage) explains draft and ready-for-review behavior. | Live GitHub validation was outside this review. |
| Offline guide and distribution | Verified locally. The suite checks `workforge guide` without a workspace. The source archive built from the tag excludes `docs/` and includes the bundled guide, as described in the [distribution guide](distribution.md#verify-the-release). | Published GitHub and PyPI artifacts were outside this review. |
| Multilingual documentation skill | The [user guide](agent-skills.md#scaffold-project-documentation) matches the [skill instructions](../skills/scaffold-project-docs/SKILL.md). | A disposable-project run is still needed to verify generated links, ID parity, and preservation of existing files. |

The clean tag passed all 191 tests. Both the wheel and source distribution built
locally. The technical baseline remains a draft with incremental updates for
the contracts affected by this release.
