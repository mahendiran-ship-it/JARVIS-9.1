"""
core/workspace.py — Central Workspace Security & File Management Manager.

PRIMARY WORKSPACE SECURITY BOUNDARY:
    WORKSPACE_ROOT = "C:\\Users\\mahen\\codez\\EXPERIMENTS"
    All file creation, modification, renaming, moving, and deletion operations
    MUST be restricted to WORKSPACE_ROOT and its subdirectories.
    
    Any write attempt outside WORKSPACE_ROOT is strictly blocked.
    Path traversal (e.g. '..\\', absolute paths to other drives or folders) is prevented.
    
    Reading/viewing files is permitted within the workspace, or on the system
    when needed for assistant functionality.

VS CODE INTEGRATION:
    Visual Studio Code is the default development environment.
    At startup, detect_vscode() locates the VS Code executable.
    open_in_vscode(target) handles files and folders reliably.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Optional, Union

from core.undo import push_undo

# ── Primary Workspace Root ───────────────────────────────────────────────────
# Canonical, resolved workspace root for all JARVIS file operations.
WORKSPACE_ROOT: Path = Path("C:/Users/mahen/codez/EXPERIMENTS").resolve()

# JARVIS's own codebase location (which lives inside WORKSPACE_ROOT)
JARVIS_PROJECT_DIR: Path = (WORKSPACE_ROOT / "JARVIS").resolve()

# Cache for detected VS Code executable
_DETECTED_VSCODE: Optional[Path] = None

# Max file size kept in memory for undo snapshots (1 MB)
_UNDO_CONTENT_LIMIT = 1_000_000

# Directory names to skip when recursively searching workspace items
IGNORED_DIRS = {
    ".git", ".svn", ".hg", "__pycache__", "node_modules",
    ".pytest_cache", ".venv", "venv", "env", "build", "dist",
    ".idea", ".vscode"
}


# ── VS Code Detection ────────────────────────────────────────────────────────

def detect_vscode() -> Optional[Path]:
    """
    Detect whether VS Code is available on the system.
    Searches:
      1. PATH via `code.cmd` or `code`
      2. Standard Windows LocalAppData install location
      3. Standard Windows ProgramFiles / ProgramFiles(x86) locations
      4. macOS / Linux default paths
    Caches and returns the Path to the executable, or None if not found.
    """
    global _DETECTED_VSCODE
    if _DETECTED_VSCODE is not None and _DETECTED_VSCODE.exists():
        return _DETECTED_VSCODE

    # 1. Try PATH
    for cmd_name in ("code.cmd", "code.exe", "code"):
        found = shutil.which(cmd_name)
        if found:
            p = Path(found).resolve()
            if p.exists():
                _DETECTED_VSCODE = p
                return p

    # 2. Windows specific locations
    if sys.platform == "win32":
        candidates = []
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            candidates.append(Path(local_app_data) / "Programs" / "Microsoft VS Code" / "bin" / "code.cmd")
            candidates.append(Path(local_app_data) / "Programs" / "Microsoft VS Code" / "Code.exe")

        prog_files = os.environ.get("ProgramFiles")
        if prog_files:
            candidates.append(Path(prog_files) / "Microsoft VS Code" / "bin" / "code.cmd")
            candidates.append(Path(prog_files) / "Microsoft VS Code" / "Code.exe")

        prog_files_x86 = os.environ.get("ProgramFiles(x86)")
        if prog_files_x86:
            candidates.append(Path(prog_files_x86) / "Microsoft VS Code" / "bin" / "code.cmd")
            candidates.append(Path(prog_files_x86) / "Microsoft VS Code" / "Code.exe")

        for candidate in candidates:
            if candidate.exists():
                _DETECTED_VSCODE = candidate.resolve()
                return _DETECTED_VSCODE

    # 3. macOS specific locations
    elif sys.platform == "darwin":
        candidates = [
            Path("/Applications/Visual Studio Code.app/Contents/Resources/app/bin/code"),
            Path("/usr/local/bin/code"),
            Path("/opt/homebrew/bin/code"),
        ]
        for candidate in candidates:
            if candidate.exists():
                _DETECTED_VSCODE = candidate.resolve()
                return _DETECTED_VSCODE

    # 4. Linux specific locations
    else:
        candidates = [
            Path("/usr/bin/code"),
            Path("/usr/local/bin/code"),
            Path("/snap/bin/code"),
        ]
        for candidate in candidates:
            if candidate.exists():
                _DETECTED_VSCODE = candidate.resolve()
                return _DETECTED_VSCODE

    return None


# Initialize detection at module load
try:
    detect_vscode()
except Exception:
    pass


# ── Path Resolution & Permission Verification ────────────────────────────────

def is_allowed_path(target: Union[str, Path], is_write: bool = True) -> bool:
    """
    Security gate: Verifies whether an operation is permitted on `target`.
    For write operations (create, edit, delete, rename, move):
      - MUST be inside WORKSPACE_ROOT (C:\\Users\\mahen\\codez\\EXPERIMENTS)
      - Returns False for any target outside WORKSPACE_ROOT.
    For read operations:
      - Permitted within WORKSPACE_ROOT or anywhere the user/system can read.
    """
    try:
        resolved = Path(target).resolve()
        is_inside_workspace = (resolved == WORKSPACE_ROOT or resolved.is_relative_to(WORKSPACE_ROOT))
        if is_write:
            return is_inside_workspace
        return True
    except Exception:
        return False


def resolve_workspace_path(path_str: Union[str, Path], base: Optional[Union[str, Path]] = None) -> Path:
    """
    Resolves a path string relative to WORKSPACE_ROOT.
    - If path_str is empty or '.', returns WORKSPACE_ROOT.
    - If path_str is already an absolute path inside WORKSPACE_ROOT, returns its resolved form.
    - If path_str is a relative path (e.g. 'main.py' or 'OGGY/app.py'), resolves it under WORKSPACE_ROOT.
    - If `base` is supplied, resolves relative to base (which defaults under WORKSPACE_ROOT).
    - Traversal attempts outside WORKSPACE_ROOT are resolved and will be caught by is_allowed_path().
    """
    if isinstance(path_str, Path):
        raw = str(path_str)
    else:
        raw = str(path_str or "").strip().strip('"').strip("'")

    if not raw or raw in (".", "./", ".\\"):
        return WORKSPACE_ROOT

    # Normalize separators
    raw = raw.replace("/", "\\") if sys.platform == "win32" else raw.replace("\\", "/")

    # Check if raw is already an absolute path
    p = Path(raw)
    if p.is_absolute():
        return p.resolve()

    # Determine base directory
    if base is not None:
        base_path = Path(base)
        if not base_path.is_absolute():
            base_path = (WORKSPACE_ROOT / base_path).resolve()
    else:
        base_path = WORKSPACE_ROOT

    return (base_path / p).resolve()


# ── Search & Disambiguation ───────────────────────────────────────────────────

def find_workspace_item(query: str, max_results: int = 20) -> list[Path]:
    """
    Searches within WORKSPACE_ROOT for files or folders matching `query`.
    Returns a list of matching Path objects.
    """
    query_str = str(query or "").strip().strip('"').strip("'")
    if not query_str:
        return []

    has_separator = ("/" in query_str) or ("\\" in query_str)
    if has_separator:
        direct = (WORKSPACE_ROOT / query_str).resolve()
        if direct.exists() and is_allowed_path(direct, is_write=False):
            return [direct]

    query_lower = query_str.lower()
    matches: list[Path] = []
    exact_matches: list[Path] = []

    try:
        for root, dirs, files in os.walk(str(WORKSPACE_ROOT)):
            # Prune noisy directories
            dirs[:] = [d for d in dirs if d not in IGNORED_DIRS and not d.startswith(".")]

            root_path = Path(root)

            # Check matching directories
            for d in dirs:
                d_lower = d.lower()
                if d_lower == query_lower:
                    exact_matches.append(root_path / d)
                elif query_lower in d_lower:
                    matches.append(root_path / d)

            # Check matching files
            for f in files:
                f_lower = f.lower()
                if f_lower == query_lower:
                    exact_matches.append(root_path / f)
                elif query_lower in f_lower:
                    matches.append(root_path / f)

            if len(exact_matches) + len(matches) >= max_results:
                break

    except Exception as e:
        print(f"[workspace] search error: {e}")

    # Prioritize exact matches
    all_results = exact_matches + [m for m in matches if m not in exact_matches]
    return all_results[:max_results]


# ── VS Code Launcher ──────────────────────────────────────────────────────────

def open_in_vscode(target_path: Union[str, Path]) -> tuple[bool, str]:
    """
    Opens target_path in Visual Studio Code.
    1. Detects VS Code executable.
    2. Resolves target_path inside WORKSPACE_ROOT.
    3. If target is a bare name with multiple matches, asks for disambiguation.
    4. Launches VS Code using detected executable with no console window flashing.
    5. Returns (success: bool, message: str).
    """
    vscode_bin = detect_vscode()
    if vscode_bin is None:
        return False, (
            "Visual Studio Code executable could not be found on your system, Sir. "
            "Please ensure VS Code is installed or added to your PATH."
        )

    raw_str = str(target_path).strip().strip('"').strip("'")
    if not raw_str or raw_str in (".", "workspace", "experiments", "root"):
        target = WORKSPACE_ROOT
    else:
        has_separator = ("/" in raw_str) or ("\\" in raw_str)
        if not has_separator:
            # Check for multiple matches across workspace
            matches = find_workspace_item(raw_str)
            exact_matches = [m for m in matches if m.name.lower() == raw_str.lower()]
            if len(exact_matches) > 1:
                options = "\n".join(f"{i+1}. {m}" for i, m in enumerate(exact_matches[:5]))
                return False, (
                    f"I found multiple items named '{raw_str}' in your workspace, Sir:\n"
                    f"{options}\n"
                    f"Which one would you like me to open?"
                )
            elif len(exact_matches) == 1:
                target = exact_matches[0]
            elif len(matches) > 1:
                options = "\n".join(f"{i+1}. {m}" for i, m in enumerate(matches[:5]))
                return False, (
                    f"I found multiple items matching '{raw_str}' in your workspace, Sir:\n"
                    f"{options}\n"
                    f"Which one would you like me to open?"
                )
            elif len(matches) == 1:
                target = matches[0]
            else:
                target = resolve_workspace_path(raw_str)
        else:
            target = resolve_workspace_path(raw_str)

    if not target.exists():
        return False, f"I could not find '{raw_str}' within the EXPERIMENTS workspace, Sir."

    try:
        cmd = [str(vscode_bin), str(target)]
        creationflags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0

        subprocess.Popen(
            cmd,
            creationflags=creationflags,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        item_type = "folder" if target.is_dir() else "file"
        return True, f"Opening {item_type} '{target.name}' in Visual Studio Code, Sir."
    except Exception as e:
        return False, f"Failed to open '{target.name}' in Visual Studio Code, Sir: {e}"


# ── File Operations ───────────────────────────────────────────────────────────

def create_file(
    path_str: Union[str, Path],
    content: str = "",
    open_after: bool = False
) -> tuple[bool, str]:
    """
    Creates a file inside WORKSPACE_ROOT.
    Optionally opens it in VS Code immediately.
    """
    target = resolve_workspace_path(path_str)

    if not is_allowed_path(target, is_write=True):
        return False, (
            f"Access denied, Sir: '{target}' is outside your allowed workspace "
            f"({WORKSPACE_ROOT}). File creation is restricted to the EXPERIMENTS workspace."
        )

    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        existed = target.exists()
        previous_content = None
        if existed:
            try:
                previous_content = target.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                previous_content = None

        target.write_text(content, encoding="utf-8")

        # Register Undo
        def _undo_create():
            if not target.exists():
                return f"'{target.name}' is already gone."
            if existed:
                if previous_content is not None:
                    target.write_text(previous_content, encoding="utf-8")
                    return f"Restored previous content of '{target.name}'."
            else:
                target.unlink()
                return f"Removed created file '{target.name}'."
            return f"Undid creation of '{target.name}'."

        push_undo(f"created file {target.name}", _undo_create)

        msg = f"File '{target.name}' created successfully in {target.parent}, Sir."
        if open_after:
            ok, open_msg = open_in_vscode(target)
            msg += f" {open_msg}"
        return True, msg

    except Exception as e:
        return False, f"Could not create file '{target.name}', Sir: {e}"


def create_folder(
    path_str: Union[str, Path],
    open_after: bool = False
) -> tuple[bool, str]:
    """
    Creates a directory inside WORKSPACE_ROOT.
    Optionally opens it in VS Code immediately.
    """
    target = resolve_workspace_path(path_str)

    if not is_allowed_path(target, is_write=True):
        return False, (
            f"Access denied, Sir: '{target}' is outside your allowed workspace "
            f"({WORKSPACE_ROOT}). Folder creation is restricted to the EXPERIMENTS workspace."
        )

    try:
        already_existed = target.exists()
        target.mkdir(parents=True, exist_ok=True)

        if not already_existed:
            def _undo_mkdir():
                if target.exists() and target.is_dir() and not any(target.iterdir()):
                    target.rmdir()
                    return f"Removed created folder '{target.name}'."
                return f"Folder '{target.name}' was not empty or already removed."
            push_undo(f"created folder {target.name}", _undo_mkdir)

        msg = f"Folder '{target.name}' created successfully in {target.parent}, Sir."
        if open_after:
            ok, open_msg = open_in_vscode(target)
            msg += f" {open_msg}"
        return True, msg

    except Exception as e:
        return False, f"Could not create folder '{target.name}', Sir: {e}"


def read_file(path_str: Union[str, Path], max_chars: int = 8000) -> tuple[bool, str]:
    """
    Reads a file. Prefers workspace resolution, but allows reading system files
    if explicitly needed for system inspection.
    """
    target = resolve_workspace_path(path_str)
    if not target.exists():
        # Fallback to direct path
        direct = Path(path_str)
        if direct.exists():
            target = direct.resolve()
        else:
            return False, f"File not found: '{path_str}', Sir."

    if not target.is_file():
        return False, f"'{target.name}' is not a file, Sir."

    try:
        content = target.read_text(encoding="utf-8", errors="ignore")
        if len(content) > max_chars:
            content = content[:max_chars] + f"\n\n[Truncated — {len(content)} total characters]"
        return True, content
    except Exception as e:
        return False, f"Could not read '{target.name}', Sir: {e}"


def write_file(
    path_str: Union[str, Path],
    content: str,
    append: bool = False
) -> tuple[bool, str]:
    """
    Writes or appends to a file inside WORKSPACE_ROOT.
    """
    target = resolve_workspace_path(path_str)

    if not is_allowed_path(target, is_write=True):
        return False, (
            f"Access denied, Sir: '{target}' is outside your allowed workspace "
            f"({WORKSPACE_ROOT}). Modifications are strictly restricted to the EXPERIMENTS workspace."
        )

    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        previous = None
        undoable = True
        if target.exists():
            try:
                if target.stat().st_size > _UNDO_CONTENT_LIMIT:
                    undoable = False
                else:
                    previous = target.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                undoable = False

        mode = "a" if append else "w"
        with open(target, mode, encoding="utf-8") as f:
            f.write(content)

        if undoable:
            def _undo_write():
                if previous is None:
                    if target.exists():
                        target.unlink()
                        return f"Removed '{target.name}'."
                else:
                    target.write_text(previous, encoding="utf-8")
                    return f"Restored previous content of '{target.name}'."
                return f"Undid write to '{target.name}'."
            push_undo(f"wrote to {target.name}", _undo_write)

        action = "Appended to" if append else "Updated"
        return True, f"{action} '{target.name}' successfully, Sir."

    except Exception as e:
        return False, f"Could not write to '{target.name}', Sir: {e}"


def move_file(src_str: Union[str, Path], dst_str: Union[str, Path]) -> tuple[bool, str]:
    """
    Moves a file/folder. Both source and destination MUST remain inside WORKSPACE_ROOT.
    """
    src = resolve_workspace_path(src_str)
    dst = resolve_workspace_path(dst_str)

    if not is_allowed_path(src, is_write=True):
        return False, f"Access denied (source): '{src}' is outside your workspace, Sir."
    if not is_allowed_path(dst, is_write=True):
        return False, f"Access denied (destination): '{dst}' is outside your workspace, Sir."

    if not src.exists():
        return False, f"Source item not found: '{src.name}', Sir."

    try:
        if dst.is_dir():
            final_dst = dst / src.name
        else:
            final_dst = dst

        final_dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(final_dst))

        # Register Undo
        def _undo_move():
            if final_dst.exists():
                src.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(final_dst), str(src))
                return f"Moved '{src.name}' back to {src.parent.name}/."
            return f"'{final_dst.name}' no longer exists."

        push_undo(f"moved {src.name} to {final_dst.parent.name}/", _undo_move)
        return True, f"Moved '{src.name}' to '{final_dst.parent.name}/', Sir."

    except Exception as e:
        return False, f"Could not move '{src.name}', Sir: {e}"


def rename_file(src_str: Union[str, Path], new_name: str) -> tuple[bool, str]:
    """
    Renames a file or folder inside WORKSPACE_ROOT.
    """
    src = resolve_workspace_path(src_str)
    clean_new_name = Path(new_name).name  # prevent path injection

    if not is_allowed_path(src, is_write=True):
        return False, f"Access denied: '{src}' is outside your workspace, Sir."

    if not src.exists():
        return False, f"Item not found: '{src.name}', Sir."

    dst = src.parent / clean_new_name
    if not is_allowed_path(dst, is_write=True):
        return False, f"Access denied: '{dst}' is outside your workspace, Sir."

    if dst.exists():
        return False, f"An item named '{clean_new_name}' already exists in {src.parent.name}/, Sir."

    try:
        src.rename(dst)

        def _undo_rename():
            if dst.exists():
                dst.rename(src)
                return f"Renamed '{dst.name}' back to '{src.name}'."
            return f"'{dst.name}' no longer exists."

        push_undo(f"renamed {src.name} to {clean_new_name}", _undo_rename)
        return True, f"Renamed '{src.name}' to '{clean_new_name}', Sir."

    except Exception as e:
        return False, f"Could not rename '{src.name}', Sir: {e}"


def delete_file(path_str: Union[str, Path], bypass_trash: bool = False) -> tuple[bool, str]:
    """
    Deletes a file or directory inside WORKSPACE_ROOT.
    Sends to Recycle Bin via send2trash whenever possible so it can be restored.
    """
    target = resolve_workspace_path(path_str)

    if not is_allowed_path(target, is_write=True):
        return False, (
            f"Access denied, Sir: '{target}' is outside your allowed workspace "
            f"({WORKSPACE_ROOT}). File deletion is strictly restricted to the EXPERIMENTS workspace."
        )

    if target == WORKSPACE_ROOT:
        return False, "Cannot delete the root EXPERIMENTS workspace, Sir."

    if not target.exists():
        return False, f"'{target.name}' was not found in your workspace, Sir."

    try:
        import send2trash
        send2trash.send2trash(str(target))
        return True, f"Moved '{target.name}' to the Recycle Bin, Sir."
    except Exception:
        # Fallback to direct deletion if send2trash fails
        try:
            if target.is_dir():
                shutil.rmtree(str(target))
            else:
                target.unlink()
            return True, f"Deleted '{target.name}' from your workspace, Sir."
        except Exception as e:
            return False, f"Could not delete '{target.name}', Sir: {e}"


def list_workspace_files(path_str: Union[str, Path] = "", show_hidden: bool = False) -> tuple[bool, str]:
    """
    Lists files and directories in a given workspace folder.
    Defaults to WORKSPACE_ROOT.
    """
    target = resolve_workspace_path(path_str)
    if not target.exists():
        return False, f"Folder '{path_str}' not found in workspace, Sir."
    if not target.is_dir():
        return False, f"'{target.name}' is a file, not a directory, Sir."

    try:
        items = []
        for item in sorted(target.iterdir()):
            if not show_hidden and item.name.startswith("."):
                continue
            if item.is_dir():
                items.append(f"📁 {item.name}/")
            else:
                size_bytes = item.stat().st_size
                if size_bytes < 1024:
                    s_str = f"{size_bytes} B"
                elif size_bytes < 1024 * 1024:
                    s_str = f"{size_bytes / 1024:.1f} KB"
                else:
                    s_str = f"{size_bytes / (1024 * 1024):.1f} MB"
                items.append(f"📄 {item.name} ({s_str})")

        if not items:
            return True, f"Directory '{target.name}/' is empty, Sir."

        out = f"Contents of {target.name}/ ({len(items)} items):\n" + "\n".join(items)
        return True, out

    except Exception as e:
        return False, f"Could not list contents of '{target.name}', Sir: {e}"
