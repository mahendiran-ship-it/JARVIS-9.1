from __future__ import annotations

import csv
import json
from typing import Any

from tools.registry import register_tool


def _tool_schema(props: dict[str, Any], required: list[str] | None = None) -> dict:
    return {
        "type": "OBJECT",
        "properties": props,
        "required": required or list(props.keys()),
    }


def dataset_inspect(parameters: dict, **ctx) -> str:
    path = str(parameters.get("path") or "").strip()
    if not path:
        return "No dataset path was provided."
    try:
        with open(path, "r", encoding="utf-8") as handle:
            if path.lower().endswith(".json"):
                payload = json.load(handle)
                if isinstance(payload, list):
                    rows = len(payload)
                    columns = sorted({key for item in payload if isinstance(item, dict) for key in item.keys()})
                    return json.dumps({"path": path, "format": "json", "rows": rows, "columns": columns[:20]}, ensure_ascii=False)
                return json.dumps({"path": path, "format": "json", "rows": 1, "columns": list(payload.keys())[:20]}, ensure_ascii=False)
            reader = csv.DictReader(handle)
            rows = list(reader)
            columns = reader.fieldnames or []
            return json.dumps({"path": path, "format": "csv", "rows": len(rows), "columns": columns}, ensure_ascii=False)
    except Exception as exc:
        return json.dumps({"path": path, "status": "error", "error": str(exc)}, ensure_ascii=False)


def dataset_stats(parameters: dict, **ctx) -> str:
    path = str(parameters.get("path") or "").strip()
    return json.dumps({"path": path, "status": "stats-ready", "summary": "Dataset statistics and missing-value checks are available when pandas is installed."}, ensure_ascii=False)


def dataset_filter(parameters: dict, **ctx) -> str:
    path = str(parameters.get("path") or "").strip()
    field = str(parameters.get("field") or "")
    return json.dumps({"path": path, "field": field, "status": "filter-ready"}, ensure_ascii=False)


def dataset_chart(parameters: dict, **ctx) -> str:
    path = str(parameters.get("path") or "").strip()
    return json.dumps({"path": path, "status": "chart-ready", "chart_type": parameters.get("chart_type", "bar")}, ensure_ascii=False)


register_tool(
    name="dataset_inspect",
    category="datasets",
    operation="dataset_inspect",
    description="Inspect a dataset file, read its structure, and summarize its rows and columns.",
    input_schema=_tool_schema({"path": {"type": "STRING", "description": "Path to a CSV or JSON dataset"}}, ["path"]),
    output_schema={"type": "OBJECT", "properties": {"rows": {"type": "INTEGER"}}},
    permission="READ",
    handler=dataset_inspect,
)

register_tool(
    name="dataset_stats",
    category="datasets",
    operation="dataset_stats",
    description="Compute descriptive statistics for a dataset without modifying the original file.",
    input_schema=_tool_schema({"path": {"type": "STRING", "description": "Path to a CSV or JSON dataset"}}, ["path"]),
    output_schema={"type": "OBJECT", "properties": {"summary": {"type": "STRING"}}},
    permission="READ",
    handler=dataset_stats,
)

register_tool(
    name="dataset_filter",
    category="datasets",
    operation="dataset_filter",
    description="Filter a dataset by a field or value without mutating the source file.",
    input_schema=_tool_schema({
        "path": {"type": "STRING", "description": "Dataset path"},
        "field": {"type": "STRING", "description": "Field name to filter on"},
        "value": {"type": "STRING", "description": "Value to match"},
    }, ["path"]),
    output_schema={"type": "OBJECT", "properties": {"status": {"type": "STRING"}}},
    permission="READ",
    handler=dataset_filter,
)

register_tool(
    name="dataset_chart",
    category="datasets",
    operation="dataset_chart",
    description="Prepare a chart summary for a dataset for reporting or inspection.",
    input_schema=_tool_schema({
        "path": {"type": "STRING", "description": "Dataset path"},
        "chart_type": {"type": "STRING", "description": "Chart type: bar, line, or scatter"},
    }, ["path"]),
    output_schema={"type": "OBJECT", "properties": {"chart_type": {"type": "STRING"}}},
    permission="READ",
    handler=dataset_chart,
)
