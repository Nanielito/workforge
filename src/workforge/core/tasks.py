import re
from collections import Counter, defaultdict, deque

from workforge.models import WorkTask


_TAG = re.compile(r"\[id: ([A-Za-z0-9][A-Za-z0-9_-]*)\] (.+)")


def split_task_title(text: str) -> tuple[str | None, str]:
    match = _TAG.fullmatch(text)
    return (match[1], match[2]) if match else (None, text)


def task_text(task: WorkTask) -> str:
    return f"[id: {task.id}] {task.title}" if task.id else task.title


def task_completion(tasks: list[WorkTask], previous: list[tuple[str, bool]]) -> list[bool]:
    by_id: dict[str, list[bool]] = defaultdict(list)
    legacy: dict[str, deque[bool]] = defaultdict(deque)
    for text, done in previous:
        task_id, title = split_task_title(text)
        if task_id is None:
            legacy[title.casefold()].append(done)
        else:
            by_id[task_id].append(done)

    incoming_titles = Counter(task.title.casefold() for task in tasks)
    result = []
    for task in tasks:
        title = task.title.casefold()
        if task.id in by_id:
            states = by_id[task.id]
            if len(states) != 1:
                raise ValueError(f"Duplicate existing task ID: {task.id}")
            result.append(states[0])
        elif legacy[title] and (task.id is None or (incoming_titles[title] == 1 and len(legacy[title]) == 1)):
            result.append(legacy[title].popleft())
        else:
            result.append(task.done)
    return result
