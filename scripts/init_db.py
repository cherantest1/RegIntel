"""
One-time (or repeatable) DB bootstrap.

Run:
    python -m scripts.init_db
from the repo root. Safe to re-run — uses INSERT OR IGNORE for seed rows.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.db import init_db, load_seed_into_db  # noqa: E402


def main():
    init_db()
    load_seed_into_db(force=False)
    print("Database initialized and seed standards loaded.")


if __name__ == "__main__":
    main()
