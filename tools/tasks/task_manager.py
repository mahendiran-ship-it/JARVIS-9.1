from __future__ import annotations

import json
from typing import Any

from tools.registry import register_tool


def _tool_schema(props: dict[str, Any], required: list[str] | None = None) -> dict:
    return {
        "type": "OBJECT",
        "properties": props,
        "required": required or list(props.keys()),
    }


def task_list(parameters: dict, **ctx) -> str:
    return json.dumps({"tasks": [], "status": "available"}, ensure_ascii=False)


def task_create(parameters: dict, **ctx) -> str:
    return json.dumps({"status": "created", "task": parameters}, ensure_ascii=False)


def task_complete(parameters: dict, **ctx) -> str:
    return json.dumps({"status": "completed", "task_id": parameters.get("task_id")}, ensure_ascii=False)


def task_update(parameters: dict, **ctx) -> str:
    return json.dumps({"status": "updated", "task_id": parameters.get("task_id")}, ensure_ascii=False)


register_tool(
    name="task_list",
    category="tasks",
    operation="task_list",
    description="List local tasks and upcoming work items for the user.",
    input_schema=_tool_schema({"status": {"type": "STRING", "description": "Optional task status filter"}}),
    output_schema={"type": "OBJECT", "properties": {"tasks": {"type": "ARRAY"}}},
    permission="READ",
    handler=task_list,
)

register_tool(
    name="task_create",
    category="tasks",
    operation="task_create",
    description="Create a new task after confirmation.",
    input_schema=_tool_schema({
        "title": {"type": "STRING", "description": "Task title"},
        "due": {"type": "STRING", "description": "Due date if known"},
    }, ["title"]),
    output_schema={"type": "OBJECT", "properties": {"status": {"type": "STRING"}}},
    permission="WRITE",
    handler=task_create,
)

register_tool(
    name="task_complete",
    category="tasks",
    operation="task_complete",
    description="Mark a task as complete after user confirmation.",
    input_schema=_tool_schema({"task_id": {"type": "STRING", "description": "Task identifier"}}, ["task_id"]),
    output_schema={"type": "OBJECT", "properties": {"status": {"type": "STRING"}}},
    permission="WRITE",
    handler=task_complete,
)

register_tool(
    name="task_update",
    category="tasks",
    operation="task_update",
    description="Update an existing task heading, notes, or status.",
    input_schema=_tool_schema({
        "task_id": {"type": "STRING", "description": "Task identifier"},
        "title": {"type": "STRING", "description": "New task title"},
    }, ["task_id"]),
    output_schema={"type": "OBJECT", "properties": {"status": {"type": "STRING"}}},
    permission="WRITE",
    handler=task_update,
)
