"""f1schedulescraper.py (refactored)

Scrape schedule info from Formula1 2025 racing pages and write outputs
into the project's `output/` directory.

Usage:
    python src/f1schedulescraper.py

Outputs (in `output/`):
    - `f1_2025_schedule.json`
    - `f1_2025_schedule.csv`

This is a best-effort scraper; website structure may change so adjust
selectors if needed.
"""
from __future__ import annotations

import csv
import json
import re
import os
from datetime import datetime
from typing import List, Dict, Optional
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup
from dateutil import parser as dateparser


BASE_URL = "https://www.formula1.com"
SEASON_PATH = "/en/racing/2025"
SEASON_URL = urljoin(BASE_URL, SEASON_PATH)

SESSION_TYPES_RE = re.compile(r"Practice|Qualifying|Race|Sprint", re.I)
DAY_MONTH_RE = re.compile(r"(\d{1,2})\s*([A-Za-z]{3,})")
TIME_ONLY_RE = re.compile(r"(\d{1,2}:\d{2})")


def parse_time_element(t):
    """Return datetime parsed from a <time> tag if it has a datetime attr,
    otherwise None.
    """
    dt_attr = t.get("datetime")
    if dt_attr:
        try:
            dt = dateparser.parse(dt_attr)
            return dt
        except Exception:
            return None
    # fallback: try text
    txt = t.get_text(strip=True)
    if TIME_ONLY_RE.search(txt):
        try:
            # combine with unknown date — caller will handle
            return dateparser.parse(txt)
        except Exception:
            return None
    return None


def get_soup(url: str) -> BeautifulSoup:
    resp = requests.get(url, timeout=15)
    resp.raise_for_status()
    return BeautifulSoup(resp.text, "html.parser")


def find_event_links(main_soup: BeautifulSoup) -> List[str]:
    links = set()
    for a in main_soup.find_all("a", href=True):
        href = a["href"]
        if "/en/racing/2025/" in href:
            parsed = urlparse(href)
            path = parsed.path
            if re.match(r"^/en/racing/2025/[^/]+/?$", path):
                full = urljoin(BASE_URL, path)
                links.add(full)
    return sorted(links)


def extract_sessions_from_event(soup: BeautifulSoup) -> List[Dict]:
    results: List[Dict] = []

    # CSS selectors observed on the site (may change)
    session_selector = "span.typography-module_display-m-bold__qgZFB.Text-module_upper__pWFEw"
    day_selector = "span.typography-module_technical-l-bold__AKrZb"
    month_selector = "span.typography-module_technical-s-regular__6LvKq"
    time_container_selector = "span.typography-module_technical-s-regular__6LvKq.text-text-3"

    for session_span in soup.select(session_selector):
        session_name = session_span.get_text(strip=True)

        date_iso = None
        start_time = None
        end_time = None
        start_iso = None
        end_iso = None

        found = False
        for anc in session_span.parents:
            if anc is None:
                break
            day_el = anc.select_one(day_selector)
            month_el = anc.select_one(month_selector)
            time_container = anc.select_one(time_container_selector)
            time_tags = anc.find_all("time")

            if day_el and month_el and (time_container or time_tags):
                day_txt = day_el.get_text(strip=True)
                month_txt = month_el.get_text(strip=True)
                try:
                    date_iso = dateparser.parse(f"{day_txt} {month_txt} 2025", dayfirst=True).date().isoformat()
                except Exception:
                    date_iso = None

                if time_tags:
                    dts = []
                    for t in time_tags:
                        dt = parse_time_element(t)
                        if dt:
                            dts.append(dt)
                        else:
                            txt = t.get_text(strip=True)
                            m = TIME_ONLY_RE.search(txt)
                            if m:
                                dts.append(m.group(1))

                    if dts:
                        iso_list = [d.isoformat() for d in dts if hasattr(d, "isoformat")]
                        if iso_list:
                            start_iso = iso_list[0]
                            start_time = dateparser.parse(start_iso).strftime("%H:%M")
                            if len(iso_list) >= 2:
                                end_iso = iso_list[1]
                                end_time = dateparser.parse(end_iso).strftime("%H:%M")
                        else:
                            if len(dts) >= 2:
                                start_time = dts[0]
                                end_time = dts[1]
                            elif len(dts) == 1:
                                start_time = dts[0]

                elif time_container:
                    t_tag = time_container.find("time")
                    if t_tag:
                        dt = parse_time_element(t_tag)
                        if dt:
                            start_iso = dt.isoformat()
                            start_time = dt.strftime("%H:%M")
                    else:
                        txt = time_container.get_text(" ", strip=True)
                        times = TIME_ONLY_RE.findall(txt)
                        if times:
                            start_time = times[0]
                            if len(times) >= 2:
                                end_time = times[1]

                found = True
                break

        if not found:
            next_times = []
            for sib in session_span.next_elements:
                if getattr(sib, "name", None) == "time":
                    dt = parse_time_element(sib)
                    if dt:
                        next_times.append(dt)
                    else:
                        txt = sib.get_text(strip=True) if hasattr(sib, "get_text") else str(sib)
                        m = TIME_ONLY_RE.search(txt)
                        if m:
                            next_times.append(m.group(1))
                if len(next_times) >= 2:
                    break

            if next_times:
                if hasattr(next_times[0], "isoformat"):
                    start_iso = next_times[0].isoformat()
                    start_time = dateparser.parse(start_iso).strftime("%H:%M")
                    if len(next_times) >= 2 and hasattr(next_times[1], "isoformat"):
                        end_iso = next_times[1].isoformat()
                        end_time = dateparser.parse(end_iso).strftime("%H:%M")
                else:
                    start_time = next_times[0]
                    if len(next_times) >= 2:
                        end_time = next_times[1]

        results.append({
            "session": session_name,
            "date": date_iso,
            "start_time": start_time,
            "end_time": end_time,
            "start_iso": start_iso,
            "end_iso": end_iso,
        })

    # de-duplicate
    seen = set()
    deduped = []
    for r in results:
        key = (r.get("session"), r.get("date"), r.get("start_time"))
        if key in seen:
            continue
        seen.add(key)
        deduped.append(r)

    return deduped


def scrape_season(output_json: str = None, output_csv: str = None) -> None:
    import os
    base_dir = os.path.dirname(os.path.abspath(__file__))
    output_dir = os.path.abspath(os.path.join(base_dir, "..", "output"))
    if output_json is None:
        output_json = os.path.join(output_dir, "f1_2025_schedule.json")
    if output_csv is None:
        output_csv = os.path.join(output_dir, "f1_2025_schedule.csv")

    print(f"Fetching season page: {SEASON_URL}")
    main_soup = get_soup(SEASON_URL)
    event_links = find_event_links(main_soup)
    print(f"Found {len(event_links)} event links")

    all_events: List[Dict] = []

    for ev in event_links:
        print(f"Visiting {ev}")
        try:
            ev_soup = get_soup(ev)
        except Exception as e:
            print(f"  Failed to fetch {ev}: {e}")
            continue

        title = ev_soup.title.string.strip() if ev_soup.title else ev

        sessions = extract_sessions_from_event(ev_soup)
        for s in sessions:
            entry = {
                "event_url": ev,
                "event_title": title,
                "session": s.get("session"),
                "date": s.get("date"),
                "start_time": s.get("start_time"),
                "end_time": s.get("end_time"),
            }
            all_events.append(entry)

    # save json
    with open(output_json, "w", encoding="utf-8") as f:
        json.dump(all_events, f, ensure_ascii=False, indent=2)
    print(f"Saved JSON -> {output_json} ({len(all_events)} items)")

    # save csv
    if all_events:
        keys = ["event_title", "event_url", "session", "date", "start_time", "end_time", "start_iso", "end_iso"]
        with open(output_csv, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=keys)
            writer.writeheader()
            for row in all_events:
                writer.writerow({k: row.get(k) for k in keys})
        print(f"Saved CSV  -> {output_csv}")


if __name__ == "__main__":
    try:
        scrape_season()
    except Exception as e:
        print("Unhandled error:", e)
