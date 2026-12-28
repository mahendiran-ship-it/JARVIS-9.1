"""
tools/permissions.py — Permission policy for new Mark-LIV tools.

Policy:
  READ            → execute automatically (no confirmation)
  WRITE           → ask for confirmation before executing
  EXTERNAL_ACTION → ask for confirmation before executing
  DESTRUCTIVE     → ask for confirmation before executing (highest risk)

The confirmation gate uses the existing core/confirm.py system.
"""
from __future__ import annotations

from enum import Enum
from typing import Callable


class PermissionLevel(str, Enum):
    """Risk levels for tool operations."""
    READ            = "READ"             # safe, no side effects
    WRITE           = "WRITE"            # modifies local files/data
    EXTERNAL_ACTION = "EXTERNAL_ACTION"  # creates/modifies external services
    DESTRUCTIVE     = "DESTRUCTIVE"      # deletes/irreversibly removes data

    @property
    def requires_confirmation(self) -> bool:
        """Only READ operations execute automatically."""
        return self != PermissionLevel.READ

    @property
    def display_label(self) -> str:
        labels = {
            "READ":            "Read-Only",
            "WRITE":           "Write / Modify Files",
            "EXTERNAL_ACTION": "External Service Action",
            "DESTRUCTIVE":     "Destructive / Delete",
        }
        return labels.get(self.value, self.value)


# ── Per-operation permission definitions ──────────────────────────────────────
# Maps (tool_name, operation) → PermissionLevel
# Used by ToolExecutor to decide whether to prompt before running.

OPERATION_PERMISSIONS: dict[str, PermissionLevel] = {
    # ── Image tools ─────────────────────────────────────────────────────────
    "image_search":          PermissionLevel.READ,
    "image_download":        PermissionLevel.WRITE,
    "image_batch_download":  PermissionLevel.WRITE,
    "image_crop":            PermissionLevel.WRITE,
    "image_resize":          PermissionLevel.WRITE,
    "image_rotate":          PermissionLevel.WRITE,
    "image_compress":        PermissionLevel.WRITE,
    "image_convert":         PermissionLevel.WRITE,
    "image_filter":          PermissionLevel.WRITE,
    "image_watermark":       PermissionLevel.WRITE,

    # ── Web research ────────────────────────────────────────────────────────
    "web_research":          PermissionLevel.READ,

    # ── Public database ─────────────────────────────────────────────────────
    "database_search":       PermissionLevel.READ,
    "database_export":       PermissionLevel.WRITE,

    # ── Document / PDF tools ────────────────────────────────────────────────
    "pdf_extract_text":      PermissionLevel.READ,
    "pdf_create":            PermissionLevel.WRITE,
    "pdf_merge":             PermissionLevel.WRITE,
    "pdf_split":             PermissionLevel.WRITE,
    "file_convert":          PermissionLevel.WRITE,
    "archive_create":        PermissionLevel.WRITE,
    "archive_extract":       PermissionLevel.WRITE,
    "file_metadata":         PermissionLevel.READ,
    "file_rename":           PermissionLevel.WRITE,
    "file_copy":             PermissionLevel.WRITE,
    "file_move":             PermissionLevel.WRITE,
    "file_organize":         PermissionLevel.WRITE,

    # ── Dataset analyzer ────────────────────────────────────────────────────
    "dataset_inspect":       PermissionLevel.READ,
    "dataset_stats":         PermissionLevel.READ,
    "dataset_filter":        PermissionLevel.READ,
    "dataset_chart":         PermissionLevel.READ,
    "dataset_clean":         PermissionLevel.WRITE,
    "dataset_export":        PermissionLevel.WRITE,

    # ── GitHub tools ────────────────────────────────────────────────────────
    "github_read_repo":      PermissionLevel.READ,
    "github_read_issues":    PermissionLevel.READ,
    "github_read_prs":       PermissionLevel.READ,
    "github_read_commits":   PermissionLevel.READ,
    "github_read_files":     PermissionLevel.READ,
    "github_search":         PermissionLevel.READ,
    "github_create_issue":   PermissionLevel.EXTERNAL_ACTION,
    "github_comment_issue":  PermissionLevel.EXTERNAL_ACTION,
    "github_create_branch":  PermissionLevel.EXTERNAL_ACTION,
    "github_create_pr":      PermissionLevel.EXTERNAL_ACTION,
    "github_apply_patch":    PermissionLevel.WRITE,

    # ── Calendar tools ──────────────────────────────────────────────────────
    "calendar_list":         PermissionLevel.READ,
    "calendar_search":       PermissionLevel.READ,
    "calendar_create":       PermissionLevel.EXTERNAL_ACTION,
    "calendar_update":       PermissionLevel.EXTERNAL_ACTION,
    "calendar_delete":       PermissionLevel.DESTRUCTIVE,
    "tamil_calendar_read":   PermissionLevel.READ,

    # ── Task tools ──────────────────────────────────────────────────────────
    "task_list":             PermissionLevel.READ,
    "task_create":           PermissionLevel.WRITE,
    "task_complete":         PermissionLevel.WRITE,
    "task_update":           PermissionLevel.WRITE,
    "task_delete":           PermissionLevel.DESTRUCTIVE,

    # ── Workflow engine ─────────────────────────────────────────────────────
    "workflow_run":          PermissionLevel.READ,   # individual steps have own permissions
}


def get_permission(operation: str) -> PermissionLevel:
    """Get the permission level for an operation. Defaults to WRITE if unknown."""
    return OPERATION_PERMISSIONS.get(operation, PermissionLevel.WRITE)


def check_permission(
    operation: str,
    tool_name: str,
    description: str,
    target: str = "",
    *,
    confirm_fn: Callable[[str, str], bool] | None = None,
) -> tuple[bool, str]:
    """
    Check if an operation is permitted. For confirmation-required ops,
    calls confirm_fn(prompt, detail) which should return True if approved.

    Returns (allowed: bool, reason: str).

    If confirm_fn is None, confirmation-required operations are DENIED.
    """
    level = get_permission(operation)

    if not level.requires_confirmation:
        return True, "READ — auto-approved"

    if confirm_fn is None:
        return False, f"Operation '{operation}' requires confirmation ({level.display_label}) but no confirm function provided."

    # Build the confirmation prompt
    prompt_lines = [
        f"🔒 Jarvis wants to perform a {level.display_label} operation:",
        f"  Tool: {tool_name}",
        f"  Operation: {operation}",
        f"  What will change: {description}",
    ]
    if target:
        prompt_lines.append(f"  Target: {target}")

    prompt = "\n".join(prompt_lines)

    approved = confirm_fn(prompt, level.value)
    if approved:
        return True, f"Approved by user — {level.display_label}"
    return False, f"Denied by user — {level.display_label}"
