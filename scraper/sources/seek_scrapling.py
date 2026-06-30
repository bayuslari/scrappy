"""SEEK scraper using Scrapling's stealth fetcher to bypass anti-bot.

SEEK serves its search results behind bot protection, so a plain requests GET
returns a page without the `__NEXT_DATA__` JSON. Scrapling's StealthyFetcher
renders the page like a real browser, after which we parse the same Next.js
JSON the old scraper relied on.

This module is intentionally isolated from the main pipeline (it's only imported
by seek_main.py and run in its own workflow), so any Scrapling/browser issue can
never affect the primary scraper. Everything degrades gracefully to [].
"""

import json
import time
import logging
from urllib.parse import urlencode

from config import MAX_AGE_DAYS, DELAY_BETWEEN

log = logging.getLogger("scraper.seek")

SEEK_SEARCH = "https://www.seek.com.au/jobs"


def _fetch_html(url: str) -> str | None:
    """Fetch a SEEK page using Scrapling's lightweight curl_cffi engine.

    SEEK's __NEXT_DATA__ JSON is server-rendered into the HTML, so we don't need
    a full browser — we just need a request that survives the bot/TLS check.
    curl_cffi impersonates a real Chrome's TLS fingerprint, which gets past the
    protection that blocked the old plain-requests scraper.

    Primary path is Scrapling's `Fetcher`; if its API differs across versions we
    fall back to curl_cffi directly (the same engine). Returns None on failure.
    """
    # Primary: Scrapling's Fetcher (built on curl_cffi).
    try:
        from scrapling.fetchers import Fetcher
        page = Fetcher.get(url, stealthy_headers=True, timeout=30)
        status = getattr(page, "status", 200) or 200
        if status < 400:
            html = (
                getattr(page, "html_content", None)
                or getattr(page, "body", None)
                or str(page)
            )
            if html and "__NEXT_DATA__" in html:
                return html
    except Exception as e:  # noqa: BLE001
        log.info(f"   ↳ Scrapling Fetcher unavailable ({e}) — using curl_cffi")

    # Fallback: curl_cffi directly with Chrome impersonation.
    try:
        from curl_cffi import requests as cffi
        resp = cffi.get(url, impersonate="chrome", timeout=30)
        if resp.status_code < 400:
            return resp.text
        log.warning(f"   ↳ SEEK fetch status {resp.status_code} for {url}")
    except Exception as e:  # noqa: BLE001
        log.warning(f"   ↳ SEEK fetch error: {e}")
    return None


def scrape_seek(query: str, location: str = "All Australia", country: str = "AU",
                max_pages: int = 3) -> list[dict]:
    """Scrape SEEK for one query via Scrapling/curl_cffi. Returns [] on problems."""
    try:
        from bs4 import BeautifulSoup
    except ImportError:
        log.warning("   ↳ SEEK skipped — beautifulsoup4 not installed")
        return []

    rows: list[dict] = []
    seen: set[str] = set()

    for page_num in range(1, max_pages + 1):
        qs = urlencode({
            "keywords": query,
            "where": location,
            "daterange": MAX_AGE_DAYS,
            "page": page_num,
        })
        url = f"{SEEK_SEARCH}?{qs}"

        try:
            html = _fetch_html(url)
        except Exception as e:  # noqa: BLE001 — browser/network can fail many ways
            log.warning(f"   ↳ SEEK page {page_num} fetch error: {e}")
            break
        if not html:
            break

        soup = BeautifulSoup(html, "html.parser")
        nd_tag = soup.find("script", id="__NEXT_DATA__")
        if not nd_tag:
            log.warning(f"   ↳ SEEK page {page_num}: __NEXT_DATA__ not found")
            break
        try:
            nd = json.loads(nd_tag.string or "{}")
        except json.JSONDecodeError:
            log.warning(f"   ↳ SEEK page {page_num}: could not parse __NEXT_DATA__")
            break

        page_props = nd.get("props", {}).get("pageProps", {})
        jobs = (
            page_props.get("jobsResult", {}).get("data")
            or page_props.get("results", {}).get("data")
            or page_props.get("jobs", {}).get("data")
            or page_props.get("jobListings")
            or []
        )
        if not jobs:
            break

        for job in jobs:
            jid = str(job.get("id", "") or job.get("jobId", ""))
            if not jid or jid in seen:
                continue
            seen.add(jid)

            advertiser = job.get("advertiser") or job.get("companyMeta") or {}
            rows.append({
                "source": "seek",
                "external_id": jid,
                "title": job.get("title", "") or "",
                "company": advertiser.get("description", "") or advertiser.get("name", "") or "",
                "location": job.get("suburb", "") or job.get("area", "") or location,
                "country": country,
                "description": job.get("teaser", "") or job.get("abstract", "") or "",
                "url": f"https://www.seek.com.au/job/{jid}",
                "salary_min": None,
                "salary_max": None,
                "salary_currency": None,
                "date_posted": (job.get("listingDate", "") or "")[:10] or None,
            })

        time.sleep(DELAY_BETWEEN)

    log.info(f"   ↳ SEEK '{query}': {len(rows)} jobs")
    return rows
