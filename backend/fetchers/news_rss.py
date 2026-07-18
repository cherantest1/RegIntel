"""
Fetcher: public medical device / regulatory news RSS feeds.

Pulls entries from backend.config.NEWS_FEEDS (currently FDA, MassDevice,
MedTech Dive, Fierce Biotech's Medtech section, and MedTech Intelligence —
add more reputable outlets there as needed) and keyword-matches each entry's
title+summary against the standards' `keywords` lists (see
data/seed_standards.json) to flag which product/standard a news item might
be relevant to.

The RSS title/summary is just a short excerpt, not the full article. For any
item that actually matches a tracked standard, we go a step further and fetch
the full article page (see fetch_article_text()) so the Gemini summarizer has
real article content to work with instead of a one-line snippet — this only
happens for the small number of actual matches, not every article pulled, to
keep request volume reasonable.

This is intentionally simple (substring match) for the demo. A production
version would use fuzzier/semantic matching over every article; here we do a
cheap keyword prefilter first and only fetch full pages / call the
summarizer for matched hits.
"""
import time
from datetime import datetime, timezone
from typing import List, Dict

import feedparser
import requests
from bs4 import BeautifulSoup

from backend.config import (
    NEWS_FEEDS,
    FETCH_DELAY_SECONDS,
    MAX_ARTICLE_CHARS,
    REQUEST_TIMEOUT_SECONDS,
    USER_AGENT,
)

HEADERS = {"User-Agent": USER_AGENT}


def fetch_article_text(url: str, max_chars: int = None) -> str:
    """
    Best-effort fetch of an article's main body text, for richer summarization
    context than the RSS snippet alone provides. Generic extraction (all <p>
    tags) since every publisher's markup differs — good enough for a demo.
    Returns "" on any failure so callers can fall back to the RSS snippet.
    """
    max_chars = MAX_ARTICLE_CHARS if max_chars is None else max_chars
    if not url or max_chars <= 0:
        return ""
    try:
        resp = requests.get(url, headers=HEADERS, timeout=REQUEST_TIMEOUT_SECONDS)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "lxml")
        paragraphs = soup.find_all("p")
        text = " ".join(p.get_text(" ", strip=True) for p in paragraphs)
        return text[:max_chars]
    except Exception:  # noqa: BLE001 - demo-grade catch-all
        return ""


def _entry_text(entry) -> str:
    title = entry.get("title", "")
    summary = entry.get("summary", "") or entry.get("description", "")
    return f"{title} {summary}"


def fetch_recent_news(max_entries_per_feed: int = 25) -> List[Dict]:
    """
    Pull recent entries from all configured feeds.
    Returns a flat list of {source, title, link, published, text}.
    """
    items = []
    for source_name, url in NEWS_FEEDS.items():
        try:
            parsed = feedparser.parse(url)
            for entry in parsed.entries[:max_entries_per_feed]:
                items.append(
                    {
                        "source": source_name,
                        "title": entry.get("title", ""),
                        "link": entry.get("link", ""),
                        "published": entry.get("published", entry.get("updated", "")),
                        "text": _entry_text(entry),
                    }
                )
        except Exception as exc:  # noqa: BLE001 - demo-grade catch-all, keep pipeline running
            items.append(
                {
                    "source": source_name,
                    "title": f"[fetch error for {source_name}]",
                    "link": url,
                    "published": datetime.now(timezone.utc).isoformat(),
                    "text": "",
                    "error": str(exc),
                }
            )
        time.sleep(FETCH_DELAY_SECONDS)
    return items


def match_news_to_standards(
    news_items: List[Dict], products: List[Dict], fetch_full_articles: bool = True
) -> List[Dict]:
    """
    For each news item, check its text against every standard's keyword list
    across all products. Returns a list of match dicts:
        {product_id, product_name, standard_id, source, title, link, published, snippet}

    When fetch_full_articles=True (default), the snippet for each match is the
    full article body (up to MAX_ARTICLE_CHARS) instead of just the RSS
    summary — fetched only for items that already matched, keeping the extra
    requests limited to real hits.
    """
    matches = []
    article_cache: Dict[str, str] = {}

    for item in news_items:
        text_lower = item.get("text", "").lower()
        if not text_lower:
            continue
        for product in products:
            for std in product["standards"]:
                for kw in std.get("keywords", []):
                    if kw.lower() in text_lower:
                        snippet = item["text"][:500]
                        if fetch_full_articles and item.get("link"):
                            link = item["link"]
                            if link not in article_cache:
                                article_cache[link] = fetch_article_text(link)
                                time.sleep(FETCH_DELAY_SECONDS)
                            snippet = article_cache[link] or snippet

                        matches.append(
                            {
                                "product_id": product["id"],
                                "product_name": product["name"],
                                "standard_id": std["standard_id"],
                                "source": item["source"],
                                "title": item["title"],
                                "link": item["link"],
                                "published": item["published"],
                                "snippet": snippet,
                            }
                        )
                        break  # one match per standard per news item is enough
    return matches


if __name__ == "__main__":
    import json
    from backend.config import SEED_STANDARDS_PATH

    with open(SEED_STANDARDS_PATH, "r", encoding="utf-8") as f:
        seed = json.load(f)

    news = fetch_recent_news()
    print(f"Fetched {len(news)} news items.")
    found = match_news_to_standards(news, seed["products"])
    print(f"Found {len(found)} keyword matches.")
    for m in found[:10]:
        print(m["product_name"], "|", m["standard_id"], "|", m["title"])
