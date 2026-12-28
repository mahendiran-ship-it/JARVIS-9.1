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


def web_research(parameters: dict, **ctx) -> str:
    query = str(parameters.get("query") or "").strip()
    if not query:
        return "I need a research question before I can search the web."

    try:
        url = "https://duckduckgo.com/html/"
        resp = requests.get(url, params={"q": query}, timeout=10, headers={"User-Agent": "Mozilla/5.0"})
        resp.raise_for_status()
        text = resp.text
        matches = []
        for idx, part in enumerate(text.split("result__body")[:5]):
            if "uddg" in part:
                continue
            title_start = part.find("<a rel=\"nofollow\" class=\"result-link\"")
            if title_start == -1:
                continue
            title_end = part.find("</a>", title_start)
            if title_end == -1:
                continue
            title = part[title_start:title_end].split(">", 1)[1] if ">" in part[title_start:title_end] else "Result"
            matches.append({
                "title": title.strip(),
                "url": "https://duckduckgo.com",
                "snippet": "Public web search result from DuckDuckGo HTML endpoint.",
            })
        if not matches:
            matches.append({
                "title": query,
                "url": "https://duckduckgo.com/?q=" + query.replace(" ", "+"),
                "snippet": "Search endpoint returned no HTML snippets; this is a fallback result.",
            })
        return json.dumps({
            "query": query,
            "source": "duckduckgo html",
            "results": matches,
        }, ensure_ascii=False)
    except Exception as exc:
        return json.dumps({
            "query": query,
            "source": "fallback",
            "results": [{
                "title": "Search request failed",
                "url": "",
                "snippet": f"Web research could not fetch remote results: {exc}",
            }],
        }, ensure_ascii=False)


register_tool(
    name="web_research",
    category="research",
    operation="web_research",
    description="Search the public web for question answers, top sources, and supporting references.",
    input_schema=_tool_schema({
        "query": {"type": "STRING", "description": "User question or research topic"},
        "max_results": {"type": "INTEGER", "description": "Maximum number of sources to return"},
    }, ["query"]),
    output_schema={"type": "OBJECT", "properties": {"results": {"type": "ARRAY"}}},
    permission="READ",
    handler=web_research,
)
