from __future__ import annotations

import json
from typing import Any

import requests

from tools.registry import register_tool


def _tool_schema(props: dict[str, Any], required: list[str] | None = None) -> dict:
    return {
        "type": "OBJECT",
        "properties": props,
        "required": required or list(props.keys()),
    }


def database_search(parameters: dict, **ctx) -> str:
    query = str(parameters.get("query") or "").strip()
    if not query:
        return "I need a database query before I can search public sources."
    try:
        url = "https://api.github.com/search/repositories"
        resp = requests.get(url, params={"q": query, "per_page": 5}, timeout=10)
        resp.raise_for_status()
        payload = resp.json()
        items = [
            {
                "name": item.get("full_name"),
                "url": item.get("html_url"),
                "description": item.get("description"),
                "stars": item.get("stargazers_count"),
            }
            for item in payload.get("items", [])
        ]
        return json.dumps({"query": query, "results": items, "source": "GitHub public API"}, ensure_ascii=False)
    except Exception as exc:
        return json.dumps({"query": query, "results": [], "source": "fallback", "error": str(exc)}, ensure_ascii=False)


def database_export(parameters: dict, **ctx) -> str:
    data = parameters.get("data") or []
    path = str(parameters.get("path") or "downloads/database_export.json")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
    return json.dumps({"status": "exported", "path": path, "rows": len(data) if isinstance(data, list) else 0}, ensure_ascii=False)


register_tool(
    name="database_search",
    category="database",
    operation="database_search",
    description="Search public, open data or public APIs for structured records and metadata.",
    input_schema=_tool_schema({
        "query": {"type": "STRING", "description": "Search or keyword to use in public databases"},
        "limit": {"type": "INTEGER", "description": "Max number of results"},
    }, ["query"]),
    output_schema={"type": "OBJECT", "properties": {"results": {"type": "ARRAY"}}},
    permission="READ",
    handler=database_search,
)

register_tool(
    name="database_export",
    category="database",
    operation="database_export",
    description="Export public dataset search results to a local JSON file after approval.",
    input_schema=_tool_schema({
        "data": {"type": "ARRAY", "description": "Rows or records to export"},
        "path": {"type": "STRING", "description": "Destination path for the exported file"},
    }, ["data"]),
    output_schema={"type": "OBJECT", "properties": {"path": {"type": "STRING"}}},
    permission="WRITE",
    handler=database_export,
)
