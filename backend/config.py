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

# --- Gemini API (free tier) ----------------------------------------------
# Get a free key at https://aistudio.google.com/apikey
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

# --- Fetcher behavior ------------------------------------------------------
FETCH_DELAY_SECONDS = float(os.getenv("FETCH_DELAY_SECONDS", "1"))
REQUEST_TIMEOUT_SECONDS = 15
USER_AGENT = "RegIntel-Demo/0.1 (regulatory intelligence demo; contact: repo owner)"

# --- News RSS sources --------------------------------------------------
# NOTE: these are public RSS feeds. URLs occasionally change upstream —
# if a feed stops returning entries, check the publisher's site for the
# current feed URL and update below. Each URL below was manually verified
# live (returned application/rss+xml) as of July 2026.
NEWS_FEEDS = {
    "FDA Medical Devices": "https://www.fda.gov/about-fda/contact-fda/stay-informed/rss-feeds/medical-devices/rss.xml",
    "MassDevice": "https://www.massdevice.com/feed/",
    "MedTech Dive": "https://www.medtechdive.com/feeds/news/",
    "Fierce Biotech (Medtech)": "https://www.fiercebiotech.com/rss/medtech/xml",
    "MedTech Intelligence": "https://medtechintelligence.com/feed/",
}

# When a news item's title/summary matches a tracked standard's keywords, we
# fetch the full article page (not just the RSS summary snippet) to give the
# Gemini summarizer richer context. This only happens for actual matches, not
# every article, to keep request volume reasonable. Set to 0 to disable and
# only ever use the RSS title/summary.
MAX_ARTICLE_CHARS = 3000

# --- FDA Recognized Consensus Standards (public web search form) -------
FDA_STANDARDS_SEARCH_URL = "https://www.accessdata.fda.gov/scripts/cdrh/cfdocs/cfStandards/results.cfm"

# --- Status values used consistently across the pipeline ------------------
STATUS_STABLE = "Stable"
STATUS_UNDER_REVISION = "Under Revision"
STATUS_WITHDRAWN = "Withdrawn"
STATUS_UPDATED = "Recently Updated"
STATUS_UNKNOWN = "Unknown"
