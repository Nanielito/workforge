## [3.11.0] - 2026-12-31

### 🚀 Features

- *(skills)* Coordinate tracked WorkForge items across execution environments

### 🐛 Bug Fixes

- *(docs)* Resolve README links and banner on PyPI

### 📚 Documentation

- Document GitHub issue closure in English and Spanish
- *(brand)* Introduce WorkForge visual identity v1.0.0
- *(brand)* Add the theme-aware WorkForge banner and README navigation
- *(brand)* Center README navigation and add CI and license badges
- *(brand)* Clarify approval status and pending licensing decisions
- *(pages)* Add a dedicated WorkForge homepage and navigation
- *(pages)* Apply Interlock light and dark themes
- *(pages)* Widen the reading column and adapt navigation for small screens
## [3.10.0] - 2026-12-30

### 🚀 Features

- *(cli)* Preview and close GitHub issues by number

### 🐛 Bug Fixes

- *(cli)* Preserve created item references when linking and saving fail
- *(cli)* Report safe discovery failures across providers
- *(parser)* Preserve fenced markdown examples as literal text
- *(cli)* Prevent item context filename collisions
- *(github)* Preserve fenced examples during task synchronization
- *(jira)* Reject incomplete discovery pages
- *(output)* Preserve existing files on interrupted writes
- *(cli)* Reject unsafe discovery output names
- *(github)* Reject ambiguous task sections
- *(package)* Read exported version from installed metadata
- *(jira)* Validate issue responses and enable strict typing
- *(github)* Reject incomplete project discovery pages
- *(trello)* Reject malformed board card responses
- *(cli)* Report saved-item mutation failures safely
- *(cli)* Guide recovery after saved context refresh failures
- *(trello)* Validate provider responses and enable strict typing
- *(github)* Validate provider responses and enable strict typing
- *(typing)* Enable strict mypy checks across the package

### 📚 Documentation

- Review provider responsibilities and extraction opportunities
- *(skills)* Standardize post-merge checks and session handoffs

### 🚜 Refactor

- *(cli)* Centralize workspace provider resolution
- *(cli)* Extract shared output persistence
- *(github)* Extract issue body markdown helpers
- *(cli)* Share saved-item mutation orchestration

### 🎨 Styling

- Normalize python source and tests with ruff

### 🧪 Testing

- *(cli)* Strip ANSI formatting from discovery errors
- *(cli)* Cover saved-item mutations and context refresh

### ⚙️ Miscellaneous Tasks

- Configure ruff and document python development standards
- Establish incremental strict type checking with mypy
- Expand strict mypy checks to eight source files
- Report Python line coverage in GitHub Actions
- Release 3.10.0
## [3.9.0] - 2026-12-29

### 🚀 Features

- *(github)* Query workflow run status from the CLI

### ⚙️ Miscellaneous Tasks

- Release 3.9.0
## [3.8.0] - 2026-12-17

### 🚀 Features

- *(cli)* Preview task updates against live github state
- *(workflow)* Carry agent contract into delegated work

### 📚 Documentation

- Review coverage for workforge 3.7.0
- *(skills)* Record multilingual scaffolding verification
- Clarify task previews and issue closure

### ⚙️ Miscellaneous Tasks

- Release 3.8.0
## [3.7.0] - 2026-12-12

### 🚀 Features

- *(cli)* Support draft pull requests
- *(skills)* Scaffold multilingual project documentation

### 🐛 Bug Fixes

- *(cli)* Report partial item creation failures

### 📚 Documentation

- Align documentation with workforge 3.6.0
- *(skills)* Scope delegated implementation and review
- *(cli)* Make the bundled guide self-contained
- *(agents)* Prefer workforge for pull request workflows
- *(agents)* Document checkout and worktree decisions

### 🧪 Testing

- *(trello)* Verify credential safety on write failures

### ⚙️ Miscellaneous Tasks

- Release 3.7.0

### 💼 Other

- Exclude repository docs from the source distribution
## [3.6.0] - 2026-12-10

### 🚀 Features

- *(skills)* Capture research evidence and follow repository RTK guidance

### 📚 Documentation

- Document optional RTK usage for pytest
- *(skills)* Document closure after investigation

### ⚙️ Miscellaneous Tasks

- Release 3.6.0
## [3.5.0] - 2026-12-09

### 🚀 Features

- *(skills)* Use GitHub PR context in retrospectives
- *(skills)* Support implementation handoffs across worktrees
- *(skills)* Triage scoped WorkForge backlogs
- *(skills)* Verify published WorkForge releases
- *(github)* Query open pull requests by branch
- *(cli)* List open pull requests by branch
- *(github)* Preview and create pull requests

### 🐛 Bug Fixes

- *(github)* Recover from concurrent pull request creation
- *(skills)* Prepare task branches and standardize PR handoffs

### 📚 Documentation

- Clarify offline usage in the quick start

### 🧪 Testing

- *(github)* Verify pull request discovery

### ⚙️ Miscellaneous Tasks

- Release 3.5.0
## [3.4.1] - 2026-12-05

### 🐛 Bug Fixes

- *(skills)* Offer missing skills after WorkForge updates

### ⚙️ Miscellaneous Tasks

- Release 3.4.1
## [3.4.0] - 2026-12-05

### 🚀 Features

- *(skills)* Update workforge and installed skills together
- *(skills)* Uninstall approved WorkForge components
- *(skills)* Plan parallel WorkForge items
- *(skills)* Hand off in-progress WorkForge tasks
- *(skills)* Audit specification coverage

### 📚 Documentation

- *(skills)* Document WorkForge uninstallation
- Shorten the readme quick start
- Document git and github workflows for agents

### ⚙️ Miscellaneous Tasks

- Release 3.4.0
## [3.3.0] - 2026-12-04

### 🚀 Features

- Improve publishing approval and pull request handoff

### 🧪 Testing

- *(cli)* Handle styled usage errors

### ⚙️ Miscellaneous Tasks

- Release 3.3.0
## [3.2.0] - 2026-12-04

### 🚀 Features

- *(skills)* Draft WorkForge requirements from technical docs
- *(skills)* Draft WorkForge requirements from technical docs
- *(skills)* Implement one tracked WorkForge task
- *(cli)* Preview saved dependency recovery links
- *(cli)* Reconcile saved dependency links on retry
- *(skills)* Publish approved WorkForge requirements
- *(skills)* Review changes against tracked WorkForge criteria
- *(skills)* Turn delivery retrospectives into follow-ups
- *(github)* Read item context directly by issue number
- *(github)* Read pull request context and head checks

### 🐛 Bug Fixes

- *(skills)* Keep workspace setup resumable after failures
- *(skills)* Use direct GitHub item context
- *(skills)* Review the exact GitHub pull request revision

### ⚡ Performance

- *(skills)* Reduce redundant work in skill workflows

### ⚙️ Miscellaneous Tasks

- Release 3.2.0
## [3.1.0] - 2026-12-03

### 🚀 Features

- *(cli)* Configure workspace provider settings
- *(cli)* Prompt for missing workspace credentials

### 🐛 Bug Fixes

- *(trello)* Verify destination access during provider checks
- *(skills)* Require compatible python for cli setup
- *(trello)* Keep credentials out of request logs
- *(trello)* Validate credentials before building auth headers
- *(skills)* Resume partial setup after destination confirmation

### 📚 Documentation

- *(skills)* Define the WorkForge setup workflow
- *(skills)* Add provider destination setup guides
- *(skills)* Document setup skill installation

### ⚙️ Miscellaneous Tasks

- Release 3.1.0
## [3.0.0] - 2026-12-02

### 🚀 Features

- *(tasks)* Preserve task identity across renames
- *(cli)* Bundle an offline workflow guide

### 🐛 Bug Fixes

- *(cli)* Include bundled workflow guide

### 📚 Documentation

- Document migration from v2 to v3

### ⚙️ Miscellaneous Tasks

- Release 3.0.0
## [2.6.0] - 2026-12-02

### 🚀 Features

- *(parser)* Support repeatable technical references
- *(cli)* Show technical references in agent context
- *(cli)* Record and display documentation impacts
- *(parser)* Validate item dependencies in previews
- *(cli)* Orchestrate item dependency synchronization
- *(github)* Synchronize issue dependencies
- *(jira)* Synchronize blocked-by issue links
- *(trello)* Represent card dependencies

### 🐛 Bug Fixes

- *(deps)* Require patched TLS dependencies
- *(trello)* Preserve manual dependency checklists

### 📚 Documentation

- Establish bilingual technical baseline
- Clarify technical context and impact retention

### 🧪 Testing

- *(cli)* Cover technical context with a mocked provider

### ⚙️ Miscellaneous Tasks

- Release 2.6.0
## [2.5.0] - 2026-08-25

### 🚀 Features

- *(workspace)* Add contributor instructions

### 📚 Documentation

- Clarify WorkForge installation modes

### ⚙️ Miscellaneous Tasks

- Release 2.5.0
## [2.4.1] - 2026-08-21

### 📚 Documentation

- Document public distribution workflow
- License WorkForge under MIT

### ⚙️ Miscellaneous Tasks

- *(github pages)* Create theme configuration file
- Updates documentation
- Release 2.4.1

### 💼 Other

- Publish releases to PyPI
## [2.4.0] - 2026-08-21

### 🚀 Features

- *(cli)* Synchronize requirement task lists

### 📚 Documentation

- Complete provider design documentation
- Define tracked issue workflow

### ⚙️ Miscellaneous Tasks

- Release 2.4.0
## [2.3.0] - 2026-08-21

### 🚀 Features

- *(cli)* Claim existing provider items

### ⚙️ Miscellaneous Tasks

- Release 2.3.0
## [2.2.0] - 2026-08-21

### 🚀 Features

- *(jira)* Add provider connectivity
- *(jira)* Create issues from requirements
- *(jira)* Track and complete issue tasks
- *(jira)* Comment on and transition issues
- *(jira)* Discover issues with JQL filters
- *(jira)* Harden provider for release

### 📚 Documentation

- Add project agent guidelines

### ⚙️ Miscellaneous Tasks

- Release 2.2.0
## [2.1.0] - 2026-08-21

### 🚀 Features

- Filter GitHub discovery by assignee and status
- Filter Trello discovery by member and list

### ⚙️ Miscellaneous Tasks

- Release 2.1.0
## [2.0.0] - 2026-08-20

### 🚀 Features

- Add GitHub provider connectivity check
- Create GitHub issues from requirements
- Add created issues to GitHub Projects
- Read GitHub issue task status
- Complete GitHub issue tasks
- Update GitHub Project item status
- Discover GitHub Project issues
- Comment on GitHub issues
- Assign GitHub milestones to requirements

### 🐛 Bug Fixes

- Harden GitHub provider failures

### 📚 Documentation

- Document GitHub Projects provider
- Add GitHub Projects example workspace
- Add v2 migration guide

### 🚜 Refactor

- Store provider output as items
- Use provider-neutral item terminology

### ⚙️ Miscellaneous Tasks

- Release 2.0.0
## [1.0.0] - 2026-08-05

### 🚀 Features

- Add trello workflow sync commands
- Add workspace init command
- Discover trello cards by label
- Add focused card context command
- Add Trello card action commands

### 📚 Documentation

- Include Trello lists and labels in example workspace

### 🧪 Testing

- Decouple shared tests from project fixtures

### ⚙️ Miscellaneous Tasks

- Scaffold workforge cli
- Scope workspace runtime environment
- Refine workspace gitignore rules
- Add test and build workflow
- Rename the Trello example workspace
- Add Python release workflow
- Release 1.0.0
