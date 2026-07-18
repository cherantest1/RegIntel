"""
Basic unit tests for the change-detection logic. Run with:
    pytest tests/test_change_detector.py -v

Uses a temporary SQLite DB (monkeypatched) so tests never touch the real
data/snapshots/regintel.db, and never call out to the network or a real
Claude API key (claude_summarizer falls back to a templated summary when
ANTHROPIC_API_KEY is unset, which is the default in a clean test environment).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend import db  # noqa: E402
from backend.change_detector import process_status_check, process_news_matches  # noqa: E402


def _fresh_db(tmp_path, monkeypatch):
    test_db_path = tmp_path / "test_regintel.db"
    monkeypatch.setattr(db, "DB_PATH", test_db_path)
    db.init_db()
    db.load_seed_into_db(force=False)


def test_first_check_sets_status_without_alert(tmp_path, monkeypatch):
    _fresh_db(tmp_path, monkeypatch)

    raised = process_status_check(
        "infusion_pump", "Infusion Pump", "ISO 14971:2019", {"status": "Stable", "source_url": "test://fda"}
    )
    assert raised is False  # first-ever check: old status was 'Unknown', so no "change"

    updated = [s for s in db.get_standards_for_product("infusion_pump") if s["standard_id"] == "ISO 14971:2019"][0]
    assert updated["status"] == "Stable"


def test_status_change_raises_alert(tmp_path, monkeypatch):
    _fresh_db(tmp_path, monkeypatch)

    process_status_check(
        "infusion_pump", "Infusion Pump", "ISO 14971:2019", {"status": "Stable", "source_url": "test://fda"}
    )
    raised = process_status_check(
        "infusion_pump",
        "Infusion Pump",
        "ISO 14971:2019",
        {"status": "Under Revision", "source_url": "test://fda"},
    )
    assert raised is True

    alerts = db.get_alerts_for_product("infusion_pump")
    assert len(alerts) == 1
    assert alerts[0]["alert_type"] == "status_change"
    assert alerts[0]["relevance"] in ("High", "Medium", "Low")


def test_news_match_creates_alert_once(tmp_path, monkeypatch):
    _fresh_db(tmp_path, monkeypatch)

    match = {
        "product_id": "implantable_stent",
        "product_name": "Implantable Stent",
        "standard_id": "ASTM F2503-20",
        "source": "MassDevice",
        "title": "New MRI safety guidance affects stent labeling",
        "link": "https://example.com/article-1",
        "published": "2026-07-10",
        "snippet": "ASTM F2503 update discussed...",
    }

    raised_count = process_news_matches([match])
    assert raised_count == 1

    # Re-processing the same match (same source link) should not duplicate the alert
    raised_again = process_news_matches([match])
    assert raised_again == 0

    alerts = db.get_alerts_for_product("implantable_stent")
    assert len(alerts) == 1
