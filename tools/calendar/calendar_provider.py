from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from tools.calendar.tamil_calendar import get_tamil_date, format_tamil_date_brief
from tools.registry import register_tool


def _tool_schema(props: dict[str, Any], required: list[str] | None = None) -> dict:
    return {
        "type": "OBJECT",
        "properties": props,
        "required": required or list(props.keys()),
    }


def calendar_list(parameters: dict, **ctx) -> str:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    return json.dumps({"timestamp": now, "events": [], "source": "local calendar provider"}, ensure_ascii=False)


def calendar_search(parameters: dict, **ctx) -> str:
    term = str(parameters.get("query") or "").strip()
    return json.dumps({"query": term, "events": [], "source": "local calendar provider"}, ensure_ascii=False)


def calendar_create(parameters: dict, **ctx) -> str:
    return json.dumps({"status": "planned", "message": "Calendar event creation requires confirmation before it is sent to an external calendar service."}, ensure_ascii=False)


def tamil_calendar_read(parameters: dict, **ctx) -> str:
    td = get_tamil_date()
    return json.dumps({
        "date": td.gregorian.isoformat(),
        "tamil_month": td.tamil_month_en,
        "tamil_day": td.tamil_day,
        "natchathiram": td.natchathiram_en,
        "summary": format_tamil_date_brief(td),
    }, ensure_ascii=False)


register_tool(
    name="calendar_list",
    category="calendar",
    operation="calendar_list",
    description="List upcoming or current calendar entries for the active provider.",
    input_schema=_tool_schema({"range_days": {"type": "INTEGER", "description": "Number of days to list"}}),
    output_schema={"type": "OBJECT", "properties": {"events": {"type": "ARRAY"}}},
    permission="READ",
    handler=calendar_list,
)

register_tool(
    name="calendar_search",
    category="calendar",
    operation="calendar_search",
    description="Search calendar entries by title, date, or keyword.",
    input_schema=_tool_schema({"query": {"type": "STRING", "description": "Search term or date text"}}),
    output_schema={"type": "OBJECT", "properties": {"events": {"type": "ARRAY"}}},
    permission="READ",
    handler=calendar_search,
)

register_tool(
    name="calendar_create",
    category="calendar",
    operation="calendar_create",
    description="Create a calendar event in an external calendar provider after confirmation.",
    input_schema=_tool_schema({
        "title": {"type": "STRING", "description": "Event title"},
        "start": {"type": "STRING", "description": "Event start time in ISO format"},
        "end": {"type": "STRING", "description": "Event end time in ISO format"},
    }, ["title", "start"]),
    output_schema={"type": "OBJECT", "properties": {"status": {"type": "STRING"}}},
    permission="EXTERNAL_ACTION",
    handler=calendar_create,
)

register_tool(
    name="tamil_calendar_read",
    category="calendar",
    operation="tamil_calendar_read",
    description="Read the current Tamil calendar date and festival information for the configured location.",
    input_schema=_tool_schema({}),
    output_schema={"type": "OBJECT", "properties": {"tamil_month": {"type": "STRING"}}},
    permission="READ",
    handler=tamil_calendar_read,
)
