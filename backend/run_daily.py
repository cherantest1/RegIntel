"""
Daily pipeline entrypoint.

Run manually:
    python -m backend.run_daily

Steps:
  1. Ensure DB exists and seed standards are loaded.
  2. For every product/standard, check FDA recognized-standard status
     and record any status changes as alerts.
  3. Pull recent news RSS + EU MDCG guidance list, keyword-match against
     tracked standards, and record any new mentions as alerts.
  4. Print a short run summary (also useful as a cron log line).
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend import db  # noqa: E402
from backend.config import SEED_STANDARDS_PATH  # noqa: E402
from backend.change_detector import process_status_check, process_news_matches  # noqa: E402
from backend.fetchers import fda_standards, news_rss, eu_mdr  # noqa: E402


def run():
    started = time.time()
    db.init_db()
    db.load_seed_into_db(force=False)

    with open(SEED_STANDARDS_PATH, "r", encoding="utf-8") as f:
        seed = json.load(f)

    status_alerts = 0
    checked = 0
    for product in seed["products"]:
        for std in product["standards"]:
            result = fda_standards.fetch_standard_status(std["standard_id"])
            checked += 1
            if process_status_check(product["id"], product["name"], std["standard_id"], result):
                status_alerts += 1

    news_items = news_rss.fetch_recent_news()
    news_matches = news_rss.match_news_to_standards(news_items, seed["products"])

    mdcg_docs = eu_mdr.fetch_mdcg_documents()
    mdcg_matches = eu_mdr.match_mdcg_to_standards(mdcg_docs, seed["products"])

    news_alerts = process_news_matches(news_matches + mdcg_matches)

    elapsed = round(time.time() - started, 1)
    print(
        f"[run_daily] checked={checked} standards | "
        f"status_alerts={status_alerts} | news_items={len(news_items)} | "
        f"news_alerts={news_alerts} | mdcg_docs={len(mdcg_docs)} | "
        f"elapsed={elapsed}s"
    )


if __name__ == "__main__":
    run()
