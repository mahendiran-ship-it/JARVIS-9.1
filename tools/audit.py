"""
tools/audit.py — Audit log for tool activity in Mark-LIV.

Records every tool execution with:
  - timestamp
  - tool name
  - operation
  - permission level
  - confirmation status (auto/approved/denied)
  - success/failure
  - duration (seconds)
  - error summary (if any)

NEVER logs: passwords, API keys, OAuth tokens, or other secrets.

The audit log is written to: config/tool_audit.jsonl
(JSON Lines format — one record per line, easy to parse and grep)
"""
from __future__ import annotations

import json
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path
from typing import Any

# ── Path resolution (matches main.py pattern) ─────────────────────────────────
def _get_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent

_AUDIT_FILE = _get_base_dir() / "config" / "tool_audit.jsonl"
_MAX_AUDIT_LINES = 10_000   # rotate after this many lines


# ── Secret scrubbing ─────────────────────────────────────────────────────────
# Keys whose VALUES must never appear in the audit log.
_SECRET_KEYS = frozenset({
    "api_key", "gemini_api_key", "github_token", "access_token",
    "refresh_token", "client_secret", "password", "secret", "token",
    "oauth_token", "bearer", "authorization",
})


def _scrub(obj: Any, depth: int = 0) -> Any:
    """Recursively replace secret values with '[REDACTED]'."""
    if depth > 6:
        return obj
    if isinstance(obj, dict):
        return {
            k: "[REDACTED]" if k.lower() in _SECRET_KEYS else _scrub(v, depth + 1)
            for k, v in obj.items()
        }
    if isinstance(obj, (list, tuple)):
        return [_scrub(v, depth + 1) for v in obj]
    return obj


# ── Audit record ──────────────────────────────────────────────────────────────

class AuditRecord:
    """One tool execution record."""

    def __init__(
        self,
        tool: str,
        operation: str,
        permission_level: str = "READ",
        parameters: dict | None = None,
    ):
        self.tool             = tool
        self.operation        = operation
        self.permission_level = permission_level
        self.parameters       = _scrub(parameters or {})
        self.started_at       = datetime.utcnow().isoformat() + "Z"
        self._start_mono      = time.monotonic()
        self.confirmation     = "auto"     # auto | approved | denied
        self.success: bool | None = None
        self.error: str       = ""
        self.duration_s: float = 0.0

    def set_confirmed(self, approved: bool) -> None:
        self.confirmation = "approved" if approved else "denied"

    def finish(self, success: bool, error: str = "") -> None:
        self.duration_s = round(time.monotonic() - self._start_mono, 3)
        self.success    = success
        self.error      = str(error)[:500] if error else ""

    def to_dict(self) -> dict:
        return {
            "ts":           self.started_at,
            "tool":         self.tool,
            "operation":    self.operation,
            "permission":   self.permission_level,
            "confirmation": self.confirmation,
            "success":      self.success,
            "duration_s":   self.duration_s,
            "error":        self.error,
        }


# ── Write to audit file ───────────────────────────────────────────────────────

def _write(record: AuditRecord) -> None:
    """Append one record to the audit log. Never raises."""
    try:
        _AUDIT_FILE.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(record.to_dict(), ensure_ascii=False)
        with open(_AUDIT_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
        _maybe_rotate()
    except Exception:
        pass  # audit failure must never affect the tool execution


def _maybe_rotate() -> None:
    """Keep the audit file from growing without bound."""
    try:
        lines = _AUDIT_FILE.read_text(encoding="utf-8").splitlines()
        if len(lines) > _MAX_AUDIT_LINES:
            # Keep last 80% of lines
            keep = lines[len(lines) - int(_MAX_AUDIT_LINES * 0.8):]
            _AUDIT_FILE.write_text("\n".join(keep) + "\n", encoding="utf-8")
    except Exception:
        pass


# ── Public API ────────────────────────────────────────────────────────────────

def log_tool_start(
    tool: str,
    operation: str,
    permission_level: str = "READ",
    parameters: dict | None = None,
) -> AuditRecord:
    """Create and return an AuditRecord. Call record.finish() when done."""
    return AuditRecord(tool, operation, permission_level, parameters)


def log_tool_end(record: AuditRecord, success: bool, error: str = "") -> None:
    """Complete the record and write it to the audit log."""
    record.finish(success, error)
    _write(record)
    _log_console(record)


def _log_console(record: AuditRecord) -> None:
    """Print a brief audit line to the console."""
    status = "✅" if record.success else "❌"
    conf   = {"auto": "🤖", "approved": "✔", "denied": "✖"}.get(record.confirmation, "?")
    print(
        f"[Audit] {status} {conf} {record.tool}.{record.operation} "
        f"({record.permission_level}) {record.duration_s:.2f}s"
        + (f" — {record.error[:60]}" if record.error else "")
    )


def get_recent(limit: int = 50) -> list[dict]:
    """Return the most recent N audit records as dicts. Returns [] on error."""
    try:
        lines = _AUDIT_FILE.read_text(encoding="utf-8").splitlines()
        records = []
        for line in reversed(lines):
            line = line.strip()
            if line:
                try:
                    records.append(json.loads(line))
                except Exception:
                    pass
            if len(records) >= limit:
                break
        return records
    except Exception:
        return []


def get_audit_file_path() -> Path:
    return _AUDIT_FILE
