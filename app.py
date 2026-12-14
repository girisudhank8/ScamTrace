"""
SCAMTRACE — Financial Crime Intelligence & Investigation Platform
Main Streamlit Application Entry Point (Command Center)
"""
import os
import sys
import logging
import streamlit as st
import pandas as pd

# ─── Path setup ───
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

import config
from modules.database import DatabaseManager
from modules import ui

# ─── Logging ───
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ─── Page config (MUST be first Streamlit call) ───
st.set_page_config(
    page_title=f"{config.APP_NAME} — Command Center",
    page_icon="🔍",
    layout="wide",
    initial_sidebar_state="expanded",
    menu_items={"About": f"# {config.APP_NAME}\n{config.APP_SUBTITLE}\nVersion {config.VERSION}"},
)


@st.cache_resource
def get_db():
    db = DatabaseManager()
    db.ensure_default_dataset()
    return db


@st.cache_data(ttl=300)
def get_stats():
    return get_db().get_overview_stats()


db = get_db()

# ─── Shared Theme, Sidebar & Command Header ───
ui.init_page(
    db=db,
    module_tag="COMMAND CENTER · PS-06",
    title=f"{config.APP_NAME} — Financial Crime Intelligence",
    subtitle="Integrated multi-hop fund tracing, mule network detection, cross-case correlation & forensic reporting.",
)

# ─── Live Telemetry Metrics (SQL aggregated across full dataset) ───
stats = get_stats()
total_tx = stats["total_tx"]
total_amt = stats["total_amt"]
if total_amt >= 1_000_000_000:
    amt_str = f"{total_amt/1_000_000_000:,.2f}B"
elif total_amt >= 10_000_000:
    amt_str = f"{total_amt/10_000_000:,.2f}Cr"
elif total_amt >= 100_000:
    amt_str = f"{total_amt/100_000:,.1f}L"
else:
    amt_str = f"{total_amt:,.0f}"

flagged_tx = stats["flagged_tx"]
sus_accs = stats["suspicious_accs"]
total_accs = stats["total_accounts"]
active_cmp = stats["active_cmp"]

k1, k2, k3, k4, k5 = st.columns(5)
with k1:
    st.markdown(ui.kpi_card("Transactions", f"{total_tx:,}", "indexed ledger records", "#3b82f6"), unsafe_allow_html=True)
with k2:
    st.markdown(ui.kpi_card("Volume Processed", amt_str, "total traced flow", "#14b8a6", "#2dd4bf"), unsafe_allow_html=True)
with k3:
    st.markdown(ui.kpi_card("Monitored Accounts", f"{total_accs:,}", f"{sus_accs:,} flagged for review", "#f59e0b"), unsafe_allow_html=True)
with k4:
    st.markdown(ui.kpi_card("Flagged / Laundering", f"{flagged_tx:,}", "tagged to AML clusters", "#ef4444", "#f87171"), unsafe_allow_html=True)
with k5:
    st.markdown(ui.kpi_card("Investigation Cases", f"{active_cmp:,}", "active clusters", "#8b5cf6"), unsafe_allow_html=True)

st.markdown("---")

# ─── Investigation Modules Grid ───
st.markdown("### Investigation Modules")
modules_grid = [
    ("01 · OVERVIEW", "Investigation Overview", "Live case telemetry, daily volume trends, transaction channels & active alerts.", "pages/01_Overview.py", "Open Overview"),
    ("02 · INGESTION", "Data Ingestion", "Upload CSV, Excel & PDF statements up to 1 GB with IBM AML & bank schema support.", "pages/02_Data_Ingestion.py", "Open Ingestion"),
    ("03 · TRACING", "Money Trail Investigation", "Indexed BFS/DFS multi-hop fund reconstruction across millions of transactions.", "pages/03_Money_Trail.py", "Trace Funds"),
    ("04 · DETECTION", "Mule Account Detection", "Explainable 6-factor scoring, Isolation Forest anomalies, SHAP waterfall & freeze notices.", "pages/04_Mule_Detection.py", "Detect Mules"),
    ("05 · CORRELATION", "Cross-Complaint Nexus", "Isolate shared mule intermediaries and synchronized timelines across cases.", "pages/05_Cross_Complaint.py", "Correlate Cases"),
    ("06 · NETWORK", "Network Intelligence", "Interactive PyVis topology, PageRank, betweenness centrality, communities & cycles.", "pages/06_Network_Intelligence.py", "Explore Graph"),
    ("07 · REPORTING", "Forensic Reports & Freeze", "Generate court-ready PDF dossiers with embedded network snapshots & Sec 102 CrPC notices.", "pages/07_Forensic_Reports.py", "Generate Reports"),
    ("08 · CUSTODY", "Evidence Integrity Vault", "Immutable raw upload retention up to 1 GB, SHA-256 verification & custody logs.", "pages/08_Evidence_Integrity.py", "Verify Evidence"),
]

for row_start in (0, 4):
    cols = st.columns(4)
    for idx, col in enumerate(cols):
        tag, name, desc, target_page, btn_label = modules_grid[row_start + idx]
        with col:
            st.markdown(
                f"""
                <div class="st-module-card">
                    <div class="st-module-num">{tag}</div>
                    <div class="st-module-name">{name}</div>
                    <div class="st-module-desc">{desc}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            st.page_link(target_page, label=f"→ {btn_label}", use_container_width=True)

st.markdown("---")

# ─── Guided Workflow & Active Dataset Control ───
col_wf, col_ctrl = st.columns([2, 1])

with col_wf:
    st.markdown("### Investigation Workflow")
    steps = [
        ("1", "Ingest Dataset", "Load LI-Small_Trans.csv or upload up to 1 GB"),
        ("2", "Inspect Overview", "Review daily volume & flagged clusters"),
        ("3", "Trace Money", "Run indexed multi-hop BFS on flagged accounts"),
        ("4", "Score Mules", "Evaluate velocity, pass-through & SHAP"),
        ("5", "Export Dossier", "Download forensic PDF + Sec 102 notice"),
    ]
    step_cols = st.columns(len(steps))
    for scol, (num, title, hint) in zip(step_cols, steps):
        with scol:
            st.markdown(
                f"""
                <div style="background:#111827; border:1px solid #1e293b; border-radius:9px; padding:12px; height:100%;">
                    <div style="font-family:'JetBrains Mono',monospace; font-size:0.68rem; color:#14b8a6; font-weight:700;">STEP {num}</div>
                    <div style="font-size:0.88rem; font-weight:700; color:#f1f5f9; margin:4px 0;">{title}</div>
                    <div style="font-size:0.74rem; color:#94a3b8; line-height:1.35;">{hint}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

with col_ctrl:
    st.markdown("### Active Dataset Control")
    loaded = db.is_data_loaded()
    ds_path = getattr(config, "DEFAULT_DATASET_PATH", "")
    ds_name = os.path.basename(ds_path) if ds_path and os.path.exists(ds_path) else "No default CSV"
    status_pill = ui.status_badge("DATASET LOADED", "success") if loaded else ui.status_badge("EMPTY", "warning")
    st.markdown(
        f"""
        <div class="st-panel" style="margin-bottom:10px;">
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px;">
                <span style="font-size:0.85rem; font-weight:600; color:#f1f5f9;">{ds_name}</span>
                {status_pill}
            </div>
            <div style="font-size:0.78rem; color:#94a3b8; line-height:1.45;">
                <b>{total_tx:,}</b> transactions across <b>{total_accs:,}</b> accounts and <b>{active_cmp:,}</b> cases in SQLite.
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if ds_path and os.path.exists(ds_path):
        if st.button(f"Reload {ds_name}", type="primary", use_container_width=True):
            with st.spinner(f"Streaming {ds_name} into SQLite..."):
                logs = db.load_csv_dataset(ds_path)
                st.cache_resource.clear()
                st.cache_data.clear()
                for log in logs:
                    st.caption(log)
                st.success(f"Loaded {ds_name}.")
                st.rerun()
    else:
        st.warning("Default dataset file not found. Upload a dataset via Data Ingestion.")

# ─── Recent Audit Activity ───
logs_df = db.get_investigation_logs(limit=6)
if not logs_df.empty:
    st.markdown("---")
    st.markdown("### Recent Audit Trail")
    display_logs = logs_df[["timestamp", "action", "details", "user"]].copy()
    display_logs["timestamp"] = pd.to_datetime(display_logs["timestamp"], errors="coerce").dt.strftime("%Y-%m-%d %H:%M:%S")
    st.dataframe(
        display_logs,
        use_container_width=True,
        hide_index=True,
        column_config={
            "timestamp": st.column_config.TextColumn("Timestamp (UTC)", width="medium"),
            "action": st.column_config.TextColumn("Event", width="small"),
            "details": st.column_config.TextColumn("Audit Details", width="large"),
            "user": st.column_config.TextColumn("Actor", width="small"),
        },
    )
