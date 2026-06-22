#!/usr/bin/env python3
"""Standalone SEEK scraper (Scrapling) — runs in its own GitHub Actions workflow.

Kept completely separate from main.py so Scrapling/browser issues can never
break the primary scraper. Best-effort: it exits 0 even when SEEK returns
nothing, so a hiccup doesn't turn the workflow red.

Environment:
    SUPABASE_URL, SUPABASE_SERVICE_KEY   (required to upload)
"""

import os
import sys
import logging

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from config import SEARCH_QUERIES
from sources.seek_scrapling import scrape_seek
from utils.dedup import dedup_and_enrich
from utils.supabase_client import get_client, upsert_jobs, get_skills

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("scraper.seek_main")

# SEEK covers AU (+ Jobstreet). One broad location keeps the run short.
SEEK_LOCATION = "All Australia"
MAX_PAGES = 3


def main() -> int:
    print("\n🪃  SEEK scraper (Scrapling) — collecting...\n")

    client = get_client()
    if client is None and os.environ.get("SUPABASE_URL"):
        log.error("Supabase configured but client could not be created — "
                  "check your SUPABASE_URL secret.")
        return 1

    extra_skills = get_skills(client)

    raw: list[dict] = []
    for query in SEARCH_QUERIES:
        log.info(f"🔍  '{query}'")
        raw += scrape_seek(query, location=SEEK_LOCATION, max_pages=MAX_PAGES)

    jobs = dedup_and_enrich(raw, extra_skills=extra_skills)
    log.info(f"After dedup + scoring: {len(jobs)}")

    if not jobs:
        # Best-effort: SEEK blocking us shouldn't fail the workflow.
        log.warning("SEEK returned no jobs (blocked or empty) — exiting clean.")
        return 0

    if client is None:
        log.warning("Supabase not configured — printing top picks instead.")
        for j in sorted(jobs, key=lambda x: x["tech_score"], reverse=True)[:10]:
            print(f"  {j['title']} @ {j['company']} (tech {j['tech_score']}) — {j['url']}")
        return 0

    n = upsert_jobs(client, jobs)
    log.info(f"✅  SEEK upserted {n} jobs to Supabase.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
