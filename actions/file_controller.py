# file_controller.py — Workspace file manager powered by core.workspace
import os
import shutil
import platform
from pathlib import Path
from datetime import datetime

from core.undo import push_undo
from core import workspace

_OS = platform.system()  # "Windows" | "Darwin" | "Linux"

def _format_size(b: int) -> str:
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if b < 1024:
            return f"{b:.1f} {unit}"
        b /= 1024
    return f"{b:.1f} TB"


def _get_target_path(path: str = "", name: str = "") -> Path:
    """Combines path and name relative to workspace root."""
    path_clean = (path or "").strip().strip('"').strip("'")
    name_clean = (name or "").strip().strip('"').strip("'")

    if not path_clean and not name_clean:
        return workspace.WORKSPACE_ROOT

    if path_clean and name_clean:
        base = workspace.resolve_workspace_path(path_clean)
        return (base / name_clean).resolve()
    elif name_clean:
        return workspace.resolve_workspace_path(name_clean)
    else:
        return workspace.resolve_workspace_path(path_clean)


def list_files(path: str = "", show_hidden: bool = False) -> str:
    target = workspace.resolve_workspace_path(path)
    ok, msg = workspace.list_workspace_files(target, show_hidden=show_hidden)
    return msg


def create_file(path: str = "", name: str = "", content: str = "", open_after: bool = False) -> str:
    target = _get_target_path(path, name)
    ok, msg = workspace.create_file(target, content=content, open_after=open_after)
    return msg


def create_folder(path: str = "", name: str = "", open_after: bool = False) -> str:
    target = _get_target_path(path, name)
    ok, msg = workspace.create_folder(target, open_after=open_after)
    return msg


def delete_file(path: str = "", name: str = "") -> str:
    target = _get_target_path(path, name)
    ok, msg = workspace.delete_file(target)
    return msg


def move_file(path: str = "", name: str = "", destination: str = "") -> str:
    src = _get_target_path(path, name)
    if not destination:
        return "No destination specified, Sir."
    dst = workspace.resolve_workspace_path(destination)
    ok, msg = workspace.move_file(src, dst)
    return msg


def copy_file(path: str = "", name: str = "", destination: str = "") -> str:
    src = _get_target_path(path, name)
    if not destination:
        return "No destination specified, Sir."
    dst = workspace.resolve_workspace_path(destination)

    if not workspace.is_allowed_path(src, is_write=True):
        return f"Access denied (source): '{src}' is outside your allowed workspace, Sir."
    if not workspace.is_allowed_path(dst, is_write=True):
        return f"Access denied (destination): '{dst}' is outside your allowed workspace, Sir."

    if not src.exists():
        return f"Source item not found: '{src.name}', Sir."

    try:
        if dst.is_dir():
            final_dst = dst / src.name
        else:
            final_dst = dst

        final_dst.parent.mkdir(parents=True, exist_ok=True)
        if src.is_dir():
            shutil.copytree(str(src), str(final_dst))
        else:
            shutil.copy2(str(src), str(final_dst))

        _copy = final_dst.resolve()
        def _undo_copy():
            if not _copy.exists():
                return f"The copy '{_copy.name}' is already gone."
            if _copy.is_dir():
                shutil.rmtree(_copy)
            else:
                _copy.unlink()
            return f"Removed the copy in {_copy.parent.name}/."

        push_undo(f"copied {src.name} to {final_dst.parent.name}/", _undo_copy)
        return f"Copied '{src.name}' to '{final_dst.parent.name}/', Sir."
    except Exception as e:
        return f"Could not copy '{src.name}', Sir: {e}"


def rename_file(path: str = "", name: str = "", new_name: str = "") -> str:
    src = _get_target_path(path, name)
    if not new_name:
        return "No new name provided, Sir."
    ok, msg = workspace.rename_file(src, new_name)
    return msg


def read_file(path: str = "", name: str = "", max_chars: int = 8000) -> str:
    target = _get_target_path(path, name)
    ok, msg = workspace.read_file(target, max_chars=max_chars)
    return msg


def write_file(path: str = "", name: str = "", content: str = "", append: bool = False) -> str:
    target = _get_target_path(path, name)
    ok, msg = workspace.write_file(target, content=content, append=append)
    return msg


def open_target(path: str = "", name: str = "") -> str:
    """Opens a file or folder in Visual Studio Code."""
    target = _get_target_path(path, name)
    ok, msg = workspace.open_in_vscode(target)
    return msg


def find_files(name: str = "", extension: str = "", path: str = "", max_results: int = 20) -> str:
    query = (name or "").strip()
    if not query and extension:
        query = extension.strip()

    matches = workspace.find_workspace_item(query, max_results=max_results)
    if extension:
        ext_clean = extension.lower() if extension.startswith(".") else f".{extension.lower()}"
        matches = [m for m in matches if m.suffix.lower() == ext_clean]

    if not matches:
        return f"No matches found for '{query}' inside {workspace.WORKSPACE_ROOT}, Sir."

    lines = [f"Found {len(matches)} match(es) in your workspace, Sir:"]
    for m in matches:
        rel = m.relative_to(workspace.WORKSPACE_ROOT) if m.is_relative_to(workspace.WORKSPACE_ROOT) else m
        icon = "📁" if m.is_dir() else "📄"
        lines.append(f"  {icon} {rel} ({m})")
    return "\n".join(lines)


def get_largest_files(path: str = "", count: int = 10) -> str:
    count = min(count, 50)
    search_path = workspace.resolve_workspace_path(path)
    if not search_path.exists():
        return f"Path not found: {search_path}, Sir."

    files = []
    try:
        for item in search_path.rglob("*"):
            if any(part in workspace.IGNORED_DIRS for part in item.parts):
                continue
            if item.is_file():
                try:
                    files.append((item.stat().st_size, item))
                except Exception:
                    continue

        files.sort(reverse=True)
        top = files[:count]
        if not top:
            return f"No files found in {search_path.name}/, Sir."

        lines = [f"Top {len(top)} largest files in {search_path.name}/:"]
        for size, f in top:
            lines.append(f"  {_format_size(size):>10}  {f.name}  ({f.parent})")
        return "\n".join(lines)
    except Exception as e:
        return f"Error scanning files, Sir: {e}"


def get_disk_usage(path: str = "") -> str:
    try:
        target = workspace.resolve_workspace_path(path)
        usage  = shutil.disk_usage(target)
        pct    = usage.used / usage.total * 100
        return (
            f"Disk usage ({target}):\n"
            f"  Total : {_format_size(usage.total)}\n"
            f"  Used  : {_format_size(usage.used)} ({pct:.1f}%)\n"
            f"  Free  : {_format_size(usage.free)}"
        )
    except Exception as e:
        return f"Could not get disk usage, Sir: {e}"


def get_file_info(path: str = "", name: str = "") -> str:
    target = _get_target_path(path, name)
    if not target.exists():
        return f"Item '{target.name}' not found, Sir."

    try:
        stat = target.stat()
        info = {
            "Name":      target.name,
            "Type":      "Folder" if target.is_dir() else "File",
            "Size":      _format_size(stat.st_size),
            "Location":  str(target.parent),
            "Created":   datetime.fromtimestamp(stat.st_ctime).strftime("%Y-%m-%d %H:%M"),
            "Modified":  datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M"),
            "Extension": target.suffix or "—",
        }
        return f"Details for {target.name}, Sir:\n" + "\n".join(f"  {k}: {v}" for k, v in info.items())
    except Exception as e:
        return f"Could not retrieve file information, Sir: {e}"


def file_controller(
    parameters: dict = None,
    response=None,
    player=None,
    session_memory=None,
) -> str:
    params = parameters or {}
    action = params.get("action", "").lower().strip()
    path   = params.get("path", "")
    name   = params.get("name", "")
    open_after = bool(params.get("open_after", False))

    if player:
        player.write_log(f"[file] {action} {name or path}")

    try:
        if action == "list":
            return list_files(path)

        elif action == "create_file":
            return create_file(path, name=name, content=params.get("content", ""), open_after=open_after)

        elif action == "create_folder":
            return create_folder(path, name=name, open_after=open_after)

        elif action in ("open", "open_vscode"):
            return open_target(path, name)

        elif action == "delete":
            return delete_file(path, name=name)

        elif action == "move":
            return move_file(path, name=name, destination=params.get("destination", ""))

        elif action == "copy":
            return copy_file(path, name=name, destination=params.get("destination", ""))

        elif action == "rename":
            return rename_file(path, name=name, new_name=params.get("new_name", ""))

        elif action == "read":
            return read_file(path, name=name)

        elif action == "write":
            return write_file(
                path, name=name,
                content=params.get("content", ""),
                append=params.get("append", False)
            )

        elif action == "find":
            return find_files(
                name=name or params.get("name", ""),
                extension=params.get("extension", ""),
                path=path,
                max_results=min(int(params.get("max_results", 20)), 50),
            )

        elif action == "largest":
            return get_largest_files(
                path=path,
                count=int(params.get("count", 10)),
            )

        elif action == "disk_usage":
            return get_disk_usage(path)

        elif action == "info":
            return get_file_info(path, name=name)

        else:
            return f"Unknown file action: '{action}', Sir."

    except Exception as e:
        return f"File controller error ({action}), Sir: {e}"


# ── Tool declaration (auto-discovered by core/action_loader.py) ──────────────
TOOL = {
    "name": "file_controller",
    "description": (
        "Manages files and folders inside the workspace (C:\\Users\\mahen\\codez\\EXPERIMENTS): "
        "list, create_file, create_folder, open, delete, move, copy, rename, read, write, find, info. "
        "All file creation and modification is strictly locked to this workspace. "
        "Use action='open' to open any file, folder or project in Visual Studio Code. "
        "Set open_after=True to create and open immediately in VS Code."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "list | create_file | create_folder | open | delete | move | copy | rename | read | write | find | largest | disk_usage | info"
            },
            "path": {
                "type": "STRING",
                "description": "File or folder path relative to EXPERIMENTS workspace (e.g. 'OGGY', 'test.py', 'OGGY/app.py')"
            },
            "name": {
                "type": "STRING",
                "description": "File or folder name (e.g. 'main.py', 'server.py', 'OGGY')"
            },
            "destination": {
                "type": "STRING",
                "description": "Destination path for move or copy"
            },
            "new_name": {
                "type": "STRING",
                "description": "New name for rename"
            },
            "content": {
                "type": "STRING",
                "description": "Content for create_file or write"
            },
            "extension": {
                "type": "STRING",
                "description": "File extension to filter when searching (e.g. '.py', '.json')"
            },
            "open_after": {
                "type": "BOOLEAN",
                "description": "If true, opens the created file or folder in Visual Studio Code immediately"
            },
            "count": {
                "type": "INTEGER",
                "description": "Number of results for largest files"
            }
        },
        "required": [
            "action"
        ]
    },
    "handler": file_controller,
}
