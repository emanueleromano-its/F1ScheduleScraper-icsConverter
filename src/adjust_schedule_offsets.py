"""Adjust schedule times for DST/standard offsets (refactored into src/).

Reads `output/f1_2025_schedule.csv` or `output/f1_2025_schedule.json` (or a
file path passed as first arg). Writes shifted outputs into `output/`.
"""
from __future__ import annotations

import csv
import json
import os
import re
import sys
from datetime import datetime, date, timedelta
from typing import List, Dict, Optional


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUT_DIR = os.path.abspath(os.path.join(BASE_DIR, "..", "output"))
DEFAULT_CSV = os.path.join(OUTPUT_DIR, "f1_2025_schedule.csv")
DEFAULT_JSON = os.path.join(OUTPUT_DIR, "f1_2025_schedule.json")
OUT_JSON = os.path.join(OUTPUT_DIR, "f1_2025_schedule_shifted.json")
OUT_CSV = os.path.join(OUTPUT_DIR, "f1_2025_schedule_shifted.csv")

# DST window for 2025 (inclusive)
DST_START = date(2025, 3, 30)
DST_END = date(2025, 10, 26)


TIME_RE = re.compile(r"^(\d{1,2}):(\d{2})$")


def find_input(path_arg: Optional[str]) -> Optional[str]:
    if path_arg:
        if not os.path.isabs(path_arg):
            rel_path = os.path.join(OUTPUT_DIR, path_arg)
            if os.path.exists(rel_path):
                return rel_path
        if os.path.exists(path_arg):
            return path_arg
        print(f"Input file not found: {path_arg}")
        return None
    if os.path.exists(DEFAULT_CSV):
        return DEFAULT_CSV
    if os.path.exists(DEFAULT_JSON):
        return DEFAULT_JSON
    return None


def shift_time_str(t: Optional[str], hours: int) -> Optional[str]:
    if not t:
        return None
    t = t.strip()
    m = TIME_RE.match(t)
    if not m:
        m2 = re.search(r"(\d{1,2}:\d{2})", t)
        if m2:
            t = m2.group(1)
            m = TIME_RE.match(t)
        else:
            return None
    h = int(m.group(1))
    mnt = int(m.group(2))
    new_h = (h + hours) % 24
    return f"{new_h:02d}:{mnt:02d}"


def in_dst_window(d: date) -> bool:
    return DST_START <= d <= DST_END


def load_rows(path: str) -> List[Dict]:
    if path.lower().endswith(".csv"):
        rows: List[Dict] = []
        with open(path, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for r in reader:
                for k, v in r.items():
                    if v is not None and isinstance(v, str) and v.strip() == "":
                        r[k] = None
                rows.append(r)
        return rows
    else:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else [data]


def write_outputs(rows: List[Dict]):
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=2)
    if rows:
        keys = ["event_title", "event_url", "session", "date", "start_time", "end_time"]
        extra = []
        for k in ("start_iso", "end_iso"):
            if k in rows[0]:
                extra.append(k)
        keys.extend(extra)
        with open(OUT_CSV, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=keys)
            writer.writeheader()
            for r in rows:
                writer.writerow({k: r.get(k) for k in keys})


def adjust_rows(rows: List[Dict]) -> List[Dict]:
    out: List[Dict] = []
    for r in rows:
        d_str = r.get("date")
        try:
            d = datetime.strptime(d_str, "%Y-%m-%d").date() if d_str else None
        except Exception:
            d = None

        if d is None:
            out.append(r.copy())
            continue

        hours = 1 if in_dst_window(d) else 2

        new_start = shift_time_str(r.get("start_time"), hours)
        new_end = shift_time_str(r.get("end_time"), hours)

        new_r = r.copy()
        new_r["start_time"] = new_start
        new_r["end_time"] = new_end
        out.append(new_r)
    return out


def main(argv: List[str]):
    inp = find_input(argv[1] if len(argv) > 1 else None)
    if not inp:
        print("No input file found. Place `f1_2025_schedule.csv` or `.json` in the output folder or pass file path.")
        return
    print(f"Using input: {inp}")
    rows = load_rows(inp)
    shifted = adjust_rows(rows)
    write_outputs(shifted)
    print(f"Wrote {OUT_JSON} and {OUT_CSV} (rows: {len(shifted)})")


if __name__ == "__main__":
    main(sys.argv)
