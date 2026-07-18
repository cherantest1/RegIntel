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
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
import streamlit as st

from backend import db
from backend.config import STATUS_STABLE, STATUS_UNDER_REVISION, STATUS_WITHDRAWN, STATUS_UPDATED

st.set_page_config(page_title="RegIntel — Medical Device Standards Radar", layout="wide")

db.init_db()
db.load_seed_into_db(force=False)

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


st.title("🩺 RegIntel — Medical Device Regulatory Intelligence (Demo)")
st.caption(
    "CE marking (EU MDR 2017/745) focus · ISO / IEC / ASTM standards · "
    "cybersecurity flagged where applicable · demo data, not a compliance system of record"
)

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
tab_product, tab_all = st.tabs([f"{selected_product} only", "All products"])

with tab_product:
    alerts = db.get_alerts_for_product(product_id, limit=50) if product_id else []
    if not alerts:
        st.info("No alerts recorded yet for this product. Run `python -m backend.run_daily` to check for updates.")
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
        st.info("No alerts recorded yet. Run `python -m backend.run_daily` to check for updates.")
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
