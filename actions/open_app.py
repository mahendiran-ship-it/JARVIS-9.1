import json
import os
import re
import threading
import time
import subprocess
import platform
import shutil
from pathlib import Path

try:
    import psutil
    _PSUTIL = True
except ImportError:
    _PSUTIL = False

from core import workspace

_SYSTEM = platform.system()

_APP_ALIASES: dict[str, dict[str, str]] = {
    "chrome":             {"Windows": "chrome",                  "Darwin": "Google Chrome",        "Linux": "google-chrome"},
    "google chrome":      {"Windows": "chrome",                  "Darwin": "Google Chrome",        "Linux": "google-chrome"},
    "firefox":            {"Windows": "firefox",                 "Darwin": "Firefox",              "Linux": "firefox"},
    "edge":               {"Windows": "msedge",                  "Darwin": "Microsoft Edge",       "Linux": "microsoft-edge"},
    "brave":              {"Windows": "brave",                   "Darwin": "Brave Browser",        "Linux": "brave-browser"},
    "safari":             {"Windows": "msedge",                  "Darwin": "Safari",               "Linux": "firefox"},
    "opera":              {"Windows": "opera",                   "Darwin": "Opera",                "Linux": "opera"},
    "whatsapp":           {"Windows": "WhatsApp",                "Darwin": "WhatsApp",             "Linux": "whatsapp"},
    "telegram":           {"Windows": "Telegram",                "Darwin": "Telegram",             "Linux": "telegram"},
    "discord":            {"Windows": "Discord",                 "Darwin": "Discord",              "Linux": "discord"},
    "slack":              {"Windows": "Slack",                   "Darwin": "Slack",                "Linux": "slack"},
    "zoom":               {"Windows": "Zoom",                    "Darwin": "zoom.us",              "Linux": "zoom"},
    "teams":              {"Windows": "msteams",                 "Darwin": "Microsoft Teams",      "Linux": "teams"},
    "skype":              {"Windows": "skype",                   "Darwin": "Skype",                "Linux": "skype"},
    "signal":             {"Windows": "signal",                  "Darwin": "Signal",               "Linux": "signal"},
    "spotify":            {"Windows": "Spotify",                 "Darwin": "Spotify",              "Linux": "spotify"},
    "vlc":                {"Windows": "vlc",                     "Darwin": "VLC",                  "Linux": "vlc"},
    "netflix":            {"Windows": "Netflix",                 "Darwin": "Netflix",              "Linux": "firefox"},
    "vscode":             {"Windows": "code",                    "Darwin": "Visual Studio Code",   "Linux": "code"},
    "visual studio code": {"Windows": "code",                    "Darwin": "Visual Studio Code",   "Linux": "code"},
    "code":               {"Windows": "code",                    "Darwin": "Visual Studio Code",   "Linux": "code"},
    "terminal":           {"Windows": "wt",                      "Darwin": "Terminal",             "Linux": "x-terminal-emulator"},
    "cmd":                {"Windows": "cmd.exe",                 "Darwin": "Terminal",             "Linux": "bash"},
    "powershell":         {"Windows": "powershell.exe",          "Darwin": "Terminal",             "Linux": "bash"},
    "postman":            {"Windows": "Postman",                 "Darwin": "Postman",              "Linux": "postman"},
    "git":                {"Windows": "git-bash",                "Darwin": "Terminal",             "Linux": "bash"},
    "figma":              {"Windows": "Figma",                   "Darwin": "Figma",                "Linux": "figma"},
    "blender":            {"Windows": "blender",                 "Darwin": "Blender",              "Linux": "blender"},
    "word":               {"Windows": "winword",                 "Darwin": "Microsoft Word",       "Linux": "libreoffice --writer"},
    "excel":              {"Windows": "excel",                   "Darwin": "Microsoft Excel",      "Linux": "libreoffice --calc"},
    "powerpoint":         {"Windows": "powerpnt",                "Darwin": "Microsoft PowerPoint", "Linux": "libreoffice --impress"},
    "libreoffice":        {"Windows": "soffice",                 "Darwin": "LibreOffice",          "Linux": "libreoffice"},
    "notepad":            {"Windows": "notepad.exe",             "Darwin": "TextEdit",             "Linux": "gedit"},
    "textedit":           {"Windows": "notepad.exe",             "Darwin": "TextEdit",             "Linux": "gedit"},
    "explorer":           {"Windows": "explorer.exe",            "Darwin": "Finder",               "Linux": "nautilus"},
    "file explorer":      {"Windows": "explorer.exe",            "Darwin": "Finder",               "Linux": "nautilus"},
    "finder":             {"Windows": "explorer.exe",            "Darwin": "Finder",               "Linux": "nautilus"},
    "task manager":       {"Windows": "taskmgr.exe",             "Darwin": "Activity Monitor",     "Linux": "gnome-system-monitor"},
    "settings":           {"Windows": "ms-settings:",            "Darwin": "System Preferences",   "Linux": "gnome-control-center"},
    "calculator":         {"Windows": "calc.exe",                "Darwin": "Calculator",           "Linux": "gnome-calculator"},
    "paint":              {"Windows": "mspaint.exe",             "Darwin": "Preview",              "Linux": "gimp"},
    "steam":              {"Windows": "steam",                   "Darwin": "Steam",                "Linux": "steam"},
    "epic":               {"Windows": "EpicGamesLauncher",       "Darwin": "Epic Games Launcher",  "Linux": "legendary"},
    "epic games":         {"Windows": "EpicGamesLauncher",       "Darwin": "Epic Games Launcher",  "Linux": "legendary"},
}


def _lookup_alias(raw: str) -> dict[str, str] | None:
    """Return the alias entry for a spoken app name, or None if it isn't a known app.

    Matching is by whole word(s) so that e.g. "digital clock" does not match the
    "git" alias (the old substring test did).
    """
    key = raw.lower().strip()
    if not key:
        return None
    if key in _APP_ALIASES:
        return _APP_ALIASES[key]
    for alias_key, os_map in _APP_ALIASES.items():
        if re.search(rf"\b{re.escape(alias_key)}\b", key):
            return os_map
    if len(key) >= 4:  # "google" -> "google chrome"
        for alias_key, os_map in _APP_ALIASES.items():
            if alias_key.startswith(key):
                return os_map
    return None


def _normalize(raw: str) -> str:
    os_map = _lookup_alias(raw)
    if os_map:
        return os_map.get(_SYSTEM, raw)
    return raw


# ── "open X" (application) vs "open X project" (VS Code) ─────────────────────
_PROJECT_WORDS_RE = re.compile(
    r"\b(project|folder|repo|repository|directory|codebase|workspace)\b", re.I)
_FILLER_RE = re.compile(r"\b(the|my|a|an|of|in|for)\b", re.I)


def _split_project_request(raw: str) -> tuple[str, bool]:
    """'whatsapp project' -> ('whatsapp', True); 'WhatsApp' -> ('WhatsApp', False)."""
    if not _PROJECT_WORDS_RE.search(raw):
        return raw, False
    cleaned = _PROJECT_WORDS_RE.sub(" ", raw)
    cleaned = _FILLER_RE.sub(" ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip(), True


def _squash(name: str) -> str:
    return re.sub(r"[\s_\-.]+", "", name.lower())


def _exact_workspace_item(name: str):
    """Cheap exact (case/separator-insensitive) match against top-level workspace
    entries only. No recursive walk, so it adds no noticeable latency."""
    try:
        direct = (workspace.WORKSPACE_ROOT / name).resolve()
        if direct.exists():
            return direct
        want = _squash(name)
        if not want:
            return None
        for entry in workspace.WORKSPACE_ROOT.iterdir():
            if _squash(entry.name) == want:
                return entry
    except Exception:
        pass
    return None


_START_APPS_CACHE: list[tuple[str, str]] | None = None
_START_APPS_FAILED_AT = 0.0
_START_APPS_LOCK = threading.Lock()


def _get_start_apps() -> list[tuple[str, str]] | None:
    """Installed apps known to Windows (Start menu entries incl. Store/UWP apps) as
    (display name, AppID). Cached for the session. Returns None if the lookup is
    unavailable (and does not retry for 60 s, so a broken PowerShell can't stall
    every command)."""
    global _START_APPS_CACHE, _START_APPS_FAILED_AT
    if _START_APPS_CACHE is not None:
        return _START_APPS_CACHE
    with _START_APPS_LOCK:
        if _START_APPS_CACHE is not None:
            return _START_APPS_CACHE
        if _START_APPS_FAILED_AT and time.time() - _START_APPS_FAILED_AT < 60:
            return None
        t0 = time.perf_counter()
        try:
            r = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command",
                 "[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
                 "Get-StartApps | ConvertTo-Json -Compress"],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=10, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if r.returncode != 0 or not r.stdout.strip():
                raise RuntimeError(f"exit {r.returncode}")
            data = json.loads(r.stdout)
            if isinstance(data, dict):
                data = [data]
            _START_APPS_CACHE = [(d["Name"], d["AppID"]) for d in data
                                 if d.get("Name") and d.get("AppID")]
            print(f"[open_app] Start-apps index: {len(_START_APPS_CACHE)} apps "
                  f"({(time.perf_counter() - t0) * 1000:.0f} ms)")
            return _START_APPS_CACHE
        except Exception as e:
            _START_APPS_FAILED_AT = time.time()
            print(f"[open_app] Start-apps lookup failed: {e}")
            return None


def _find_start_app(names: list[str]) -> tuple[bool, tuple[str, str] | None]:
    """(lookup_available, match). Exact name first, then name-prefix, then whole word."""
    apps = _get_start_apps()
    if apps is None:
        return False, None
    for want in (n.lower().strip() for n in names if n and n.strip()):
        for matcher in (
            lambda nm: nm == want,
            lambda nm: nm.startswith(want),
            lambda nm: re.search(rf"\b{re.escape(want)}\b", nm) is not None,
        ):
            for name, app_id in apps:
                if matcher(name.lower()):
                    return True, (name, app_id)
    return True, None


def _app_paths_exe(app_name: str) -> str | None:
    """Return '<name>.exe' if Windows has it registered under App Paths, else None."""
    try:
        import winreg
    except ImportError:
        return None
    exe = app_name if app_name.lower().endswith(".exe") else app_name + ".exe"
    sub = rf"Software\Microsoft\Windows\CurrentVersion\App Paths\{exe}"
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            winreg.CloseKey(winreg.OpenKey(hive, sub))
            return exe
        except OSError:
            continue
    return None


def _launch_windows(app_name: str, spoken: str = "") -> bool | None:
    """True = launch started, False = no such installed app found,
    None = could not verify (lookup unavailable)."""
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    t0 = time.perf_counter()

    def _done(via: str) -> bool:
        print(f"[open_app] '{app_name}' launched via {via} "
              f"({(time.perf_counter() - t0) * 1000:.0f} ms)")
        return True

    try:
        # 1. URI-style targets, e.g. "ms-settings:"
        if app_name.endswith(":"):
            os.startfile(app_name)
            return _done("uri")

        # 2. A real executable on PATH (no shell involved)
        exe = shutil.which(app_name)
        if exe:
            subprocess.Popen([exe], creationflags=flags,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return _done("PATH")

        # 3. Registered Windows application (App Paths: chrome, winword, ...)
        registered = _app_paths_exe(app_name)
        if registered:
            os.startfile(registered)
            return _done("App Paths")

        # 4. Start-menu apps, incl. Microsoft Store apps such as WhatsApp
        available, match = _find_start_app([spoken, app_name])
        if match:
            subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{match[1]}"],
                             creationflags=flags)
            return _done(f"Start apps ('{match[0]}')")
        if available:
            print(f"[open_app] '{app_name}' not found among installed apps")
            return False
    except Exception as e:
        print(f"[open_app] launch failed for '{app_name}': {e}")
        raise  # reported to the user by open_app(); never fall into blind typing

    # 5. Last resort, only when the installed-app lookup itself was unavailable:
    #    Start-menu keyboard search. Cannot confirm the result, so report None.
    try:
        import pyautogui
        pyautogui.PAUSE = 0.1
        pyautogui.press("win")
        time.sleep(0.7)
        pyautogui.write(app_name, interval=0.05)
        time.sleep(0.9)
        pyautogui.press("enter")
        return None
    except Exception as e:
        print(f"[open_app] Start Menu search failed: {e}")
    return None


def _launch_macos(app_name: str) -> bool:
    try:
        result = subprocess.run(["open", "-a", app_name], capture_output=True, timeout=8)
        if result.returncode == 0:
            time.sleep(1.0)
            return True
    except Exception:
        pass

    try:
        result = subprocess.run(["open", "-a", f"{app_name}.app"], capture_output=True, timeout=8)
        if result.returncode == 0:
            time.sleep(1.0)
            return True
    except Exception:
        pass

    binary = shutil.which(app_name) or shutil.which(app_name.lower())
    if binary:
        try:
            subprocess.Popen([binary], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            time.sleep(1.0)
            return True
        except Exception:
            pass

    try:
        import pyautogui
        pyautogui.hotkey("command", "space")
        time.sleep(0.6)
        pyautogui.write(app_name, interval=0.05)
        time.sleep(0.8)
        pyautogui.press("enter")
        time.sleep(1.5)
        return True
    except Exception as e:
        print(f"[open_app] Spotlight failed: {e}")

    return False


_LINUX_TERMINAL_FALLBACKS = [
    "x-terminal-emulator", "gnome-terminal", "konsole", "xfce4-terminal",
    "xterm", "lxterminal", "mate-terminal", "tilix", "alacritty", "kitty",
]

def _launch_linux(app_name: str) -> bool:
    if app_name in ("x-terminal-emulator", "gnome-terminal", "terminal"):
        for term in _LINUX_TERMINAL_FALLBACKS:
            if shutil.which(term):
                try:
                    subprocess.Popen([term], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    time.sleep(1.0)
                    return True
                except Exception:
                    continue

    binary = (
        shutil.which(app_name) or
        shutil.which(app_name.lower()) or
        shutil.which(app_name.lower().replace(" ", "-")) or
        shutil.which(app_name.lower().replace(" ", "_"))
    )
    if binary:
        try:
            subprocess.Popen([binary], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            time.sleep(1.0)
            return True
        except Exception:
            pass

    try:
        subprocess.run(["xdg-open", app_name], capture_output=True, timeout=5)
        return True
    except Exception:
        pass

    for desktop_name in [
        app_name.lower(),
        app_name.lower().replace(" ", "-"),
        app_name.lower().replace(" ", ""),
    ]:
        try:
            result = subprocess.run(["gtk-launch", desktop_name], capture_output=True, timeout=5)
            if result.returncode == 0:
                return True
        except Exception:
            pass

    return False


_OS_LAUNCHERS = {
    "Windows": _launch_windows,
    "Darwin":  _launch_macos,
    "Linux":   _launch_linux,
}

def open_app(
    parameters=None,
    response=None,
    player=None,
    session_memory=None,
) -> str:
    params = parameters or {}
    app_name = params.get("app_name", "").strip()
    target_path = params.get("target_path", "").strip()

    if not app_name and not target_path:
        return "No application or target specified, Sir."

    # ── 1. If target_path is specified ───────────────────────────────────────
    if target_path:
        if app_name.lower() in ("notepad", "notepad.exe"):
            try:
                resolved_target = workspace.resolve_workspace_path(target_path)
                subprocess.Popen(["notepad.exe", str(resolved_target)])
                return f"Opening '{resolved_target.name}' in Notepad, Sir."
            except Exception as e:
                return f"Failed to open '{target_path}' in Notepad, Sir: {e}"
        else:
            # VS Code is the default development environment
            ok, msg = workspace.open_in_vscode(target_path)
            return msg

    # ── 2. If app_name is explicitly VS Code ─────────────────────────────────
    if app_name.lower() in ("vscode", "visual studio code", "code"):
        ok, msg = workspace.open_in_vscode(workspace.WORKSPACE_ROOT)
        return msg

    # ── 3. "<name> project/folder/repo" → always a VS Code workspace item ────
    # "open whatsapp" launches the app; "open whatsapp project" opens the folder.
    project_name, wants_project = _split_project_request(app_name)
    if wants_project:
        ok, msg = workspace.open_in_vscode(project_name or ".")
        return msg

    # ── 4. Known application names always launch the application ─────────────
    # (checked BEFORE the workspace so a folder called "WhatsApp" can't hijack it)
    known_app = _lookup_alias(app_name) is not None

    # ── 5. Otherwise an exact workspace name (e.g. "OGGY", "main.py") → VS Code
    if not known_app:
        item = _exact_workspace_item(app_name)
        if item is not None:
            ok, msg = workspace.open_in_vscode(item)
            return msg

    # ── 6. Standard Desktop Application Launcher ─────────────────────────────
    launcher = _OS_LAUNCHERS.get(_SYSTEM)
    if launcher is None:
        return f"Unsupported operating system: {_SYSTEM}, Sir."

    normalized = _normalize(app_name)
    print(f"[open_app] Launching: '{app_name}' → '{normalized}' ({_SYSTEM})")

    if player:
        player.write_log(f"[open_app] {app_name}")

    try:
        if _SYSTEM == "Windows":
            status = launcher(normalized, app_name)
        else:
            status = launcher(normalized)
            if not status and normalized.lower() != app_name.lower():
                status = launcher(app_name)
    except Exception as e:
        print(f"[open_app] Error: {e}")
        return f"Failed to open {app_name}, Sir: {e}"

    if status is True:
        return f"Opening {app_name}, Sir."

    # ── 7. Not an installed app: a fuzzy workspace match is the next-best guess
    # (never for known apps — a missing WhatsApp must not open an unrelated folder)
    if status is False and not known_app and workspace.find_workspace_item(app_name):
        ok, msg = workspace.open_in_vscode(app_name)
        return msg

    if status is False:
        return (
            f"I couldn't find an installed application called '{app_name}', Sir. "
            f"If you meant a project folder, say 'open {app_name} project'."
        )
    return (
        f"I asked Windows to open {app_name}, Sir, but I can't confirm it launched."
    )


# ── Tool declaration (auto-discovered by core/action_loader.py) ──────────────
TOOL = {
    "name": "open_app",
    "description": (
        "Opens an installed application (e.g. 'Chrome', 'WhatsApp', 'Spotify'), or opens a "
        "workspace project, folder, or source file in Visual Studio Code. "
        "A plain app name such as 'WhatsApp' ALWAYS launches the application. "
        "To open a code project or folder, include the word 'project' or 'folder' in app_name "
        "(e.g. 'WhatsApp project', 'OGGY project'), or give a file name such as 'main.py'. "
        "Notepad is used only when explicitly requested."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "app_name": {
                "type": "STRING",
                "description": "Name of the application (e.g. 'Chrome', 'WhatsApp'). For a code project/folder add the word project or folder (e.g. 'WhatsApp project'); a file name like 'main.py' also opens in VS Code"
            },
            "target_path": {
                "type": "STRING",
                "description": "Optional file or folder path to open (defaults to opening in VS Code)"
            }
        },
        "required": [
            "app_name"
        ]
    },
    "handler": open_app,
}
