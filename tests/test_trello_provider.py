import asyncio
import json

import httpx
import pytest

from workforge.models import CreatedItem, Requirement, WorkTask
from workforge.providers.base import CreationError, DependencyError
from workforge.providers.trello import (
    TrelloProvider,
    _build_description,
    _card_matches_label,
    _card_matches_member,
    _find_task,
    _task_statuses_from_checklists,
)


def test_check_reads_the_destination_list_without_logging_credentials(caplog: pytest.LogCaptureFixture) -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.path == "/1/lists/todo-list"
        assert dict(request.url.params) == {"fields": "closed"}
        assert request.headers["Authorization"] == 'OAuth oauth_consumer_key="example-key", oauth_token="example-token"'
        return httpx.Response(200, json={"closed": False})

    provider = TrelloProvider(
        {"list_id": "todo-list"},
        {"TRELLO_API_KEY": "example-key", "TRELLO_API_TOKEN": "example-token"},
        transport=httpx.MockTransport(respond),
    )
    with caplog.at_level("INFO", logger="httpx"):
        result = asyncio.run(provider.check())

    assert result.ok
    assert "GET https://api.trello.com/1/lists/todo-list?fields=closed" in caplog.text
    for value in ("example-key", "example-token"):
        assert value not in caplog.text
        assert value not in result.message


@pytest.mark.parametrize(
    ("status_code", "payload", "message"),
    [
        (401, {"message": "example-token"}, "HTTP 401"),
        (200, {"closed": True}, "closed"),
        (200, {}, "could not verify"),
    ],
)
def test_check_reports_invalid_destinations_without_exposing_credentials(status_code, payload, message, caplog) -> None:
    provider = TrelloProvider(
        {"list_id": "todo-list"},
        {"TRELLO_API_KEY": "example-key", "TRELLO_API_TOKEN": "example-token"},
        transport=httpx.MockTransport(lambda request: httpx.Response(status_code, json=payload)),
    )
    with caplog.at_level("INFO", logger="httpx"):
        result = asyncio.run(provider.check())
    assert not result.ok
    assert message in result.message
    assert "example-token" not in result.message
    assert "example-key" not in result.message
    assert "example-token" not in caplog.text
    assert "example-key" not in caplog.text


@pytest.mark.parametrize("failure_path", ["/1/cards", "/1/cards/card-1/checklists", "/1/checklists/tasks-1/checkItems"])
def test_create_write_failures_keep_response_credentials_out_of_errors_and_logs(failure_path, caplog) -> None:
    credentials = {"TRELLO_API_KEY": "synthetic-card-key", "TRELLO_API_TOKEN": "synthetic-card-token"}
    authorization = 'OAuth oauth_consumer_key="synthetic-card-key", oauth_token="synthetic-card-token"'

    def respond(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/1/cards":
            if failure_path == request.url.path:
                return httpx.Response(403, text=f"Authorization: {authorization}")
            return httpx.Response(201, json={"id": "card-1", "shortUrl": "https://trello.com/c/card-1"})
        if request.url.path == failure_path:
            return httpx.Response(403, text=f"Authorization: {authorization}")
        return httpx.Response(201, json={"id": "tasks-1"})

    provider = TrelloProvider(
        {"list_id": "list-1"},
        credentials,
        transport=httpx.MockTransport(respond),
    )
    requirement = Requirement(title="Example", tasks=[WorkTask(title="Write tests")])
    with caplog.at_level("INFO", logger="httpx"):
        expected_error = httpx.HTTPStatusError if failure_path == "/1/cards" else CreationError
        with pytest.raises(expected_error) as error:
            asyncio.run(provider.create_requirement(requirement))

    assert any(record.name == "httpx" and failure_path in record.getMessage() for record in caplog.records)
    assert "authorization" not in caplog.text.lower()
    for value in (*credentials.values(), authorization):
        assert value not in str(error.value)
        assert value not in caplog.text


def test_check_validates_local_configuration_before_the_request() -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        pytest.fail("Invalid configuration should not contact Trello")

    provider = TrelloProvider({}, {}, transport=httpx.MockTransport(respond))
    result = asyncio.run(provider.check())
    assert not result.ok
    assert "TRELLO_API_TOKEN" in result.message


@pytest.mark.parametrize(
    ("setting", "value"),
    [("TRELLO_API_KEY", "example-key\n"), ("TRELLO_API_TOKEN", "example-tokén")],
)
def test_malformed_credentials_are_rejected_before_reads_and_writes(setting: str, value: str) -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        pytest.fail("Invalid credentials should not contact Trello")

    credentials = {"TRELLO_API_KEY": "example-key", "TRELLO_API_TOKEN": "example-token"}
    credentials[setting] = value
    provider = TrelloProvider({"list_id": "todo-list"}, credentials, transport=httpx.MockTransport(respond))

    result = asyncio.run(provider.check())
    assert not result.ok
    assert result.message == f"Invalid configuration: {setting} must contain only printable ASCII characters."
    with pytest.raises(RuntimeError) as error:
        asyncio.run(provider.create_requirement(Requirement(title="Example")))
    assert str(error.value) == result.message


def test_dependency_retry_preserves_checklists_and_attachments() -> None:
    blocked_url = "https://trello.com/c/blocked"
    prerequisite_url = "https://trello.com/c/prerequisite"
    managed_link = f"[WorkForge prerequisite]({prerequisite_url})"
    manual_checklist = {
        "name": "Dependencies",
        "checkItems": [
            {"id": "manual", "name": "Review", "state": "incomplete"},
            {"id": "legacy", "name": prerequisite_url, "state": "incomplete"},
        ],
    }
    checklists = [manual_checklist]
    attachments = [{"url": "https://example.com/document"}]
    writes = []

    def respond(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        assert request.headers["Authorization"] == 'OAuth oauth_consumer_key="key", oauth_token="secret-token"'
        assert "key" not in request.url.params
        assert "token" not in request.url.params
        if request.method == "GET":
            if path == "/1/cards/blocked":
                return httpx.Response(200, json={"id": "blocked", "name": "Blocked"})
            if path == "/1/cards/blocked/checklists":
                return httpx.Response(200, json=checklists)
            if path == "/1/cards/prerequisite/attachments":
                return httpx.Response(200, json=attachments)
            raise AssertionError(path)
        if request.method == "PUT":
            assert path == "/1/cards/blocked/checkItem/manual"
            assert json.loads(request.content) == {"state": "complete"}
            manual_checklist["checkItems"][0]["state"] = "complete"
            return httpx.Response(200, json={})
        assert request.method == "POST"
        body = {"url": request.url.params["url"]} if path.endswith("/attachments") else json.loads(request.content)
        writes.append((path, body))
        if path == "/1/cards/blocked/checklists":
            checklists.append({"id": "deps", **body, "checkItems": []})
            return httpx.Response(200, json=checklists[-1])
        if path == "/1/checklists/deps/checkItems":
            checklists[-1]["checkItems"].append(body)
            return httpx.Response(200, json=body)
        assert path == "/1/cards/prerequisite/attachments"
        if len(writes) == 3:
            return httpx.Response(403, json={"message": "secret-token"})
        attachments.append(body)
        return httpx.Response(200, json=body)

    provider = TrelloProvider(
        {"list_id": "list"},
        {"TRELLO_API_KEY": "key", "TRELLO_API_TOKEN": "secret-token"},
        transport=httpx.MockTransport(respond),
    )
    blocked = CreatedItem(provider="trello", id="blocked", title="Blocked", url=blocked_url)
    prerequisite = CreatedItem(provider="trello", id="prerequisite", title="API", url=prerequisite_url)
    with pytest.raises(DependencyError, match=r"backlink attachment \(HTTP 403\)") as error:
        asyncio.run(provider.add_dependency(blocked, prerequisite))
    assert "secret-token" not in str(error.value)
    asyncio.run(provider.add_dependency(blocked, prerequisite))
    asyncio.run(provider.add_dependency(blocked, prerequisite))

    assert writes == [
        ("/1/cards/blocked/checklists", {"name": "Dependencies (WorkForge)"}),
        ("/1/checklists/deps/checkItems", {"name": managed_link}),
        ("/1/cards/prerequisite/attachments", {"url": blocked_url}),
        ("/1/cards/prerequisite/attachments", {"url": blocked_url}),
    ]
    assert attachments == [{"url": "https://example.com/document"}, {"url": blocked_url}]
    assert checklists[0]["checkItems"] == [
        {"id": "manual", "name": "Review", "state": "incomplete"},
        {"id": "legacy", "name": prerequisite_url, "state": "incomplete"},
    ]
    checklists[1]["checkItems"].append({"id": "extra", "name": "Manual in managed checklist"})
    status = asyncio.run(provider.get_item_status(blocked))
    assert [task.id for task in status.tasks] == ["manual", "legacy", "extra"]
    completed = asyncio.run(provider.complete_task(blocked, "Review"))
    assert [task.done for task in completed.tasks] == [True, False, False]
    with pytest.raises(ValueError, match="Task not found"):
        _find_task(checklists, managed_link)


def test_build_description_excludes_internal_metadata() -> None:
    requirement = Requirement(
        title="Fix UI",
        description="Create an operative post-install experience.",
        source="external_review",
        namespace="examples/sample",
        priority="high",
        labels=["product-review", "required"],
    )

    description = _build_description(requirement)

    assert description == "Create an operative post-install experience."
    assert "Source:" not in description
    assert "Namespace:" not in description
    assert "Priority:" not in description
    assert "Labels:" not in description


def test_label_ids_for_maps_requirement_labels_to_trello_label_ids() -> None:
    provider = TrelloProvider(
        config={
            "list_id": "list-123",
            "labels": {
                "product-review": "label-review",
                "required": "label-required",
            },
        },
        env={"TRELLO_API_KEY": "key", "TRELLO_API_TOKEN": "token"},
    )

    label_ids = provider._label_ids_for(["product-review", "missing", "required"])

    assert label_ids == ["label-review", "label-required"]


def test_configured_label_id_resolves_logical_label_names() -> None:
    provider = TrelloProvider(
        config={
            "list_id": "list-123",
            "labels": {
                "product": "label-product",
            },
        },
        env={"TRELLO_API_KEY": "key", "TRELLO_API_TOKEN": "token"},
    )

    assert provider._configured_label_id("product") == "label-product"
    assert provider._configured_label_id("missing") is None


def test_configured_list_id_resolves_logical_list_names() -> None:
    provider = TrelloProvider(
        config={
            "list_id": "list-todo",
            "lists": {
                "todo": "list-todo",
                "doing": "list-doing",
            },
        },
        env={"TRELLO_API_KEY": "key", "TRELLO_API_TOKEN": "token"},
    )

    assert provider._configured_list_id("doing") == "list-doing"
    assert provider._configured_list_id("missing") is None


def test_card_matches_label_by_id_labels_or_embedded_labels() -> None:
    assert _card_matches_label({"idLabels": ["label-product"]}, "label-product") is True
    assert _card_matches_label({"labels": [{"id": "label-product"}]}, "label-product") is True
    assert _card_matches_label({"idLabels": ["label-other"]}, "label-product") is False
    assert _card_matches_label({"idLabels": []}, None) is True


def test_card_matches_member() -> None:
    assert _card_matches_member({"idMembers": ["member-1"]}, "member-1") is True
    assert _card_matches_member({"idMembers": ["member-2"]}, "member-1") is False
    assert _card_matches_member({}, None) is True


@pytest.mark.parametrize("stable", [False, True])
def test_update_requirement_tasks_replaces_managed_checklist_and_preserves_completion(stable) -> None:
    target_index = 1 if stable else 0
    checklists = [
        {
            "id": "tasks-old",
            "name": "Tasks",
            "checkItems": [
                {"id": "task-old", "name": "[id: keep] Existing" if stable else "Existing", "state": "complete"},
                {"id": "task-removed", "name": "Removed", "state": "incomplete"},
            ],
        },
        {"id": "manual", "name": "Manual", "checkItems": []},
    ]
    created: list[dict[str, str]] = []

    def respond(request: httpx.Request) -> httpx.Response:
        if request.method == "GET" and request.url.path == "/1/cards/card-1":
            return httpx.Response(200, json={"id": "card-1", "name": "Item", "closed": False})
        if request.method == "GET" and request.url.path == "/1/cards/card-1/checklists":
            if created:
                return httpx.Response(
                    200, json=[checklists[1], {"id": "tasks-new", "name": "Tasks", "checkItems": created}]
                )
            return httpx.Response(200, json=checklists)
        if request.method == "DELETE":
            assert request.url.path == "/1/checklists/tasks-old"
            return httpx.Response(200, json={})
        if request.url.path == "/1/cards/card-1/checklists":
            return httpx.Response(200, json={"id": "tasks-new"})
        if request.url.path == "/1/checklists/tasks-new/checkItems":
            name = json.loads(request.content)["name"]
            task = {"id": f"new-{len(created)}", "name": name, "state": "incomplete"}
            created.append(task)
            return httpx.Response(200, json=task)
        assert request.url.path == f"/1/cards/card-1/checkItem/new-{target_index}"
        created[target_index]["state"] = "complete"
        return httpx.Response(200, json=created[target_index])

    provider = TrelloProvider(
        {"list_id": "list-1"},
        {"TRELLO_API_KEY": "key", "TRELLO_API_TOKEN": "token"},
        transport=httpx.MockTransport(respond),
    )

    status = asyncio.run(
        provider.update_requirement_tasks(
            CreatedItem(provider="trello", id="card-1", title="Item"),
            Requirement(
                title="Item",
                tasks=(
                    [WorkTask(id="other", title="Renamed"), WorkTask(id="keep", title="Renamed")]
                    if stable
                    else [WorkTask(title="Existing"), WorkTask(title="Added")]
                ),
            ),
        )
    )

    if stable:
        assert [(task.id, task.title, task.done) for task in status.tasks] == [
            ("other", "Renamed", False),
            ("keep", "Renamed", True),
        ]
        checklists = [{"name": "Tasks", "checkItems": created}]
        assert _find_task(checklists, "keep")["id"] == "new-1"
        assert _find_task(checklists, "new-1")["name"] == "[id: keep] Renamed"
    else:
        assert [(task.title, task.done) for task in status.tasks] == [("Existing", True), ("Added", False)]


def test_discover_items_filters_member_list_and_label() -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/1/lists/list-todo":
            return httpx.Response(200, json={"idBoard": "board-1"})
        if request.url.path == "/1/boards/board-1/members":
            return httpx.Response(
                200,
                json=[
                    {"id": "member-1", "username": "nanielito", "fullName": "Daniel Ramirez"},
                    {"id": "member-2", "username": "other", "fullName": "Other User"},
                ],
            )
        assert request.url.path == "/1/boards/board-1/cards"
        return httpx.Response(
            200,
            json=[
                {
                    "id": "card-1",
                    "name": "Matching card",
                    "shortUrl": "https://trello.com/c/abc",
                    "url": "https://trello.com/c/abc/1-matching",
                    "closed": False,
                    "idLabels": ["label-feature"],
                    "idMembers": ["member-1"],
                    "idList": "list-doing",
                },
                {
                    "id": "closed",
                    "name": "Archived",
                    "closed": True,
                    "idLabels": ["label-feature"],
                    "idMembers": ["member-1"],
                    "idList": "list-doing",
                },
                {
                    "id": "unlabeled",
                    "name": "No label",
                    "idMembers": ["member-1"],
                    "idList": "list-doing",
                },
                {
                    "id": "card-2",
                    "name": "Other member",
                    "closed": False,
                    "idLabels": ["label-feature"],
                    "idMembers": ["member-2"],
                    "idList": "list-doing",
                },
                {
                    "id": "card-3",
                    "name": "Other list",
                    "closed": False,
                    "idLabels": ["label-feature"],
                    "idMembers": ["member-1"],
                    "idList": "list-todo",
                },
            ],
        )

    provider = TrelloProvider(
        config={
            "list_id": "list-todo",
            "lists": {"doing": "list-doing"},
            "labels": {"feature": "label-feature"},
        },
        env={"TRELLO_API_KEY": "key", "TRELLO_API_TOKEN": "token"},
        transport=httpx.MockTransport(respond),
    )

    items = asyncio.run(provider.discover_items("feature", "@nanielito", "doing"))

    assert [item.id for item in items] == ["card-1"]
    assert items[0].url == "https://trello.com/c/abc"


def test_claim_item_assigns_authenticated_member() -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/1/lists/list-1":
            return httpx.Response(200, json={"idBoard": "board-1"})
        if request.url.path == "/1/members/me":
            return httpx.Response(200, json={"id": "member-1"})
        if request.url.path == "/1/cards/card-1/idMembers":
            assert request.url.params["value"] == "member-1"
            return httpx.Response(200, json={})
        if request.url.path == "/1/cards/card-1/checklists":
            return httpx.Response(200, json=[])
        return httpx.Response(200, json={"id": "card-1", "name": "Claim me", "closed": False})

    provider = TrelloProvider(
        {"list_id": "list-1"},
        {"TRELLO_API_KEY": "key", "TRELLO_API_TOKEN": "token"},
        transport=httpx.MockTransport(respond),
    )

    status = asyncio.run(provider.claim_item(CreatedItem(provider="trello", id="card-1", title="Claim me")))

    assert status.id == "card-1"


def test_discover_items_resolves_me() -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/1/lists/list-todo":
            return httpx.Response(200, json={"idBoard": "board-1"})
        if request.url.path == "/1/members/me":
            return httpx.Response(200, json={"id": "member-1"})
        return httpx.Response(
            200,
            json=[
                {
                    "id": "card-1",
                    "name": "My card",
                    "url": "https://trello.com/c/xyz/1-my-card",
                    "closed": False,
                    "idMembers": ["member-1"],
                    "idList": "list-todo",
                }
            ],
        )

    provider = TrelloProvider(
        config={"list_id": "list-todo"},
        env={"TRELLO_API_KEY": "key", "TRELLO_API_TOKEN": "token"},
        transport=httpx.MockTransport(respond),
    )

    items = asyncio.run(provider.discover_items(assignee_ref="@me"))

    assert [item.id for item in items] == ["card-1"]
    assert items[0].url == "https://trello.com/c/xyz/1-my-card"


def test_task_statuses_from_checklists_preserves_check_item_ids() -> None:
    statuses = _task_statuses_from_checklists(
        [
            {
                "checkItems": [
                    {"id": "task-1", "name": "Add status panel", "state": "complete"},
                    {"id": "task-2", "name": "Remove empty template", "state": "incomplete"},
                ]
            }
        ]
    )

    assert statuses[0].id == "task-1"
    assert statuses[0].done is True
    assert statuses[1].id == "task-2"
    assert statuses[1].done is False


def test_find_task_matches_by_id_exact_title_or_unique_partial() -> None:
    checklists = [
        {
            "checkItems": [
                {"id": "task-1", "name": "Add status panel", "state": "incomplete"},
                {"id": "task-2", "name": "Remove empty template", "state": "complete"},
            ]
        }
    ]

    assert _find_task(checklists, "task-1")["name"] == "Add status panel"
    assert _find_task(checklists, "Remove empty template")["id"] == "task-2"
    assert _find_task(checklists, "status panel")["id"] == "task-1"


@pytest.mark.parametrize(
    ("filters", "path", "payload"),
    [
        ({}, "lists/list", {"idBoard": " "}),
        ({"assignee_ref": "@me"}, "members/me", {"id": 42}),
        ({"assignee_ref": "user"}, "boards/board/members", [{"username": "user", "id": None}]),
        ({"assignee_ref": "user"}, "boards/board/members", [{"username": ["private"]}]),
        ({"label_ref": "bug"}, "boards/board/labels", {"detail": "private"}),
        ({"label_ref": "bug"}, "boards/board/labels", [{"name": "bug", "id": ""}]),
    ],
)
def test_discovery_rejects_invalid_lookup_data(filters, path, payload):
    def respond(request: httpx.Request) -> httpx.Response:
        if request.url.path == f"/1/{path}":
            return httpx.Response(200, json=payload)
        assert request.url.path == "/1/lists/list"
        return httpx.Response(200, json={"idBoard": "board"})

    provider = TrelloProvider(
        {"list_id": "list"},
        {"TRELLO_API_KEY": "key", "TRELLO_API_TOKEN": "token"},
        transport=httpx.MockTransport(respond),
    )
    with pytest.raises(ValueError, match="^Invalid Trello") as error:
        asyncio.run(provider.discover_items(**filters))
    assert "private" not in str(error.value)


@pytest.mark.parametrize("bad_response", [[], {"id": " "}, {"id": 42}])
def test_invalid_checklist_preserves_created_card(bad_response):
    def respond(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/1/cards":
            return httpx.Response(201, json={"id": "card"})
        assert request.url.path == "/1/cards/card/checklists"
        return httpx.Response(201, json=bad_response)

    provider = TrelloProvider(
        {"list_id": "list"},
        {"TRELLO_API_KEY": "key", "TRELLO_API_TOKEN": "token"},
        transport=httpx.MockTransport(respond),
    )
    requirement = Requirement(title="Demo", tasks=[WorkTask(title="Review")])
    with pytest.raises(CreationError) as error:
        asyncio.run(provider.create_requirement(requirement))
    assert error.value.item == CreatedItem(provider="trello", id="card", title="Demo")


@pytest.mark.parametrize("payload", [None, [None], [{"checkItems": ["private"]}], [{"name": "Tasks"}]])
def test_invalid_checklists_stop_task_update_before_writes(payload):
    def respond(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        if request.url.path == "/1/cards/card":
            return httpx.Response(200, json={"id": "card"})
        assert request.url.path == "/1/cards/card/checklists"
        return httpx.Response(200, content=json.dumps(payload))

    provider = TrelloProvider(
        {"list_id": "list"},
        {"TRELLO_API_KEY": "key", "TRELLO_API_TOKEN": "token"},
        transport=httpx.MockTransport(respond),
    )
    item = CreatedItem(provider="trello", id="card", title="Demo")
    with pytest.raises(ValueError, match="^Invalid Trello (collection|id)$"):
        asyncio.run(
            provider.update_requirement_tasks(item, Requirement(title="Demo", tasks=[WorkTask(title="Review")]))
        )


@pytest.mark.parametrize("operation", ["comment_item", "move_item"])
@pytest.mark.parametrize("valid", [True, False])
def test_card_mutation_response(operation, valid):
    def respond(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            assert valid
            if request.url.path == "/1/cards/card/checklists":
                return httpx.Response(200, json=[])
            assert request.url.path == "/1/cards/card"
            return httpx.Response(200, json={"id": "card", "name": "Updated"})
        if operation == "comment_item":
            assert (request.method, request.url.path) == ("POST", "/1/cards/card/actions/comments")
            assert json.loads(request.content) == {"text": "value"}
        else:
            assert (request.method, request.url.path) == ("PUT", "/1/cards/card")
            assert json.loads(request.content) == {"idList": "value"}
        return httpx.Response(200, json={"id": "result"} if valid else ["private"])

    provider = TrelloProvider(
        {"list_id": "list"},
        {"TRELLO_API_KEY": "key", "TRELLO_API_TOKEN": "token"},
        transport=httpx.MockTransport(respond),
    )
    item = CreatedItem(provider="trello", id="card", title="Demo")
    mutation = getattr(provider, operation)(item, "value")
    if valid:
        assert asyncio.run(mutation).title == "Updated"
    else:
        with pytest.raises(ValueError, match="^Invalid Trello object$"):
            asyncio.run(mutation)
