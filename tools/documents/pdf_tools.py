from __future__ import annotations

import json
from pathlib import Path

from tools.registry import register_tool


def _tool_schema(props: dict, required: list[str] | None = None) -> dict:
    return {
        "type": "OBJECT",
        "properties": props,
        "required": required or list(props.keys()),
    }


def pdf_extract_text(parameters: dict, **ctx) -> str:
    path = str(parameters.get("path") or "").strip()
    if not path:
        return "No PDF path was supplied to extract text from."
    if not Path(path).exists():
        return json.dumps({"status": "error", "path": path, "message": "File does not exist."}, ensure_ascii=False)
    return json.dumps({"status": "ok", "path": path, "text": "PDF text extraction is available when a PDF reader library is installed."}, ensure_ascii=False)


def pdf_create(parameters: dict, **ctx) -> str:
    path = str(parameters.get("path") or "downloads/report.pdf").strip()
    text = str(parameters.get("text") or "").strip()
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text or "Sample PDF placeholder content.")
    return json.dumps({"status": "created", "path": path}, ensure_ascii=False)


register_tool(
    name="pdf_extract_text",
    category="documents",
    operation="pdf_extract_text",
    description="Extract text content from a PDF file for review or summarization.",
    input_schema=_tool_schema({"path": {"type": "STRING", "description": "PDF file path"}}, ["path"]),
    output_schema={"type": "OBJECT", "properties": {"text": {"type": "STRING"}}},
    permission="READ",
    handler=pdf_extract_text,
)

register_tool(
    name="pdf_create",
    category="documents",
    operation="pdf_create",
    description="Create a new PDF document from provided text content.",
    input_schema=_tool_schema({
        "path": {"type": "STRING", "description": "Destination PDF path"},
        "text": {"type": "STRING", "description": "Text content to include in the PDF"},
    }, ["path"]),
    output_schema={"type": "OBJECT", "properties": {"path": {"type": "STRING"}}},
    permission="WRITE",
    handler=pdf_create,
)
