# RegIntel — Medical Device Regulatory Intelligence (Demo)

A demo tool that tracks ISO/IEC/ASTM standards and CE-marking-relevant EU
regulations for three sample medical device products — **Infusion Pump**,
**Implantable Pacemaker**, and **Implantable Stent** — and surfaces upcoming
or recent changes on a Streamlit dashboard.

This is a proof-of-concept, not a validated regulatory system of record.
Always confirm standard status and applicability with your regulatory/quality
team and official sources before making compliance decisions.

## What it does

- Maps each product to up to 20 CE-marking-relevant standards (`data/seed_standards.json`), flagging which ones are cybersecurity-related.
- Daily job (`backend/run_daily.py`):
  - Checks each standard's recognition status via the FDA Recognized Consensus Standards database.
  - Pulls public medical device news RSS feeds (FDA, MassDevice, MedTech Dive, Fierce Biotech's Medtech section, MedTech Intelligence — add more in `backend/config.py`'s `NEWS_FEEDS`) and the EU MDCG guidance list, keyword-matching against tracked standards. For actual matches, it fetches the full article page (not just the RSS blurb) for richer context before summarizing.
  - Detects changes vs. the last snapshot and raises alerts.
  - Uses the Google Gemini API (free tier) to turn each raw change into a short plain-English "why this matters" summary with a High/Medium/Low relevance rating. If no API key is set, falls back to a templated summary — the demo runs fully for free either way.
- Streamlit dashboard (`frontend/app.py`) shows, per product: the standards table with status, and a live alerts feed.

## Architecture

```
Seed mapping (JSON) ─┐
                      ├─> Fetchers (FDA / RSS / EU MDCG) ─> Change Detector ─> Claude Summarizer ─> SQLite ─> Streamlit
Daily scheduler ──────┘
```

## Project structure

```
RegIntel/
├── data/
│   ├── seed_standards.json   # product -> standards mapping (CE marking scope)
│   └── snapshots/            # SQLite DB + daily snapshots (gitignored)
├── backend/
│   ├── config.py              # paths, env vars, feed URLs, status constants
│   ├── db.py                  # SQLite schema + read/write helpers
│   ├── fetchers/
│   │   ├── fda_standards.py   # FDA recognized consensus standards status
│   │   ├── news_rss.py        # public regulatory/medtech news RSS
│   │   └── eu_mdr.py          # EU MDCG guidance document list
│   ├── change_detector.py     # diff logic -> alerts
│   ├── claude_summarizer.py   # Gemini API (free tier): summary + relevance rating — filename is historical, see file docstring
│   ├── run_daily.py           # orchestrates one full daily run
│   └── scheduler.py           # APScheduler wrapper (runs run_daily on a cron)
├── frontend/
│   └── app.py                 # Streamlit dashboard
├── scripts/
│   └── init_db.py             # one-time/repeatable DB bootstrap
├── tests/
│   └── test_change_detector.py
├── requirements.txt
└── .env.example
```

## Setup

```bash
git clone https://github.com/cherantest1/RegIntel.git
cd RegIntel
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env         # then add your GEMINI_API_KEY (free — see below), or leave it blank
python -m scripts.init_db
```

### Getting a free Gemini API key (optional)

The Claude summarization step is fully optional — leave `GEMINI_API_KEY` blank
in `.env` and the demo still runs end-to-end with templated (non-LLM) summaries.

To get real LLM-generated summaries at no cost:
1. Go to https://aistudio.google.com/apikey and sign in with a Google account.
2. Click **Create API key**, copy it.
3. Paste it into `.env` as `GEMINI_API_KEY=...`.

The free tier covers Gemini's Flash models (the default here), which is plenty
for this demo's volume (60 standards + a handful of news items, once a day).

## Running

Run the dashboard (auto-initializes the DB if needed):

```bash
streamlit run frontend/app.py
```

Run the daily fetch/alert pipeline manually:

```bash
python -m backend.run_daily
```

Run it on an automatic daily schedule at 6:00 AM IST — two options:

**Option A: keep a terminal open** (simplest, but stops if you close the window or log off):
```bash
python -m backend.scheduler
```

**Option B: Windows Task Scheduler** (recommended — runs even after reboot, no window needed):
1. Open **Task Scheduler** (search for it in the Start menu).
2. Click **Create Basic Task** → name it `RegIntel Daily Run` → Next.
3. Trigger: **Daily** → set start time to **6:00:00 AM** → Next.
4. Action: **Start a program** → Next.
5. Program/script: the full path to your venv's Python, e.g.
   `C:\RegIntel\RegIntel\.venv\Scripts\python.exe`
6. Add arguments: `-m backend.run_daily`
7. Start in: `C:\RegIntel\RegIntel` (this matters — it's how the script finds its own files)
8. Finish, then right-click the new task → **Run** once to test it immediately.

Either way, the dashboard's "Recent alerts" section shows *when* it last ran and what it found — no need to run anything manually to check.

Run tests:

```bash
pip install pytest
pytest tests/ -v
```

## Deploying a public demo (Streamlit Community Cloud)

To share a live link with others without them needing to install anything:

1. Go to **share.streamlit.io** and sign in with GitHub.
2. Click **Create app** → pick this repo → branch `main` → main file path `frontend/app.py` → **Deploy**.
3. Once it's up, go to the app's **Settings → Secrets** and paste:
   ```toml
   GEMINI_API_KEY = "your_api_key_here"
   GEMINI_MODEL = "gemini-2.5-flash"
   ```
   (a template is at `.streamlit/secrets.toml.example` — never commit a real secrets file). You can also just leave this out entirely; the demo still runs with templated summaries instead of Gemini-generated ones.
4. You'll get a public URL like `https://your-app-name.streamlit.app`.

**Data freshness on a public deployment:** Community Cloud's free tier has no persistent background scheduler (unlike your own machine with Task Scheduler), and its storage isn't guaranteed to survive container restarts. To handle this, the app checks on load whether its data is more than 20 hours old and automatically runs the full check (FDA, EU MDCG, news feeds) inline if so — visitors might see a "running a fresh check..." spinner for up to a minute on a cold app, but the demo stays self-updating without extra infrastructure. There's also a manual **🔄 Refresh now** button on the page for on-demand updates (handy right before showing the demo to someone).

## Notes / limitations (demo scope)

- ISO/IEC/ASTM standard **full text** is paywalled — this demo tracks public
  *status/metadata* signals (FDA recognized-standards DB, EU MDCG guidance,
  news mentions), not full standard content.
- The FDA and EU scrapers target public HTML pages without documented APIs;
  if either site changes its markup, the corresponding fetcher degrades to
  "Unknown" status rather than crashing the pipeline — check
  `backend/fetchers/*.py` docstrings if you need to fix a selector.
- News matching is simple keyword substring matching, not semantic — expect
  some false positives/negatives; the Claude summarization step is meant to
  help a human quickly judge real relevance.
- No authentication/multi-user support — this is a local/demo single-user tool.

## Adding/editing tracked standards

Edit `data/seed_standards.json` and re-run `python -m scripts.init_db` (safe —
uses `INSERT OR IGNORE`, existing statuses are preserved). Set `force=True` in
`db.load_seed_into_db()` if you want title/category/keyword edits to overwrite
existing rows.

## Git tips (avoiding the mess we hit last time)

- Always run `git clone <url> <target-folder>` with an explicit target folder
  name, or `cd` into the destination folder *first* before cloning without one —
  otherwise git creates a nested subfolder named after the repo (e.g.
  `C:\RegIntel\RegIntel`), which is easy to lose track of.
- Prefer plain `git add / commit / push` from a terminal over IDE
  Source-Control "Sync"/rebase buttons until the repo has a stable initial
  history — auto-rebase-on-pull settings can leave a repo mid-rebase if a
  conflict occurs, which corrupts nothing permanently but blocks all git
  commands until resolved with `git rebase --abort` or `git merge --abort`.
