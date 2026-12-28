"""
tools/registry.py — Central Tool Registry for Mark-LIV.

This registry is a LAYER ON TOP of the existing action_loader and plugin_loader.
It does NOT replace them. New modular tools register here; they are then
exposed to the LLM via thin shim files in actions/ that follow the existing
TOOL dict pattern (so action_loader discovers them automatically).

Architecture:
  tools/registry.py    ← this file, singleton registry
  tools/executor.py    ← permission-aware execution wrapper
  tools/permissions.py ← READ/WRITE/EXTERNAL_ACTION/DESTRUCTIVE policy
  tools/audit.py       ← audit log

Each new tool module (e.g. tools/image/downloader.py) calls:
  from tools.registry import register_tool
  register_tool(...)

The registry is lazily populated the first time it is imported.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass
class ToolSpec:
    """Complete specification for a registered tool operation."""
    # Identification
    name:        str          # unique tool name (snake_case, fed to LLM)
    category:    str          # e.g. "image", "research", "github"
    operation:   str          # specific op within the tool, e.g. "download"
    description: str          # what the LLM reads to route calls

    # Gemini function-declaration schema
    input_schema:  dict       # {"type": "OBJECT", "properties": {...}, "required": [...]}
    output_schema: dict       # {"type": "OBJECT", "properties": {...}}  (informational)

    # Permission policy
    permission:  str          # PermissionLevel value string

    # Execution
    handler:     Callable     # fn(parameters: dict, **ctx) -> str
    confirm_required: bool    # derived from permission, but can be overridden

    # Metadata
    enabled:     bool  = True
    tags:        list  = field(default_factory=list)


class ToolRegistry:
    """
    Singleton registry for all modular Mark-LIV tools.
    Thread-safe for concurrent reads during execution.
    """

    def __init__(self) -> None:
        self._tools:  dict[str, ToolSpec]  = {}   # name → ToolSpec
        self._lock = threading.RLock()

    def register(self, spec: ToolSpec) -> None:
        """Register a tool. Silently replaces an existing entry with the same name."""
        with self._lock:
            self._tools[spec.name] = spec

    def get(self, name: str) -> ToolSpec | None:
        with self._lock:
            return self._tools.get(name)

    def has(self, name: str) -> bool:
        with self._lock:
            return name in self._tools

    def list_all(self) -> list[ToolSpec]:
        with self._lock:
            return list(self._tools.values())

    def list_by_category(self, category: str) -> list[ToolSpec]:
        with self._lock:
            return [t for t in self._tools.values() if t.category == category]

    def get_enabled_action_dicts(self) -> list[dict]:
        """
        Return TOOL-dict compatible declarations for all enabled registered tools.
        These follow the exact format that core/action_loader.py expects, so they
        can be fed directly to the Gemini Live config.
        """
        with self._lock:
            out = []
            for spec in self._tools.values():
                if spec.enabled:
                    out.append({
                        "name":        spec.name,
                        "description": spec.description,
                        "parameters":  spec.input_schema,
                        # handler is NOT included in the declaration sent to LLM
                    })
            return out


# ── Singleton ──────────────────────────────────────────────────────────────────
_registry = ToolRegistry()


def get_registry() -> ToolRegistry:
    """Return the global tool registry."""
    return _registry


def register_tool(
    name:          str,
    category:      str,
    operation:     str,
    description:   str,
    input_schema:  dict,
    output_schema: dict,
    permission:    str,
    handler:       Callable,
    *,
    enabled:       bool = True,
    tags:          list | None = None,
) -> ToolSpec:
    """
    Convenience function for registering a new tool.

    Args:
        name:          Unique tool name exposed to the LLM (snake_case)
        category:      Grouping (image / research / github / calendar / etc.)
        operation:     Specific operation within the category
        description:   LLM-facing description (what, when, and how to call)
        input_schema:  Gemini function-declaration parameters dict
        output_schema: Documentation-only output description
        permission:    PermissionLevel string (READ/WRITE/EXTERNAL_ACTION/DESTRUCTIVE)
        handler:       Callable(parameters: dict, **ctx) -> str
        enabled:       Whether the tool is active (default True)
        tags:          Optional list of string tags

    Returns:
        The created ToolSpec (also stored in the registry).
    """
    from tools.permissions import PermissionLevel
    try:
        level = PermissionLevel(permission)
    except ValueError:
        level = PermissionLevel.WRITE

    spec = ToolSpec(
        name=name,
        category=category,
        operation=operation,
        description=description,
        input_schema=input_schema,
        output_schema=output_schema,
        permission=level.value,
        handler=handler,
        confirm_required=level.requires_confirmation,
        enabled=enabled,
        tags=tags or [],
    )
    _registry.register(spec)
    return spec


def enable_tool(name: str) -> None:
    """Enable a registered tool by name."""
    spec = _registry.get(name)
    if spec:
        spec.enabled = True


def disable_tool(name: str) -> None:
    """Disable a registered tool by name."""
    spec = _registry.get(name)
    if spec:
        spec.enabled = False
