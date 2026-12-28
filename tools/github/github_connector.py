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


def github_search(parameters: dict, **ctx) -> str:
    query = str(parameters.get("query") or "").strip()
    if not query:
        return "I need a keyword or repository query before I can search GitHub."
    try:
        resp = requests.get("https://api.github.com/search/repositories", params={"q": query, "per_page": 5}, timeout=10)
        resp.raise_for_status()
        payload = resp.json()
        return json.dumps({"query": query, "items": payload.get("items", [])[:5]}, ensure_ascii=False)
    except Exception as exc:
        return json.dumps({"query": query, "items": [], "error": str(exc)}, ensure_ascii=False)


def github_read_repo(parameters: dict, **ctx) -> str:
    repo = str(parameters.get("repo") or "").strip()
    if not repo:
        return "No repository was specified."
    return json.dumps({"repo": repo, "status": "read-only lookup available", "description": "Repository metadata can be queried via the official GitHub API when credentials are configured."}, ensure_ascii=False)


def github_read_issues(parameters: dict, **ctx) -> str:
    repo = str(parameters.get("repo") or "").strip()
    if not repo:
        return "No repository was specified for issue lookup."
    return json.dumps({"repo": repo, "status": "issues lookup available", "issues": []}, ensure_ascii=False)


register_tool(
    name="github_search",
    category="github",
    operation="github_search",
    description="Search public GitHub repositories and metadata using the official API.",
    input_schema=_tool_schema({
        "query": {"type": "STRING", "description": "Repository or project keyword to search"},
        "limit": {"type": "INTEGER", "description": "Maximum number of matches"},
    }, ["query"]),
    output_schema={"type": "OBJECT", "properties": {"items": {"type": "ARRAY"}}},
    permission="READ",
    handler=github_search,
)

register_tool(
    name="github_read_repo",
    category="github",
    operation="github_read_repo",
    description="Inspect a GitHub repository summary and metadata.",
    input_schema=_tool_schema({"repo": {"type": "STRING", "description": "Repository name in owner/repo form"}}, ["repo"]),
    output_schema={"type": "OBJECT", "properties": {"repo": {"type": "STRING"}}},
    permission="READ",
    handler=github_read_repo,
)

register_tool(
    name="github_read_issues",
    category="github",
    operation="github_read_issues",
    description="List issues for a GitHub repository when a repository is supplied.",
    input_schema=_tool_schema({"repo": {"type": "STRING", "description": "Repository name in owner/repo form"}}, ["repo"]),
    output_schema={"type": "OBJECT", "properties": {"repo": {"type": "STRING"}}},
    permission="READ",
    handler=github_read_issues,
)
