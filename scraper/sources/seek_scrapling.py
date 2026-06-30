"""SEEK scraper — hits SEEK's internal JSON search API via curl_cffi.

SEEK no longer embeds the `__NEXT_DATA__` JSON in its HTML, so HTML parsing
returns nothing. Instead we call the same JSON API its own frontend uses —
`/api/chalice-search/v4/search` — which returns the job listings directly.

We fetch it with curl_cffi impersonating a real Chrome (TLS fingerprint), which
gets past the bot protection that blocks plain requests. curl_cffi is the same
stealth HTTP engine Scrapling is built on; we use it directly because
Scrapling's `Fetcher` pulls in Playwright (a full browser) which we don't need.

This module is isolated from the main pipeline (only imported by seek_main.py,
run in its own workflow), and degrades gracefully to [] on any problem.
"""

import logging
import time

from config import DELAY_BETWEEN

log = logging.getLogger("scraper.seek")

SEARCH_API = "https://www.seek.com.au/api/chalice-search/v4/search"


def _fetch_json(query: str, location: str, page: int) -> dict | None:
    """Call SEEK's chalice search API with Chrome impersonation."""
    try:
        from curl_cffi import requests as cffi
    except ImportError:
        log.warning("   ↳ SEEK skipped — curl_cffi not installed")
        return None

    params = {
        "siteKey": "AU-Main",
        "sourcesystem": "houston",
        "where": location,
        "keywords": query,
        "page": page,
        "locale": "en-AU",
    }
    headers = {
        "Accept": "application/json, text/plain, */*",
        "Referer": "https://www.seek.com.au/",
        "Accept-Language": "en-AU,en;q=0.9",
    }
    try:
        resp = cffi.get(SEARCH_API, params=params, headers=headers,
                        impersonate="chrome", timeout=30)
    except Exception as e:  # noqa: BLE001
        log.warning(f"   ↳ SEEK fetch error: {e}")
        return None

    if resp.status_code >= 400:
        log.warning(f"   ↳ SEEK API status {resp.status_code}")
        return None
    try:
        return resp.json()
    except Exception as e:  # noqa: BLE001
        log.warning(f"   ↳ SEEK API returned non-JSON: {e}")
        return None


def scrape_seek(query: str, location: str = "All Australia", country: str = "AU",
                max_pages: int = 3) -> list[dict]:
    """Scrape SEEK for one query via its JSON API. Returns [] on any problem."""
    rows: list[dict] = []
    seen: set[str] = set()

    for page_num in range(1, max_pages + 1):
        data = _fetch_json(query, location, page_num)
        if not data:
            break

        jobs = data.get("data") or []
        if not jobs:
            break

        for job in jobs:
            jid = str(job.get("id", "") or job.get("jobId", ""))
            if not jid or jid in seen:
                continue
            seen.add(jid)

            advertiser = job.get("advertiser") or job.get("companyMeta") or {}
            bullets = job.get("bulletPoints") or []
            teaser = job.get("teaser", "") or job.get("abstract", "") or ""
            desc = teaser + ("\n• " + "\n• ".join(bullets) if bullets else "")

            rows.append({
                "source": "seek",
                "external_id": jid,
                "title": job.get("title", "") or "",
                "company": advertiser.get("description", "") or advertiser.get("name", "") or "",
                "location": job.get("suburb", "") or job.get("area", "")
                            or job.get("location", "") or location,
                "country": country,
                "description": desc,
                "url": f"https://www.seek.com.au/job/{jid}",
                "salary_min": None,
                "salary_max": None,
                "salary_currency": None,
                "date_posted": (job.get("listingDate", "") or "")[:10] or None,
            })

        time.sleep(DELAY_BETWEEN)

    log.info(f"   ↳ SEEK '{query}': {len(rows)} jobs")
    return rows
