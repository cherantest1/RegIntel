"""
RegIntel demo dashboard.

Run:
    streamlit run frontend/app.py

Shows, for each of the 3 demo products (Infusion Pump, Implantable Pacemaker,
Implantable Stent), the up-to-20 CE-marking-relevant standards tracked, their
current status, and a feed of recently detected changes/alerts (with a
Claude-generated plain-English summary and relevance rating).

If the DB hasn't been initialized yet, this page will do it automatically
(safe / idempotent) so `streamlit run` works standalone without a separate
init step.
"""
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
import streamlit as st

# Bridge Streamlit Community Cloud's secrets manager into plain env vars,
# BEFORE importing anything from backend (backend.config reads os.getenv(...)
# at import time). Locally this is a no-op — st.secrets just won't have
# anything set and .env / python-dotenv handles it instead. On Community
# Cloud, paste your GEMINI_API_KEY into the app's "Secrets" settings and it
# lands here automatically.
try:
    for _key in ("GEMINI_API_KEY", "GEMINI_MODEL", "FETCH_DELAY_SECONDS"):
        if _key in st.secrets:
            os.environ[_key] = str(st.secrets[_key])
except Exception:  # noqa: BLE001 - no secrets.toml locally is expected, not an error
    pass

from backend import db  # noqa: E402
from backend.config import STATUS_STABLE, STATUS_UNDER_REVISION, STATUS_WITHDRAWN, STATUS_UPDATED  # noqa: E402
from backend.run_daily import run as run_daily_pipeline  # noqa: E402

IST = ZoneInfo("Asia/Kolkata")
STALE_AFTER_HOURS = 20  # auto-refresh data if older than this (mainly for public/hosted deployments)


def _format_last_run() -> str:
    """Human-readable 'last checked' line from pipeline_meta, converted to IST."""
    last_run_at = db.get_meta("last_run_at")
    if not last_run_at:
        return "Not yet run — no automatic check has completed."

    try:
        dt = datetime.fromisoformat(last_run_at).astimezone(IST)
        when = dt.strftime("%d %b %Y, %I:%M %p IST")
    except ValueError:
        when = last_run_at

    summary_raw = db.get_meta("last_run_summary")
    if summary_raw:
        s = json.loads(summary_raw)
        return (
            f"Last checked: {when} — {s.get('checked', '?')} standards checked, "
            f"{s.get('status_alerts', 0)} status alerts, {s.get('news_alerts', 0)} news alerts."
        )
    return f"Last checked: {when}"

st.set_page_config(page_title="RegIntel — Medical Device Standards Radar", layout="wide")

# Auto-refresh the browser page periodically so it picks up new data from the
# nightly run without a manual reload. Adjust the interval as you like —
# 1800s = 30 min is a reasonable default for a once-a-day data refresh.
AUTO_REFRESH_SECONDS = 1800
st.markdown(f'<meta http-equiv="refresh" content="{AUTO_REFRESH_SECONDS}">', unsafe_allow_html=True)

db.init_db()
db.load_seed_into_db(force=False)


def _hours_since_last_run() -> float:
    last_run_at = db.get_meta("last_run_at")
    if not last_run_at:
        return float("inf")
    try:
        dt = datetime.fromisoformat(last_run_at)
        return (datetime.now(timezone.utc) - dt).total_seconds() / 3600
    except ValueError:
        return float("inf")


# Auto-refresh data once per browser session if it's stale (missing or older
# than STALE_AFTER_HOURS). This matters most for a publicly hosted deployment
# (e.g. Streamlit Community Cloud) that has no persistent background
# scheduler of its own — it makes the demo self-updating for visitors even
# without Task Scheduler / backend.scheduler running anywhere.
if "auto_refresh_attempted" not in st.session_state:
    st.session_state.auto_refresh_attempted = True
    if _hours_since_last_run() > STALE_AFTER_HOURS:
        with st.spinner("Data is stale — running a fresh check (FDA, EU MDCG, news feeds)... this can take ~1 minute."):
            try:
                run_daily_pipeline()
            except Exception as exc:  # noqa: BLE001 - never let a bad refresh break the page
                st.warning(f"Automatic refresh failed, showing existing data. ({exc})")

if st.button("🔄 Refresh now"):
    with st.spinner("Running a fresh check (FDA, EU MDCG, news feeds)... this can take ~1 minute."):
        try:
            run_daily_pipeline()
        except Exception as exc:  # noqa: BLE001
            st.error(f"Refresh failed: {exc}")
    st.rerun()

STATUS_COLORS = {
    STATUS_STABLE: "🟢",
    STATUS_UNDER_REVISION: "🟠",
    STATUS_WITHDRAWN: "🔴",
    STATUS_UPDATED: "🟡",
    "Unknown": "⚪",
}

RELEVANCE_COLORS = {"High": "🔴", "Medium": "🟠", "Low": "⚪"}


def status_badge(status: str) -> str:
    return f"{STATUS_COLORS.get(status, '⚪')} {status}"


def relevance_badge(rel: str) -> str:
    return f"{RELEVANCE_COLORS.get(rel, '⚪')} {rel}"


st.title("🩺 Medical Device Regulatory Intelligence (Demo)")

all_standards = db.get_all_standards()
if not all_standards:
    st.warning("No standards loaded yet. Run `python -m scripts.init_db` and reload.")
    st.stop()

products = sorted({s["product_name"] for s in all_standards})

col_left, col_right = st.columns([1, 2])

with col_left:
    selected_product = st.selectbox("Select product", products)

product_standards = [s for s in all_standards if s["product_name"] == selected_product]
product_id = product_standards[0]["product_id"] if product_standards else None

with col_right:
    total = len(product_standards)
    cyber_count = sum(1 for s in product_standards if s["cybersecurity_relevant"])
    changed_count = sum(1 for s in product_standards if s["last_changed"])
    m1, m2, m3 = st.columns(3)
    m1.metric("Standards tracked", total)
    m2.metric("Cybersecurity-relevant", cyber_count)
    m3.metric("Ever flagged changed", changed_count)

st.subheader(f"Applicable standards — {selected_product}")

df = pd.DataFrame(product_standards)
if not df.empty:
    df["Status"] = df["status"].apply(status_badge)
    df["Cybersecurity"] = df["cybersecurity_relevant"].apply(lambda v: "🔐 Yes" if v else "—")
    display_df = df[
        ["standard_id", "title", "category", "Cybersecurity", "Status", "last_checked", "last_changed"]
    ].rename(
        columns={
            "standard_id": "Standard",
            "title": "Title",
            "category": "Category",
            "last_checked": "Last Checked",
            "last_changed": "Last Changed",
        }
    )
    st.dataframe(display_df, use_container_width=True, hide_index=True)
else:
    st.info("No standards found for this product.")

st.divider()

st.subheader("🔔 Recent alerts")
st.caption(_format_last_run())
tab_product, tab_all = st.tabs([f"{selected_product} only", "All products"])

with tab_product:
    alerts = db.get_alerts_for_product(product_id, limit=50) if product_id else []
    if not alerts:
        st.info("No alerts for this product yet.")
    for a in alerts:
        with st.container(border=True):
            st.markdown(
                f"**{a['standard_id']}** — {relevance_badge(a['relevance'])}  \n"
                f"{a['claude_summary']}"
            )
            st.caption(
                f"{a['alert_type']} · source: {a['source']} · detected {a['detected_at']}"
                + (f" · [link]({a['source_url']})" if a["source_url"] else "")
            )

with tab_all:
    all_alerts = db.get_recent_alerts(limit=100)
    if not all_alerts:
        st.info("No alerts recorded yet.")
    for a in all_alerts:
        with st.container(border=True):
            st.markdown(
                f"**{a['product_name']}** · **{a['standard_id']}** — {relevance_badge(a['relevance'])}  \n"
                f"{a['claude_summary']}"
            )
            st.caption(
                f"{a['alert_type']} · source: {a['source']} · detected {a['detected_at']}"
                + (f" · [link]({a['source_url']})" if a["source_url"] else "")
            )

st.divider()
st.caption(
    "Data sources (demo): FDA Recognized Consensus Standards database, "
    "EU MDCG guidance list, public medical device news RSS feeds. "
    "Not a substitute for your regulatory/quality team's own standard-tracking process."
)
