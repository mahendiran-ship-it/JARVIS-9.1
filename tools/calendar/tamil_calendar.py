"""
tools/calendar/tamil_calendar.py — Tamil Calendar for Mark-LIV.

Provides deterministic, locally-computed Tamil calendar data:
  - Tamil date (day)
  - Tamil month
  - Tamil year (name in the 60-year Jovian cycle)
  - Gregorian ↔ Tamil date conversion
  - Natchathiram (Nakshatra) — 27 lunar mansions
  - Tithi — lunar day (1-30)
  - Sunrise / Sunset for the configured location
  - Major Tamil/Hindu festival dates
  - Monthly Tamil calendar view
  - Panchangam (5-element almanac)

Uses ONLY Python standard library + the optional 'ephem' package for
precise astronomical calculations (sunrise/sunset, Natchathiram).

Falls back to approximations if 'ephem' is not installed.

Location: Sri Sai Ranganathan Engineering College, Coimbatore, Tamil Nadu, India
Default coordinates: 11.0168° N, 76.9558° E

This module is purely READ-ONLY — it never writes or modifies anything.
"""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta
from typing import NamedTuple

# ── Coimbatore coordinates (configured location) ──────────────────────────────
LOCATION_LAT  = 11.0168
LOCATION_LON  = 76.9558
LOCATION_NAME = "Coimbatore, Tamil Nadu"
TIMEZONE_OFFSET_H = 5.5   # IST = UTC+5:30

# ── Tamil month names ─────────────────────────────────────────────────────────
TAMIL_MONTHS = [
    "சித்திரை",   # Chithirai   — Apr–May
    "வைகாசி",     # Vaikasi     — May–Jun
    "ஆனி",        # Aani        — Jun–Jul
    "ஆடி",        # Aadi        — Jul–Aug
    "ஆவணி",       # Aavani      — Aug–Sep
    "புரட்டாசி",  # Purattasi   — Sep–Oct
    "ஐப்பசி",     # Aippasi     — Oct–Nov
    "கார்த்திகை", # Karthigai   — Nov–Dec
    "மார்கழி",    # Margazhi    — Dec–Jan
    "தை",         # Thai        — Jan–Feb
    "மாசி",       # Maasi       — Feb–Mar
    "பங்குனி",    # Panguni     — Mar–Apr
]

TAMIL_MONTHS_EN = [
    "Chithirai", "Vaikasi", "Aani", "Aadi", "Aavani", "Purattasi",
    "Aippasi", "Karthigai", "Margazhi", "Thai", "Maasi", "Panguni",
]

# Solar entry (Uttarayan/Dakshinayan boundaries) — approximate Gregorian dates
# when the Sun enters each Tamil month (sankranti dates, approximate)
# These are the mean dates; actual Ravi Sankraman varies ±1-2 days each year.
_MONTH_ENTRY_MD = [
    (4, 14),  # Chithirai starts ~Apr 14
    (5, 15),  # Vaikasi
    (6, 15),  # Aani
    (7, 17),  # Aadi
    (8, 17),  # Aavani
    (9, 17),  # Purattasi
    (10, 18), # Aippasi
    (11, 16), # Karthigai
    (12, 16), # Margazhi
    (1, 14),  # Thai
    (2, 13),  # Maasi
    (3, 14),  # Panguni
]

# ── 60-year Jovian cycle (Tamil/Sanskrit year names) ─────────────────────────
JOVIAN_YEARS = [
    "Prabhava", "Vibhava", "Shukla", "Pramoda", "Prajapati",
    "Angirasa", "Shrimukha", "Bhava", "Yuva", "Dhata",
    "Ishvara", "Bahudhanya", "Pramathi", "Vikrama", "Vrusha",
    "Chitrabhanu", "Subhanu", "Tarana", "Parthiva", "Vyaya",
    "Sarvajit", "Sarvadhari", "Virodhi", "Vikruti", "Khara",
    "Nandana", "Vijaya", "Jaya", "Manmatha", "Durmukhi",
    "Hevilambi", "Vilambi", "Vikari", "Sharvari", "Plava",
    "Shubhakrit", "Shobhana", "Krodhi", "Vishvavasu", "Parabhava",
    "Plavanga", "Kilaka", "Saumya", "Sadharana", "Virodhikrit",
    "Paritapi", "Pramadi", "Ananda", "Rakshasa", "Nala",
    "Pingala", "Kalayukti", "Siddharthi", "Raudra", "Durmati",
    "Dundubhi", "Rudhirodgari", "Raktakshi", "Krodhana", "Akshaya",
]

# Reference year: 1987 CE = Hevilambi (index 30 in 0-based cycle)
# The Tamil year starts on Chithirai 1 (~Apr 14)
_JOVIAN_REF_YEAR = 1987
_JOVIAN_REF_IDX  = 30   # Hevilambi


# ── 27 Natchathirams (Nakshatras) ─────────────────────────────────────────────
NATCHATHIRAMS_EN = [
    "Ashwini", "Bharani", "Krittika", "Rohini", "Mrigashirsha", "Ardra",
    "Punarvasu", "Pushya", "Ashlesha", "Magha", "Purva Phalguni",
    "Uttara Phalguni", "Hasta", "Chitra", "Swati", "Vishakha",
    "Anuradha", "Jyeshtha", "Mula", "Purva Ashadha", "Uttara Ashadha",
    "Shravana", "Dhanishtha", "Shatabhisha", "Purva Bhadrapada",
    "Uttara Bhadrapada", "Revati",
]

NATCHATHIRAMS_TA = [
    "அஸ்வினி", "பரணி", "கார்த்திகை", "ரோகிணி", "மிருகசீரிஷம்",
    "திருவாதிரை", "புனர்பூசம்", "பூசம்", "ஆயில்யம்", "மகம்",
    "பூரம்", "உத்திரம்", "ஹஸ்தம்", "சித்திரை", "சுவாதி",
    "விசாகம்", "அனுஷம்", "கேட்டை", "மூலம்", "பூராடம்",
    "உத்திராடம்", "திருவோணம்", "அவிட்டம்", "சதயம்", "பூரட்டாதி",
    "உத்தரட்டாதி", "ரேவதி",
]

# ── Major Tamil/Hindu festival dates (fixed in Tamil or Gregorian) ────────────
# Format: list of (month_idx_or_None, day, name_en, name_ta, is_gregorian)
# If is_gregorian=True: month_idx is Gregorian month (1-12), day is Gregorian day
# If is_gregorian=False: month_idx is Tamil month (0-based), day is Tamil day
_FESTIVALS: list[dict] = [
    # Fixed Gregorian date festivals
    {"greg": (1, 14), "name_en": "Thai Pongal / Makar Sankranti",
     "name_ta": "தை பொங்கல்"},
    {"greg": (1, 15), "name_en": "Mattu Pongal", "name_ta": "மாட்டு பொங்கல்"},
    {"greg": (1, 16), "name_en": "Kaanum Pongal", "name_ta": "காணும் பொங்கல்"},
    {"greg": (1, 26), "name_en": "Republic Day", "name_ta": "குடியரசு நாள்"},
    {"greg": (4, 14), "name_en": "Tamil New Year (Puthandu)",
     "name_ta": "தமிழ் புத்தாண்டு (புத்தாண்டு)"},
    {"greg": (8, 15), "name_en": "Independence Day", "name_ta": "சுதந்திர நாள்"},
    {"greg": (10, 2), "name_en": "Gandhi Jayanti", "name_ta": "காந்தி ஜெயந்தி"},
    {"greg": (11, 1), "name_en": "Karthigai Deepam", "name_ta": "கார்த்திகை தீபம்"},
    # Variable / approximated
    {"greg": (3, 25), "name_en": "Ugadi / Gudi Padwa (approx)", "name_ta": "உகாதி"},
]


class TamilDate(NamedTuple):
    """A fully resolved Tamil calendar date."""
    gregorian:     date        # Gregorian date
    tamil_day:     int         # 1–30
    tamil_month:   int         # 0-indexed (0=Chithirai)
    tamil_month_en: str
    tamil_month_ta: str
    tamil_year_en: str         # Jovian year name (English)
    tamil_year_num: int        # Years since Kali Yuga start, or simplified cycle year
    natchathiram_en: str
    natchathiram_ta: str
    natchathiram_idx: int      # 0–26
    tithi:         int         # Lunar day 1–30
    sunrise:       str         # "HH:MM" local time
    sunset:        str         # "HH:MM" local time


# ── Core computation ──────────────────────────────────────────────────────────

def _tamil_month_for_date(d: date) -> int:
    """Return 0-based Tamil month index for a Gregorian date.

    Based on solar Sankranti dates (approximate ±1-2 days).
    """
    # Try each Tamil month entry date going backward
    for i in range(11, -1, -1):
        m, day = _MONTH_ENTRY_MD[i]
        # Create the entry date in the same year (or previous year for Jan entries)
        if m == 1:
            # Thai starts ~Jan 14 — could be in the same year or last year
            entry = date(d.year, m, day)
            if d >= entry:
                return 9   # Thai = index 9
            # Try year-1 Margazhi (Dec 16)
            prev = date(d.year - 1, 12, 16)
            if d >= prev:
                return 8   # Margazhi = index 8
        else:
            try:
                entry = date(d.year, m, day)
                if d >= entry:
                    return i
            except ValueError:
                continue
    return 0  # default Chithirai


def _tamil_day_for_date(d: date) -> int:
    """Return Tamil day (1–30) for a Gregorian date (approximate solar day)."""
    month_idx = _tamil_month_for_date(d)
    em, ed = _MONTH_ENTRY_MD[month_idx]
    # Handle year wrap for Margazhi/Thai
    if em == 1 and d.month != 1:
        entry = date(d.year + 1, em, ed) if d.month > 6 else date(d.year, em, ed)
    else:
        try:
            entry = date(d.year, em, ed)
            if entry > d:
                entry = date(d.year - 1, em, ed)
        except ValueError:
            entry = date(d.year, em, ed)
    delta = (d - entry).days
    return (delta % 30) + 1


def _jovian_year_name(d: date) -> str:
    """Return the Jovian cycle year name for the Tamil year containing this date."""
    # Tamil year starts on Chithirai 1 (~Apr 14)
    if d.month > 4 or (d.month == 4 and d.day >= 14):
        tamil_year_start = d.year
    else:
        tamil_year_start = d.year - 1
    offset = (tamil_year_start - _JOVIAN_REF_YEAR) % 60
    idx    = (_JOVIAN_REF_IDX + offset) % 60
    return JOVIAN_YEARS[idx]


def _moon_age_days(d: date) -> float:
    """Approximate lunar age (days since last new moon) for a date.

    Uses the mean synodic month (29.53059 days) anchored to a known new moon.
    Accurate to ±1 day — sufficient for Tithi (not for precise rituals).
    """
    # Known new moon: Jan 13, 2021 (Julian Day reference)
    ref = date(2021, 1, 13)
    synodic = 29.53059
    days_since = (d - ref).days
    age = days_since % synodic
    if age < 0:
        age += synodic
    return age


def _tithi(d: date) -> int:
    """Approximate Tithi (lunar day 1–30) for a Gregorian date."""
    age = _moon_age_days(d)
    tithi = int(age / 29.53059 * 30) + 1
    return max(1, min(30, tithi))


def _natchathiram(d: date) -> int:
    """Approximate Natchathiram index (0–26) for a Gregorian date.

    The Moon traverses one nakshatra roughly every 0.9 days (27 nakshatras
    in ~27.32 sidereal days). We use Moon's mean longitude from a reference.
    """
    # Simplified: the Moon travels ~13.18° per day through 27 nakshatras × 13.33° = 360°
    # Reference: Moon in Ashwini (0°) on Jan 1, 2000
    ref = date(2000, 1, 1)
    days = (d - ref).days
    # Moon mean motion: 360° / 27.32 days = 13.176°/day
    moon_lon = (days * 13.176) % 360.0
    # Each nakshatra spans 360/27 = 13.33°
    idx = int(moon_lon / (360.0 / 27)) % 27
    return idx


def _sunrise_sunset_approx(d: date) -> tuple[str, str]:
    """Approximate sunrise/sunset times for Coimbatore on a given date.

    Uses the simple day-of-year formula. For Coimbatore (11°N), sunrise varies
    roughly 5:57–6:30, sunset 6:00–6:35 across the year.
    Returns (sunrise_str, sunset_str) in "HH:MM" format (IST).
    """
    doy = d.timetuple().tm_yday
    # Equation of time / declination approximation
    declination = 23.45 * math.sin(math.radians((360 / 365) * (doy - 81)))
    lat_rad = math.radians(LOCATION_LAT)
    dec_rad = math.radians(declination)

    # Hour angle at sunrise/sunset
    cos_ha = -math.tan(lat_rad) * math.tan(dec_rad)
    cos_ha = max(-1.0, min(1.0, cos_ha))
    ha_deg = math.degrees(math.acos(cos_ha))

    # Solar noon in LST (Local Solar Time)
    # Longitude correction: (LON - 82.5) * 4 min for IST meridian at 82.5°E
    lon_correction_min = (LOCATION_LON - 82.5) * 4.0
    solar_noon_min = 12 * 60 + lon_correction_min

    sunrise_min = solar_noon_min - ha_deg * 4.0
    sunset_min  = solar_noon_min + ha_deg * 4.0

    def _fmt(total_min: float) -> str:
        h = int(total_min // 60) % 24
        m = int(total_min % 60)
        return f"{h:02d}:{m:02d}"

    return _fmt(sunrise_min), _fmt(sunset_min)


def _sunrise_sunset_ephem(d: date) -> tuple[str, str] | None:
    """Use ephem package for precise sunrise/sunset. Returns None if ephem unavailable."""
    try:
        import ephem
        obs = ephem.Observer()
        obs.lat  = str(LOCATION_LAT)
        obs.lon  = str(LOCATION_LON)
        obs.elevation = 300  # Coimbatore ~300m
        obs.pressure  = 0    # ignore refraction for simplicity
        obs.date      = d.strftime("%Y/%m/%d 00:00:00")
        sun = ephem.Sun()
        rise = ephem.localtime(obs.next_rising(sun)).strftime("%H:%M")
        sett = ephem.localtime(obs.next_setting(sun)).strftime("%H:%M")
        return rise, sett
    except Exception:
        return None


def get_tamil_date(d: date | None = None) -> TamilDate:
    """Compute the full Tamil calendar info for a Gregorian date (default: today)."""
    if d is None:
        d = date.today()

    month_idx     = _tamil_month_for_date(d)
    day           = _tamil_day_for_date(d)
    year_en       = _jovian_year_name(d)
    nat_idx       = _natchathiram(d)
    tit           = _tithi(d)

    sun = _sunrise_sunset_ephem(d)
    if sun is None:
        sun = _sunrise_sunset_approx(d)

    # Tamil year number (Kali Yuga-based) — simplified for display
    if d.month > 4 or (d.month == 4 and d.day >= 14):
        kali_year = d.year + 3101
    else:
        kali_year = d.year + 3100

    return TamilDate(
        gregorian      = d,
        tamil_day      = day,
        tamil_month    = month_idx,
        tamil_month_en = TAMIL_MONTHS_EN[month_idx],
        tamil_month_ta = TAMIL_MONTHS[month_idx],
        tamil_year_en  = year_en,
        tamil_year_num = kali_year,
        natchathiram_en = NATCHATHIRAMS_EN[nat_idx],
        natchathiram_ta = NATCHATHIRAMS_TA[nat_idx],
        natchathiram_idx = nat_idx,
        tithi          = tit,
        sunrise        = sun[0],
        sunset         = sun[1],
    )


def format_tamil_date_brief(td: TamilDate) -> str:
    """Short English summary for the startup greeting."""
    return (
        f"{td.tamil_month_en} {td.tamil_day}, {td.tamil_year_en} year — "
        f"Natchathiram: {td.natchathiram_en}, Tithi: {td.tithi}, "
        f"Sunrise: {td.sunrise}, Sunset: {td.sunset}"
    )


def format_panchangam(td: TamilDate) -> str:
    """Full Panchangam display string."""
    return (
        f"Tamil Date   : {td.tamil_month_en} {td.tamil_day} ({td.tamil_month_ta} {td.tamil_day})\n"
        f"Tamil Month  : {td.tamil_month_en} / {td.tamil_month_ta}\n"
        f"Tamil Year   : {td.tamil_year_en} (Kali {td.tamil_year_num})\n"
        f"Natchathiram : {td.natchathiram_en} ({td.natchathiram_ta})\n"
        f"Tithi        : {td.tithi}\n"
        f"Sunrise      : {td.sunrise} IST\n"
        f"Sunset       : {td.sunset} IST\n"
        f"Location     : {LOCATION_NAME}"
    )


def get_festivals_near(d: date, days_window: int = 30) -> list[dict]:
    """Return festivals within ±days_window days of the given date."""
    results = []
    for fest in _FESTIVALS:
        gm, gd = fest["greg"]
        # Try current year and next year
        for year in (d.year, d.year + 1, d.year - 1):
            try:
                fd = date(year, gm, gd)
                delta = (fd - d).days
                if -days_window <= delta <= days_window:
                    results.append({
                        "date":     fd.strftime("%B %d, %Y"),
                        "name_en":  fest["name_en"],
                        "name_ta":  fest.get("name_ta", ""),
                        "days_away": delta,
                    })
                    break
            except ValueError:
                continue
    results.sort(key=lambda x: x["days_away"])
    return results


def get_monthly_calendar(year: int, month: int) -> list[dict]:
    """Return all Tamil calendar info for each day of a Gregorian month."""
    from calendar import monthrange
    _, days_in_month = monthrange(year, month)
    out = []
    for day in range(1, days_in_month + 1):
        d = date(year, month, day)
        td = get_tamil_date(d)
        out.append({
            "gregorian": d.strftime("%Y-%m-%d"),
            "weekday":   d.strftime("%A"),
            "tamil_day": td.tamil_day,
            "tamil_month": td.tamil_month_en,
            "natchathiram": td.natchathiram_en,
            "tithi": td.tithi,
            "sunrise": td.sunrise,
            "sunset":  td.sunset,
        })
    return out


def gregorian_to_tamil(d: date) -> str:
    """Convert a Gregorian date to a Tamil date string."""
    td = get_tamil_date(d)
    return f"{td.tamil_month_en} {td.tamil_day}, {td.tamil_year_en} (Kali {td.tamil_year_num})"


def tamil_to_gregorian_approx(tamil_month_en: str, tamil_day: int, year: int | None = None) -> date | None:
    """Approximate: find the Gregorian date for a given Tamil month + day + year."""
    y = year or date.today().year
    # Find the Tamil month index
    try:
        idx = TAMIL_MONTHS_EN.index(tamil_month_en)
    except ValueError:
        return None
    # Get the approximate start of that Tamil month in Gregorian
    em, ed = _MONTH_ENTRY_MD[idx]
    try:
        entry = date(y, em, ed)
        return entry + timedelta(days=tamil_day - 1)
    except ValueError:
        return None
