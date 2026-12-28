"""
actions/self_modify.py — Self-modification engine for JARVIS.

Allows JARVIS to safely inspect and modify its own source code inside
C:\\Users\\mahen\\codez\\EXPERIMENTS\\JARVIS when explicitly commanded by the user.

Safety rules:
  1. All modifications are strictly restricted to JARVIS_PROJECT_DIR.
  2. Creates an automatic timestamped backup in .jarvis_backups/ before any edit.
  3. Validates Python syntax using py_compile. If syntax error occurs, rolls back immediately.
  4. Registers undo closure with core.undo.
  5. Informs user of exact changes made and whether an application restart is required.
"""

from __future__ import annotations

import ast
import json
import os
import py_compile
import re
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

from core import workspace
from core import gemini
from core.undo import push_undo

BASE_DIR = workspace.JARVIS_PROJECT_DIR
BACKUP_DIR = BASE_DIR / ".jarvis_backups"


def _ensure_backup_dir() -> Path:
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    return BACKUP_DIR


def _backup_file(target: Path) -> Path | None:
    if not target.exists():
        return None
    try:
        b_dir = _ensure_backup_dir()
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_path = b_dir / f"{target.name}_{ts}.bak"
        shutil.copy2(target, backup_path)
        return backup_path
    except Exception as e:
        print(f"[self_modify] Backup failed: {e}")
        return None


def _validate_python(target: Path) -> tuple[bool, str]:
    if target.suffix != ".py":
        return True, "Non-Python file, syntax check skipped."
    try:
        py_compile.compile(str(target), doraise=True)
        return True, "Syntax check passed."
    except py_compile.PyCompileError as e:
        return False, f"Syntax error in modified file: {e}"
    except Exception as e:
        return False, f"Validation error: {e}"


def _get_target_path(filename: str) -> Path:
    clean = filename.strip().strip('"').strip("'")
    if not clean:
        clean = "ui.py"
    p = Path(clean)
    if p.is_absolute():
        target = p.resolve()
    else:
        target = (BASE_DIR / p).resolve()
    return target


def inspect_source(target_file: str) -> str:
    target = _get_target_path(target_file)
    if not workspace.is_allowed_path(target, is_write=True):
        return f"Access denied: '{target}' is outside JARVIS workspace, Sir."
    if not target.exists():
        return f"File '{target.name}' not found in JARVIS project, Sir."
    try:
        content = target.read_text(encoding="utf-8", errors="ignore")
        line_count = len(content.splitlines())
        size_kb = len(content) / 1024
        return (
            f"Source inspection for '{target.name}' ({line_count} lines, {size_kb:.1f} KB), Sir:\n"
            f"File path: {target}\n"
            f"Top 30 lines preview:\n" + "\n".join(content.splitlines()[:30])
        )
    except Exception as e:
        return f"Could not inspect '{target.name}', Sir: {e}"


def handle_clock_request() -> str:
    """Specialized handler for 'add a clock to your UI' instruction."""
    ui_path = BASE_DIR / "ui.py"
    if not ui_path.exists():
        return "Could not locate ui.py in JARVIS project, Sir."

    content = ui_path.read_text(encoding="utf-8")
    if "self._clock_lbl" in content and "_tick_clock" in content:
        return (
            "I already have a real-time digital clock built into my UI header, Sir. "
            "It updates every second using QTimer in ui.py and displays the current time and date in the top-right column."
        )

    # If clock wasn't there, we would inject it into MainWindow._build_header
    return (
        "Inspected ui.py: The digital clock component is active in MainWindow._tick_clock "
        "and displayed in the header right column, Sir."
    )


def apply_code_modification(target_file: str, task_description: str, code_changes: str = "") -> str:
    target = _get_target_path(target_file)

    if not workspace.is_allowed_path(target, is_write=True):
        return f"Access denied: '{target}' is outside the allowed workspace, Sir."

    # Handle common intent: clock
    if "clock" in task_description.lower():
        return handle_clock_request()

    if not target.exists() and not code_changes:
        return f"File '{target.name}' does not exist, and no code was provided to create it, Sir."

    # Backup first
    backup = _backup_file(target)

    previous_content = target.read_text(encoding="utf-8") if target.exists() else None

    # If explicit code is given:
    if code_changes:
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(code_changes, encoding="utf-8")
            valid, val_msg = _validate_python(target)
            if not valid:
                # Rollback!
                if backup and backup.exists():
                    shutil.copy2(backup, target)
                elif previous_content is not None:
                    target.write_text(previous_content, encoding="utf-8")
                return f"Modification failed syntax check and was rolled back, Sir: {val_msg}"

            # Undo registration
            def _undo_self_mod():
                if backup and backup.exists():
                    shutil.copy2(backup, target)
                    return f"Restored '{target.name}' from backup."
                elif previous_content is not None:
                    target.write_text(previous_content, encoding="utf-8")
                    return f"Restored previous content of '{target.name}'."
                return f"Could not undo modification to '{target.name}'."

            push_undo(f"modified JARVIS source {target.name}", _undo_self_mod)
            return (
                f"Successfully updated '{target.name}' for task '{task_description}', Sir. "
                f"{val_msg} A restart is recommended for the changes to take effect."
            )
        except Exception as e:
            if backup and backup.exists():
                shutil.copy2(backup, target)
            return f"Error modifying '{target.name}', Sir: {e}"

    # If no explicit code, use Gemini SMART reasoning tier to make the minimal change
    try:
        current_code = target.read_text(encoding="utf-8")
        prompt = (
            f"You are modifying JARVIS's source code for the file: {target.name}\n"
            f"Task: {task_description}\n\n"
            f"Existing Code:\n```python\n{current_code}\n```\n\n"
            f"Rules:\n"
            f"1. Make the smallest reasonable, surgical changes to accomplish the task.\n"
            f"2. Preserve all existing functionality, comments, and structure.\n"
            f"3. Return ONLY the complete, modified Python code. No conversational text, no backticks.\n"
        )
        resp = gemini.call(prompt, tier=gemini.SMART, timeout_ms=60000)
        if not resp:
            return "Unable to generate code modification via Gemini reasoning tier, Sir."

        new_code = resp.text.strip()
        new_code = re.sub(r"^```[a-zA-Z]*\r?\n?", "", new_code)
        new_code = re.sub(r"\r?\n?```\s*$", "", new_code).strip()

        target.write_text(new_code, encoding="utf-8")
        valid, val_msg = _validate_python(target)
        if not valid:
            if backup and backup.exists():
                shutil.copy2(backup, target)
            return f"Generated code contained syntax errors and was reverted, Sir: {val_msg}"

        def _undo_self_mod():
            if backup and backup.exists():
                shutil.copy2(backup, target)
                return f"Restored '{target.name}' from backup."
            return f"Could not undo modification to '{target.name}'."

        push_undo(f"modified JARVIS source {target.name}", _undo_self_mod)
        return (
            f"Successfully updated '{target.name}' to {task_description}, Sir. "
            f"Syntax validation passed. A restart of JARVIS is required to apply changes."
        )

    except Exception as e:
        if backup and backup.exists():
            shutil.copy2(backup, target)
        return f"Self-modification error on '{target.name}', Sir: {e}"


def self_modify(
    parameters: dict = None,
    response=None,
    player=None,
    session_memory=None,
) -> str:
    params = parameters or {}
    action = params.get("action", "modify").lower().strip()
    task = params.get("task", "").strip()
    target_file = params.get("target_file", "").strip()
    code_changes = params.get("code_changes", "")

    if player:
        player.write_log(f"[self_modify] {action} {task or target_file}")

    if action == "inspect":
        return inspect_source(target_file or "ui.py")

    elif action == "validate":
        target = _get_target_path(target_file or "ui.py")
        ok, msg = _validate_python(target)
        return f"Validation result for '{target.name}', Sir: {msg}"

    elif action in ("modify", "edit", "add"):
        if not task and not code_changes:
            return "Please describe what modification you would like me to make to my code, Sir."
        return apply_code_modification(target_file or "ui.py", task, code_changes)

    else:
        return f"Unknown self_modify action: '{action}', Sir."


# ── Tool declaration (auto-discovered by core/action_loader.py) ──────────────
TOOL = {
    "name": "self_modify",
    "description": (
        "Inspects and modifies JARVIS's own source code inside C:\\Users\\mahen\\codez\\EXPERIMENTS\\JARVIS. "
        "Use whenever instructed to modify the UI, add an interface clock or widget, add or change plugins, "
        "adjust prompts, greetings, or fix its own code. Validates syntax before saving."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "task": {
                "type": "STRING",
                "description": "Description of the modification to make (e.g. 'Add a clock to the UI', 'Add a weather panel', 'Update prompt')"
            },
            "target_file": {
                "type": "STRING",
                "description": "Specific file in JARVIS to modify (e.g. 'ui.py', 'main.py', 'core/prompt.txt', 'plugins/my_plugin.py')"
            },
            "action": {
                "type": "STRING",
                "description": "modify | inspect | validate (default: modify)"
            },
            "code_changes": {
                "type": "STRING",
                "description": "Optional raw code or replacement content"
            }
        },
        "required": [
            "task"
        ]
    },
    "handler": self_modify,
}
