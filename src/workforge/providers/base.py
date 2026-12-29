from abc import ABC, abstractmethod

from workforge.models import (
    CreatedItem,
    ItemClosure,
    ItemStatus,
    ProviderCheck,
    PullRequestContext,
    PullRequestDraft,
    PullRequestSummary,
    Requirement,
    TaskUpdateComparison,
    WorkflowRun,
)


class CreationError(RuntimeError):
    """Safe creation diagnostic, optionally carrying a confirmed provider item."""

    def __init__(self, message: str, item: CreatedItem | None = None):
        super().__init__(message)
        self.item = item


class DependencyError(RuntimeError):
    """Dependency failure whose message is safe to show to the user."""


class ItemLookupError(RuntimeError):
    """Provider lookup failure whose message is safe to show to the user."""


class PlanningProvider(ABC):
    name: str
    supports_dependencies = False
    dependency_preview_note: str | None = None

    @abstractmethod
    async def check(self) -> ProviderCheck:
        raise NotImplementedError

    @abstractmethod
    async def create_requirement(self, requirement: Requirement) -> CreatedItem:
        raise NotImplementedError

    async def add_dependency(self, item: CreatedItem, prerequisite: CreatedItem) -> None:
        """Link an item to an item that blocks it."""
        raise NotImplementedError

    async def compare_task_update(self, item: CreatedItem, requirement: Requirement) -> TaskUpdateComparison:
        raise ItemLookupError("Task update comparison is only supported for GitHub.")

    @abstractmethod
    async def update_requirement_tasks(self, item: CreatedItem, requirement: Requirement) -> ItemStatus:
        raise NotImplementedError

    @abstractmethod
    async def get_item_status(self, item: CreatedItem) -> ItemStatus:
        raise NotImplementedError

    async def get_item_status_by_id(self, item_id: str) -> ItemStatus:
        raise ItemLookupError(f"{self.name} requires a saved source for item context.")

    async def close_item(
        self,
        item_id: str,
        reason: str,
        *,
        comment: str | None = None,
        execute: bool = False,
    ) -> ItemClosure:
        raise ItemLookupError(f"{self.name} does not support item closure.")

    async def get_pull_request_context(self, number: str) -> PullRequestContext:
        raise ItemLookupError(f"{self.name} does not support pull request context.")

    async def workflow_runs(
        self,
        *,
        branch: str | None = None,
        workflow: str | None = None,
        sha: str | None = None,
        run_id: int | None = None,
    ) -> list[WorkflowRun]:
        raise ItemLookupError(f"{self.name} does not support workflow runs.")

    async def list_open_pull_requests(self, head: str, base: str | None = None) -> list[PullRequestSummary]:
        raise ItemLookupError(f"{self.name} does not support pull request discovery.")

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
        raise ItemLookupError(f"{self.name} does not support pull request creation.")

    @abstractmethod
    async def complete_task(self, item: CreatedItem, task_ref: str) -> ItemStatus:
        raise NotImplementedError

    @abstractmethod
    async def comment_item(self, item: CreatedItem, text: str) -> ItemStatus:
        raise NotImplementedError

    @abstractmethod
    async def move_item(self, item: CreatedItem, status_ref: str) -> ItemStatus:
        raise NotImplementedError

    @abstractmethod
    async def claim_item(self, item: CreatedItem, assignee_ref: str = "@me") -> ItemStatus:
        raise NotImplementedError

    @abstractmethod
    async def discover_items(
        self,
        label_ref: str | None = None,
        assignee_ref: str | None = None,
        status_ref: str | None = None,
    ) -> list[CreatedItem]:
        raise NotImplementedError
