# Prepare a provider destination

Choose the section for your provider. Use the provider's UI to create resources
with an account that has permission to manage them. Enter credentials only in
the local WorkForge credential prompt.

Pass the destination and workflow settings as JSON to `workforge setup` with
`--settings`. Use the exact status names or list IDs from the provider.

| Provider | JSON shape |
| --- | --- |
| `github` | `{"owner":"octocat","repository":"example","project_number":7,"status":{"field":"Status","values":{"todo":"Todo","doing":"In Progress","done":"Done"}}}` |
| `jira` | `{"site_url":"https://example.atlassian.net","project_key":"WF","issue_type":"Task","status":{"values":{"todo":"To Do","doing":"In Progress","done":"Done"}}}` |
| `trello` | `{"list_id":"todo-id","lists":{"todo":"todo-id","doing":"doing-id","done":"done-id"}}` |

## GitHub Projects

1. Use an existing repository with Issues enabled or select **New repository**
   and choose its owner, name, and visibility. Record the `owner/repository`
   from the repository URL. [Create a repository](https://docs.github.com/en/repositories/creating-and-managing-repositories/creating-a-new-repository)
2. Open the owner's **Projects** page and choose **New project**. Use the
   number at the end of the Project URL, for example `7` in
   `https://github.com/users/octocat/projects/7`. Record the status field and
   its exact options for `todo`, `doing`, and `done`. The current WorkForge
   adapter supports user-owned Projects. [Create a project](https://docs.github.com/en/issues/planning-and-tracking-with-projects/creating-projects/creating-a-project)
3. Use a token whose account can access the repository and Project. For later
   synchronization, grant write access to Issues and Projects. WorkForge reads
   the token from `GITHUB_TOKEN`. [Manage personal access tokens](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens)

## Jira Cloud

1. In Jira, use an existing space or select **Spaces → Create space**. Choose
   a template with a work type suitable for WorkForge, such as **Task**. Jira
   Cloud may display *space* and *work type* where WorkForge uses *project*
   and *issue type*. [Create a Jira space](https://support.atlassian.com/jira-software-cloud/docs/create-a-new-project/)
2. Record the HTTPS site URL, the project key shown in space settings or at
   the start of a work item key (`WF` in `WF-42`), the work type, and the exact
   workflow status names for `todo`, `doing`, and `done`.
3. Use an Atlassian account that can browse the space. For later
   synchronization, the account also needs permission to create work items
   and perform the transitions it will use. Use the account email and API
   token as `JIRA_EMAIL` and `JIRA_API_TOKEN`. [Manage API tokens](https://support.atlassian.com/atlassian-account/docs/manage-api-tokens-for-your-atlassian-account/)

## Trello

1. Select a Workspace or create one, then select **Create → Create Board**
   and choose that Workspace. Create a destination list for incoming cards
   and the lists you need for `todo`, `doing`, and `done`. The incoming list
   can also serve as `todo`. [Create a Workspace](https://support.atlassian.com/trello/docs/creating-a-new-workspace/) · [Create a board and lists](https://support.atlassian.com/trello/docs/creating-a-new-board/)
2. Record the board short link from `/b/<short-link>/` in the board URL. In an
   authenticated local client, use `GET /1/boards/{id}/lists` to find the `id`
   for each list by name. Use those list IDs for WorkForge's destination and
   status mappings. [Get lists on a board](https://developer.atlassian.com/cloud/trello/rest/api-group-boards/#api-boards-id-lists-get)
3. Use an API key and token for an account with access to the board. For later
   synchronization, authorize write access and ensure the account can create
   and move cards. WorkForge reads `TRELLO_API_KEY` and `TRELLO_API_TOKEN`.
   `workforge providers test` checks that the destination list is readable and open.
   [Generate a key and token](https://support.atlassian.com/trello/docs/getting-started-with-trello-rest-api/)
