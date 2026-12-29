# WorkForge CLI guide

Run `workforge --help` to list commands and `workforge COMMAND --help` to
inspect arguments and flags. The examples use a workspace at `.workforge`.

## Run your first preview

From your project directory, run the following in a POSIX shell. Choose
`github`, `jira`, or `trello` for the workspace's default provider. Both
`init` and `preview` run locally without provider credentials.

```sh
workforge init .workforge --provider github

cat > .workforge/inbox/plan.md <<'EOF'
# Project plan

## Add a contact page

- Draft the page copy
- Add a link to the navigation
EOF

workforge preview .workforge/inbox/plan.md --workspace .workforge
```

The preview shows the contact page requirement and its two tasks. Add
`--save` to write `.workforge/output/plan/preview.json`. In a Git project,
add the paths printed by `init` to `.gitignore`.

Each `##` heading defines a requirement and each `- ` line defines a task.
Give a task a stable ID with `- [id: write-tests] Write tests`.

## Connect a provider and publish items

Run the setup command for the provider you selected above. Replace the
example values with your destination and exact status names or list IDs.

```sh
# GitHub Projects: repository owner, repository name, and user-owned project number
workforge setup .workforge --provider github --settings '{"owner":"octocat","repository":"example","project_number":7,"status":{"field":"Status","values":{"todo":"Todo","doing":"In Progress","done":"Done"}}}'

# Jira Cloud: HTTPS site URL, project key, and issue type
workforge setup .workforge --provider jira --settings '{"site_url":"https://example.atlassian.net","project_key":"WF","issue_type":"Task","status":{"values":{"todo":"To Do","doing":"In Progress","done":"Done"}}}'

# Trello: destination list ID and workflow list IDs
workforge setup .workforge --provider trello --settings '{"list_id":"todo-id","lists":{"todo":"todo-id","doing":"doing-id","done":"done-id"}}'
```

In an interactive terminal, enter credentials with `setup-credentials`.
It saves them in the workspace's `.env` with terminal echo disabled. Use a
GitHub token with access to the repository and project, a Jira account email
and API token, or a Trello API key and token with access to the board.
Publishing also requires permission to create items in the destination.

```sh
workforge setup-credentials .workforge
workforge providers test --workspace .workforge
workforge create .workforge/inbox/plan.md --workspace .workforge --dry-run --summary
```

The Trello access check reads the destination list and verifies that it is
open. Review the destination, requirements, tasks, and local save path shown
in the publication preview. To publish and save the item references, run:

```sh
workforge create .workforge/inbox/plan.md --workspace .workforge --execute --save
```

With the default `defaults.dry_run: true`, `create` previews unless given
`--execute`. With `dry_run: false`, it writes to the provider by default.
Use `preview` or `create --dry-run` to guarantee a preview.
Use `create --dry-run --summary` to show the destination, titles, tasks,
and the local path that a saved publication would write.
`create --execute --save` saves provider references as
`.workforge/output/plan/items.json`. If creation fails partway through,
the command exits with status 1 and prints the confirmed references. With
`--save`, it reports where it saved them, using a separate output directory if
the usual mapping already exists. Check the references and provider state
before creating the remaining items. Retrying the whole batch can create
duplicates. Add any missing prerequisite references before reconciling links.
Use `workforge resume-dependencies plan.md --workspace .workforge` to preview
the saved dependency pairs locally. Run it with `--execute` to reconcile those
links without creating items. Keep `items.json` to retry failed links.

## Work on existing items

```sh
workforge discover --workspace .workforge --save
workforge item-context discovered --workspace .workforge --item ITEM_ID
workforge complete-task discovered --workspace .workforge --item ITEM_ID --task TASK_ID
```

`discover --save` writes `.workforge/output/discovered/items.json`. Use the
item ID from discovery and the task ID or an unambiguous title from
`item-context`. If you used `--output-name`, pass that name instead of
`discovered`. For items created from a Markdown file, pass that file path
instead. Use the same workspace and provider across commands.

For GitHub, `workforge item-context --workspace .workforge --item 61` reads
the exact issue number without a saved source. Use a saved source for local
technical references and task updates.

Use `workforge pr-context --workspace .workforge --pr 95` to read a GitHub
PR and its head commit's check runs.

For GitHub Actions, grant **Actions: read** and use the full commit SHA
that landed on the target branch. Set `MERGE_SHA` to that SHA. For releases,
replace the example run ID with the `id` from the matching release row.

```bash
workforge workflow-runs -w .workforge --branch main --sha "$MERGE_SHA"
workforge workflow-runs -w .workforge --workflow release.yml
workforge workflow-runs -w .workforge --run-id 123456789
```

Combine branch, workflow filename or numeric ID, and SHA filters for up to
30 recent matches. Use `--run-id` alone to recheck one run. Confirm the
expected `head_sha`, `status` of `completed` and `conclusion` of `success`.
An empty array means no matches. A null conclusion means no verdict yet.

Use `workforge pr-list --workspace .workforge --head feature/example` to find
open GitHub PRs for a branch owned by the configured repository owner. Add
`--base main` to filter by target branch. The command prints a JSON array with
`number`, `url`, `head_ref`, and `base_ref`; no matches produce `[]`. A skill
can pass the matching `number` to `pr-context`.

Run `workforge pr-create --workspace .workforge --head feature/example --base main --title "Example change" --body-file pr.md`
to preview a GitHub PR for a pushed branch. After the user approves the
preview, rerun the same command with `--execute` to open the PR.

## Close an item after manual verification

An item is the entire issue, ticket or card. A task is a managed checkbox
inside it. Use `complete-task` for one checkbox. For a GitHub issue that
remains open after a PR using `Refs #61`, preview closure by exact number:

```bash
workforge close-item -w .workforge -p github --item 61 --reason completed --comment "Verified manually."
```

Use `--reason not_planned` for dismissed work. Review the issue URL, reason,
optional comment and pending tasks. With approval, repeat with `--execute`.
Closure leaves checkboxes unchanged. Already closed issues receive no writes.
Use `Closes #61` for automatic closure when merging a PR that finishes the work.

## Know what a command changes

- Local only: `guide`, `--help`, and `preview`. `init`, `setup`, and
  `setup-credentials` write local workspace files.
  `record-documentation-impact` records a local suggestion.
- Provider reads: `providers test`, `discover`, `status`, `agent-context`,
  `item-context`, `pr-context`, `workflow-runs`, and `pr-list`. `--save` writes local output where supported.
- Provider writes: `create` can write as configured above. `pr-create` and `close-item`
  write only with `--execute`. `resume-dependencies`
  writes links only with `--execute`. `update` previews
  saved items by default and writes with `--execute`. `complete-task`,
  `claim-item`, `move-item`, and `comment-item` write immediately and can
  also refresh local output. Confirm intent before invoking a write.
