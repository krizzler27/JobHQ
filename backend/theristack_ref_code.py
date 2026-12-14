#!/usr/bin/env python3
"""
Daily TheirStack job fetcher (max 10 credits/run, 5-day rolling deduplication).

Usage:
    export THEIRSTACK_API_KEY="your_api_key_here"
    python3 fetch_theirstack_jobs.py
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

API_URL = "https://api.theirstack.com/v1/jobs/search"
STATE_FILE = Path(__file__).with_name("theirstack_state.json")
OUTPUT_DIR = Path(__file__).parent

MAX_AGE_DAYS = 5
DAILY_LIMIT = 10


def load_state() -> dict:
    if not STATE_FILE.exists():
        return {"last_discovered_at": None, "seen_ids": {}}
    with STATE_FILE.open("r", encoding="utf-8") as f:
        data = json.load(f)

    # Prune job IDs older than MAX_AGE_DAYS so job_id_not stays small (~30-50 IDs max)
    cutoff = (datetime.now(timezone.utc) - timedelta(days=MAX_AGE_DAYS)).date()
    pruned_ids = {
        jid: d
        for jid, d in data.get("seen_ids", {}).items()
        if datetime.strptime(d, "%Y-%m-%d").date() >= cutoff
    }
    return {
        "last_discovered_at": data.get("last_discovered_at"),
        "seen_ids": pruned_ids,
    }


def save_state(state: dict) -> None:
    with STATE_FILE.open("w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)


def build_payload(state: dict) -> dict:
    payload = {
        "limit": DAILY_LIMIT,
        "page": 0,
        "posted_at_max_age_days": MAX_AGE_DAYS,
        "is_closed": False,
        "company_type": "direct_employer",
        "job_title_or": [
            "python developer",
            "backend engineer",
            "backend developer",
            "api developer",
        ],
        "job_title_not": [
            "intern",
            "lead",
            "principal",
            "staff",
            "manager",
            "architect",
        ],
        "job_seniority_or": ["mid_level"],
        "job_technology_slug_and": ["python", "postgresql"],
        "job_description_contains_or": ["FastAPI", "REST API", "SQL"],
        "job_country_code_or": ["IN"],
        "workplace_types_or": ["remote", "hybrid", "on_site"],
    }

    if state["last_discovered_at"]:
        payload["discovered_at_gte"] = state["last_discovered_at"]

    if state["seen_ids"]:
        payload["job_id_not"] = [int(jid) for jid in state["seen_ids"].keys()]

    return payload


def fetch_jobs(api_key: str, payload: dict) -> list[dict]:
    req = urllib.request.Request(
        API_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            return body.get("data", [])
    except urllib.error.HTTPError as e:
        error_body = e.read().decode("utf-8", errors="replace")
        print(f"HTTP {e.code} error from TheirStack: {error_body}", file=sys.stderr)
        sys.exit(1)


def main() -> None:
    api_key = os.getenv("THEIRSTACK_API_KEY")
    if not api_key:
        print("Error: set THEIRSTACK_API_KEY environment variable.", file=sys.stderr)
        sys.exit(1)

    state = load_state()
    payload = build_payload(state)
    jobs = fetch_jobs(api_key, payload)

    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if not jobs:
        print("No new matching jobs found today (0 credits spent).")
        save_state(state)
        return

    out_file = OUTPUT_DIR / f"jobs_{today_str}.json"
    with out_file.open("w", encoding="utf-8") as f:
        json.dump(jobs, f, indent=2)

    max_discovered = state["last_discovered_at"]
    print(f"Fetched {len(jobs)} new job(s) -> saved to {out_file.name}\n")

    for i, job in enumerate(jobs, start=1):
        jid = str(job["id"])
        state["seen_ids"][jid] = today_str

        discovered = job.get("discovered_at")
        if discovered and (not max_discovered or discovered > max_discovered):
            max_discovered = discovered

        apply_url = job.get("final_url") or job.get("url") or job.get("source_url") or "N/A"
        company = job.get("company") or "Unknown"
        title = job.get("job_title") or "Untitled"
        location = job.get("short_location") or job.get("location") or "N/A"
        posted = job.get("date_posted") or "N/A"
        print(f"{i}. {title} @ {company} ({location}) | Posted: {posted}")
        print(f"   Apply: {apply_url}\n")

    state["last_discovered_at"] = max_discovered
    save_state(state)


if __name__ == "__main__":
    main()
