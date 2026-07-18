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
    """
    Best-effort param guess for a designation-number search.
    NOTE: verify/adjust field name (`txtSearch`) against the live form if results are empty.
    """
    return {
        "start_search": "1",
        "txtSearch": designation_number,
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
        withdrawn = False
        for table in tables:
            rows = table.find_all("tr")
            for row in rows:
                text = row.get_text(" ", strip=True)
                if short_id.split(" ")[-1] in text and len(text) > 5:
                    row_count += 1
                    if "withdraw" in text.lower():
                        withdrawn = True

        if row_count == 0:
            return {
                "status": STATUS_UNKNOWN,
                "found": False,
                "raw_rows": 0,
                "source_url": resp.url,
            }

        return {
            "status": "Withdrawn" if withdrawn else STATUS_STABLE,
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
