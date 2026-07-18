"""
Central configuration for the RegIntel demo.

Loads environment variables (via .env) and defines shared paths/constants
used across the backend and frontend.
"""
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# --- Paths -------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
SNAPSHOTS_DIR = DATA_DIR / "snapshots"
SEED_STANDARDS_PATH = DATA_DIR / "seed_standards.json"
DB_PATH = SNAPSHOTS_DIR / "regintel.db"

SNAPSHOTS_DIR.mkdir(parents=True, exist_ok=True)

# --- Claude API ----------------------------------------------------------
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
CLAUDE_MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-5")

# --- Fetcher behavior ------------------------------------------------------
FETCH_DELAY_SECONDS = float(os.getenv("FETCH_DELAY_SECONDS", "1"))
REQUEST_TIMEOUT_SECONDS = 15
USER_AGENT = "RegIntel-Demo/0.1 (regulatory intelligence demo; contact: repo owner)"

# --- News RSS sources --------------------------------------------------
# NOTE: these are public RSS feeds. URLs occasionally change upstream —
# if a feed stops returning entries, check the publisher's site for the
# current feed URL and update below.
NEWS_FEEDS = {
    "FDA Medical Devices": "https://www.fda.gov/about-fda/contact-fda/stay-informed/rss-feeds/medical-devices/rss.xml",
    "MassDevice": "https://www.massdevice.com/feed/",
    "MedTech Dive": "https://www.medtechdive.com/feeds/news/",
}

# --- FDA Recognized Consensus Standards (public web search form) -------
FDA_STANDARDS_SEARCH_URL = "https://www.accessdata.fda.gov/scripts/cdrh/cfdocs/cfStandards/results.cfm"

# --- Status values used consistently across the pipeline ------------------
STATUS_STABLE = "Stable"
STATUS_UNDER_REVISION = "Under Revision"
STATUS_WITHDRAWN = "Withdrawn"
STATUS_UPDATED = "Recently Updated"
STATUS_UNKNOWN = "Unknown"
