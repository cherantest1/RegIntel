"""
SQLite persistence layer for the RegIntel demo.

Tables:
  standards   - current known state of each product/standard pair
  snapshots   - one row per daily fetch, used to diff day-over-day
  alerts      - detected changes (status change or relevant news mention),
                enriched with a Claude-generated summary/relevance rating
"""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from backend.config import DB_PATH, SEED_STANDARDS_PATH


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    """Create tables if they don't exist yet."""
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS standards (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id TEXT NOT NULL,
                product_name TEXT NOT NULL,
                standard_id TEXT NOT NULL,
                title TEXT,
                category TEXT,
                cybersecurity_relevant INTEGER DEFAULT 0,
                keywords TEXT,
                status TEXT DEFAULT 'Unknown',
                last_checked TEXT,
                last_changed TEXT,
                UNIQUE(product_id, standard_id)
            );

            CREATE TABLE IF NOT EXISTS snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id TEXT NOT NULL,
                standard_id TEXT NOT NULL,
                status TEXT,
                fetched_at TEXT NOT NULL,
                raw_payload TEXT
            );

            CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id TEXT NOT NULL,
                product_name TEXT NOT NULL,
                standard_id TEXT NOT NULL,
                alert_type TEXT NOT NULL,   -- 'status_change' | 'news_mention'
                source TEXT,
                source_url TEXT,
                detected_at TEXT NOT NULL,
                raw_snippet TEXT,
                claude_summary TEXT,
                relevance TEXT,             -- 'High' | 'Medium' | 'Low'
                acknowledged INTEGER DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS pipeline_meta (
                key TEXT PRIMARY KEY,
                value TEXT
            );

            CREATE INDEX IF NOT EXISTS idx_alerts_detected_at ON alerts(detected_at);
            CREATE INDEX IF NOT EXISTS idx_standards_product ON standards(product_id);
            """
        )


def load_seed_into_db(force: bool = False):
    """
    Populate the `standards` table from data/seed_standards.json.
    Existing rows are left alone unless force=True (which resets status/dates).
    """
    with open(SEED_STANDARDS_PATH, "r", encoding="utf-8") as f:
        seed = json.load(f)

    with get_conn() as conn:
        for product in seed["products"]:
            for std in product["standards"]:
                if force:
                    conn.execute(
                        """
                        INSERT INTO standards
                            (product_id, product_name, standard_id, title, category,
                             cybersecurity_relevant, keywords, status, last_checked)
                        VALUES (?, ?, ?, ?, ?, ?, ?, 'Unknown', ?)
                        ON CONFLICT(product_id, standard_id) DO UPDATE SET
                            product_name=excluded.product_name,
                            title=excluded.title,
                            category=excluded.category,
                            cybersecurity_relevant=excluded.cybersecurity_relevant,
                            keywords=excluded.keywords
                        """,
                        (
                            product["id"],
                            product["name"],
                            std["standard_id"],
                            std.get("title", ""),
                            std.get("category", ""),
                            1 if std.get("cybersecurity_relevant") else 0,
                            json.dumps(std.get("keywords", [])),
                            _now_iso(),
                        ),
                    )
                else:
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO standards
                            (product_id, product_name, standard_id, title, category,
                             cybersecurity_relevant, keywords, status, last_checked)
                        VALUES (?, ?, ?, ?, ?, ?, ?, 'Unknown', ?)
                        """,
                        (
                            product["id"],
                            product["name"],
                            std["standard_id"],
                            std.get("title", ""),
                            std.get("category", ""),
                            1 if std.get("cybersecurity_relevant") else 0,
                            json.dumps(std.get("keywords", [])),
                            _now_iso(),
                        ),
                    )


def get_all_standards():
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM standards ORDER BY product_name, standard_id").fetchall()
        return [dict(r) for r in rows]


def get_standards_for_product(product_id: str):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM standards WHERE product_id = ? ORDER BY standard_id", (product_id,)
        ).fetchall()
        return [dict(r) for r in rows]


def update_standard_status(product_id: str, standard_id: str, status: str, changed: bool):
    with get_conn() as conn:
        now = _now_iso()
        if changed:
            conn.execute(
                """
                UPDATE standards SET status=?, last_checked=?, last_changed=?
                WHERE product_id=? AND standard_id=?
                """,
                (status, now, now, product_id, standard_id),
            )
        else:
            conn.execute(
                "UPDATE standards SET status=?, last_checked=? WHERE product_id=? AND standard_id=?",
                (status, now, product_id, standard_id),
            )


def insert_snapshot(product_id: str, standard_id: str, status: str, raw_payload: dict):
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO snapshots (product_id, standard_id, status, fetched_at, raw_payload)
            VALUES (?, ?, ?, ?, ?)
            """,
            (product_id, standard_id, status, _now_iso(), json.dumps(raw_payload or {})),
        )


def get_latest_snapshot(product_id: str, standard_id: str):
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT * FROM snapshots
            WHERE product_id=? AND standard_id=?
            ORDER BY fetched_at DESC LIMIT 1
            """,
            (product_id, standard_id),
        ).fetchone()
        return dict(row) if row else None


def insert_alert(
    product_id: str,
    product_name: str,
    standard_id: str,
    alert_type: str,
    source: str,
    source_url: str,
    raw_snippet: str,
    claude_summary: str = "",
    relevance: str = "Medium",
):
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO alerts
                (product_id, product_name, standard_id, alert_type, source, source_url,
                 detected_at, raw_snippet, claude_summary, relevance)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                product_id,
                product_name,
                standard_id,
                alert_type,
                source,
                source_url,
                _now_iso(),
                raw_snippet,
                claude_summary,
                relevance,
            ),
        )


def get_recent_alerts(limit: int = 50):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM alerts ORDER BY detected_at DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]


def get_alerts_for_product(product_id: str, limit: int = 50):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM alerts WHERE product_id=? ORDER BY detected_at DESC LIMIT ?",
            (product_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]


def set_meta(key: str, value: str):
    """Store a small piece of pipeline metadata, e.g. last_run_at, last_run_summary."""
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO pipeline_meta (key, value) VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value=excluded.value
            """,
            (key, value),
        )


def get_meta(key: str, default=None):
    with get_conn() as conn:
        row = conn.execute("SELECT value FROM pipeline_meta WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default
