from typing import Any

import httpx

from workforge.core.tasks import split_task_title, task_completion, task_text
from workforge.models import CreatedItem, ItemStatus, ProviderCheck, Requirement, TaskStatus
from workforge.providers.base import CreationError, DependencyError, PlanningProvider

_DEPENDENCIES = "Dependencies (WorkForge)"
_DEPENDENCY_LINK = "[WorkForge prerequisite]("


class TrelloProvider(PlanningProvider):
    name = "trello"
    supports_dependencies = True
    dependency_preview_note = (
        "Trello represents dependencies with a Dependencies (WorkForge) checklist and card backlinks. "
        "These links do not enforce a block."
    )

    def __init__(
        self,
        config: dict[str, Any],
        env: dict[str, str],
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self.config = config
        self.env = env
        self.api_key = env.get("TRELLO_API_KEY", "")
        self.api_token = env.get("TRELLO_API_TOKEN", "")
        self.list_id = config.get("list_id", "")
        self.labels = config.get("labels", {})
        self.lists = config.get("lists", {})
        self.base_url = "https://api.trello.com/1"
        self.transport = transport

    async def check(self) -> ProviderCheck:
        if error := self._configuration_error():
            return ProviderCheck(provider=self.name, ok=False, message=error)
        if (
            not isinstance(self.list_id, str)
            or not self.list_id.isascii()
            or not self.list_id.replace("-", "").isalnum()
        ):
            return ProviderCheck(provider=self.name, ok=False, message="Invalid providers.trello.list_id.")

        try:
            async with self._client() as client:
                response = await client.get(f"/lists/{self.list_id}", params={"fields": "closed"})
                response.raise_for_status()
                closed = response.json()["closed"]
        except httpx.HTTPStatusError as exc:
            return ProviderCheck(
                provider=self.name,
                ok=False,
                message=f"Trello could not read the destination list (HTTP {exc.response.status_code}).",
            )
        except (httpx.RequestError, ValueError, KeyError, TypeError):
            return ProviderCheck(provider=self.name, ok=False, message="Trello could not verify the destination list.")

        if closed is not False:
            return ProviderCheck(
                provider=self.name, ok=False, message="The Trello destination list is closed or invalid."
            )
        return ProviderCheck(
            provider=self.name, ok=True, message="Trello read access verified for the destination list."
        )

    def _configuration_error(self) -> str | None:
        credentials = {"TRELLO_API_KEY": self.api_key, "TRELLO_API_TOKEN": self.api_token}
        required = {**credentials, "providers.trello.list_id": self.list_id}
        missing = [name for name, value in required.items() if not value]
        if missing:
            return f"Missing configuration: {', '.join(missing)}"
        for name, value in credentials.items():
            if not value.isascii() or not value.isprintable():
                return f"Invalid configuration: {name} must contain only printable ASCII characters."
        return None

    async def create_requirement(self, requirement: Requirement) -> CreatedItem:
        if error := self._configuration_error():
            raise CreationError(error)

        async with self._client() as client:
            card = await self._create_card(client, requirement)
            item = CreatedItem(
                provider=self.name,
                id=card["id"],
                url=card.get("shortUrl") or card.get("url"),
                title=requirement.title,
            )
            if requirement.tasks:
                try:
                    checklist = await self._create_checklist(client, item.id)
                    for task in requirement.tasks:
                        await self._create_check_item(client, checklist["id"], task_text(task))
                except (httpx.HTTPError, ValueError, KeyError, TypeError):
                    raise CreationError("Trello card created, but writing its task checklist failed.", item) from None

        return item

    async def add_dependency(self, item: CreatedItem, prerequisite: CreatedItem) -> None:
        if error := self._configuration_error():
            raise DependencyError(error)
        if any(ref.provider != self.name for ref in (item, prerequisite)):
            raise DependencyError("Trello dependencies require two Trello cards.")

        step = "read card URLs"
        try:
            async with self._client() as client:
                urls = []
                for ref in (item, prerequisite):
                    url = ref.url
                    if not url:
                        card = await self._get_card(client, ref.id)
                        url = card.get("shortUrl") or card.get("url")
                    if not url:
                        raise DependencyError("Trello requires card URLs for dependency checklist items and backlinks.")
                    urls.append(url)
                blocked_url, prerequisite_url = urls

                step = "add the Dependencies checklist item"
                checklists = await self._get_card_checklists(client, item.id)
                matching = [checklist for checklist in checklists if checklist.get("name") == _DEPENDENCIES]
                if len(matching) > 1:
                    raise DependencyError(f"Trello found multiple {_DEPENDENCIES} checklists on the blocked card.")
                checklist = matching[0] if matching else await self._create_checklist(client, item.id, _DEPENDENCIES)
                link = f"{_DEPENDENCY_LINK}{prerequisite_url})"
                if not any(entry.get("name") == link for entry in checklist.get("checkItems", [])):
                    await self._create_check_item(client, _required_text(checklist, "id"), link)

                step = "add the dependency backlink attachment"
                path = f"/cards/{prerequisite.id}/attachments"
                response = await client.get(path)
                response.raise_for_status()
                if not any(attachment.get("url") == blocked_url for attachment in _objects(response.json())):
                    response = await client.post(path, params={"url": blocked_url})
                    response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise DependencyError(f"Trello could not {step} (HTTP {exc.response.status_code}).") from None
        except (httpx.RequestError, ValueError, KeyError, TypeError, AttributeError):
            raise DependencyError(f"Trello could not {step}. Check network access and card permissions.") from None

    async def get_item_status(self, item: CreatedItem) -> ItemStatus:
        if error := self._configuration_error():
            raise RuntimeError(error)

        async with self._client() as client:
            card = await self._get_card(client, item.id)
            checklists = await self._get_card_checklists(client, item.id)

        tasks = _task_statuses_from_checklists(checklists)

        return ItemStatus(
            provider=self.name,
            id=card["id"],
            url=card.get("shortUrl") or card.get("url") or item.url,
            title=card.get("name") or item.title,
            closed=bool(card.get("closed")),
            tasks=tasks,
        )

    async def update_requirement_tasks(self, item: CreatedItem, requirement: Requirement) -> ItemStatus:
        if error := self._configuration_error():
            raise RuntimeError(error)

        async with self._client() as client:
            card = await self._get_card(client, item.id)
            checklists = await self._get_card_checklists(client, item.id)
            managed = [checklist for checklist in checklists if checklist.get("name") == "Tasks"]
            managed_ids = [_required_text(checklist, "id") for checklist in managed]
            completed = task_completion(
                requirement.tasks,
                [
                    (entry["name"], entry.get("state") == "complete")
                    for checklist in managed
                    for entry in checklist.get("checkItems", [])
                ],
            )
            updated_checklists = [checklist for checklist in checklists if checklist not in managed]
            if requirement.tasks:
                checklist = await self._create_checklist(client, item.id)
                for task, done in zip(requirement.tasks, completed, strict=False):
                    created = await self._create_check_item(client, checklist["id"], task_text(task))
                    if done:
                        await self._update_check_item_state(client, item.id, _required_text(created, "id"), "complete")
            for checklist_id in managed_ids:
                await self._delete_checklist(client, checklist_id)
            if requirement.tasks:
                updated_checklists = await self._get_card_checklists(client, item.id)

        return ItemStatus(
            provider=self.name,
            id=card["id"],
            url=card.get("shortUrl") or card.get("url") or item.url,
            title=card.get("name") or item.title,
            closed=bool(card.get("closed")),
            tasks=_task_statuses_from_checklists(updated_checklists),
        )

    async def complete_task(self, item: CreatedItem, task_ref: str) -> ItemStatus:
        if error := self._configuration_error():
            raise RuntimeError(error)

        async with self._client() as client:
            card = await self._get_card(client, item.id)
            checklists = await self._get_card_checklists(client, item.id)
            task = _find_task(checklists, task_ref)
            await self._update_check_item_state(client, item.id, _required_text(task, "id"), "complete")
            updated_checklists = await self._get_card_checklists(client, item.id)

        return ItemStatus(
            provider=self.name,
            id=card["id"],
            url=card.get("shortUrl") or card.get("url") or item.url,
            title=card.get("name") or item.title,
            closed=bool(card.get("closed")),
            tasks=_task_statuses_from_checklists(updated_checklists),
        )

    async def comment_item(self, item: CreatedItem, text: str) -> ItemStatus:
        if error := self._configuration_error():
            raise RuntimeError(error)

        async with self._client() as client:
            await self._comment_card(client, item.id, text)

        return await self.get_item_status(item)

    async def move_item(self, item: CreatedItem, status_ref: str) -> ItemStatus:
        if error := self._configuration_error():
            raise RuntimeError(error)

        list_id = self._configured_list_id(status_ref) or status_ref

        async with self._client() as client:
            await self._move_card(client, item.id, list_id)

        return await self.get_item_status(item)

    async def claim_item(self, item: CreatedItem, assignee_ref: str = "@me") -> ItemStatus:
        if error := self._configuration_error():
            raise RuntimeError(error)

        async with self._client() as client:
            board_id = await self._get_board_id_for_list(client, self.list_id)
            member_id = await self._resolve_member_id(client, board_id, assignee_ref)
            response = await client.post(
                f"/cards/{item.id}/idMembers",
                params={"value": member_id},
            )
            response.raise_for_status()

        return await self.get_item_status(item)

    async def discover_items(
        self,
        label_ref: str | None = None,
        assignee_ref: str | None = None,
        status_ref: str | None = None,
    ) -> list[CreatedItem]:
        if error := self._configuration_error():
            raise RuntimeError(error)

        async with self._client() as client:
            board_id = await self._get_board_id_for_list(client, self.list_id)
            label_id = await self._resolve_label_id(client, board_id, label_ref) if label_ref else None
            member_id = await self._resolve_member_id(client, board_id, assignee_ref) if assignee_ref else None
            list_id = self._configured_list_id(status_ref) or status_ref if status_ref else None
            cards = await self._get_board_cards(client, board_id)

        discovered_cards = [
            card
            for card in cards
            if not card.get("closed")
            and _card_matches_label(card, label_id)
            and _card_matches_member(card, member_id)
            and (list_id is None or card.get("idList") == list_id)
        ]

        return [
            CreatedItem(
                provider=self.name,
                id=card["id"],
                url=card.get("shortUrl") or card.get("url"),
                title=card["name"],
            )
            for card in discovered_cards
        ]

    def _client(self) -> httpx.AsyncClient:
        authorization = f'OAuth oauth_consumer_key="{self.api_key}", oauth_token="{self.api_token}"'
        return httpx.AsyncClient(
            base_url=self.base_url,
            timeout=20,
            transport=self.transport,
            headers={"Authorization": authorization},
        )

    async def _create_card(self, client: httpx.AsyncClient, requirement: Requirement) -> dict[str, Any]:
        description = _build_description(requirement)
        label_ids = self._label_ids_for(requirement.labels)
        response = await client.post(
            "/cards",
            json={
                "idList": self.list_id,
                "name": requirement.title,
                "desc": description,
                "idLabels": label_ids,
            },
        )
        response.raise_for_status()
        return _identified_object(response.json())

    def _label_ids_for(self, label_names: list[str]) -> list[str]:
        if not isinstance(self.labels, dict):
            return []

        return [
            label_id
            for label_name in label_names
            if isinstance(label_id := self.labels.get(label_name), str) and label_id
        ]

    def _configured_label_id(self, label_ref: str) -> str | None:
        if not isinstance(self.labels, dict):
            return None

        value = self.labels.get(label_ref)
        if isinstance(value, str) and value:
            return value

        return None

    def _configured_list_id(self, list_ref: str) -> str | None:
        if not isinstance(self.lists, dict):
            return None

        value = self.lists.get(list_ref)
        if isinstance(value, str) and value:
            return value

        return None

    async def _create_checklist(
        self,
        client: httpx.AsyncClient,
        card_id: str,
        name: str = "Tasks",
    ) -> dict[str, Any]:
        response = await client.post(
            f"/cards/{card_id}/checklists",
            json={"name": name},
        )
        response.raise_for_status()
        return _identified_object(response.json())

    async def _create_check_item(self, client: httpx.AsyncClient, checklist_id: str, name: str) -> dict[str, Any]:
        response = await client.post(
            f"/checklists/{checklist_id}/checkItems",
            json={"name": name},
        )
        response.raise_for_status()
        return _object(response.json())

    async def _delete_checklist(self, client: httpx.AsyncClient, checklist_id: str) -> None:
        response = await client.delete(f"/checklists/{checklist_id}")
        response.raise_for_status()

    async def _get_card(self, client: httpx.AsyncClient, card_id: str) -> dict[str, Any]:
        response = await client.get(
            f"/cards/{card_id}",
            params={"fields": "id,name,closed,shortUrl,url"},
        )
        response.raise_for_status()
        return _identified_object(response.json())

    async def _get_card_checklists(self, client: httpx.AsyncClient, card_id: str) -> list[dict[str, Any]]:
        response = await client.get(
            f"/cards/{card_id}/checklists",
            params={"checkItems": "all"},
        )
        response.raise_for_status()
        checklists = _objects(response.json())
        for checklist in checklists:
            for entry in _objects(checklist.get("checkItems", [])):
                _required_text(entry, "name")
        return checklists

    async def _get_board_id_for_list(self, client: httpx.AsyncClient, list_id: str) -> str:
        response = await client.get(
            f"/lists/{list_id}",
            params={"fields": "idBoard"},
        )
        response.raise_for_status()
        return _required_text(_object(response.json()), "idBoard")

    async def _get_board_cards(self, client: httpx.AsyncClient, board_id: str) -> list[dict[str, Any]]:
        response = await client.get(
            f"/boards/{board_id}/cards",
            params={"fields": "id,name,closed,shortUrl,url,idLabels,labels,idMembers,idList"},
        )
        response.raise_for_status()
        cards = _objects(response.json())
        for card in cards:
            _required_text(card, "id")
            _required_text(card, "name")
        return cards

    async def _resolve_member_id(self, client: httpx.AsyncClient, board_id: str, member_ref: str) -> str:
        if member_ref.casefold() == "@me":
            response = await client.get(
                "/members/me",
                params={"fields": "id"},
            )
            response.raise_for_status()
            return _required_text(_object(response.json()), "id")

        response = await client.get(
            f"/boards/{board_id}/members",
            params={"fields": "id,username,fullName"},
        )
        response.raise_for_status()
        expected = member_ref.removeprefix("@").casefold()
        matches = [
            member
            for member in _objects(response.json())
            if member.get("id") == member_ref
            or _optional_text(member, "username").casefold() == expected
            or _optional_text(member, "fullName").casefold() == expected
        ]
        if len(matches) == 1:
            return _required_text(matches[0], "id")
        if len(matches) > 1:
            raise ValueError(f"Multiple Trello members matched: {member_ref}")
        raise ValueError(f"Trello member not found: {member_ref}")

    async def _get_board_labels(self, client: httpx.AsyncClient, board_id: str) -> list[dict[str, Any]]:
        response = await client.get(
            f"/boards/{board_id}/labels",
            params={"fields": "id,name,color"},
        )
        response.raise_for_status()
        return _objects(response.json())

    async def _resolve_label_id(self, client: httpx.AsyncClient, board_id: str, label_ref: str) -> str:
        configured_label_id = self._configured_label_id(label_ref)
        if configured_label_id:
            return configured_label_id

        labels = await self._get_board_labels(client, board_id)
        exact_matches = [
            label
            for label in labels
            if label.get("id") == label_ref or _optional_text(label, "name").casefold() == label_ref.casefold()
        ]

        if len(exact_matches) == 1:
            return _required_text(exact_matches[0], "id")
        if len(exact_matches) > 1:
            raise ValueError(f"Multiple Trello labels matched: {label_ref}")

        raise ValueError(f"Trello label not found: {label_ref}")

    async def _update_check_item_state(
        self,
        client: httpx.AsyncClient,
        card_id: str,
        check_item_id: str,
        state: str,
    ) -> dict[str, Any]:
        response = await client.put(
            f"/cards/{card_id}/checkItem/{check_item_id}",
            json={"state": state},
        )
        response.raise_for_status()
        return _object(response.json())

    async def _comment_card(self, client: httpx.AsyncClient, card_id: str, text: str) -> dict[str, Any]:
        response = await client.post(
            f"/cards/{card_id}/actions/comments",
            json={"text": text},
        )
        response.raise_for_status()
        return _object(response.json())

    async def _move_card(self, client: httpx.AsyncClient, card_id: str, list_id: str) -> dict[str, Any]:
        response = await client.put(
            f"/cards/{card_id}",
            json={"idList": list_id},
        )
        response.raise_for_status()
        return _object(response.json())


def _object(value: object) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError("Invalid Trello object")
    return value


def _identified_object(value: object) -> dict[str, Any]:
    data = _object(value)
    _required_text(data, "id")
    return data


def _objects(value: object) -> list[dict[str, Any]]:
    if not isinstance(value, list) or not all(isinstance(entry, dict) for entry in value):
        raise ValueError("Invalid Trello collection")
    return value


def _optional_text(data: dict[str, Any], field: str) -> str:
    value = data.get(field, "")
    if not isinstance(value, str):
        raise ValueError(f"Invalid Trello {field}")
    return value


def _required_text(data: dict[str, Any], field: str) -> str:
    value = _optional_text(data, field)
    if not value.strip():
        raise ValueError(f"Invalid Trello {field}")
    return value


def _task_entries(checklists: list[dict[str, Any]]) -> list[tuple[dict[str, Any], str | None, str]]:
    return [
        (entry, *_check_item_identity(checklist, entry))
        for checklist in checklists
        for entry in checklist.get("checkItems", [])
        if not (
            checklist.get("name") == _DEPENDENCIES
            and entry.get("name", "").startswith(_DEPENDENCY_LINK)
            and entry["name"].endswith(")")
        )
    ]


def _task_statuses_from_checklists(checklists: list[dict[str, Any]]) -> list[TaskStatus]:
    return [
        TaskStatus(
            id=logical_id or check_item.get("id"),
            title=title,
            done=check_item.get("state") == "complete",
        )
        for check_item, logical_id, title in _task_entries(checklists)
    ]


def _check_item_identity(checklist: dict[str, Any], entry: dict[str, Any]) -> tuple[str | None, str]:
    text = entry.get("name", "")
    return split_task_title(text) if checklist.get("name") == "Tasks" else (None, text)


def _card_matches_label(card: dict[str, Any], label_id: str | None) -> bool:
    if label_id is None:
        return True

    if label_id in card.get("idLabels", []):
        return True

    return any(label.get("id") == label_id for label in card.get("labels", []))


def _card_matches_member(card: dict[str, Any], member_id: str | None) -> bool:
    return member_id is None or member_id in card.get("idMembers", [])


def _find_task(checklists: list[dict[str, Any]], task_ref: str) -> dict[str, Any]:
    tasks = _task_entries(checklists)

    logical = [task for task, task_id, _ in tasks if task_id == task_ref]
    exact_matches = logical or [
        task for task, _, title in tasks if task.get("id") == task_ref or title.casefold() == task_ref.casefold()
    ]
    if len(exact_matches) == 1:
        return exact_matches[0]
    if len(exact_matches) > 1:
        raise ValueError(f"Multiple tasks matched exactly: {task_ref}")

    partial_matches = [task for task, _, title in tasks if task_ref.casefold() in title.casefold()]
    if len(partial_matches) == 1:
        return partial_matches[0]
    if len(partial_matches) > 1:
        titles = ", ".join(task.get("name", "") for task in partial_matches)
        raise ValueError(f"Multiple tasks matched '{task_ref}': {titles}")

    raise ValueError(f"Task not found: {task_ref}")


def _build_description(requirement: Requirement) -> str:
    parts = [
        requirement.description,
    ]
    return "\n".join(part for part in parts if part)
