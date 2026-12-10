# WorkForge CLI guide

Run `workforge --help` to list commands and `workforge COMMAND --help` to
inspect arguments and flags. The examples use a workspace at `.workforge`.

## Set up a workspace

```sh
workforge init .workforge --provider github
```

Supported providers are `github`, `jira`, and `trello`. Edit
`.workforge/workforge.yaml` for the project or board. Copy `.env.example`
to `.env` in that workspace and fill in the provider credentials. Keep
`.env` private. Run `workforge providers test --workspace .workforge` to
check the configuration. Trello's check verifies required values are present.

## Preview and create items

Save requirements in a Markdown file such as `.workforge/inbox/plan.md`.
Each `##` heading defines a requirement and each `- ` line defines a task.
Give a task a stable ID with `- [id: write-tests] Write tests`.

```sh
workforge preview .workforge/inbox/plan.md --workspace .workforge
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

Use `workforge pr-list --workspace .workforge --head feature/example` to find
open GitHub PRs for a branch owned by the configured repository owner. Add
`--base main` to filter by target branch. The command prints a JSON array with
`number`, `url`, `head_ref`, and `base_ref`; no matches produce `[]`. A skill
can pass the matching `number` to `pr-context`.

Run `workforge pr-create --workspace .workforge --head feature/example --base main --title "Example change" --body-file pr.md`
to preview a GitHub PR for a pushed branch. After the user approves the
preview, rerun the same command with `--execute` to open the PR.

## Know what a command changes

- Local only: `guide`, `--help`, and `preview`. `init` writes scaffold files.
  `record-documentation-impact` records a local suggestion.
- Provider reads: `providers test`, `discover`, `status`, `agent-context`,
  `item-context`, `pr-context`, and `pr-list`. `--save` writes local output where supported.
- Provider writes: `create` can write as configured above. `pr-create` writes
  only with `--execute`. `resume-dependencies`
  writes links only with `--execute`. `update` previews
  saved items by default and writes with `--execute`. `complete-task`,
  `claim-item`, `move-item`, and `comment-item` write immediately and can
  also refresh local output. Confirm intent before invoking a write.
