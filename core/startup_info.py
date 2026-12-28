"""
core/startup_info.py — Deterministic startup information collector.

Gathers live data for the Jarvis startup greeting WITHOUT involving the LLM:
  - Current date and time (from system clock)
  - Weather for the configured location (from wttr.in or OpenWeatherMap API)
  - Tamil calendar data (from tools/calendar/tamil_calendar.py)
  - Configured location name

The greeting sentence itself is generated from this structured data using a
local template — no LLM API call needed for the basic greeting. If the existing
morning briefing flow is already running, this module coexists with it without
conflict.

THREAD-SAFE: All functions are safe to call from background threads.
"""
from __future__ import annotations

import json
import time
from datetime import datetime
from typing import NamedTuple

import requests


class StartupInfo(NamedTuple):
    """All startup data collected for the Jarvis greeting."""
    timestamp:        datetime
    date_str:         str        # "Saturday, October 03, 2026"
    time_str:         str        # "07:15 PM"
    time_period:      str        # "morning" | "afternoon" | "evening" | "night"
    weather_temp_c:   float | None
    weather_temp_f:   float | None
    weather_desc:     str        # "partly cloudy"
    weather_humidity: int | None
    weather_feels_c:  float | None
    weather_success:  bool
    location_name:    str
    tamil_date_brief: str        # Tamil calendar one-liner
    tamil_month_en:   str
    tamil_day:        int
    natchathiram:     str
    sunrise:          str        # "06:12"
    sunset:           str        # "18:30"
    festivals_near:   list       # upcoming festivals in next 7 days


def collect(timeout: float = 8.0) -> StartupInfo:
    """
    Collect all startup information.

    Args:
        timeout: Max seconds to wait for weather API.

    Returns:
        StartupInfo (always succeeds — weather fields may be None on failure).
    """
    from memory.config_manager import (
        get_startup_city, get_startup_location,
        get_weather_provider, get_openweathermap_key,
        get_tamil_calendar_enabled,
    )
    from tools.calendar.tamil_calendar import (
        get_tamil_date, format_tamil_date_brief, get_festivals_near,
    )

    now = datetime.now()
    date_str = now.strftime("%A, %B %d, %Y")
    time_str = now.strftime("%I:%M %p").lstrip("0")
    hour = now.hour
    if 5 <= hour < 12:
        period = "morning"
    elif 12 <= hour < 17:
        period = "afternoon"
    elif 17 <= hour < 21:
        period = "evening"
    else:
        period = "night"

    city     = get_startup_city()
    location = get_startup_location()
    provider = get_weather_provider()
    owm_key  = get_openweathermap_key()

    # ── Fetch weather ─────────────────────────────────────────────────────────
    weather_ok   = False
    temp_c       = None
    temp_f       = None
    desc         = "unknown"
    humidity     = None
    feels_c      = None

    try:
        if provider == "openweathermap" and owm_key:
            temp_c, temp_f, desc, humidity, feels_c, weather_ok = _fetch_owm(
                city, owm_key, timeout
            )
        else:
            temp_c, temp_f, desc, humidity, feels_c, weather_ok = _fetch_wttr(
                city, timeout
            )
    except Exception as e:
        print(f"[StartupInfo] Weather fetch error: {e}")

    # ── Tamil calendar ────────────────────────────────────────────────────────
    tamil_brief = ""
    tamil_month = ""
    tamil_day_n = 0
    natch       = ""
    sunrise_str = "06:10"
    sunset_str  = "18:25"
    festivals   = []

    if get_tamil_calendar_enabled():
        try:
            td = get_tamil_date()
            tamil_brief = format_tamil_date_brief(td)
            tamil_month = td.tamil_month_en
            tamil_day_n = td.tamil_day
            natch       = td.natchathiram_en
            sunrise_str = td.sunrise
            sunset_str  = td.sunset
            festivals   = get_festivals_near(now.date(), days_window=7)
        except Exception as e:
            print(f"[StartupInfo] Tamil calendar error: {e}")

    return StartupInfo(
        timestamp        = now,
        date_str         = date_str,
        time_str         = time_str,
        time_period      = period,
        weather_temp_c   = temp_c,
        weather_temp_f   = temp_f,
        weather_desc     = desc,
        weather_humidity = humidity,
        weather_feels_c  = feels_c,
        weather_success  = weather_ok,
        location_name    = location,
        tamil_date_brief = tamil_brief,
        tamil_month_en   = tamil_month,
        tamil_day        = tamil_day_n,
        natchathiram     = natch,
        sunrise          = sunrise_str,
        sunset           = sunset_str,
        festivals_near   = festivals,
    )


def build_greeting(info: StartupInfo, user_name: str = "") -> str:
    """
    Build a natural startup greeting from structured data — NO LLM call needed.

    Example output:
      "Good morning. Today is Saturday, October 3rd. The time is 7:15 AM.
       The weather in Coimbatore is 29 degrees Celsius with partly cloudy skies.
       Tamil calendar: Purattasi 18, Saumya year. Natchathiram: Swati.
       Sunrise at 6:10 AM, sunset at 6:28 PM. I'm ready for your commands."
    """
    greeting = f"Good {info.time_period}."

    if user_name:
        greeting += f" Good {info.time_period}, {user_name}."

    greeting += f" Today is {info.date_str}. The time is {info.time_str}."

    if info.weather_success and info.weather_temp_c is not None:
        city_name = _short_city(info.location_name)
        temp_part = f"{info.weather_temp_c:.0f} degrees Celsius"
        if info.weather_desc and info.weather_desc != "unknown":
            greeting += f" The weather in {city_name} is {temp_part} with {info.weather_desc}."
        else:
            greeting += f" It is {temp_part} in {city_name}."
        if info.weather_humidity:
            greeting += f" Humidity is {info.weather_humidity} percent."
    else:
        greeting += " Weather data is currently unavailable."

    if info.tamil_date_brief:
        greeting += (
            f" Tamil calendar: {info.tamil_date_brief}."
            if not info.tamil_month_en
            else f" Tamil calendar: {info.tamil_month_en} {info.tamil_day}, {info.natchathiram} Natchathiram."
        )

    greeting += f" Sunrise at {_fmt_time(info.sunrise)}, sunset at {_fmt_time(info.sunset)}."

    if info.festivals_near:
        today_fests = [f for f in info.festivals_near if f.get("days_away", 99) == 0]
        soon_fests  = [f for f in info.festivals_near if 0 < f.get("days_away", 99) <= 3]
        if today_fests:
            names = " and ".join(f["name_en"] for f in today_fests[:2])
            greeting += f" Today is {names}."
        elif soon_fests:
            f0 = soon_fests[0]
            greeting += f" {f0['name_en']} is in {f0['days_away']} days."

    greeting += " I'm ready for your commands, Sir."
    return greeting


# ── Weather fetchers ───────────────────────────────────────────────────────────

def _fetch_wttr(city: str, timeout: float):
    """Fetch weather from wttr.in (no API key needed)."""
    url = f"https://wttr.in/{city}?format=j1"
    r   = requests.get(url, timeout=timeout, headers={"User-Agent": "Mark-LIV/1.0"})
    r.raise_for_status()
    data       = r.json()
    current    = data["current_condition"][0]
    temp_c     = float(current.get("temp_C", 0))
    temp_f     = float(current.get("temp_F", 0))
    desc_list  = current.get("weatherDesc", [{}])
    desc       = desc_list[0].get("value", "").lower() if desc_list else ""
    humidity   = int(current.get("humidity", 0)) or None
    feels_c    = float(current.get("FeelsLikeC", temp_c))
    return temp_c, temp_f, desc, humidity, feels_c, True


def _fetch_owm(city: str, api_key: str, timeout: float):
    """Fetch weather from OpenWeatherMap API."""
    url = (
        f"https://api.openweathermap.org/data/2.5/weather"
        f"?q={city}&appid={api_key}&units=metric"
    )
    r = requests.get(url, timeout=timeout)
    r.raise_for_status()
    data     = r.json()
    temp_c   = float(data["main"]["temp"])
    temp_f   = temp_c * 9 / 5 + 32
    desc     = data["weather"][0]["description"].lower() if data.get("weather") else ""
    humidity = int(data["main"].get("humidity", 0)) or None
    feels_c  = float(data["main"].get("feels_like", temp_c))
    return temp_c, temp_f, desc, humidity, feels_c, True


# ── Helpers ────────────────────────────────────────────────────────────────────

def _short_city(location: str) -> str:
    """Extract the city name from a full location string."""
    parts = location.split(",")
    # Try to find a short city-like token
    for part in parts:
        p = part.strip()
        if p and len(p) < 30:
            return p
    return location.split(",")[0].strip() if "," in location else location


def _fmt_time(hhmm: str) -> str:
    """Convert '06:10' to '6:10 AM'."""
    try:
        h, m = map(int, hhmm.split(":"))
        period = "AM" if h < 12 else "PM"
        h12    = h % 12 or 12
        return f"{h12}:{m:02d} {period}"
    except Exception:
        return hhmm
