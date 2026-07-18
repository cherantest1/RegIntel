"""
Fetcher: EU MDCG guidance documents (CE marking / MDR 2017/745 relevant).

Source page:
    https://health.ec.europa.eu/medical-devices-sector/new-regulations/guidance-mdcg-endorsed-documents-and-other-guidance_en

This page lists MDCG guidance documents (e.g. "MDCG 2019-16"). We scrape link
text/titles and check for mentions of the MDCG numbers already in our seed
standards list (e.g. "MDCG 2019-16" for cybersecurity) plus a generic scan for
any *new* MDCG document numbers not yet in our seed data, so the dashboard can
flag "new guidance published" even before we've mapped it to a product.

Like the FDA fetcher, this degrades gracefully: if the EC site structure has
changed or is JS-rendered in a way requests/BeautifulSoup can't see, this
returns an empty list rather than raising.
"""
import re
import time
from typing import List, Dict

import requests
from bs4 import BeautifulSoup

from backend.config import REQUEST_TIMEOUT_SECONDS, USER_AGENT, FETCH_DELAY_SECONDS

MDCG_PAGE_URL = (
    "https://health.ec.europa.eu/medical-devices-sector/new-regulations/"
    "guidance-mdcg-endorsed-documents-and-other-guidance_en"
)
MDCG_PATTERN = re.compile(r"MDCG\s?\d{4}-\d+(?:\s?Rev\.?\s?\d+)?", re.IGNORECASE)
HEADERS = {"User-Agent": USER_AGENT}


def fetch_mdcg_documents() -> List[Dict]:
    """
    Scrape the MDCG guidance list page.
    Returns a list of {doc_id, title, link} — best-effort, may be empty on failure.
    """
    try:
        resp = requests.get(MDCG_PAGE_URL, headers=HEADERS, timeout=REQUEST_TIMEOUT_SECONDS)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "lxml")

        results = []
        seen_ids = set()
        for link in soup.find_all("a"):
            text = link.get_text(" ", strip=True)
            match = MDCG_PATTERN.search(text)
            if match:
                doc_id = match.group(0).upper().replace("  ", " ")
                if doc_id in seen_ids:
                    continue
                seen_ids.add(doc_id)
                href = link.get("href", "")
                if href and not href.startswith("http"):
                    href = "https://health.ec.europa.eu" + href
                results.append({"doc_id": doc_id, "title": text, "link": href or MDCG_PAGE_URL})
        return results

    except Exception as exc:  # noqa: BLE001 - demo-grade catch-all
        return [{"doc_id": "", "title": f"[fetch error: {exc}]", "link": MDCG_PAGE_URL, "error": str(exc)}]


def match_mdcg_to_standards(mdcg_docs: List[Dict], products: List[Dict]) -> List[Dict]:
    """
    Cross-reference scraped MDCG doc IDs against standard_ids already present
    in seed data (e.g. "MDCG 2019-16") to flag which products are affected.
    """
    matches = []
    for doc in mdcg_docs:
        if not doc.get("doc_id"):
            continue
        for product in products:
            for std in product["standards"]:
                if std["standard_id"].upper() == doc["doc_id"]:
                    matches.append(
                        {
                            "product_id": product["id"],
                            "product_name": product["name"],
                            "standard_id": std["standard_id"],
                            "source": "EU MDCG",
                            "title": doc["title"],
                            "link": doc["link"],
                            "published": "",
                            "snippet": doc["title"],
                        }
                    )
    time.sleep(FETCH_DELAY_SECONDS)
    return matches


if __name__ == "__main__":
    docs = fetch_mdcg_documents()
    print(f"Found {len(docs)} MDCG documents on page.")
    for d in docs[:15]:
        print(d)
