import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))

from core.startup_info import StartupInfo, build_greeting
from memory.config_manager import (
    clear_jarvis_startup_mode,
    get_jarvis_startup_mode,
    save_jarvis_startup_mode,
)


def test_startup_mode_clears_after_first_launch():
    save_jarvis_startup_mode(True)
    assert get_jarvis_startup_mode() is True
    clear_jarvis_startup_mode()
    assert get_jarvis_startup_mode() is False


def test_startup_greeting_has_expected_structure():
    info = StartupInfo(
        timestamp=None,
        date_str="Saturday, October 03, 2026",
        time_str="7:15 AM",
        time_period="morning",
        weather_temp_c=28.0,
        weather_temp_f=82.0,
        weather_desc="partly cloudy",
        weather_humidity=64,
        weather_feels_c=29.0,
        weather_success=True,
        location_name="Coimbatore, Tamil Nadu, India",
        tamil_date_brief="Purattasi 18",
        tamil_month_en="Purattasi",
        tamil_day=18,
        natchathiram="Swati",
        sunrise="06:10",
        sunset="18:28",
        festivals_near=[],
    )

    greeting = build_greeting(info, "Sir")
    assert "Good morning" in greeting
    assert "Saturday, October 03, 2026" in greeting
    assert "weather" in greeting.lower()
    assert "Tamil calendar" in greeting
    assert "I'm ready for your commands" in greeting
