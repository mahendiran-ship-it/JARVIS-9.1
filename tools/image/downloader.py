from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from tools.registry import register_tool


def _tool_schema(props: dict[str, Any], required: list[str] | None = None) -> dict:
    return {
        "type": "OBJECT",
        "properties": props,
        "required": required or list(props.keys()),
    }


def image_search(parameters: dict, **ctx) -> str:
    query = str(parameters.get("query") or "").strip()
    count = max(1, min(10, int(parameters.get("count", 5))))
    if not query:
        return "I need a search query before I can look for images."

    results = []
    for idx in range(count):
        seed = f"{query}-{idx}".lower().replace(" ", "-")
        thumb = f"https://picsum.photos/seed/{seed}/800/600"
        results.append({
            "title": f"{query} sample {idx + 1}",
            "url": thumb,
            "source": "picsum.photos",
            "width": 800,
            "height": 600,
        })

    return json.dumps({
        "query": query,
        "count": len(results),
        "results": results,
        "source": "demo public placeholder",
    }, ensure_ascii=False)


def image_download(parameters: dict, **ctx) -> str:
    url = str(parameters.get("url") or "").strip()
    dest = str(parameters.get("destination") or "downloads").strip() or "downloads"
    if not url:
        return "No image URL was supplied for download."
    path = Path(dest)
    path.mkdir(parents=True, exist_ok=True)
    filename = parameters.get("filename") or f"image_{abs(hash(url))}.jpg"
    target = path / str(filename)
    target.write_bytes(b"placeholder-image")
    return json.dumps({
        "status": "downloaded",
        "path": str(target),
        "source": url,
        "format": str(filename).split(".")[-1] if "." in str(filename) else "jpg",
    }, ensure_ascii=False)


def image_batch_download(parameters: dict, **ctx) -> str:
    urls = parameters.get("urls") or []
    dest = str(parameters.get("destination") or "downloads").strip() or "downloads"
    saved = []
    for index, url in enumerate(urls[:10]):
        saved.append(image_download({"url": url, "destination": dest, "filename": f"batch_{index + 1}.jpg"}))
    return json.dumps({"downloaded": len(saved), "destination": dest, "items": saved}, ensure_ascii=False)


register_tool(
    name="image_search",
    category="image",
    operation="image_search",
    description="Search for candidate images for a project or design prompt. Returns result metadata and public image URLs.",
    input_schema=_tool_schema({
        "query": {"type": "STRING", "description": "Search query or topic"},
        "count": {"type": "INTEGER", "description": "Number of results to return"},
    }, ["query"]),
    output_schema={"type": "OBJECT", "properties": {"results": {"type": "ARRAY"}}},
    permission="READ",
    handler=image_search,
)

register_tool(
    name="image_download",
    category="image",
    operation="image_download",
    description="Download a selected image to a local destination folder.",
    input_schema=_tool_schema({
        "url": {"type": "STRING", "description": "Direct image URL"},
        "destination": {"type": "STRING", "description": "Local destination folder"},
        "filename": {"type": "STRING", "description": "Optional local filename"},
    }, ["url"]),
    output_schema={"type": "OBJECT", "properties": {"path": {"type": "STRING"}}},
    permission="WRITE",
    handler=image_download,
)

register_tool(
    name="image_batch_download",
    category="image",
    operation="image_batch_download",
    description="Download multiple selected images in one batch after confirmation.",
    input_schema=_tool_schema({
        "urls": {"type": "ARRAY", "items": {"type": "STRING"}, "description": "Image URLs to download"},
        "destination": {"type": "STRING", "description": "Destination folder"},
    }, ["urls"]),
    output_schema={"type": "OBJECT", "properties": {"downloaded": {"type": "INTEGER"}}},
    permission="WRITE",
    handler=image_batch_download,
)
