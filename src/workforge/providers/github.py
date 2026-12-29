import re
from typing import Any

import httpx

from workforge.core.parser import fenced_lines
from workforge.core.tasks import split_task_title, task_completion, task_text
from workforge.models import (
    CreatedItem,
    ItemClosure,
    ItemStatus,
    ProviderCheck,
    PullRequestCheck,
    PullRequestContext,
    PullRequestDraft,
    PullRequestSummary,
    Requirement,
    TaskStatus,
    TaskUpdateComparison,
    WorkflowRun,
)
from workforge.providers.base import CreationError, DependencyError, ItemLookupError, PlanningProvider

_CHECK_QUERY = """
query($owner: String!, $repository: String!, $project: Int!) {
  viewer { login }
  user(login: $owner) {
    repository(name: $repository) { nameWithOwner }
    projectV2(number: $project) { title }
  }
}
"""

_PROJECT_QUERY = """
query($owner: String!, $project: Int!) {
  user(login: $owner) { projectV2(number: $project) { id } }
}
"""

_ADD_PROJECT_ITEM_MUTATION = """
mutation($project: ID!, $content: ID!) {
  addProjectV2ItemById(input: {projectId: $project, contentId: $content}) { item { id } }
}
"""

_STATUS_CONTEXT_QUERY = """
query($owner: String!, $repository: String!, $project: Int!, $issue: Int!) {
  user(login: $owner) {
    projectV2(number: $project) {
      id
      fields(first: 50) {
        nodes {
          ... on ProjectV2SingleSelectField { id name options { id name } }
        }
      }
    }
  }
  repository(owner: $owner, name: $repository) {
    issue(number: $issue) {
      projectItems(first: 20) { nodes { id project { id } } }
    }
  }
}
"""

_UPDATE_STATUS_MUTATION = """
mutation($project: ID!, $item: ID!, $field: ID!, $option: String!) {
  updateProjectV2ItemFieldValue(
    input: {
      projectId: $project
      itemId: $item
      fieldId: $field
      value: {singleSelectOptionId: $option}
    }
  ) { projectV2Item { id } }
}
"""

_PROJECT_ITEMS_QUERY = """
query($owner: String!, $project: Int!, $cursor: String) {
  viewer { login }
  user(login: $owner) {
    projectV2(number: $project) {
      items(first: 100, after: $cursor) {
        nodes {
          fieldValues(first: 20) {
            nodes {
              ... on ProjectV2ItemFieldSingleSelectValue {
                name
                field { ... on ProjectV2FieldCommon { name } }
              }
            }
          }
          content {
            ... on Issue {
              number
              title
              url
              state
              repository { nameWithOwner }
              labels(first: 100) { nodes { id name } }
              assignees(first: 100) { nodes { id login } }
            }
          }
        }
        pageInfo { hasNextPage endCursor }
      }
    }
  }
}
"""

_TASK_PATTERN = re.compile(r"^- \[([ xX])\] (.+)$")


class GitHubProvider(PlanningProvider):
    name = "github"
    supports_dependencies = True

    def __init__(
        self,
        config: dict[str, Any],
        env: dict[str, str],
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self.token = env.get("GITHUB_TOKEN", "")
        self.owner = config.get("owner", "")
        self.repository = config.get("repository", "")
        self.project_number = config.get("project_number")
        self.labels = config.get("labels", {})
        self.milestones = config.get("milestones", {})
        self.status = config.get("status", {})
        self.transport = transport

    async def check(self) -> ProviderCheck:
        if error := self._configuration_error():
            return ProviderCheck(provider=self.name, ok=False, message=error)

        try:
            async with httpx.AsyncClient(timeout=20, transport=self.transport) as client:
                response = await client.post(
                    "https://api.github.com/graphql",
                    headers={"Authorization": f"Bearer {self.token}"},
                    json={
                        "query": _CHECK_QUERY,
                        "variables": {
                            "owner": self.owner,
                            "repository": self.repository,
                            "project": self.project_number,
                        },
                    },
                )
                response.raise_for_status()
                payload = response.json()
        except (httpx.HTTPError, ValueError) as error:
            return ProviderCheck(
                provider=self.name, ok=False, message=f"GitHub request failed: {self._safe_message(error)}"
            )

        if errors := payload.get("errors"):
            return ProviderCheck(
                provider=self.name,
                ok=False,
                message=self._safe_message(errors[0].get("message", "GitHub GraphQL error.")),
            )

        owner = payload.get("data", {}).get("user")
        if not owner:
            return ProviderCheck(
                provider=self.name, ok=False, message=f"GitHub user not found or inaccessible: {self.owner}"
            )
        if not owner.get("repository"):
            return ProviderCheck(
                provider=self.name,
                ok=False,
                message=f"GitHub repository not found or inaccessible: {self.owner}/{self.repository}",
            )
        if not owner.get("projectV2"):
            return ProviderCheck(
                provider=self.name,
                ok=False,
                message=f"GitHub Project v2 not found or inaccessible: {self.project_number}",
            )

        return ProviderCheck(
            provider=self.name,
            ok=True,
            message=f"GitHub access verified for {owner['repository']['nameWithOwner']} and project {owner['projectV2']['title']}.",
        )

    async def create_requirement(self, requirement: Requirement) -> CreatedItem:
        if error := self._configuration_error():
            raise CreationError(error)

        async with httpx.AsyncClient(timeout=20, transport=self.transport) as client:
            project_id = await self._get_project_id(client)
            payload: dict[str, Any] = {
                "title": requirement.title,
                "body": _build_issue_body(requirement),
                "labels": self._label_names_for(requirement.labels),
            }
            if requirement.milestone:
                payload["milestone"] = self._milestone_number_for(requirement.milestone)

            response = await client.post(
                f"https://api.github.com/repos/{self.owner}/{self.repository}/issues",
                headers=self._rest_headers(),
                json=payload,
            )
            response.raise_for_status()
            issue = response.json()
            item = CreatedItem(
                provider=self.name,
                id=str(issue["number"]),
                url=issue.get("html_url"),
                title=issue.get("title") or requirement.title,
            )
            try:
                await self._add_issue_to_project(client, project_id, issue["node_id"])
            except (httpx.HTTPError, RuntimeError, ValueError, KeyError, TypeError):
                location = f" at {item.url}" if item.url else f" as #{item.id}"
                raise CreationError(
                    f"Issue created{location}, but adding it to GitHub Project v2 failed.", item
                ) from None

        return item

    async def add_dependency(self, item: CreatedItem, prerequisite: CreatedItem) -> None:
        self._require_configuration()
        if any(ref.provider != self.name or not re.fullmatch(r"[1-9][0-9]*", ref.id) for ref in (item, prerequisite)):
            raise DependencyError("GitHub dependencies require two GitHub issue numbers.")

        try:
            async with httpx.AsyncClient(timeout=20, transport=self.transport) as client:
                blocker = await self._get_issue(client, prerequisite.id)
                issue_id = blocker.get("id") if isinstance(blocker, dict) else None
                if type(issue_id) is not int or issue_id < 1:
                    raise DependencyError("GitHub did not return a valid prerequisite issue ID.")
                url = f"https://api.github.com/repos/{self.owner}/{self.repository}/issues/{item.id}/dependencies/blocked_by"
                headers = self._rest_headers()
                if await self._has_dependency(client, url, headers, issue_id):
                    return
                response = await client.post(url, headers=headers, json={"issue_id": issue_id})
                if response.status_code == 422 and await self._has_dependency(client, url, headers, issue_id):
                    return
                response.raise_for_status()
        except httpx.HTTPStatusError as error:
            status = error.response.status_code
            reason = {
                401: "check the workspace token",
                403: "check Issues write access or rate limits",
                404: "check that both issues exist and the token can access them",
                422: "GitHub rejected the dependency",
            }.get(status, "GitHub could not complete the request")
            raise DependencyError(f"GitHub dependency request failed (HTTP {status}): {reason}.") from None
        except httpx.RequestError:
            raise DependencyError("GitHub dependency request failed. Check network access.") from None
        except ValueError:
            raise DependencyError("GitHub returned an invalid dependency response.") from None

    async def _has_dependency(
        self, client: httpx.AsyncClient, url: str, headers: dict[str, str], issue_id: int
    ) -> bool:
        page = 1
        while True:
            response = await client.get(url, headers=headers, params={"page": page, "per_page": 100})
            response.raise_for_status()
            links = response.json()
            if not isinstance(links, list) or any(not isinstance(link, dict) for link in links):
                raise ValueError("Invalid GitHub dependency list")
            if any(link.get("id") == issue_id for link in links):
                return True
            if "next" not in response.links:
                return False
            page += 1

    def _missing_configuration(self, *, require_project: bool) -> list[str]:
        settings = {
            "GITHUB_TOKEN": self.token,
            "providers.github.owner": self.owner,
            "providers.github.repository": self.repository,
        }
        if require_project:
            settings["providers.github.project_number"] = self.project_number
        return [name for name, value in settings.items() if value in (None, "")]

    def _configuration_error(self) -> str | None:
        if missing := self._missing_configuration(require_project=True):
            return f"Missing configuration: {', '.join(missing)}"
        if isinstance(self.project_number, bool) or not isinstance(self.project_number, int) or self.project_number < 1:
            return "providers.github.project_number must be a positive integer."
        return None

    def _require_configuration(self) -> None:
        if error := self._configuration_error():
            raise RuntimeError(error)

    def _safe_message(self, error: object) -> str:
        message = str(error)
        return message.replace(self.token, "[REDACTED]") if self.token else message

    def _label_names_for(self, logical_names: list[str]) -> list[str]:
        if not isinstance(self.labels, dict):
            return []
        return [label for name in logical_names if isinstance(label := self.labels.get(name), str) and label]

    def _milestone_number_for(self, logical_name: str) -> int:
        number = self.milestones.get(logical_name) if isinstance(self.milestones, dict) else None
        if isinstance(number, bool) or not isinstance(number, int) or number < 1:
            raise ValueError(f"GitHub milestone is not configured: {logical_name}")
        return number

    async def _get_project_id(self, client: httpx.AsyncClient) -> str:
        payload = await self._graphql(
            client,
            _PROJECT_QUERY,
            {"owner": self.owner, "project": self.project_number},
        )
        owner = payload.get("data", {}).get("user") or {}
        project = owner.get("projectV2")
        if not project:
            raise RuntimeError(f"GitHub Project v2 not found or inaccessible: {self.project_number}")
        return project["id"]

    async def _add_issue_to_project(self, client: httpx.AsyncClient, project_id: str, issue_id: str) -> None:
        await self._graphql(
            client,
            _ADD_PROJECT_ITEM_MUTATION,
            {"project": project_id, "content": issue_id},
        )

    async def _graphql(self, client: httpx.AsyncClient, query: str, variables: dict[str, Any]) -> dict[str, Any]:
        response = await client.post(
            "https://api.github.com/graphql",
            headers={"Authorization": f"Bearer {self.token}"},
            json={"query": query, "variables": variables},
        )
        response.raise_for_status()
        payload = response.json()
        if errors := payload.get("errors"):
            raise RuntimeError(self._safe_message(errors[0].get("message", "GitHub GraphQL error.")))
        return payload

    async def get_item_status(self, item: CreatedItem) -> ItemStatus:
        self._require_configuration()

        async with httpx.AsyncClient(timeout=20, transport=self.transport) as client:
            issue = await self._get_issue(client, item.id)

        return self._item_status_from_issue(issue, item)

    async def get_item_status_by_id(self, item_id: str) -> ItemStatus:
        if not re.fullmatch(r"[1-9][0-9]*", item_id):
            raise ItemLookupError("Use a positive GitHub issue number.")
        self._require_repository_lookup_configuration()

        try:
            async with httpx.AsyncClient(timeout=20, transport=self.transport) as client:
                issue = await self._get_issue(client, item_id)
            if not isinstance(issue, dict) or str(issue.get("number")) != item_id:
                raise ValueError("Invalid issue number in response")
            if "pull_request" in issue:
                raise ItemLookupError("That GitHub number refers to a pull request. Provide an issue number.")
            if issue.get("state") not in ("open", "closed"):
                raise ValueError("Invalid issue state")
            return self._item_status_from_issue(issue, CreatedItem(provider=self.name, id=item_id, title=""))
        except httpx.HTTPStatusError as error:
            status = error.response.status_code
            raise ItemLookupError(
                f"GitHub issue lookup failed (HTTP {status}). Check the issue number and token access."
            ) from None
        except httpx.RequestError:
            raise ItemLookupError("GitHub issue lookup failed. Check network access.") from None
        except (ValueError, TypeError, AttributeError):
            raise ItemLookupError("GitHub returned an invalid issue response.") from None

    def _require_repository_lookup_configuration(self) -> None:
        if missing := self._missing_configuration(require_project=False):
            raise ItemLookupError(f"Missing configuration: {', '.join(missing)}")
        if any(
            not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_.-]+", value) or value in (".", "..")
            for value in (self.owner, self.repository)
        ):
            raise ItemLookupError("Invalid GitHub repository configuration. Check owner and repository.")

    async def workflow_runs(
        self,
        *,
        branch: str | None = None,
        workflow: str | None = None,
        sha: str | None = None,
        run_id: int | None = None,
    ) -> list[WorkflowRun]:
        self._require_repository_lookup_configuration()
        url = f"https://api.github.com/repos/{self.owner}/{self.repository}/actions"
        params = {}
        if run_id is not None:
            if run_id <= 0 or any(value is not None for value in (branch, workflow, sha)):
                raise ItemLookupError("Provide a positive run ID without filters.")
            url += f"/runs/{run_id}"
        else:
            if workflow is not None:
                if not re.fullmatch(r"[0-9]+|[A-Za-z0-9_.-]+[.]ya?ml", workflow):
                    raise ItemLookupError("Provide a workflow ID or YAML filename.")
                url += f"/workflows/{workflow}"
            url += "/runs"
            params["per_page"] = "30"
            if branch is not None:
                if not branch.strip():
                    raise ItemLookupError("Provide a non-empty branch.")
                params["branch"] = branch
            if sha is not None:
                if not re.fullmatch(r"[a-fA-F0-9]{40}", sha):
                    raise ItemLookupError("Provide a full commit SHA.")
                params["head_sha"] = sha

        try:
            async with httpx.AsyncClient(timeout=20, transport=self.transport) as client:
                response = await client.get(url, headers=self._rest_headers(), params=params)
                response.raise_for_status()
                data = response.json()
            runs = [data] if run_id is not None else data["workflow_runs"]
            if not isinstance(runs, list):
                raise ValueError
            return [
                WorkflowRun.model_validate(
                    {
                        "id": run["id"],
                        "workflow": run["name"],
                        "branch": run["head_branch"],
                        "head_sha": run["head_sha"],
                        "url": run["html_url"],
                        "status": run["status"],
                        "conclusion": run["conclusion"],
                    },
                    strict=True,
                )
                for run in runs
            ]
        except httpx.HTTPStatusError as error:
            status = error.response.status_code
            raise ItemLookupError(
                f"GitHub workflow lookup failed (HTTP {status}). Check repository, workflow or run ID and Actions read access."
            ) from None
        except httpx.RequestError:
            raise ItemLookupError("GitHub workflow lookup failed. Check network access.") from None
        except (ValueError, KeyError, TypeError):
            raise ItemLookupError("GitHub returned invalid workflow run data.") from None

    async def list_open_pull_requests(self, head: str, base: str | None = None) -> list[PullRequestSummary]:
        if not head.strip() or (base is not None and not base.strip()):
            raise ItemLookupError("Provide non-empty pull request branch names.")
        self._require_repository_lookup_configuration()
        url = f"https://api.github.com/repos/{self.owner}/{self.repository}/pulls"
        params = {"state": "open", "head": f"{self.owner}:{head}", "per_page": "100"}
        if base is not None:
            params["base"] = base
        pulls = []
        page = 1
        try:
            async with httpx.AsyncClient(timeout=20, transport=self.transport) as client:
                while True:
                    response = await client.get(url, headers=self._rest_headers(), params={**params, "page": page})
                    response.raise_for_status()
                    data = response.json()
                    if not isinstance(data, list):
                        raise ValueError("Invalid pull request list")
                    pulls.extend(
                        PullRequestSummary.model_validate(
                            {
                                "number": pull["number"],
                                "url": pull["html_url"],
                                "head_ref": pull["head"]["ref"],
                                "base_ref": pull["base"]["ref"],
                                "draft": pull.get("draft", False),
                            },
                            strict=True,
                        )
                        for pull in data
                    )
                    if "next" not in response.links:
                        return pulls
                    page += 1
        except httpx.HTTPStatusError as error:
            status = error.response.status_code
            raise ItemLookupError(
                f"GitHub pull request lookup failed (HTTP {status}). Check repository and token access."
            ) from None
        except httpx.RequestError:
            raise ItemLookupError("GitHub pull request lookup failed. Check network access.") from None
        except (ValueError, KeyError, TypeError):
            raise ItemLookupError("GitHub returned invalid pull request data.") from None

    async def create_pull_request(
        self,
        head: str,
        base: str,
        title: str,
        body: str,
        *,
        draft: bool = False,
        execute: bool = False,
    ) -> PullRequestDraft | PullRequestSummary:
        if not all(value.strip() for value in (head, base, title)):
            raise ItemLookupError("Provide non-empty head and base branches and a pull request title.")
        self._require_repository_lookup_configuration()
        repository = f"{self.owner}/{self.repository}"
        if not execute:
            return PullRequestDraft(
                repository=repository, head_ref=head, base_ref=base, title=title, body=body, draft=draft
            )

        def resolve_existing(pull: PullRequestSummary) -> PullRequestSummary:
            if draft and not pull.draft:
                raise ItemLookupError(f"Pull request #{pull.number} already exists and is ready for review.")
            return pull

        matches = await self.list_open_pull_requests(head, base)
        if matches:
            return resolve_existing(matches[0])
        payload: dict[str, Any] = {"head": head, "base": base, "title": title, "body": body}
        if draft:
            payload["draft"] = True
        try:
            async with httpx.AsyncClient(timeout=20, transport=self.transport) as client:
                response = await client.post(
                    f"https://api.github.com/repos/{repository}/pulls",
                    headers=self._rest_headers(),
                    json=payload,
                )
                response.raise_for_status()
                pull = response.json()
                return PullRequestSummary.model_validate(
                    {
                        "number": pull["number"],
                        "url": pull["html_url"],
                        "head_ref": pull["head"]["ref"],
                        "base_ref": pull["base"]["ref"],
                    },
                    strict=True,
                )
        except httpx.HTTPStatusError as error:
            if error.response.status_code == 422:
                # GitHub can reject creation if another run opened the PR after our lookup.
                matches = await self.list_open_pull_requests(head, base)
                if matches:
                    return resolve_existing(matches[0])
            raise ItemLookupError(
                f"GitHub pull request creation failed (HTTP {error.response.status_code}). "
                "Check branch names and token access."
            ) from None
        except httpx.RequestError:
            raise ItemLookupError("GitHub pull request creation failed. Check network access.") from None
        except (ValueError, KeyError, TypeError):
            raise ItemLookupError("GitHub returned invalid pull request data.") from None

    async def get_pull_request_context(self, number: str) -> PullRequestContext:
        if not re.fullmatch(r"[1-9][0-9]*", number):
            raise ItemLookupError("Use a positive GitHub pull request number.")
        self._require_repository_lookup_configuration()
        repo_url = f"https://api.github.com/repos/{self.owner}/{self.repository}"
        headers = self._rest_headers()
        step = "pull request"
        try:
            async with httpx.AsyncClient(timeout=20, transport=self.transport) as client:
                response = await client.get(f"{repo_url}/pulls/{number}", headers=headers)
                response.raise_for_status()
                pull = response.json()
                context = PullRequestContext.model_validate(
                    {
                        "number": pull["number"],
                        "url": pull["html_url"],
                        "state": pull["state"],
                        "draft": pull["draft"],
                        "merged": pull["merged"],
                        "base_ref": pull["base"]["ref"],
                        "head_ref": pull["head"]["ref"],
                        "head_sha": pull["head"]["sha"],
                    },
                    strict=True,
                )
                if str(context.number) != number or not re.fullmatch(r"[0-9a-f]{40}", context.head_sha):
                    raise ValueError("Invalid pull request identity")

                step = "check runs"
                url = f"{repo_url}/commits/{context.head_sha}/check-runs"
                page = 1
                while True:
                    response = await client.get(url, headers=headers, params={"page": page, "per_page": 100})
                    response.raise_for_status()
                    runs = response.json()["check_runs"]
                    if not isinstance(runs, list):
                        raise ValueError("Invalid check runs list")
                    context.checks.extend(PullRequestCheck.model_validate(run, strict=True) for run in runs)
                    if "next" not in response.links:
                        return context
                    page += 1
        except httpx.HTTPStatusError as error:
            status = error.response.status_code
            raise ItemLookupError(
                f"GitHub {step} lookup failed (HTTP {status}). Check repository and token access."
            ) from None
        except httpx.RequestError:
            raise ItemLookupError(f"GitHub {step} lookup failed. Check network access.") from None
        except (ValueError, KeyError, TypeError):
            raise ItemLookupError(f"GitHub returned invalid {step} data.") from None

    async def compare_task_update(self, item: CreatedItem, requirement: Requirement) -> TaskUpdateComparison:
        if error := self._configuration_error():
            raise ItemLookupError(error)
        if not re.fullmatch(r"[1-9][0-9]*", item.id):
            raise ItemLookupError("The saved GitHub issue number is invalid. Check the saved item mapping.")

        try:
            async with httpx.AsyncClient(timeout=20, transport=self.transport) as client:
                issue = await self._get_issue(client, item.id)
        except httpx.HTTPStatusError as error:
            code = error.response.status_code
            raise ItemLookupError(
                f"GitHub issue #{item.id} lookup failed (HTTP {code}). Check issue and token access."
            ) from None
        except httpx.RequestError:
            raise ItemLookupError(f"GitHub issue #{item.id} lookup failed. Check network access.") from None
        except ValueError:
            raise ItemLookupError("GitHub returned invalid issue data.") from None

        if (
            not isinstance(issue, dict)
            or str(issue.get("number")) != item.id
            or "pull_request" in issue
            or issue.get("state") not in ("open", "closed")
            or (issue.get("body") is not None and not isinstance(issue["body"], str))
        ):
            raise ItemLookupError(f"GitHub did not return the expected issue #{item.id}. Check the saved item mapping.")
        body = issue.get("body") or ""
        projected_body = _sync_tasks_in_issue_body(body, requirement)
        try:
            return TaskUpdateComparison(
                repository=f"{self.owner}/{self.repository}",
                project_number=self.project_number,
                current=self._item_status_from_issue(issue, item),
                projected=self._item_status_from_issue({**issue, "body": projected_body}, item),
                changed=projected_body != body,
            )
        except ValueError:
            raise ItemLookupError("GitHub returned invalid issue data.") from None

    async def update_requirement_tasks(self, item: CreatedItem, requirement: Requirement) -> ItemStatus:
        self._require_configuration()

        async with httpx.AsyncClient(timeout=20, transport=self.transport) as client:
            issue = await self._get_issue(client, item.id)
            body = issue.get("body") or ""
            updated_body = _sync_tasks_in_issue_body(body, requirement)
            if updated_body != body:
                issue = await self._update_issue_body(client, item.id, updated_body)

        return self._item_status_from_issue(issue, item)

    async def complete_task(self, item: CreatedItem, task_ref: str) -> ItemStatus:
        self._require_configuration()

        async with httpx.AsyncClient(timeout=20, transport=self.transport) as client:
            issue = await self._get_issue(client, item.id)
            body = issue.get("body") or ""
            updated_body = _complete_task_in_issue_body(body, task_ref)
            if updated_body != body:
                issue = await self._update_issue_body(client, item.id, updated_body)

        return self._item_status_from_issue(issue, item)

    async def close_item(
        self,
        item_id: str,
        reason: str,
        *,
        comment: str | None = None,
        execute: bool = False,
    ) -> ItemClosure:
        if reason not in ("completed", "not_planned"):
            raise ItemLookupError("Use completed or not_planned as the closure reason.")
        if comment is not None and not comment.strip():
            raise ItemLookupError("Comment text cannot be empty.")
        item = await self.get_item_status_by_id(item_id)
        if item.closed or not execute:
            return ItemClosure(
                item=item, action="already_closed" if item.closed else "preview", reason=reason, comment=comment
            )

        url = f"https://api.github.com/repos/{self.owner}/{self.repository}/issues/{item_id}"
        async with httpx.AsyncClient(timeout=20, transport=self.transport) as client:
            try:
                response = await client.patch(
                    url, headers=self._rest_headers(), json={"state": "closed", "state_reason": reason}
                )
                response.raise_for_status()
                issue = response.json()
                if (
                    not isinstance(issue, dict)
                    or str(issue.get("number")) != item_id
                    or issue.get("state") != "closed"
                    or issue.get("state_reason") != reason
                ):
                    raise ValueError
            except (httpx.HTTPError, ValueError):
                raise ItemLookupError(
                    "Could not confirm GitHub issue closure. Check issue state and Issues write access."
                ) from None

            if comment is not None:
                try:
                    await self._comment_issue(client, item_id, comment)
                except httpx.HTTPError:
                    raise ItemLookupError(
                        "Issue closed. Could not confirm comment delivery. Check the issue before commenting again."
                    ) from None
        return ItemClosure(
            item=item.model_copy(update={"closed": True}), action="closed", reason=reason, comment=comment
        )

    async def comment_item(self, item: CreatedItem, text: str) -> ItemStatus:
        self._require_configuration()
        if not text.strip():
            raise ValueError("Comment text cannot be empty.")

        async with httpx.AsyncClient(timeout=20, transport=self.transport) as client:
            await self._comment_issue(client, item.id, text)

        return await self.get_item_status(item)

    async def move_item(self, item: CreatedItem, status_ref: str) -> ItemStatus:
        self._require_configuration()
        if not isinstance(self.status, dict) or not self.status.get("field"):
            raise RuntimeError("Missing configuration: providers.github.status.field")

        async with httpx.AsyncClient(timeout=20, transport=self.transport) as client:
            context = await self._get_status_context(client, item, status_ref)
            await self._graphql(
                client,
                _UPDATE_STATUS_MUTATION,
                {
                    "project": context["project_id"],
                    "item": context["item_id"],
                    "field": context["field_id"],
                    "option": context["option_id"],
                },
            )

        return await self.get_item_status(item)

    async def claim_item(self, item: CreatedItem, assignee_ref: str = "@me") -> ItemStatus:
        self._require_configuration()

        async with httpx.AsyncClient(timeout=20, transport=self.transport) as client:
            assignee = assignee_ref.removeprefix("@")
            if assignee_ref.casefold() == "@me":
                response = await client.get("https://api.github.com/user", headers=self._rest_headers())
                response.raise_for_status()
                assignee = response.json()["login"]
            response = await client.post(
                f"https://api.github.com/repos/{self.owner}/{self.repository}/issues/{item.id}/assignees",
                headers=self._rest_headers(),
                json={"assignees": [assignee]},
            )
            response.raise_for_status()

        return await self.get_item_status(item)

    async def discover_items(
        self,
        label_ref: str | None = None,
        assignee_ref: str | None = None,
        status_ref: str | None = None,
    ) -> list[CreatedItem]:
        self._require_configuration()
        if status_ref and (not isinstance(self.status, dict) or not self.status.get("field")):
            raise RuntimeError("Missing configuration: providers.github.status.field")

        discovered: list[CreatedItem] = []
        cursor: str | None = None
        async with httpx.AsyncClient(timeout=20, transport=self.transport) as client:
            while True:
                payload = await self._graphql(
                    client,
                    _PROJECT_ITEMS_QUERY,
                    {"owner": self.owner, "project": self.project_number, "cursor": cursor},
                )
                project = (payload.get("data", {}).get("user") or {}).get("projectV2") or {}
                viewer_login = payload.get("data", {}).get("viewer", {}).get("login", "")
                items = project.get("items")
                if not items:
                    raise ValueError(f"GitHub Project v2 not found: {self.project_number}")

                for node in items.get("nodes", []):
                    node = node or {}
                    issue = node.get("content") or {}
                    if self._is_discoverable_issue(node, label_ref, assignee_ref, status_ref, viewer_login):
                        discovered.append(
                            CreatedItem(
                                provider=self.name,
                                id=str(issue["number"]),
                                url=issue.get("url"),
                                title=issue["title"],
                            )
                        )

                page_info = items.get("pageInfo", {})
                if not page_info.get("hasNextPage"):
                    break
                cursor = page_info.get("endCursor")

        return discovered

    def _is_discoverable_issue(
        self,
        item: dict[str, Any],
        label_ref: str | None,
        assignee_ref: str | None,
        status_ref: str | None,
        viewer_login: str,
    ) -> bool:
        issue = item.get("content") or {}
        if issue.get("state") != "OPEN":
            return False
        repository = issue.get("repository", {}).get("nameWithOwner", "")
        if repository.casefold() != f"{self.owner}/{self.repository}".casefold():
            return False
        if label_ref:
            configured_name = self.labels.get(label_ref) if isinstance(self.labels, dict) else None
            expected = configured_name or label_ref
            if not any(
                label.get("id") == expected or label.get("name", "").casefold() == expected.casefold()
                for label in issue.get("labels", {}).get("nodes", [])
            ):
                return False
        if assignee_ref:
            expected = viewer_login if assignee_ref.casefold() == "@me" else assignee_ref.removeprefix("@")
            if not any(
                assignee.get("id") == expected or assignee.get("login", "").casefold() == expected.casefold()
                for assignee in issue.get("assignees", {}).get("nodes", [])
            ):
                return False
        if status_ref:
            field_name = str(self.status["field"])
            values = self.status.get("values", {})
            expected = values.get(status_ref, status_ref) if isinstance(values, dict) else status_ref
            if not any(
                value.get("name", "").casefold() == expected.casefold()
                and value.get("field", {}).get("name", "").casefold() == field_name.casefold()
                for value in item.get("fieldValues", {}).get("nodes", [])
                if value
            ):
                return False
        return True

    async def _get_issue(self, client: httpx.AsyncClient, issue_number: str) -> dict[str, Any]:
        response = await client.get(
            f"https://api.github.com/repos/{self.owner}/{self.repository}/issues/{issue_number}",
            headers=self._rest_headers(),
        )
        response.raise_for_status()
        return response.json()

    async def _get_status_context(
        self,
        client: httpx.AsyncClient,
        item: CreatedItem,
        status_ref: str,
    ) -> dict[str, str]:
        payload = await self._graphql(
            client,
            _STATUS_CONTEXT_QUERY,
            {
                "owner": self.owner,
                "repository": self.repository,
                "project": self.project_number,
                "issue": int(item.id),
            },
        )
        project = (payload.get("data", {}).get("user") or {}).get("projectV2") or {}
        project_id = project.get("id")
        if not project_id:
            raise ValueError(f"GitHub Project v2 not found: {self.project_number}")

        field_name = str(self.status["field"])
        fields = [field for field in project.get("fields", {}).get("nodes", []) if field]
        field = next((field for field in fields if field.get("name", "").casefold() == field_name.casefold()), None)
        if not field:
            raise ValueError(f"GitHub Project status field not found: {field_name}")

        values = self.status.get("values", {})
        option_name = values.get(status_ref, status_ref) if isinstance(values, dict) else status_ref
        option = next(
            (
                option
                for option in field.get("options", [])
                if option.get("name", "").casefold() == option_name.casefold()
            ),
            None,
        )
        if not option:
            raise ValueError(f"GitHub Project status option not found: {option_name}")

        issue = (payload.get("data", {}).get("repository") or {}).get("issue") or {}
        project_items = issue.get("projectItems", {}).get("nodes", [])
        project_item = next(
            (project_item for project_item in project_items if project_item.get("project", {}).get("id") == project_id),
            None,
        )
        if not project_item:
            raise ValueError(f"Issue is not attached to GitHub Project v2: {item.id}")

        return {
            "project_id": project_id,
            "item_id": project_item["id"],
            "field_id": field["id"],
            "option_id": option["id"],
        }

    async def _update_issue_body(
        self,
        client: httpx.AsyncClient,
        issue_number: str,
        body: str,
    ) -> dict[str, Any]:
        response = await client.patch(
            f"https://api.github.com/repos/{self.owner}/{self.repository}/issues/{issue_number}",
            headers=self._rest_headers(),
            json={"body": body},
        )
        response.raise_for_status()
        return response.json()

    async def _comment_issue(self, client: httpx.AsyncClient, issue_number: str, text: str) -> None:
        response = await client.post(
            f"https://api.github.com/repos/{self.owner}/{self.repository}/issues/{issue_number}/comments",
            headers=self._rest_headers(),
            json={"body": text},
        )
        response.raise_for_status()

    def _item_status_from_issue(self, issue: dict[str, Any], item: CreatedItem) -> ItemStatus:
        return ItemStatus(
            provider=self.name,
            id=str(issue["number"]),
            url=issue.get("html_url") or item.url,
            title=issue.get("title") or item.title,
            closed=issue.get("state") == "closed",
            tasks=_task_statuses_from_issue_body(issue.get("body") or ""),
        )

    def _rest_headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }


def _build_issue_body(requirement: Requirement) -> str:
    if not requirement.tasks:
        return requirement.description
    tasks = [f"- [{'x' if task.done else ' '}] {task_text(task)}" for task in requirement.tasks]
    return _append_tasks(requirement.description, tasks)


def _append_tasks(body: str, tasks: list[str]) -> str:
    _, unclosed = fenced_lines(body.splitlines())
    if unclosed:
        body += ("" if body.endswith("\n") else "\n") + unclosed
    return (body + "\n\n" if body else "") + "## Tasks\n\n" + "\n".join(tasks)


def _task_statuses_from_issue_body(body: str) -> list[TaskStatus]:
    return [
        TaskStatus(id=logical_id or task_id, title=title, done=done)
        for task_id, text, done, _ in _task_entries(body)
        for logical_id, title in [split_task_title(text)]
    ]


def _task_entries(body: str) -> list[tuple[str, str, bool, int]]:
    tasks: list[tuple[str, str, bool, int]] = []
    in_tasks = False
    lines = body.splitlines()
    fenced, _ = fenced_lines(lines)
    for line_index, line in enumerate(lines):
        if line_index in fenced:
            continue
        if line.strip() == "## Tasks":
            in_tasks = True
            continue
        if in_tasks and line.startswith("## "):
            break
        if in_tasks and (match := _TASK_PATTERN.fullmatch(line)):
            tasks.append(
                (
                    f"task-{len(tasks) + 1}",
                    match.group(2).strip(),
                    match.group(1).casefold() == "x",
                    line_index,
                )
            )
    return tasks


def _complete_task_in_issue_body(body: str, task_ref: str) -> str:
    tasks = _task_entries(body)
    logical = [task for task in tasks if split_task_title(task[1])[0] == task_ref]
    exact_matches = logical or [
        task for task in tasks if task[0] == task_ref or split_task_title(task[1])[1].casefold() == task_ref.casefold()
    ]
    if len(exact_matches) > 1:
        raise ValueError(f"Multiple tasks matched exactly: {task_ref}")

    matches = exact_matches or [
        task for task in tasks if task_ref.casefold() in split_task_title(task[1])[1].casefold()
    ]
    if len(matches) > 1:
        raise ValueError(f"Multiple tasks matched '{task_ref}': {', '.join(task[1] for task in matches)}")
    if not matches:
        raise ValueError(f"Task not found: {task_ref}")

    _, _, done, line_index = matches[0]
    if done:
        return body

    lines = body.splitlines(keepends=True)
    lines[line_index] = lines[line_index].replace("- [ ]", "- [x]", 1)
    return "".join(lines)


def _sync_tasks_in_issue_body(body: str, requirement: Requirement) -> str:
    completed = task_completion(requirement.tasks, [(text, done) for _, text, done, _ in _task_entries(body)])
    task_lines = [
        f"- [{'x' if done else ' '}] {task_text(task)}"
        for task, done in zip(requirement.tasks, completed, strict=False)
    ]
    lines = body.splitlines(keepends=True)
    fenced, _ = fenced_lines(lines)
    start = next((i for i, line in enumerate(lines) if i not in fenced and line.strip() == "## Tasks"), None)
    if start is None:
        if not task_lines:
            return body
        return _append_tasks(body, task_lines) + ("\n" if body.endswith("\n") else "")

    end = next((i for i in range(start + 1, len(lines)) if i not in fenced and lines[i].startswith("## ")), len(lines))
    examples = "".join(lines[i] for i in range(start + 1, end) if i in fenced)
    suffix = examples + "".join(lines[end:])
    prefix = "".join(lines[:start])
    if not task_lines:
        if suffix:
            return prefix + suffix
        trimmed = prefix.rstrip("\r\n")
        if not trimmed:
            return ""
        line_count = len(trimmed.splitlines())
        if line_count - 1 in fenced:
            return "".join(lines[:line_count])
        return trimmed + ("\n" if body.endswith("\n") else "")

    section = "## Tasks\n\n" + "\n".join(task_lines)
    separator = "\n\n" if suffix else ("\n" if body.endswith("\n") else "")
    return prefix + section + separator + suffix
