import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))

from tools import load_builtin_tools
from tools.permissions import PermissionLevel, get_permission, check_permission
from tools.registry import get_registry


def test_builtin_tool_registry_loads_core_modules():
    load_builtin_tools()
    registry = get_registry()

    required = {
        "image_search",
        "image_download",
        "image_crop",
        "web_research",
        "database_search",
        "pdf_extract_text",
        "dataset_inspect",
        "github_search",
        "calendar_list",
        "tamil_calendar_read",
        "task_list",
        "workflow_run",
    }

    missing = sorted(name for name in required if not registry.has(name))
    assert not missing, f"Missing tools: {missing}"


def test_permission_levels_match_expected_policy():
    assert get_permission("image_download") == PermissionLevel.WRITE
    assert get_permission("web_research") == PermissionLevel.READ
    assert get_permission("calendar_create") == PermissionLevel.EXTERNAL_ACTION
    assert get_permission("calendar_delete") == PermissionLevel.DESTRUCTIVE


def test_confirmation_gate_requires_user_approval():
    ok, reason = check_permission("image_download", "image_download", "download image", "save/to/file.jpg")
    assert ok is False
    assert "requires confirmation" in reason.lower()
