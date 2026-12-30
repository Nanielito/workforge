import asyncio
import json

import httpx
import pytest

from workforge.models import CreatedItem, Requirement, WorkTask
from workforge.providers.base import DependencyError, ItemLookupError
from workforge.providers.github import GitHubProvider
from workforge.providers.github_markdown import (
    _build_issue_body,
    _complete_task_in_issue_body,
    _sync_tasks_in_issue_body,
    _task_statuses_from_issue_body,
)
from workforge.providers.registry import build_provider


@pytest.mark.parametrize(
    ("lookup_status", "link_status", "message"),
    [(200, 201, None), (404, None, "both issues exist"), (200, 403, "Issues write"), (200, 422, "rejected")],
)
def test_add_dependency_uses_numeric_prerequisite_id(lookup_status, link_status, message) -> None:
    requests = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append((request.method, request.url.path))
        if request.method == "GET":
            if request.url.path.endswith("/blocked_by"):
                return httpx.Response(200, json=[])
            return httpx.Response(lookup_status, json={"id": 4321, "message": "secret-token"})
        assert json.loads(request.content) == {"issue_id": 4321}
        return httpx.Response(link_status, json={"message": "secret-token"})

    provider = GitHubProvider(
        {"owner": "owner", "repository": "workforge", "project_number": 1},
        {"GITHUB_TOKEN": "secret-token"},
        transport=httpx.MockTransport(respond),
    )
    blocked = CreatedItem(provider="github", id="12", title="Blocked")
    prerequisite = CreatedItem(provider="github", id="34", title="Prerequisite")
    if message:
        with pytest.raises(DependencyError, match=message) as error:
            asyncio.run(provider.add_dependency(blocked, prerequisite))
        assert "secret-token" not in str(error.value)
    else:
        asyncio.run(provider.add_dependency(blocked, prerequisite))

    expected = [("GET", "/repos/owner/workforge/issues/34")]
    if link_status:
        path = "/repos/owner/workforge/issues/12/dependencies/blocked_by"
        expected.extend([("GET", path), ("POST", path)])
        if link_status == 422:
            expected.append(("GET", path))
    assert requests == expected


def test_add_dependency_skips_existing_link_on_a_later_page() -> None:
    pages = []

    def respond(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        if request.url.path.endswith("/issues/34"):
            return httpx.Response(200, json={"id": 4321})
        assert request.url.path.endswith("/issues/12/dependencies/blocked_by")
        page = request.url.params["page"]
        pages.append(page)
        if page == "1":
            return httpx.Response(
                200, json=[{"id": 123}], headers={"Link": '<https://api.github.com/?page=2>; rel="next"'}
            )
        assert page == "2"
        return httpx.Response(200, json=[{"id": 4321}])

    provider = GitHubProvider(
        {"owner": "owner", "repository": "workforge", "project_number": 1},
        {"GITHUB_TOKEN": "example-token"},
        transport=httpx.MockTransport(respond),
    )
    blocked = CreatedItem(provider="github", id="12", title="Blocked")
    prerequisite = CreatedItem(provider="github", id="34", title="Prerequisite")
    asyncio.run(provider.add_dependency(blocked, prerequisite))

    assert pages == ["1", "2"]


def test_check_rejects_missing_configuration() -> None:
    result = asyncio.run(GitHubProvider({}, {}).check())

    assert result.ok is False
    assert "GITHUB_TOKEN" in result.message
    assert "providers.github.project_number" in result.message


@pytest.mark.parametrize("number", [0, -1, True, "1"])
def test_invalid_project_number_is_rejected_before_request(number) -> None:
    def fail_if_called(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"Unexpected request: {request.url}")

    provider = GitHubProvider(
        {"owner": "owner", "repository": "workforge", "project_number": number},
        {"GITHUB_TOKEN": "token"},
        transport=httpx.MockTransport(fail_if_called),
    )

    result = asyncio.run(provider.check())

    assert result.ok is False
    assert result.message == "providers.github.project_number must be a positive integer."
    with pytest.raises(RuntimeError, match="positive integer"):
        asyncio.run(provider.discover_items())
    with pytest.raises(ItemLookupError, match="positive integer"):
        asyncio.run(
            provider.compare_task_update(
                CreatedItem(provider="github", id="1", title="Demo"), Requirement(title="Demo")
            )
        )


def test_graphql_errors_redact_token() -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"errors": [{"message": "Denied secret-token"}]})

    provider = GitHubProvider(
        {"owner": "owner", "repository": "workforge", "project_number": 1},
        {"GITHUB_TOKEN": "secret-token"},
        transport=httpx.MockTransport(respond),
    )

    result = asyncio.run(provider.check())

    assert result.message == "Denied [REDACTED]"


def test_rest_errors_do_not_expose_token() -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"message": "Bad credentials"})

    provider = GitHubProvider(
        {"owner": "owner", "repository": "workforge", "project_number": 1},
        {"GITHUB_TOKEN": "secret-token"},
        transport=httpx.MockTransport(respond),
    )

    result = asyncio.run(provider.check())

    assert result.ok is False
    assert "secret-token" not in result.message
    assert "401 Unauthorized" in result.message


def test_check_verifies_personal_repository_and_project() -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer token"
        return httpx.Response(
            200,
            json={
                "data": {
                    "viewer": {"login": "owner"},
                    "user": {
                        "repository": {"nameWithOwner": "owner/workforge"},
                        "projectV2": {"title": "Workforge"},
                    },
                }
            },
        )

    provider = GitHubProvider(
        {"owner": "owner", "repository": "workforge", "project_number": 1},
        {"GITHUB_TOKEN": "token"},
        transport=httpx.MockTransport(respond),
    )

    result = asyncio.run(provider.check())

    assert result.ok is True
    assert result.message == "GitHub access verified for owner/workforge and project Workforge."


def test_registry_builds_github_provider() -> None:
    assert isinstance(build_provider("github", {}, {}), GitHubProvider)


def test_sync_tasks_preserves_completion_and_unmanaged_body() -> None:
    body = "Keep this.\n\n## Tasks\n\n- [x] Existing\n- [ ] Removed\n\n## Notes\n\nAlso keep this.\n"

    updated = _sync_tasks_in_issue_body(
        body,
        Requirement(title="Item", tasks=[WorkTask(title="Existing"), WorkTask(title="Added")]),
    )

    assert updated == "Keep this.\n\n## Tasks\n\n- [x] Existing\n- [ ] Added\n\n## Notes\n\nAlso keep this.\n"


def test_task_ids_preserve_state_through_adoption_rename_and_reorder() -> None:
    legacy = _build_issue_body(Requirement(title="Item", tasks=[WorkTask(title="Existing", done=True)]))
    adopted = _sync_tasks_in_issue_body(
        legacy,
        Requirement(title="Item", tasks=[WorkTask(id="keep", title="Existing")]),
    )
    updated = _sync_tasks_in_issue_body(
        adopted,
        Requirement(title="Item", tasks=[WorkTask(id="new", title="Renamed"), WorkTask(id="keep", title="Renamed")]),
    )
    assert updated.endswith("- [ ] [id: new] Renamed\n- [x] [id: keep] Renamed")


def test_milestone_must_be_configured() -> None:
    provider = GitHubProvider({}, {})

    with pytest.raises(ValueError, match="GitHub milestone is not configured: missing"):
        provider._milestone_number_for("missing")


def test_create_requirement_creates_issue_with_tasks_and_mapped_labels() -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        if request.url.path == "/repos/owner/workforge/issues":
            assert payload == {
                "title": "Add status view",
                "body": "Show current progress.\n\n## Tasks\n\n- [ ] Build view\n- [x] Add tests",
                "labels": ["enhancement"],
                "milestone": 1,
            }
            return httpx.Response(
                201,
                json={
                    "number": 12,
                    "node_id": "issue-node",
                    "html_url": "https://github.com/owner/workforge/issues/12",
                    "title": "Add status view",
                },
            )

        assert request.url.path == "/graphql"
        if "addProjectV2ItemById" in payload["query"]:
            assert payload["variables"] == {"project": "project-node", "content": "issue-node"}
            return httpx.Response(200, json={"data": {"addProjectV2ItemById": {"item": {"id": "item-node"}}}})

        assert payload["variables"] == {"owner": "owner", "project": 1}
        return httpx.Response(200, json={"data": {"user": {"projectV2": {"id": "project-node"}}}})

    provider = GitHubProvider(
        {
            "owner": "owner",
            "repository": "workforge",
            "project_number": 1,
            "labels": {"feature": "enhancement"},
            "milestones": {"v2": 1},
        },
        {"GITHUB_TOKEN": "token"},
        transport=httpx.MockTransport(respond),
    )
    requirement = Requirement(
        title="Add status view",
        description="Show current progress.",
        milestone="v2",
        labels=["feature", "unmapped"],
        tasks=[WorkTask(title="Build view"), WorkTask(title="Add tests", done=True)],
    )

    item = asyncio.run(provider.create_requirement(requirement))

    assert item.id == "12"
    assert item.url == "https://github.com/owner/workforge/issues/12"


def test_create_requirement_reports_issue_when_project_insertion_fails() -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        if request.url.path == "/repos/owner/workforge/issues":
            return httpx.Response(
                201,
                json={
                    "number": 12,
                    "node_id": "issue-node",
                    "html_url": "https://github.com/owner/workforge/issues/12",
                    "title": "Add status view",
                },
            )
        if "addProjectV2ItemById" in payload["query"]:
            return httpx.Response(200, json={"errors": [{"message": "Project write denied"}]})
        return httpx.Response(200, json={"data": {"user": {"projectV2": {"id": "project-node"}}}})

    provider = GitHubProvider(
        {"owner": "owner", "repository": "workforge", "project_number": 1},
        {"GITHUB_TOKEN": "token"},
        transport=httpx.MockTransport(respond),
    )

    with pytest.raises(RuntimeError, match=r"Issue created at https://github.com/owner/workforge/issues/12"):
        asyncio.run(provider.create_requirement(Requirement(title="Add status view")))


def test_get_item_status_reads_issue_and_managed_tasks() -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/repos/owner/workforge/issues/12"
        return httpx.Response(
            200,
            json={
                "number": 12,
                "html_url": "https://github.com/owner/workforge/issues/12",
                "title": "Add status view",
                "state": "closed",
                "body": (
                    "- [x] Unrelated checkbox\n\n"
                    "## Tasks\n\n"
                    "- [ ] Build view\n"
                    "- [x] Add tests\n\n"
                    "## Notes\n\n"
                    "- [ ] Another unrelated checkbox"
                ),
            },
        )

    provider = GitHubProvider(
        {"owner": "owner", "repository": "workforge", "project_number": 1},
        {"GITHUB_TOKEN": "token"},
        transport=httpx.MockTransport(respond),
    )

    status = asyncio.run(provider.get_item_status(CreatedItem(provider="github", id="12", title="Fallback title")))

    assert status.closed is True
    assert [(task.id, task.title, task.done) for task in status.tasks] == [
        ("task-1", "Build view", False),
        ("task-2", "Add tests", True),
    ]


@pytest.mark.parametrize(("prefix", "task_ref"), [("", "task-1"), ("[id: view] ", "view")])
def test_complete_task_updates_only_the_selected_managed_checkbox(prefix, task_ref) -> None:
    original_body = f"- [ ] Unrelated\n\n## Tasks\n\n- [ ] {prefix}Build view\n- [ ] Add tests\n"
    updated_body = f"- [ ] Unrelated\n\n## Tasks\n\n- [x] {prefix}Build view\n- [ ] Add tests\n"

    def respond(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/repos/owner/workforge/issues/12"
        if request.method == "PATCH":
            assert json.loads(request.content) == {"body": updated_body}
            body = updated_body
        else:
            body = original_body
        return httpx.Response(
            200,
            json={
                "number": 12,
                "html_url": "https://github.com/owner/workforge/issues/12",
                "title": "Add status view",
                "state": "open",
                "body": body,
            },
        )

    provider = GitHubProvider(
        {"owner": "owner", "repository": "workforge", "project_number": 1},
        {"GITHUB_TOKEN": "token"},
        transport=httpx.MockTransport(respond),
    )

    status = asyncio.run(
        provider.complete_task(
            CreatedItem(provider="github", id="12", title="Add status view"),
            task_ref,
        )
    )

    assert [task.done for task in status.tasks] == [True, False]
    assert (status.tasks[0].id, status.tasks[0].title) == (task_ref, "Build view")


def test_move_item_updates_project_status_from_configured_alias() -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(
                200,
                json={
                    "number": 12,
                    "html_url": "https://github.com/owner/workforge/issues/12",
                    "title": "Add status view",
                    "state": "open",
                    "body": "",
                },
            )

        payload = json.loads(request.content)
        if "updateProjectV2ItemFieldValue" in payload["query"]:
            assert payload["variables"] == {
                "project": "project-node",
                "item": "project-item-node",
                "field": "status-field-node",
                "option": "done-option",
            }
            return httpx.Response(
                200, json={"data": {"updateProjectV2ItemFieldValue": {"projectV2Item": {"id": "project-item-node"}}}}
            )

        assert payload["variables"] == {
            "owner": "owner",
            "repository": "workforge",
            "project": 1,
            "issue": 12,
        }
        return httpx.Response(
            200,
            json={
                "data": {
                    "user": {
                        "projectV2": {
                            "id": "project-node",
                            "fields": {
                                "nodes": [
                                    {
                                        "id": "status-field-node",
                                        "name": "Status",
                                        "options": [
                                            {"id": "todo-option", "name": "Todo"},
                                            {"id": "done-option", "name": "Done"},
                                        ],
                                    }
                                ]
                            },
                        }
                    },
                    "repository": {
                        "issue": {
                            "projectItems": {"nodes": [{"id": "project-item-node", "project": {"id": "project-node"}}]}
                        }
                    },
                }
            },
        )

    provider = GitHubProvider(
        {
            "owner": "owner",
            "repository": "workforge",
            "project_number": 1,
            "status": {"field": "Status", "values": {"done": "Done"}},
        },
        {"GITHUB_TOKEN": "token"},
        transport=httpx.MockTransport(respond),
    )

    status = asyncio.run(provider.move_item(CreatedItem(provider="github", id="12", title="Add status view"), "done"))

    assert status.id == "12"


def test_claim_item_assigns_authenticated_user() -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/user":
            return httpx.Response(200, json={"login": "octocat"})
        if request.url.path.endswith("/assignees"):
            assert json.loads(request.content) == {"assignees": ["octocat"]}
            return httpx.Response(201, json={})
        return httpx.Response(
            200,
            json={"number": 12, "title": "Claim me", "state": "open", "body": ""},
        )

    provider = GitHubProvider(
        {"owner": "owner", "repository": "workforge", "project_number": 1},
        {"GITHUB_TOKEN": "token"},
        transport=httpx.MockTransport(respond),
    )

    status = asyncio.run(provider.claim_item(CreatedItem(provider="github", id="12", title="Claim me")))

    assert status.id == "12"


def test_discover_items_paginates_and_filters_repository_state_and_label() -> None:
    def issue(number: int, repository: str = "owner/workforge", state: str = "OPEN") -> dict[str, object]:
        return {
            "fieldValues": {"nodes": []},
            "content": {
                "number": number,
                "title": f"Issue {number}",
                "url": f"https://github.com/{repository}/issues/{number}",
                "state": state,
                "repository": {"nameWithOwner": repository},
                "labels": {"nodes": [{"id": "label-node", "name": "enhancement"}]},
                "assignees": {"nodes": []},
            },
        }

    def respond(request: httpx.Request) -> httpx.Response:
        variables = json.loads(request.content)["variables"]
        if variables["cursor"] is None:
            nodes = [issue(1), issue(2, repository="owner/other"), None, {"content": None}, {"content": {}}]
            page_info = {"hasNextPage": True, "endCursor": "next-page"}
        else:
            assert variables["cursor"] == "next-page"
            nodes = [issue(3), issue(4, state="CLOSED")]
            page_info = {"hasNextPage": False, "endCursor": None}
        return httpx.Response(
            200,
            json={
                "data": {
                    "viewer": {"login": "owner"},
                    "user": {"projectV2": {"items": {"nodes": nodes, "pageInfo": page_info}}},
                }
            },
        )

    provider = GitHubProvider(
        {
            "owner": "owner",
            "repository": "workforge",
            "project_number": 1,
            "labels": {"feature": "enhancement"},
        },
        {"GITHUB_TOKEN": "token"},
        transport=httpx.MockTransport(respond),
    )

    items = asyncio.run(provider.discover_items("feature"))

    assert [item.id for item in items] == ["1", "3"]


def test_discover_items_filters_assignee_and_project_status_alias() -> None:
    def item(number: int, assignee: str, status: str) -> dict[str, object]:
        return {
            "fieldValues": {"nodes": [{"name": status, "field": {"name": "Status"}}]},
            "content": {
                "number": number,
                "title": f"Issue {number}",
                "url": f"https://github.com/owner/workforge/issues/{number}",
                "state": "OPEN",
                "repository": {"nameWithOwner": "owner/workforge"},
                "labels": {"nodes": []},
                "assignees": {"nodes": [{"id": f"user-{number}", "login": assignee}]},
            },
        }

    def respond(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "data": {
                    "viewer": {"login": "owner"},
                    "user": {
                        "projectV2": {
                            "items": {
                                "nodes": [
                                    item(1, "owner", "Todo"),
                                    item(2, "someone-else", "Todo"),
                                    item(3, "owner", "Done"),
                                ],
                                "pageInfo": {"hasNextPage": False, "endCursor": None},
                            }
                        }
                    },
                }
            },
        )

    provider = GitHubProvider(
        {
            "owner": "owner",
            "repository": "workforge",
            "project_number": 1,
            "status": {"field": "Status", "values": {"todo": "Todo"}},
        },
        {"GITHUB_TOKEN": "token"},
        transport=httpx.MockTransport(respond),
    )

    items = asyncio.run(provider.discover_items(assignee_ref="@me", status_ref="todo"))

    assert [item.id for item in items] == ["1"]


def test_comment_item_adds_issue_comment_and_returns_status() -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            assert request.url.path == "/repos/owner/workforge/issues/12/comments"
            assert json.loads(request.content) == {"body": "Implementation complete."}
            return httpx.Response(201, json={"id": 1})
        return httpx.Response(
            200,
            json={
                "number": 12,
                "html_url": "https://github.com/owner/workforge/issues/12",
                "title": "Add status view",
                "state": "open",
                "body": "",
            },
        )

    provider = GitHubProvider(
        {"owner": "owner", "repository": "workforge", "project_number": 1},
        {"GITHUB_TOKEN": "token"},
        transport=httpx.MockTransport(respond),
    )

    status = asyncio.run(
        provider.comment_item(
            CreatedItem(provider="github", id="12", title="Add status view"),
            "Implementation complete.",
        )
    )

    assert status.id == "12"


@pytest.mark.parametrize("marker", ["`", "~"])
def test_fenced_tasks_are_literal(marker: str) -> None:
    fence = marker * 4
    example = f"{fence}md\r\n## Tasks\r\n- [ ] Example\r\n{marker * 3}\r\n{fence}"
    assert not _task_statuses_from_issue_body(example)
    body = f"{example}\n\n## Tasks\n\n- [ ] Actual"
    assert [task.title for task in _task_statuses_from_issue_body(body)] == ["Actual"]
    assert _complete_task_in_issue_body(body, "task-1") == body.replace("[ ] Actual", "[x] Actual")
    requirement = Requirement(title="Real", tasks=[WorkTask(title="Actual")])
    assert _sync_tasks_in_issue_body(body, requirement) == body
    assert _sync_tasks_in_issue_body(example, requirement) == body
    assert _sync_tasks_in_issue_body(body, Requirement(title="Real")) == example + "\n"


def test_example_inside_managed_section_survives_repeated_updates() -> None:
    example = "~~~\r\n## Notes\r\n- [x] Fake\r\n~~~\r\n"
    body = f"## Tasks\n\n{example}- [ ] Real\n\n## Notes\nKeep me"
    assert _complete_task_in_issue_body(body, "Real") == body.replace("[ ] Real", "[x] Real")
    requirement = Requirement(title="Item", tasks=[WorkTask(title="New")])
    updated = _sync_tasks_in_issue_body(body, requirement)
    assert updated == f"## Tasks\n\n- [ ] New\n\n{example}## Notes\nKeep me"
    assert _sync_tasks_in_issue_body(updated, requirement) == updated
    assert _sync_tasks_in_issue_body(updated, Requirement(title="Item")) == example + "## Notes\nKeep me"


@pytest.mark.parametrize("marker", ["````", "~~~"])
def test_close_unfinished_example_before_appending_tasks(marker: str) -> None:
    example = f"{marker}md\n## Tasks\n- [ ] Example"
    requirement = Requirement(title="Item", description=example, tasks=[WorkTask(title="Actual")])
    expected = f"{example}\n{marker}\n\n## Tasks\n\n- [ ] Actual"
    assert _build_issue_body(requirement) == expected
    assert _sync_tasks_in_issue_body(example, requirement) == expected
    assert _sync_tasks_in_issue_body(expected, requirement) == expected
    assert [task.title for task in _task_statuses_from_issue_body(expected)] == ["Actual"]


@pytest.mark.parametrize(
    ("reference", "message"),
    [
        ("Missing", "Task not found: Missing"),
        ("Review", "Multiple tasks matched 'Review': Review API, Review UI, Review UI"),
        ("Review UI", "Multiple tasks matched exactly: Review UI"),
    ],
)
def test_completion_rejects_missing_or_ambiguous_references(reference: str, message: str) -> None:
    body = "## Tasks\n\n- [ ] Review API\n- [ ] Review UI\n- [x] Review UI"
    with pytest.raises(ValueError) as error:
        _complete_task_in_issue_body(body, reference)
    assert str(error.value) == message


@pytest.mark.parametrize("cursors", [[None], ["a", "a"], ["a", "b", "a"]])
def test_discovery_empty_pages_and_cursor_cycles(cursors):
    remaining = iter(cursors)

    def respond(request: httpx.Request) -> httpx.Response:
        cursor = next(remaining)
        items = {"nodes": [], "pageInfo": {"hasNextPage": cursor is not None, "endCursor": cursor}}
        return httpx.Response(200, json={"data": {"user": {"projectV2": {"items": items}}}})

    provider = GitHubProvider(
        {"owner": "demo", "repository": "sample", "project_number": 1},
        {"GITHUB_TOKEN": "example"},
        transport=httpx.MockTransport(respond),
    )
    if cursors == [None]:
        assert asyncio.run(provider.discover_items()) == []
        return
    with pytest.raises(ValueError, match="Invalid GitHub Project cursor"):
        asyncio.run(provider.discover_items())


@pytest.mark.parametrize(
    "payload",
    [
        ["private"],
        {"errors": "private"},
        {"errors": [None]},
        {"errors": [{"message": ["private"]}]},
        {"data": None},
        {"data": {"user": ["private"]}},
        {"data": {"user": {"repository": {"nameWithOwner": "owner/workforge"}, "projectV2": {"title": ["private"]}}}},
    ],
)
def test_check_rejects_malformed_graphql(payload):
    provider = GitHubProvider(
        {"owner": "owner", "repository": "workforge", "project_number": 1},
        {"GITHUB_TOKEN": "token"},
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json=payload)),
    )
    result = asyncio.run(provider.check())
    assert not result.ok
    assert "private" not in result.message


@pytest.mark.parametrize("project_id", [None, " ", 42])
def test_invalid_project_id_prevents_issue_creation(project_id):
    def respond(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/graphql"
        assert "mutation" not in json.loads(request.content)["query"]
        return httpx.Response(200, json={"data": {"user": {"projectV2": {"id": project_id}}}})

    provider = GitHubProvider(
        {"owner": "owner", "repository": "workforge", "project_number": 1},
        {"GITHUB_TOKEN": "token"},
        transport=httpx.MockTransport(respond),
    )
    with pytest.raises(ValueError, match="Invalid GitHub project ID"):
        asyncio.run(provider.create_requirement(Requirement(title="Demo")))


@pytest.mark.parametrize("payload", [["private"], {"number": 2, "body": "private"}, {"number": 1, "body": 42}])
def test_complete_task_rejects_invalid_update_response(payload):
    def respond(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/repos/owner/workforge/issues/1"
        if request.method == "GET":
            return httpx.Response(200, json={"number": 1, "body": "## Tasks\n- [ ] Review"})
        assert request.method == "PATCH"
        return httpx.Response(200, json=payload)

    provider = GitHubProvider(
        {"owner": "owner", "repository": "workforge", "project_number": 1},
        {"GITHUB_TOKEN": "token"},
        transport=httpx.MockTransport(respond),
    )
    with pytest.raises(ValueError, match="Invalid GitHub") as error:
        asyncio.run(provider.complete_task(CreatedItem(provider="github", id="1", title="Demo"), "Review"))
    assert "private" not in str(error.value)
