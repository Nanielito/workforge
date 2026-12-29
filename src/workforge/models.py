from typing import Literal

from pydantic import BaseModel, Field, SerializerFunctionWrapHandler, model_serializer

Priority = Literal["low", "medium", "high", "urgent"]


# Use type comments so Pydantic keeps deriving serialization schemas from model fields.
class WorkTask(BaseModel):
    title: str
    done: bool = False
    id: str | None = None

    @model_serializer(mode="wrap")
    def _serialize(self, handler: SerializerFunctionWrapHandler):
        # type: (...) -> dict[str, object]
        data: dict[str, object] = handler(self)
        if self.id is None:
            data.pop("id", None)
        return data


class Requirement(BaseModel):
    title: str
    description: str = ""
    source: str = "manual"
    namespace: str = "default"
    priority: Priority = "medium"
    milestone: str | None = None
    labels: list[str] = Field(default_factory=list)
    tasks: list[WorkTask] = Field(default_factory=list)
    technical_references: list[str] = Field(default_factory=list)
    requirement_id: str | None = None
    depends_on: list[str] = Field(default_factory=list)

    @model_serializer(mode="wrap")
    def _serialize(self, handler: SerializerFunctionWrapHandler):
        # type: (...) -> dict[str, object]
        data: dict[str, object] = handler(self)
        if not self.technical_references:
            data.pop("technical_references", None)
        if self.requirement_id is None:
            data.pop("requirement_id", None)
        if not self.depends_on:
            data.pop("depends_on", None)
        return data


class CreatedItem(BaseModel):
    provider: str
    id: str
    url: str | None = None
    title: str


class TaskStatus(BaseModel):
    id: str | None = None
    title: str
    done: bool = False


class PullRequestDraft(BaseModel):
    repository: str
    head_ref: str
    base_ref: str
    title: str
    body: str
    draft: bool = False


class WorkflowRun(BaseModel):
    id: int = Field(gt=0)
    workflow: str | None
    branch: str | None
    head_sha: str
    url: str
    status: str
    conclusion: str | None


class PullRequestSummary(BaseModel):
    number: int
    url: str
    head_ref: str
    base_ref: str
    draft: bool = Field(default=False, exclude=True)


class PullRequestCheck(BaseModel):
    name: str
    status: str
    conclusion: str | None


class PullRequestContext(BaseModel):
    number: int
    url: str
    state: Literal["open", "closed"]
    draft: bool
    merged: bool
    base_ref: str
    head_ref: str
    head_sha: str
    checks: list[PullRequestCheck] = Field(default_factory=list)


class ItemStatus(BaseModel):
    provider: str
    id: str
    url: str | None = None
    title: str
    closed: bool = False
    tasks: list[TaskStatus] = Field(default_factory=list)

    @property
    def completed_tasks(self) -> int:
        return sum(1 for task in self.tasks if task.done)


class ItemClosure(BaseModel):
    item: ItemStatus
    action: Literal["preview", "closed", "already_closed"]
    reason: Literal["completed", "not_planned"]
    comment: str | None = None


class TaskUpdateComparison(BaseModel):
    repository: str
    project_number: int
    current: ItemStatus
    projected: ItemStatus
    changed: bool


class DocumentationImpact(BaseModel):
    provider: str
    item_id: str
    document: str
    reason: str
    provenance: str
    evidence: str | None = None


class ProviderCheck(BaseModel):
    provider: str
    ok: bool
    message: str
