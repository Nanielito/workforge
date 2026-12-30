from typing import Any
from urllib.parse import urlparse

import httpx

from workforge.core.tasks import split_task_title, task_completion, task_text
from workforge.models import CreatedItem, ItemStatus, ProviderCheck, Requirement, TaskStatus
from workforge.providers.base import CreationError, DependencyError, PlanningProvider


class JiraProvider(PlanningProvider):
    name = "jira"
    supports_dependencies = True

    def __init__(
        self,
        config: dict[str, Any],
        env: dict[str, str],
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self.site_url = config.get("site_url", "").rstrip("/")
        self.project_key = config.get("project_key", "")
        self.issue_type = config.get("issue_type", "")
        self.labels = config.get("labels", {})
        self.versions = config.get("versions", {})
        self.status = config.get("status", {})
        self.dependency_link_type = config.get("dependency_link_type", "Blocks")
        self.dependency_blocked_by = config.get("dependency_blocked_by", "is blocked by")
        self.email = env.get("JIRA_EMAIL", "")
        self.api_token = env.get("JIRA_API_TOKEN", "")
        self.transport = transport

    async def check(self) -> ProviderCheck:
        if config_error := self._configuration_error():
            return ProviderCheck(provider=self.name, ok=False, message=config_error)

        try:
            async with httpx.AsyncClient(
                base_url=self.site_url,
                auth=(self.email, self.api_token),
                timeout=20,
                transport=self.transport,
            ) as client:
                user_response = await client.get("/rest/api/3/myself")
                user_response.raise_for_status()
                project_response = await client.get(f"/rest/api/3/project/{self.project_key}")
                project_response.raise_for_status()
                user = user_response.json()
                project = project_response.json()
        except (httpx.HTTPError, ValueError) as error:
            return ProviderCheck(
                provider=self.name, ok=False, message=f"Jira request failed: {self._safe_message(error)}"
            )

        return ProviderCheck(
            provider=self.name,
            ok=True,
            message=f"Jira access verified for {user.get('displayName', self.email)} and project {project.get('key', self.project_key)}.",
        )

    def _configuration_error(self) -> str | None:
        missing = [
            name
            for name, value in {
                "JIRA_EMAIL": self.email,
                "JIRA_API_TOKEN": self.api_token,
                "providers.jira.site_url": self.site_url,
                "providers.jira.project_key": self.project_key,
                "providers.jira.issue_type": self.issue_type,
            }.items()
            if not value
        ]
        if missing:
            return f"Missing configuration: {', '.join(missing)}"

        parsed_url = urlparse(self.site_url)
        if parsed_url.scheme != "https" or not parsed_url.netloc:
            return "providers.jira.site_url must be an HTTPS URL."
        return None

    def _safe_message(self, error: object) -> str:
        message = str(error)
        if isinstance(error, httpx.HTTPStatusError):
            try:
                payload = error.response.json()
                details = [*payload.get("errorMessages", []), *payload.get("errors", {}).values()]
                if details:
                    message += f": {'; '.join(str(detail) for detail in details)}"
            except (ValueError, AttributeError):
                pass
        for secret in (self.api_token, self.email):
            if secret:
                message = message.replace(secret, "[REDACTED]")
        return message

    async def create_requirement(self, requirement: Requirement) -> CreatedItem:
        if config_error := self._configuration_error():
            raise CreationError(config_error)

        fields: dict[str, Any] = {
            "project": {"key": self.project_key},
            "issuetype": {"name": self.issue_type},
            "summary": requirement.title,
            "description": _adf_document(requirement),
            "labels": self._label_names_for(requirement.labels),
        }
        if requirement.milestone:
            fields["fixVersions"] = [{"id": self._version_id_for(requirement.milestone)}]

        try:
            async with httpx.AsyncClient(
                base_url=self.site_url,
                auth=(self.email, self.api_token),
                timeout=20,
                transport=self.transport,
            ) as client:
                response = await client.post("/rest/api/3/issue", json={"fields": fields})
                response.raise_for_status()
                issue = response.json()
        except (httpx.HTTPError, ValueError) as error:
            raise RuntimeError(f"Jira request failed: {self._safe_message(error)}") from error

        return CreatedItem(
            provider=self.name,
            id=issue["key"],
            url=f"{self.site_url}/browse/{issue['key']}",
            title=requirement.title,
        )

    async def add_dependency(self, item: CreatedItem, prerequisite: CreatedItem) -> None:
        if config_error := self._configuration_error():
            raise DependencyError(config_error)
        if any(ref.provider != self.name or not ref.id.strip() for ref in (item, prerequisite)):
            raise DependencyError("Jira dependencies require two Jira issue keys.")
        name, label = self.dependency_link_type, self.dependency_blocked_by
        if any(not isinstance(value, str) or not value.strip() for value in (name, label)):
            raise DependencyError("Jira dependency link type and blocked-by label must be nonempty strings.")

        try:
            async with httpx.AsyncClient(
                base_url=self.site_url,
                auth=(self.email, self.api_token),
                timeout=20,
                transport=self.transport,
            ) as client:
                response = await client.get("/rest/api/3/issueLinkType")
                response.raise_for_status()
                link_type = next(
                    (entry for entry in response.json()["issueLinkTypes"] if entry["name"] == name),
                    None,
                )
                if link_type is None:
                    raise DependencyError("Jira dependency link type was not found. Check dependency_link_type.")
                inward = link_type.get("inward") == label
                outward = link_type.get("outward") == label
                if inward == outward:
                    raise DependencyError("Jira requires a unique blocked-by label. Check dependency_blocked_by.")
                response = await client.post(
                    "/rest/api/3/issueLink",
                    json={
                        "type": {"name": name},
                        "inwardIssue": {"key": prerequisite.id if inward else item.id},
                        "outwardIssue": {"key": item.id if inward else prerequisite.id},
                    },
                )
                response.raise_for_status()
        except httpx.HTTPStatusError as error:
            status = error.response.status_code
            reason = {
                400: "check issue linking and the configured link type",
                401: "check the workspace credentials",
                403: "check Browse Projects and Link Issues permissions",
                404: "check that issue linking is enabled and both issues are accessible",
            }.get(status, "Jira could not complete the request")
            raise DependencyError(f"Jira dependency request failed (HTTP {status}): {reason}.") from None
        except httpx.RequestError:
            raise DependencyError("Jira dependency request failed. Check network access.") from None
        except (ValueError, KeyError, TypeError):
            raise DependencyError("Jira returned an invalid issue link type response.") from None

    def _label_names_for(self, logical_names: list[str]) -> list[str]:
        if not isinstance(self.labels, dict):
            return []
        return [label for name in logical_names if isinstance(label := self.labels.get(name), str) and label]

    def _version_id_for(self, logical_name: str) -> str:
        version_id = self.versions.get(logical_name) if isinstance(self.versions, dict) else None
        if isinstance(version_id, bool) or not isinstance(version_id, (str, int)) or not str(version_id):
            raise ValueError(f"Jira version is not configured: {logical_name}")
        return str(version_id)

    async def get_item_status(self, item: CreatedItem) -> ItemStatus:
        if config_error := self._configuration_error():
            raise RuntimeError(config_error)

        try:
            async with httpx.AsyncClient(
                base_url=self.site_url,
                auth=(self.email, self.api_token),
                timeout=20,
                transport=self.transport,
            ) as client:
                issue = await self._get_issue(client, item.id)
        except (httpx.HTTPError, ValueError) as error:
            raise RuntimeError(f"Jira request failed: {self._safe_message(error)}") from error

        return self._item_status_from_issue(issue, item)

    async def update_requirement_tasks(self, item: CreatedItem, requirement: Requirement) -> ItemStatus:
        if config_error := self._configuration_error():
            raise RuntimeError(config_error)

        try:
            async with httpx.AsyncClient(
                base_url=self.site_url,
                auth=(self.email, self.api_token),
                timeout=20,
                transport=self.transport,
            ) as client:
                issue = await self._get_issue(client, item.id)
                description = issue.get("fields", {}).get("description") or _empty_adf_document()
                updated = _sync_adf_tasks(description, requirement)
                if updated != description:
                    response = await client.put(
                        f"/rest/api/3/issue/{item.id}", json={"fields": {"description": updated}}
                    )
                    response.raise_for_status()
                    issue["fields"]["description"] = updated
        except (httpx.HTTPError, ValueError) as error:
            raise RuntimeError(f"Jira request failed: {self._safe_message(error)}") from error

        return self._item_status_from_issue(issue, item)

    async def complete_task(self, item: CreatedItem, task_ref: str) -> ItemStatus:
        if config_error := self._configuration_error():
            raise RuntimeError(config_error)

        try:
            async with httpx.AsyncClient(
                base_url=self.site_url,
                auth=(self.email, self.api_token),
                timeout=20,
                transport=self.transport,
            ) as client:
                issue = await self._get_issue(client, item.id)
                description = issue.get("fields", {}).get("description") or _empty_adf_document()
                task = _find_adf_task(description, task_ref)
                if task.get("attrs", {}).get("state") != "DONE":
                    task.setdefault("attrs", {})["state"] = "DONE"
                    response = await client.put(
                        f"/rest/api/3/issue/{item.id}", json={"fields": {"description": description}}
                    )
                    response.raise_for_status()
        except (httpx.HTTPError, ValueError) as error:
            raise RuntimeError(f"Jira request failed: {self._safe_message(error)}") from error

        return self._item_status_from_issue(issue, item)

    async def _get_issue(self, client: httpx.AsyncClient, issue_id: str) -> dict[str, Any]:
        response = await client.get(
            f"/rest/api/3/issue/{issue_id}",
            params={"fields": "summary,status,description"},
        )
        response.raise_for_status()
        issue = response.json()
        if not isinstance(issue, dict) or not isinstance(issue.get("fields"), dict):
            raise ValueError("Invalid Jira issue response")
        return issue

    def _item_status_from_issue(self, issue: dict[str, Any], item: CreatedItem) -> ItemStatus:
        fields = issue.get("fields", {})
        status_category = fields.get("status", {}).get("statusCategory", {}).get("key")
        return ItemStatus(
            provider=self.name,
            id=issue.get("key", item.id),
            url=f"{self.site_url}/browse/{issue.get('key', item.id)}",
            title=fields.get("summary") or item.title,
            closed=status_category == "done",
            tasks=_task_statuses_from_adf(fields.get("description")),
        )

    async def comment_item(self, item: CreatedItem, text: str) -> ItemStatus:
        if config_error := self._configuration_error():
            raise RuntimeError(config_error)
        if not text.strip():
            raise ValueError("Comment text cannot be empty.")

        try:
            async with httpx.AsyncClient(
                base_url=self.site_url,
                auth=(self.email, self.api_token),
                timeout=20,
                transport=self.transport,
            ) as client:
                response = await client.post(
                    f"/rest/api/3/issue/{item.id}/comment",
                    json={"body": _paragraph_adf(text)},
                )
                response.raise_for_status()
        except httpx.HTTPError as error:
            raise RuntimeError(f"Jira request failed: {self._safe_message(error)}") from error

        return await self.get_item_status(item)

    async def move_item(self, item: CreatedItem, status_ref: str) -> ItemStatus:
        if config_error := self._configuration_error():
            raise RuntimeError(config_error)

        try:
            async with httpx.AsyncClient(
                base_url=self.site_url,
                auth=(self.email, self.api_token),
                timeout=20,
                transport=self.transport,
            ) as client:
                response = await client.get(f"/rest/api/3/issue/{item.id}/transitions")
                response.raise_for_status()
                transitions = response.json().get("transitions", [])
                transition = self._resolve_transition(transitions, status_ref)
                response = await client.post(
                    f"/rest/api/3/issue/{item.id}/transitions",
                    json={"transition": {"id": transition["id"]}},
                )
                response.raise_for_status()
        except httpx.HTTPError as error:
            raise RuntimeError(f"Jira request failed: {self._safe_message(error)}") from error

        return await self.get_item_status(item)

    async def claim_item(self, item: CreatedItem, assignee_ref: str = "@me") -> ItemStatus:
        if config_error := self._configuration_error():
            raise RuntimeError(config_error)

        try:
            async with httpx.AsyncClient(
                base_url=self.site_url,
                auth=(self.email, self.api_token),
                timeout=20,
                transport=self.transport,
            ) as client:
                account_id = assignee_ref
                if assignee_ref.casefold() == "@me":
                    response = await client.get("/rest/api/3/myself")
                    response.raise_for_status()
                    account_id = response.json()["accountId"]
                response = await client.put(
                    f"/rest/api/3/issue/{item.id}/assignee",
                    json={"accountId": account_id},
                )
                response.raise_for_status()
        except (httpx.HTTPError, ValueError, KeyError) as error:
            raise RuntimeError(f"Jira request failed: {self._safe_message(error)}") from error

        return await self.get_item_status(item)

    def _resolve_transition(self, transitions: list[dict[str, Any]], status_ref: str) -> dict[str, Any]:
        values = self.status.get("values", {}) if isinstance(self.status, dict) else {}
        target = values.get(status_ref, status_ref) if isinstance(values, dict) else status_ref
        matches = [
            transition
            for transition in transitions
            if transition.get("id") == target
            or transition.get("name", "").casefold() == str(target).casefold()
            or transition.get("to", {}).get("name", "").casefold() == str(target).casefold()
        ]
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            raise ValueError(f"Multiple Jira transitions matched: {status_ref}")
        available = ", ".join(
            f"{transition.get('id')} ({transition.get('name')} → {transition.get('to', {}).get('name')})"
            for transition in transitions
        )
        raise ValueError(f"Jira transition not available for '{status_ref}'. Available: {available or 'none'}")

    async def discover_items(
        self,
        label_ref: str | None = None,
        assignee_ref: str | None = None,
        status_ref: str | None = None,
    ) -> list[CreatedItem]:
        if config_error := self._configuration_error():
            raise RuntimeError(config_error)

        jql = self._discovery_jql(label_ref, assignee_ref, status_ref)
        discovered: list[CreatedItem] = []
        next_page_token: str | None = None
        try:
            async with httpx.AsyncClient(
                base_url=self.site_url,
                auth=(self.email, self.api_token),
                timeout=20,
                transport=self.transport,
            ) as client:
                while True:
                    body: dict[str, Any] = {"jql": jql, "fields": ["summary"], "maxResults": 100}
                    if next_page_token:
                        body["nextPageToken"] = next_page_token
                    response = await client.post("/rest/api/3/search/jql", json=body)
                    response.raise_for_status()
                    page = response.json()
                    if not isinstance(page, dict) or not isinstance(page.get("issues"), list):
                        raise ValueError("Invalid Jira discovery page")
                    for issue in page["issues"]:
                        key = issue.get("key") if isinstance(issue, dict) else None
                        if not isinstance(key, str) or not key.strip():
                            raise ValueError("Invalid Jira issue key")
                        fields = issue.get("fields", {})
                        if not isinstance(fields, dict):
                            raise ValueError("Invalid Jira issue fields")
                        summary = fields.get("summary")
                        if summary is not None and not isinstance(summary, str):
                            raise ValueError("Invalid Jira issue summary")
                        discovered.append(
                            CreatedItem(
                                provider=self.name, id=key, url=f"{self.site_url}/browse/{key}", title=summary or key
                            )
                        )
                    next_page_token = page.get("nextPageToken")
                    if next_page_token is None:
                        break
                    if not isinstance(next_page_token, str) or not next_page_token.strip():
                        raise ValueError("Invalid Jira pagination token")
        except (httpx.HTTPError, ValueError) as error:
            raise RuntimeError(f"Jira request failed: {self._safe_message(error)}") from error

        return discovered

    def _discovery_jql(
        self,
        label_ref: str | None,
        assignee_ref: str | None,
        status_ref: str | None,
    ) -> str:
        clauses = [f"project = {_jql_quote(self.project_key)}", 'statusCategory != "Done"']
        if label_ref:
            label = self.labels.get(label_ref, label_ref) if isinstance(self.labels, dict) else label_ref
            clauses.append(f"labels = {_jql_quote(str(label))}")
        if assignee_ref:
            assignee = "currentUser()" if assignee_ref.casefold() == "@me" else _jql_quote(assignee_ref)
            clauses.append(f"assignee = {assignee}")
        if status_ref:
            values = self.status.get("values", {}) if isinstance(self.status, dict) else {}
            status = values.get(status_ref, status_ref) if isinstance(values, dict) else status_ref
            clauses.append(f"status = {_jql_quote(str(status))}")
        return " AND ".join(clauses) + " ORDER BY created ASC"


def _adf_document(requirement: Requirement) -> dict[str, Any]:
    content: list[dict[str, Any]] = []
    if requirement.description:
        content.append({"type": "paragraph", "content": [{"type": "text", "text": requirement.description}]})
    if requirement.tasks:
        content.extend(
            [
                {"type": "heading", "attrs": {"level": 2}, "content": [{"type": "text", "text": "Tasks"}]},
                {
                    "type": "taskList",
                    "attrs": {"localId": "workforge-tasks"},
                    "content": [
                        {
                            "type": "taskItem",
                            "attrs": {
                                "localId": f"workforge-task-{index}",
                                "state": "DONE" if task.done else "TODO",
                            },
                            "content": [{"type": "text", "text": task_text(task)}],
                        }
                        for index, task in enumerate(requirement.tasks, start=1)
                    ],
                },
            ]
        )
    return {"type": "doc", "version": 1, "content": content}


def _empty_adf_document() -> dict[str, Any]:
    return {"type": "doc", "version": 1, "content": []}


def _paragraph_adf(text: str) -> dict[str, Any]:
    return {
        "type": "doc",
        "version": 1,
        "content": [{"type": "paragraph", "content": [{"type": "text", "text": text}]}],
    }


def _jql_quote(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _managed_adf_tasks(description: dict[str, Any] | None) -> list[dict[str, Any]]:
    if not isinstance(description, dict):
        return []
    for node in description.get("content", []):
        if node.get("type") == "taskList" and node.get("attrs", {}).get("localId") == "workforge-tasks":
            return [task for task in node.get("content", []) if task.get("type") == "taskItem"]
    return []


def _task_title(task: dict[str, Any]) -> str:
    return "".join(node.get("text", "") for node in task.get("content", []) if node.get("type") == "text")


def _task_statuses_from_adf(description: dict[str, Any] | None) -> list[TaskStatus]:
    return [
        TaskStatus(
            id=logical_id or task.get("attrs", {}).get("localId"),
            title=title,
            done=task.get("attrs", {}).get("state") == "DONE",
        )
        for task in _managed_adf_tasks(description)
        for logical_id, title in [split_task_title(_task_title(task))]
    ]


def _sync_adf_tasks(description: dict[str, Any], requirement: Requirement) -> dict[str, Any]:
    content = description.get("content", [])
    list_index = next(
        (
            index
            for index, node in enumerate(content)
            if node.get("type") == "taskList" and node.get("attrs", {}).get("localId") == "workforge-tasks"
        ),
        None,
    )
    completed = task_completion(
        requirement.tasks,
        [(_task_title(task), task.get("attrs", {}).get("state") == "DONE") for task in _managed_adf_tasks(description)],
    )

    tasks = []
    for index, (task, done) in enumerate(zip(requirement.tasks, completed, strict=False), start=1):
        tasks.append(
            {
                "type": "taskItem",
                "attrs": {"localId": f"workforge-task-{index}", "state": "DONE" if done else "TODO"},
                "content": [{"type": "text", "text": task_text(task)}],
            }
        )

    updated_content = list(content)
    if list_index is not None:
        if tasks:
            updated_content[list_index] = {
                "type": "taskList",
                "attrs": {"localId": "workforge-tasks"},
                "content": tasks,
            }
        else:
            updated_content.pop(list_index)
            if list_index and _is_tasks_heading(updated_content[list_index - 1]):
                updated_content.pop(list_index - 1)
    elif tasks:
        updated_content.extend(
            [
                {"type": "heading", "attrs": {"level": 2}, "content": [{"type": "text", "text": "Tasks"}]},
                {"type": "taskList", "attrs": {"localId": "workforge-tasks"}, "content": tasks},
            ]
        )
    return {**description, "content": updated_content}


def _is_tasks_heading(node: dict[str, Any]) -> bool:
    return node.get("type") == "heading" and _task_title(node) == "Tasks"


def _find_adf_task(description: dict[str, Any], task_ref: str) -> dict[str, Any]:
    tasks = _managed_adf_tasks(description)
    logical = [task for task in tasks if split_task_title(_task_title(task))[0] == task_ref]
    exact = logical or [
        task
        for task in tasks
        if task.get("attrs", {}).get("localId") == task_ref
        or split_task_title(_task_title(task))[1].casefold() == task_ref.casefold()
    ]
    if len(exact) == 1:
        return exact[0]
    if len(exact) > 1:
        raise ValueError(f"Multiple tasks matched exactly: {task_ref}")

    partial = [task for task in tasks if task_ref.casefold() in split_task_title(_task_title(task))[1].casefold()]
    if len(partial) == 1:
        return partial[0]
    if len(partial) > 1:
        raise ValueError(f"Multiple tasks matched '{task_ref}': {', '.join(_task_title(task) for task in partial)}")
    raise ValueError(f"Task not found: {task_ref}")
