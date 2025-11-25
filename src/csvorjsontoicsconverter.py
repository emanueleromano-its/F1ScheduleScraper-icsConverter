"""Convert `f1_2025_schedule.csv` or `f1_2025_schedule.json` to ICS.

This refactored copy reads from the project's `output/` directory and writes
the `.ics` into `output/` as well.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import uuid
from datetime import datetime, timedelta
from typing import List, Dict, Optional

from dateutil import parser as dateparser
try:
    from zoneinfo import ZoneInfo
except Exception:
    ZoneInfo = None


# small mapping slug -> IANA tz
TRACK_TZ_MAP = {
    "las-vegas": "America/Los_Angeles",
    "united-states": "America/Chicago",
    "miami": "America/New_York",
    "canada": "America/Toronto",
    "brazil": "America/Sao_Paulo",
    "mexico": "America/Mexico_City",
    "australia": "Australia/Melbourne",
    "japan": "Asia/Tokyo",
    "china": "Asia/Shanghai",
    "singapore": "Asia/Singapore",
    "azerbaijan": "Asia/Baku",
    "qatar": "Asia/Qatar",
    "saudi-arabia": "Asia/Riyadh",
    "united-arab-emirates": "Asia/Dubai",
    "spain": "Europe/Madrid",
    "great-britain": "Europe/London",
    "monaco": "Europe/Monaco",
    "italy": "Europe/Rome",
    "austria": "Europe/Vienna",
}


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUT_DIR = os.path.abspath(os.path.join(BASE_DIR, "..", "output"))
DEFAULT_INPUT_CSV = os.path.join(OUTPUT_DIR, "f1_2025_schedule.csv")
DEFAULT_INPUT_JSON = os.path.join(OUTPUT_DIR, "f1_2025_schedule.json")
OUTPUT_ICS = os.path.join(OUTPUT_DIR, "f1_2025_schedule.ics")


def infer_tz_for_event(event: Dict, fallback_tz: Optional[str]) -> Optional[str]:
    for key in ("start_iso", "end_iso", "start_datetime", "end_datetime"):
        val = event.get(key)
        if val:
            try:
                dt = dateparser.parse(val)
                if dt.tzinfo is not None:
                    try:
                        return dt.tzinfo.key
                    except Exception:
                        return fallback_tz
            except Exception:
                pass

    url = event.get("event_url") or ""
    slug = url.strip("/\n ").split("/")[-1].lower() if url else ""
    for k, tz in TRACK_TZ_MAP.items():
        if k in slug:
            return tz
    return fallback_tz


def re_iso_date(s: str) -> bool:
    if not isinstance(s, str):
        return False
    parts = s.split("-")
    return len(parts) == 3 and all(p.isdigit() for p in parts)


def re_day_month(s: str) -> bool:
    if not isinstance(s, str):
        return False
    s = s.strip()
    if len(s.split()) >= 2 and s.split()[0].isdigit():
        return True
    if "/" in s or "." in s:
        sep = "/" if "/" in s else "."
        parts = s.split(sep)
        if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
            return True
    return False


def find_input_file(provided: Optional[str]) -> Optional[str]:
    if provided:
        if not os.path.isabs(provided):
            rel = os.path.join(OUTPUT_DIR, provided)
            if os.path.exists(rel):
                return rel
        if os.path.exists(provided):
            return provided
        print(f"Input file not found: {provided}")
        return None
    if os.path.exists(DEFAULT_INPUT_CSV):
        return DEFAULT_INPUT_CSV
    if os.path.exists(DEFAULT_INPUT_JSON):
        return DEFAULT_INPUT_JSON
    return None


def load_rows_from_csv(path: str) -> List[Dict]:
    rows: List[Dict] = []
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for r in reader:
            rows.append({k: (v.strip() if isinstance(v, str) else v) for k, v in r.items()})
    return rows


def load_rows_from_json(path: str) -> List[Dict]:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, list):
        return data
    return [data]


def parse_event_datetime(date_str: str, time_str: str, tz: Optional[str] = None) -> Optional[datetime]:
    if not date_str or not time_str:
        return None
    time_str = time_str.strip()
    if "-" in time_str:
        time_str = time_str.split("-")[0].strip()

    dt = None
    try:
        if re_iso_date(date_str):
            combined = f"{date_str} {time_str}"
            dt = dateparser.parse(combined)
        else:
            if re_day_month(date_str):
                combined = f"{date_str} 2025 {time_str}"
                dt = dateparser.parse(combined, dayfirst=True)
            else:
                dt = dateparser.parse(f"{date_str} {time_str}", dayfirst=True)
    except Exception:
        dt = None

    if not dt:
        return None

    if tz and ZoneInfo is not None:
        try:
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=ZoneInfo(tz))
            else:
                dt = dt.astimezone(ZoneInfo(tz))
        except Exception:
            pass

    return dt


def format_dt_for_ics(dt: datetime, assume_tz: Optional[str], convert_to_utc: bool) -> tuple[str, Optional[str]]:
    if convert_to_utc:
        if dt.tzinfo is None and assume_tz and ZoneInfo is not None:
            try:
                dt = dt.replace(tzinfo=ZoneInfo(assume_tz))
            except Exception:
                pass
        if ZoneInfo is not None and dt.tzinfo is not None:
            try:
                dt_utc = dt.astimezone(ZoneInfo("UTC"))
                return dt_utc.strftime("%Y%m%dT%H%M%SZ"), None
            except Exception:
                return dt.strftime("%Y%m%dT%H%M%S"), None
        return dt.strftime("%Y%m%dT%H%M%S"), None

    if assume_tz:
        if ZoneInfo is not None:
            try:
                if dt.tzinfo is None:
                    dt_local = dt.replace(tzinfo=ZoneInfo(assume_tz))
                else:
                    dt_local = dt.astimezone(ZoneInfo(assume_tz))
                return dt_local.strftime("%Y%m%dT%H%M%S"), assume_tz
            except Exception:
                return dt.strftime("%Y%m%dT%H%M%S"), assume_tz
        else:
            return dt.strftime("%Y%m%dT%H%M%S"), assume_tz

    return dt.strftime("%Y%m%dT%H%M%S"), None


def build_ics(events: List[Dict], assume_tz: Optional[str] = None, convert_to_utc: bool = True) -> str:
    lines = [
        "BEGIN:VCALENDAR",
        "PRODID:-//f1-scraper//EN",
        "VERSION:2.0",
        "CALSCALE:GREGORIAN",
    ]

    dtstamp = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")

    for ev in events:
        uid = f"{uuid.uuid4()}@f1-scraper"
        summary = ev.get("event_title") or ev.get("event_url") or "F1 Session"
        session = ev.get("session")
        if session:
            summary = f"{summary} — {session}"

        description_parts = []
        if ev.get("event_url"):
            description_parts.append(ev.get("event_url"))
        if ev.get("session"):
            description_parts.append(f"Session: {ev.get('session')}")
        description = "\\n".join(description_parts)

        date_str = ev.get("date")
        start_time = ev.get("start_time")
        end_time = ev.get("end_time")
        start_iso_field = ev.get("start_iso") or ev.get("start_datetime")
        end_iso_field = ev.get("end_iso") or ev.get("end_datetime")

        dtstart = None
        dtend = None
        if start_iso_field:
            try:
                dtstart = dateparser.parse(start_iso_field)
            except Exception:
                dtstart = None

        if end_iso_field:
            try:
                dtend = dateparser.parse(end_iso_field)
            except Exception:
                dtend = None

        if dtstart is None:
            dtstart = parse_event_datetime(date_str, start_time, tz=assume_tz)
        if not dtstart:
            continue

        if dtend is None:
            if end_time:
                dtend = parse_event_datetime(date_str, end_time, tz=assume_tz)
            else:
                dtend = dtstart + timedelta(hours=1)

        if not dtend:
            dtend = dtstart + timedelta(hours=1)

        dtstart_str, dtstart_tzid = format_dt_for_ics(dtstart, assume_tz, convert_to_utc)
        dtend_str, dtend_tzid = format_dt_for_ics(dtend, assume_tz, convert_to_utc)

        dtstart_line = f"DTSTART:{dtstart_str}" if dtstart_tzid is None else f"DTSTART;TZID={dtstart_tzid}:{dtstart_str}"
        dtend_line = f"DTEND:{dtend_str}" if dtend_tzid is None else f"DTEND;TZID={dtend_tzid}:{dtend_str}"

        lines.extend([
            "BEGIN:VEVENT",
            f"UID:{uid}",
            f"DTSTAMP:{dtstamp}",
            dtstart_line,
            dtend_line,
            f"SUMMARY:{escape_ics_text(summary)}",
            f"DESCRIPTION:{escape_ics_text(description)}",
            "END:VEVENT",
        ])

    lines.append("END:VCALENDAR")
    return "\n".join(lines)


def escape_ics_text(text: Optional[str]) -> str:
    if not text:
        return ""
    return text.replace("\\", "\\\\").replace("\n", "\\n").replace(",", "\\,").replace(";", "\\;")


def main(argv: List[str]):
    parser = argparse.ArgumentParser(description="Convert F1 schedule CSV/JSON to ICS with timezone handling")
    parser.add_argument("input", nargs="?", help="Input CSV or JSON file (default: output/f1_2025_schedule.csv then output/f1_2025_schedule.json)")
    parser.add_argument("--tz", dest="tz", help="Assume input times are in this IANA timezone (e.g. Europe/London). If omitted, datetimes remain naive.")
    parser.add_argument("--no-utc", dest="no_utc", action="store_true", help="Do not convert times to UTC/Z — produce floating local times in ICS")
    args = parser.parse_args(argv[1:])

    inp = find_input_file(args.input)
    if not inp:
        print("No input file found. Provide a CSV or JSON in output/ (e.g. f1_2025_schedule.csv).")
        sys.exit(1)

    print(f"Using input: {inp}")
    if inp.lower().endswith(".csv"):
        rows = load_rows_from_csv(inp)
    else:
        rows = load_rows_from_json(inp)

    assume_tz = args.tz
    convert_to_utc = not args.no_utc

    if assume_tz and ZoneInfo is None:
        print("Warning: zoneinfo not available; timezone localization will be skipped.")

    ics_text = build_ics(rows, assume_tz=assume_tz, convert_to_utc=convert_to_utc)
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    with open(OUTPUT_ICS, "w", encoding="utf-8", newline="\n") as f:
        f.write(ics_text)

    print(f"Written {OUTPUT_ICS} with {len(rows)} source rows (events may be fewer if parsing failed).")


if __name__ == "__main__":
    main(sys.argv)
