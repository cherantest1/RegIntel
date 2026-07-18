"""
Change detection: compares freshly fetched data against what's stored in the
DB and raises alerts for anything new.

Two kinds of alerts:
  1. status_change  - a standard's recognition/status flips (e.g. Stable -> Under Revision)
  2. news_mention    - a news/RSS item or MDCG document mentions a standard we track,
                        and we haven't already alerted on that exact source link

Each alert is enriched with a Claude-generated summary before being stored.
"""
from typing import List, Dict

from backend import db
from backend.claude_summarizer import summarize_change


def process_status_check(product_id: str, product_name: str, standard_id: str, fetch_result: dict) -> bool:
    """
    Compare a freshly fetched status against the stored standards table.
    Inserts a snapshot row always; inserts an alert + updates `standards`
    only if the status actually changed from a previously *known* value.

    Returns True if an alert was raised.
    """
    new_status = fetch_result.get("status", "Unknown")
    db.insert_snapshot(product_id, standard_id, new_status, fetch_result)

    current = next(
        (s for s in db.get_standards_for_product(product_id) if s["standard_id"] == standard_id),
        None,
    )
    old_status = current["status"] if current else "Unknown"

    changed = old_status != "Unknown" and old_status != new_status
    db.update_standard_status(product_id, standard_id, new_status, changed=changed)

    if changed:
        context = {
            "alert_type": "status_change",
            "product_name": product_name,
            "standard_id": standard_id,
            "old_status": old_status,
            "new_status": new_status,
        }
        result = summarize_change(context)
        db.insert_alert(
            product_id=product_id,
            product_name=product_name,
            standard_id=standard_id,
            alert_type="status_change",
            source=fetch_result.get("source_url", "FDA Recognized Consensus Standards"),
            source_url=fetch_result.get("source_url", ""),
            raw_snippet=f"Status changed from '{old_status}' to '{new_status}'.",
            claude_summary=result["summary"],
            relevance=result["relevance"],
        )
        return True
    return False


def _alert_already_exists(product_id: str, standard_id: str, source_url: str) -> bool:
    """Avoid duplicate news alerts for the same article/standard pair."""
    existing = db.get_alerts_for_product(product_id, limit=500)
    return any(a["standard_id"] == standard_id and a["source_url"] == source_url for a in existing)


def process_news_matches(matches: List[Dict]) -> int:
    """
    Takes matches produced by news_rss.match_news_to_standards() or
    eu_mdr.match_mdcg_to_standards() and inserts new alerts (with Claude
    summary/relevance) for any that aren't already recorded.

    Returns number of new alerts raised.
    """
    raised = 0
    for m in matches:
        if _alert_already_exists(m["product_id"], m["standard_id"], m.get("link", "")):
            continue

        context = {
            "alert_type": "news_mention",
            "product_name": m["product_name"],
            "standard_id": m["standard_id"],
            "title": m.get("title", ""),
            "snippet": m.get("snippet", ""),
            "source": m.get("source", ""),
        }
        result = summarize_change(context)
        db.insert_alert(
            product_id=m["product_id"],
            product_name=m["product_name"],
            standard_id=m["standard_id"],
            alert_type="news_mention",
            source=m.get("source", ""),
            source_url=m.get("link", ""),
            raw_snippet=m.get("snippet", "")[:500],
            claude_summary=result["summary"],
            relevance=result["relevance"],
        )
        raised += 1
    return raised
