import re

from workforge.core.parser import fenced_lines
from workforge.core.tasks import split_task_title, task_completion, task_text
from workforge.models import Requirement, TaskStatus
from workforge.providers.base import ItemLookupError

_TASK_PATTERN = re.compile(r"^- \[([ xX])\] (.+)$")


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
    found_tasks = False
    in_tasks = False
    lines = body.splitlines()
    fenced, _ = fenced_lines(lines)
    for line_index, line in enumerate(lines):
        if line_index in fenced:
            continue
        if line.strip() == "## Tasks":
            if found_tasks:
                raise ItemLookupError("Multiple GitHub task sections. Merge them into one ## Tasks section.")
            found_tasks = True
            in_tasks = True
            continue
        if in_tasks and line.startswith("## "):
            in_tasks = False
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
