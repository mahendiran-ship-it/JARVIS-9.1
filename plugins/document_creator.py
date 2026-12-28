"""
JARVIS plugin: document_creator
Creates PDF, Word (.docx) and Excel (.xlsx) files by voice and saves them
in the user's Documents folder.

Install once:
    pip install reportlab python-docx openpyxl

Drop this file into the plugins folder (same place as the template).
No other file needs to change.
"""

import os
import re
import sys
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

PLUGIN = {
    "name": "document_creator",
    "description": (
        "Creates a PDF, Word (.docx) or Excel (.xlsx) file and saves it in the user's "
        "Documents folder. Use for requests like 'create a pdf of limitations of AI', "
        "'make a word document about climate change', 'create an excel sheet of monthly "
        "expenses'. YOU must write the complete, well-structured content yourself and pass "
        "it in 'content' - never leave it empty. For PDF/Word use simple markdown: '# ' "
        "heading, '## ' subheading, '- ' bullets, '1. ' numbered items, blank line between "
        "paragraphs, **bold** for emphasis. For Excel put one row per line and separate "
        "cells with '|' (first line = column headers). Do NOT use this to open or edit an "
        "existing file."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "file_type": {
                "type": "STRING",
                "description": "One of: pdf, word (or docx), excel (or xlsx). Default pdf.",
            },
            "title": {
                "type": "STRING",
                "description": "Document title, e.g. 'Limitations of AI'. Also used for the file name.",
            },
            "content": {
                "type": "STRING",
                "description": "Full body text you wrote, in the simple markdown / table format described above.",
            },
            "filename": {
                "type": "STRING",
                "description": "Optional file name without extension. Defaults to the title.",
            },
            "open_after": {
                "type": "BOOLEAN",
                "description": "Open the file after creating it. Default false.",
            },
        },
        "required": ["file_type", "title", "content"],
    },
}


# ----------------------------------------------------------------- helpers

def _documents_dir() -> Path:
    """Real Documents folder (handles OneDrive redirection on Windows)."""
    if sys.platform.startswith("win"):
        try:
            import ctypes
            from ctypes import wintypes

            buf = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
            # CSIDL_PERSONAL = 5 (My Documents)
            if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0 and buf.value:
                return Path(buf.value)
        except Exception:
            pass
    docs = Path.home() / "Documents"
    docs.mkdir(parents=True, exist_ok=True)
    return docs


def _safe_name(name: str) -> str:
    name = re.sub(r'[\\/:*?"<>|\r\n\t]', "", name).strip().strip(".")
    name = re.sub(r"\s+", "_", name)
    return name[:80] or f"document_{datetime.now():%Y%m%d_%H%M%S}"


def _unique_path(folder: Path, base: str, ext: str) -> Path:
    path = folder / f"{base}{ext}"
    i = 2
    while path.exists():
        path = folder / f"{base}_{i}{ext}"
        i += 1
    return path


def _normalize_type(file_type: str) -> str:
    t = (file_type or "pdf").strip().lower().lstrip(".")
    if t in ("pdf",):
        return "pdf"
    if t in ("word", "docx", "doc", "document", "word document"):
        return "docx"
    if t in ("excel", "xlsx", "xls", "spreadsheet", "sheet"):
        return "xlsx"
    return ""


def _parse_blocks(content: str):
    """Turn simple markdown into [(kind, text)] with kinds h1/h2/h3/bullet/number/para."""
    blocks = []
    for raw in content.replace("\r\n", "\n").split("\n"):
        line = raw.rstrip()
        if not line.strip():
            continue
        s = line.strip()
        m = re.match(r"^(#{1,3})\s+(.*)$", s)
        if m:
            blocks.append((f"h{len(m.group(1))}", m.group(2).strip()))
        elif re.match(r"^[-*\u2022]\s+", s):
            blocks.append(("bullet", re.sub(r"^[-*\u2022]\s+", "", s)))
        elif re.match(r"^\d+[.)]\s+", s):
            blocks.append(("number", s))
        else:
            blocks.append(("para", s))
    return blocks


def _rl_inline(text: str) -> str:
    """Escape text for reportlab and convert **bold** to <b>."""
    text = escape(text)
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)


# ----------------------------------------------------------------- builders

def _build_pdf(path: Path, title: str, content: str):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    styles = getSampleStyleSheet()
    body = ParagraphStyle("Body", parent=styles["BodyText"], fontSize=11, leading=15, spaceAfter=6)
    bullet = ParagraphStyle("Bul", parent=body, leftIndent=18, bulletIndent=6, spaceAfter=3)
    number = ParagraphStyle("Num", parent=body, leftIndent=18, spaceAfter=3)

    doc = SimpleDocTemplate(
        str(path), pagesize=A4, title=title,
        leftMargin=2.2 * cm, rightMargin=2.2 * cm, topMargin=2 * cm, bottomMargin=2 * cm,
    )
    story = [Paragraph(_rl_inline(title), styles["Title"]), Spacer(1, 10)]
    for kind, text in _parse_blocks(content):
        if kind == "h1":
            story.append(Paragraph(_rl_inline(text), styles["Heading1"]))
        elif kind == "h2":
            story.append(Paragraph(_rl_inline(text), styles["Heading2"]))
        elif kind == "h3":
            story.append(Paragraph(_rl_inline(text), styles["Heading3"]))
        elif kind == "bullet":
            story.append(Paragraph(_rl_inline(text), bullet, bulletText="\u2022"))
        elif kind == "number":
            story.append(Paragraph(_rl_inline(text), number))
        else:
            story.append(Paragraph(_rl_inline(text), body))
    doc.build(story)


def _add_runs(paragraph, text: str):
    """Add text to a python-docx paragraph, honouring **bold**."""
    for i, part in enumerate(re.split(r"\*\*(.+?)\*\*", text)):
        if part:
            run = paragraph.add_run(part)
            run.bold = (i % 2 == 1)


def _build_docx(path: Path, title: str, content: str):
    from docx import Document

    doc = Document()
    doc.add_heading(title, level=0)
    for kind, text in _parse_blocks(content):
        if kind in ("h1", "h2", "h3"):
            doc.add_heading(text, level=int(kind[1]))
        elif kind == "bullet":
            _add_runs(doc.add_paragraph(style="List Bullet"), text)
        elif kind == "number":
            _add_runs(doc.add_paragraph(style="List Number"), re.sub(r"^\d+[.)]\s+", "", text))
        else:
            _add_runs(doc.add_paragraph(), text)
    doc.save(str(path))


def _to_cell(value: str):
    v = value.strip()
    if re.fullmatch(r"-?\d+", v):
        return int(v)
    if re.fullmatch(r"-?\d+\.\d+", v):
        return float(v)
    return v


def _build_xlsx(path: Path, title: str, content: str):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = (re.sub(r"[\\/*?:\[\]]", "", title)[:31] or "Sheet1")

    rows = []
    for line in content.replace("\r\n", "\n").split("\n"):
        if not line.strip():
            continue
        # skip markdown table separator rows like |---|---|
        if re.fullmatch(r"[\s|:\-]+", line):
            continue
        line = line.strip().strip("|")
        sep = "|" if "|" in line else ","
        rows.append([_to_cell(c) for c in line.split(sep)])

    for r in rows:
        ws.append(r)

    if rows:
        for cell in ws[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="1F4E78")
            cell.alignment = Alignment(horizontal="center")
        ws.freeze_panes = "A2"
        for col in range(1, ws.max_column + 1):
            longest = max(
                (len(str(c.value)) for c in ws[get_column_letter(col)] if c.value is not None),
                default=8,
            )
            ws.column_dimensions[get_column_letter(col)].width = min(max(longest + 3, 10), 60)
    wb.save(str(path))


_BUILDERS = {
    "pdf": (".pdf", _build_pdf, "reportlab", "PDF"),
    "docx": (".docx", _build_docx, "python-docx", "Word document"),
    "xlsx": (".xlsx", _build_xlsx, "openpyxl", "Excel sheet"),
}


# ----------------------------------------------------------------- entry point

def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        kind = _normalize_type(parameters.get("file_type", "pdf"))
        if not kind:
            return "Sir, I can create PDF, Word or Excel files. Which one would you like?"

        title = (parameters.get("title") or "").strip() or "Untitled Document"
        content = (parameters.get("content") or "").strip()
        if not content:
            return "Sir, I have no content to put in the file. Please tell me the topic again."

        ext, builder, package, label = _BUILDERS[kind]
        folder = _documents_dir()
        base = _safe_name(parameters.get("filename") or title)
        path = _unique_path(folder, base, ext)

        try:
            builder(path, title, content)
        except ImportError:
            return (
                f"Sir, the {package} library is missing. "
                f"Please run: pip install {package}"
            )

        if parameters.get("open_after"):
            try:
                if sys.platform.startswith("win"):
                    os.startfile(str(path))  # type: ignore[attr-defined]
                elif sys.platform == "darwin":
                    os.system(f'open "{path}"')
                else:
                    os.system(f'xdg-open "{path}"')
            except Exception:
                pass

        result_text = f"Done, sir. Your {label} '{path.name}' is saved in your Documents folder."
    except Exception as e:
        return f"Sir, document_creator failed: {e}"

    if player:
        try:
            player.write_log(f"JARVIS: {result_text} ({path})")
        except Exception:
            pass
    return result_text
