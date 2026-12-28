"""Routing tests for actions/open_app.py (no real apps are launched)."""
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))

from actions import open_app as oa
from core import workspace


class _Rec:
    def __init__(self, monkeypatch, tmp_path, launcher_result=True, system="Windows"):
        (tmp_path / "WhatsApp").mkdir()          # the folder that used to hijack "open whatsapp"
        (tmp_path / "OGGY").mkdir()
        (tmp_path / "notion_notes.txt").write_text("x")
        monkeypatch.setattr(workspace, "WORKSPACE_ROOT", tmp_path.resolve())
        self.vscode, self.launched = [], []
        monkeypatch.setattr(workspace, "open_in_vscode",
                            lambda t: (self.vscode.append(str(t)) or (True, f"vscode:{Path(str(t)).name}")))
        def fake_launch(name, spoken=""):
            self.launched.append(name)
            return launcher_result
        monkeypatch.setattr(oa, "_SYSTEM", system)
        monkeypatch.setitem(oa._OS_LAUNCHERS, system, fake_launch)

    def run(self, name):
        return oa.open_app({"app_name": name})


def test_open_whatsapp_launches_app_not_vscode(monkeypatch, tmp_path):
    r = _Rec(monkeypatch, tmp_path)
    msg = r.run("WhatsApp")
    assert r.launched == ["WhatsApp"] and r.vscode == [], msg


def test_open_whatsapp_project_opens_vscode(monkeypatch, tmp_path):
    r = _Rec(monkeypatch, tmp_path)
    r.run("whatsapp project")
    r.run("WhatsApp folder")
    r.run("the whatsapp project")
    assert r.launched == []
    assert [v.lower() for v in r.vscode] == ["whatsapp"] * 3


def test_whatsapp_not_installed_reports_and_does_not_open_folder(monkeypatch, tmp_path):
    r = _Rec(monkeypatch, tmp_path, launcher_result=False)
    msg = r.run("WhatsApp")
    assert r.vscode == []
    assert "couldn't find an installed application" in msg


def test_exact_workspace_name_still_opens_in_vscode(monkeypatch, tmp_path):
    r = _Rec(monkeypatch, tmp_path)
    r.run("oggy")
    assert r.launched == [] and len(r.vscode) == 1 and r.vscode[0].endswith("OGGY")


def test_other_apps_still_launch(monkeypatch, tmp_path):
    r = _Rec(monkeypatch, tmp_path)
    for spoken, expected in [("Chrome", "chrome"), ("telegram", "Telegram"), ("calculator", "calc.exe")]:
        r.run(spoken)
        assert r.launched[-1] == expected
    assert r.vscode == []


def test_unknown_app_not_installed_falls_back_to_fuzzy_workspace(monkeypatch, tmp_path):
    r = _Rec(monkeypatch, tmp_path, launcher_result=False)
    monkeypatch.setattr(workspace, "find_workspace_item", lambda q, max_results=20: [tmp_path / "notion_notes.txt"])
    r.run("notion")
    assert r.vscode == ["notion"]


def test_alias_matching_is_whole_word():
    assert oa._lookup_alias("digital clock") is None      # used to match "git"
    assert oa._lookup_alias("microsoft word") is not None
    assert oa._lookup_alias("google") is not None


def test_start_app_matching_prefers_exact(monkeypatch):
    monkeypatch.setattr(oa, "_START_APPS_CACHE",
                        [("WhatsApp Beta", "id-beta"), ("WhatsApp", "id-main"), ("Notepad", "id-np")])
    assert oa._find_start_app(["whatsapp"]) == (True, ("WhatsApp", "id-main"))
    assert oa._find_start_app(["nonexistent"]) == (True, None)


def test_start_app_lookup_unavailable_is_not_reported_as_missing(monkeypatch):
    monkeypatch.setattr(oa, "_START_APPS_CACHE", None)
    monkeypatch.setattr(oa, "_get_start_apps", lambda: None)
    assert oa._find_start_app(["whatsapp"]) == (False, None)
