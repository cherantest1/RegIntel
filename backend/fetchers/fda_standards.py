"""
Fetcher: FDA Recognized Consensus Standards database.

Public search UI (no documented JSON API):
    https://www.accessdata.fda.gov/scripts/cdrh/cfdocs/cfstandards/search.cfm

This is a legacy ColdFusion form. There is no stable public API, so this
fetcher does a best-effort GET against the results page with a designation
number and scrapes the results table. FDA occasionally changes this form's
field names/markup — if this stops returning matches, open the search page
in a browser, submit a search, and check the Network tab for the exact
request URL/params, then update `_build_search_params()` below.

The real search field is `title` (confirmed by manually testing the live
form: `title=ISO 14971` correctly returns 17 matching rows including
"ISO 14971 Third Edition 2019-12 ... Complete", whereas an earlier guessed
field name silently returned all ~1,740 unfiltered rows instead).

Note: only ISO/IEC/ASTM technical standards are expected to show up here.
EU-specific regulatory references in the seed data (EU MDR Annex numbers,
MDCG guidance numbers, EN 45502 etc.) are NOT FDA-recognized consensus
standards, so they will legitimately keep returning "Unknown" from this
fetcher — that's correct behavior, not a bug. Those are covered instead by
backend/fetchers/eu_mdr.py. A standard "disappearing" from this database
between two runs (previously found, now not found) is how the change
detector infers a possible withdrawal, since the FDA listing itself doesn't
label anything "withdrawn" directly.

For demo robustness, any failure (network, parsing, no match) degrades to
status "Unknown" rather than raising, so the rest of the pipeline keeps running.
"""
import time
from typing import Optional

import requests
from bs4 import BeautifulSoup

from backend.config import (
    FDA_STANDARDS_SEARCH_URL,
    REQUEST_TIMEOUT_SECONDS,
    USER_AGENT,
    FETCH_DELAY_SECONDS,
    STATUS_STABLE,
    STATUS_UNKNOWN,
)

HEADERS = {"User-Agent": USER_AGENT}


def _build_search_params(designation_number: str) -> dict:
    """Confirmed-working params for a designation-number/keyword search."""
    return {
        "start_search": "1",
        "title": designation_number,
        "pagenum": "50",
        "sortcolumn": "in",
    }


def fetch_standard_status(standard_id: str) -> dict:
    """
    Look up a single standard's recognition status on the FDA database.

    Returns a dict: {"status": str, "found": bool, "raw_rows": int, "source_url": str}
    Never raises — network/parse errors degrade to status=Unknown.
    """
    # Use just the designation number portion (e.g. "ISO 14971" from "ISO 14971:2019")
    short_id = standard_id.split(":")[0].strip()
    params = _build_search_params(short_id)

    try:
        resp = requests.get(
            FDA_STANDARDS_SEARCH_URL,
            params=params,
            headers=HEADERS,
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "lxml")
        tables = soup.find_all("table")
        row_count = 0
        for table in tables:
            rows = table.find_all("tr")
            for row in rows:
                text = row.get_text(" ", strip=True)
                if short_id.split(" ")[-1] in text and len(text) > 5:
                    row_count += 1

        if row_count == 0:
            # Not found — either not FDA-recognized (expected for EU-only refs), or
            # possibly withdrawn if a prior run had found it (change_detector handles that).
            return {
                "status": STATUS_UNKNOWN,
                "found": False,
                "raw_rows": 0,
                "source_url": resp.url,
            }

        return {
            "status": STATUS_STABLE,
            "found": True,
            "raw_rows": row_count,
            "source_url": resp.url,
        }

    except (requests.RequestException, Exception) as exc:  # noqa: BLE001 - demo-grade catch-all
        return {
            "status": STATUS_UNKNOWN,
            "found": False,
            "raw_rows": 0,
            "source_url": FDA_STANDARDS_SEARCH_URL,
            "error": str(exc),
        }


def fetch_statuses_for_standards(standard_ids: list, delay: Optional[float] = None) -> dict:
    """Fetch statuses for a list of standard IDs, pausing between requests."""
    delay = FETCH_DELAY_SECONDS if delay is None else delay
    results = {}
    for sid in standard_ids:
        results[sid] = fetch_standard_status(sid)
        time.sleep(delay)
    return results


if __name__ == "__main__":
    # Quick manual smoke test
    test_ids = ["ISO 14971:2019", "IEC 60601-1:2005+A1:2012+A2:2020"]
    for sid, result in fetch_statuses_for_standards(test_ids).items():
        print(sid, "->", result)
