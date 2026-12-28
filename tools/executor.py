"""
tools/executor.py — Permission-aware tool executor for Mark-LIV.

This executor wraps every new modular tool call with:
  1. Registry lookup — ensure the tool exists and is enabled
  2. Permission check — READ executes immediately; anything else asks the user
  3. Audit logging — start + end record
  4. Error handling — never crash, always return a spoken string

It integrates with:
  - tools/registry.py    → looks up the tool spec
  - tools/permissions.py → determines if confirmation is needed
  - tools/audit.py       → records every execution
  - core/confirm.py      → the existing NON-BLOCKING confirmation gate

How confirmation works (matching core/confirm.py design):
  - For READ operations: execute immediately, return result string
  - For WRITE/EXTERNAL_ACTION/DESTRUCTIVE:
      → call confirm.request(key, title, detail, run=<actual_fn>)
      → confirm.request() displays the CONFIRM/CANCEL banner in the UI
      → returns a sentence for the LLM to speak out loud
      → if user clicks CONFIRM, the stored run() is executed
      → if user clicks CANCEL, nothing happens

Usage (from an actions/*.py shim):
    from tools.executor import execute_tool

    def my_handler(parameters: dict, player=None, **ctx) -> str:
        return execute_tool("my_tool_name", parameters, player=player)
"""
from __future__ import annotations

import inspect
import traceback
from typing import Any, Callable

from tools.registry    import get_registry
from tools.permissions import get_permission
from tools.audit       import log_tool_start, log_tool_end


def execute_tool(
    name:       str,
    parameters: dict,
    *,
    player:         Any = None,     # JarvisUI instance for logging / confirmation
    speak:          Callable | None = None,
    session_memory: Any = None,
) -> str:
    """
    Execute a registered tool by name with full permission + audit lifecycle.

    For READ ops: executes immediately, returns result string.
    For WRITE/EXTERNAL_ACTION/DESTRUCTIVE: shows confirm banner, returns a
    sentence for the LLM to speak. The actual action runs only after user
    presses CONFIRM in the UI.

    Returns:
        A natural-language result string suitable for the LLM to speak.
    """
    registry = get_registry()
    spec = registry.get(name)

    # ── Tool not found ────────────────────────────────────────────────────────
    if spec is None:
        return f"Tool '{name}' is not registered. This is a configuration issue."
    if not spec.enabled:
        return f"Tool '{name}' is currently disabled in settings."

    # ── Permission check ──────────────────────────────────────────────────────
    permission_level = get_permission(spec.operation)

    if not permission_level.requires_confirmation:
        # READ — execute immediately
        record = log_tool_start(name, spec.operation, permission_level.value, parameters)
        try:
            result = _call_handler(spec.handler, parameters, player, speak, session_memory)
            log_tool_end(record, success=True)
            _write_log(player, f"TOOL: {name} → {str(result)[:120]}")
            return result
        except Exception as e:
            err_msg = str(e)
            traceback.print_exc()
            log_tool_end(record, success=False, error=err_msg)
            _write_log(player, f"ERR: {name} — {err_msg[:120]}")
            return f"Sir, {name} encountered an error: {err_msg[:200]}"

    else:
        # WRITE / EXTERNAL_ACTION / DESTRUCTIVE — use the non-blocking confirm gate
        param_summary = _summarize_params(parameters, spec.input_schema)
        description   = spec.description
        if param_summary:
            description += f"\n  Parameters: {param_summary}"

        # The run function that will execute if the user confirms
        def _run() -> str:
            record = log_tool_start(name, spec.operation, permission_level.value, parameters)
            record.set_confirmed(True)
            try:
                result = _call_handler(spec.handler, parameters, player, speak, session_memory)
                log_tool_end(record, success=True)
                _write_log(player, f"TOOL (confirmed): {name} → {str(result)[:120]}")
                return str(result)
            except Exception as e:
                err_msg = str(e)
                traceback.print_exc()
                log_tool_end(record, success=False, error=err_msg)
                _write_log(player, f"ERR (confirmed): {name} — {err_msg[:120]}")
                return f"Sir, {name} failed: {err_msg[:200]}"

        # Log the confirmation request (pending)
        record = log_tool_start(name, spec.operation, permission_level.value, parameters)
        record.set_confirmed(False)  # pending — will be updated in _run if approved
        log_tool_end(record, success=None, error="awaiting_confirmation")  # type: ignore[arg-type]

        # Use the existing confirm gate — returns a sentence for the LLM to say
        return _request_confirmation(
            tool_name        = name,
            operation        = spec.operation,
            description      = description,
            permission_level = permission_level.display_label,
            run_fn           = _run,
        )


def _call_handler(
    handler:        Callable,
    parameters:     dict,
    player:         Any,
    speak:          Callable | None,
    session_memory: Any,
) -> str:
    """Invoke the handler passing only the context kwargs it declares."""
    sig = inspect.signature(handler)
    params = sig.parameters
    has_var_kw = any(
        p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()
    )
    ctx: dict[str, Any] = {}
    if "player" in params or has_var_kw:
        ctx["player"] = player
    if "speak" in params or has_var_kw:
        ctx["speak"] = speak
    if "session_memory" in params or has_var_kw:
        ctx["session_memory"] = session_memory

    result = handler(parameters=parameters, **ctx)
    return str(result) if result is not None else "Done."


def _request_confirmation(
    tool_name:        str,
    operation:        str,
    description:      str,
    permission_level: str,
    run_fn:           Callable,
) -> str:
    """
    Use the existing core/confirm.py NON-BLOCKING pattern.

    Shows the confirmation banner and returns a sentence for the LLM to speak.
    The actual action runs only if the user presses CONFIRM in the UI.
    """
    try:
        from core import confirm as confirm_gate
        title  = f"{permission_level}: {tool_name}"
        detail = (
            f"Operation: {operation}\n\n{description}"
        )
        return confirm_gate.request(
            key    = f"{tool_name}.{operation}",
            title  = title,
            detail = detail,
            run    = run_fn,
        )
    except Exception as e:
        print(f"[Executor] Confirmation gate error: {e}")
        return (
            f"I could not display the confirmation dialog for {tool_name}. "
            f"Nothing was done. Error: {e}"
        )


def _summarize_params(parameters: dict, schema: dict) -> str:
    """Build a short human-readable summary of the parameters."""
    if not parameters:
        return ""
    parts = []
    props = schema.get("properties", {}) if isinstance(schema, dict) else {}
    for k, v in list(parameters.items())[:5]:
        label   = k
        val_str = str(v)
        if len(val_str) > 60:
            val_str = val_str[:57] + "..."
        parts.append(f"{label}={val_str!r}")
    return ", ".join(parts)


def _write_log(player: Any, message: str) -> None:
    """Write to the UI log if player is available."""
    try:
        if player and hasattr(player, "write_log"):
            player.write_log(message)
    except Exception:
        pass
