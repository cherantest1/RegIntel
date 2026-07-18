"""
Fetcher: public medical device / regulatory news RSS feeds.

Pulls entries from backend.config.NEWS_FEEDS and keyword-matches each entry
title+summary against the standards' `keywords` lists (see data/seed_standards.json)
to flag which product/standard a news item might be relevant to.

This is intentionally simple (substring match) for the demo. A production
version would use fuzzier matching or an LLM pass over every article; here
we do a cheap keyword prefilter and only send matched hits to Claude for
summarization (backend/claude_summarizer.py) to keep API calls low.
"""
import time
from datetime import datetime, timezone
from typing import List, Dict

import feedparser

from backend.config import NEWS_FEEDS, FETCH_DELAY_SECONDS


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


def match_news_to_standards(news_items: List[Dict], products: List[Dict]) -> List[Dict]:
    """
    For each news item, check its text against every standard's keyword list
    across all products. Returns a list of match dicts:
        {product_id, product_name, standard_id, source, title, link, published, snippet}
    """
    matches = []
    for item in news_items:
        text_lower = item.get("text", "").lower()
        if not text_lower:
            continue
        for product in products:
            for std in product["standards"]:
                for kw in std.get("keywords", []):
                    if kw.lower() in text_lower:
                        matches.append(
                            {
                                "product_id": product["id"],
                                "product_name": product["name"],
                                "standard_id": std["standard_id"],
                                "source": item["source"],
                                "title": item["title"],
                                "link": item["link"],
                                "published": item["published"],
                                "snippet": item["text"][:500],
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
