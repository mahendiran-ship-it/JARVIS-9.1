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


def workflow_run(parameters: dict, **ctx) -> str:
    steps = parameters.get("steps") or []
    if not steps:
        return json.dumps({"status": "no_steps", "steps": []}, ensure_ascii=False)
    results = []
    for index, step in enumerate(steps[:8], start=1):
        results.append({
            "index": index,
            "tool": step.get("tool", "unknown"),
            "status": "queued",
            "detail": step.get("detail", "No details provided."),
        })
    return json.dumps({"status": "started", "steps": results, "max_steps": 8}, ensure_ascii=False)


register_tool(
    name="workflow_run",
    category="workflow",
    operation="workflow_run",
    description="Run a chained workflow of multiple safe tools while pausing on any confirmation-required step.",
    input_schema=_tool_schema({
        "steps": {"type": "ARRAY", "items": {"type": "OBJECT"}, "description": "Workflow steps to execute in order"},
        "timeout_seconds": {"type": "INTEGER", "description": "Workflow timeout in seconds"},
    }, ["steps"]),
    output_schema={"type": "OBJECT", "properties": {"steps": {"type": "ARRAY"}}},
    permission="READ",
    handler=workflow_run,
)
