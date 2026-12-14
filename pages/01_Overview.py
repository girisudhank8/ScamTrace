"""
ScamTrace — Page 1: Investigation Overview
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import streamlit as st
import plotly.express as px
import pandas as pd
import config
from modules.database import DatabaseManager
from modules import ui

st.set_page_config(page_title="Overview — SCAMTRACE", layout="wide", page_icon="📊")


@st.cache_resource
def get_db():
    db = DatabaseManager()
    db.ensure_default_dataset()
    return db


@st.cache_data(ttl=300)
def load_overview():
    d = get_db()
    return d.get_overview_stats(), d.get_complaints()


db = get_db()

ui.init_page(
    db=db,
    module_tag="MODULE 01 · OVERVIEW",
    title="Investigation Overview",
    subtitle="Real-time operational telemetry across ingested transactions, flagged mule accounts, and active cases.",
)

stats, cmp_df = load_overview()
logs_df = db.get_investigation_logs(limit=10)

# ─── Top Metrics ───
c1, c2, c3, c4, c5 = st.columns(5)
total_tx = stats["total_tx"]
total_amt = stats["total_amt"]
flagged_tx = stats["flagged_tx"]
active_cmp = stats["active_cmp"]
suspicious_accs = stats["suspicious_accs"]

if total_amt >= 1_000_000_000:
    amt_str = f"{total_amt/1_000_000_000:,.2f}B"
elif total_amt >= 10_000_000:
    amt_str = f"{total_amt/10_000_000:,.2f}Cr"
elif total_amt >= 100_000:
    amt_str = f"{total_amt/100_000:,.1f}L"
else:
    amt_str = f"{total_amt:,.0f}"

with c1:
    st.markdown(ui.kpi_card("Total Transactions", f"{total_tx:,}", "in database", "#3b82f6"), unsafe_allow_html=True)
with c2:
    st.markdown(ui.kpi_card("Amount Processed", amt_str, "total volume", "#14b8a6", "#2dd4bf"), unsafe_allow_html=True)
with c3:
    st.markdown(ui.kpi_card("Suspicious Accounts", f"{suspicious_accs:,}", "flagged for review", "#f59e0b", "#fbbf24"), unsafe_allow_html=True)
with c4:
    st.markdown(ui.kpi_card("Flagged Transactions", f"{flagged_tx:,}", "laundering / linked", "#ef4444", "#f87171"), unsafe_allow_html=True)
with c5:
    st.markdown(ui.kpi_card("Active Cases", f"{active_cmp:,}", "investigation clusters", "#8b5cf6", "#a78bfa"), unsafe_allow_html=True)

st.markdown("---")

# ─── Charts ───
col_l, col_r = st.columns(2)

with col_l:
    st.markdown("#### Transaction Volume by Day")
    daily = stats["daily_volume"]
    if not daily.empty:
        fig = px.bar(
            daily,
            x="date",
            y="amount",
            color_discrete_sequence=["#2563eb"],
            labels={"date": "Date", "amount": "Volume"},
        )
        fig.update_traces(
            marker_line_color="#3b82f6",
            marker_line_width=1,
            hovertemplate="<b>%{x}</b><br>Volume: %{y:,.0f}<extra></extra>",
        )
        ui.style_plotly(fig, height=290)
        fig.update_layout(xaxis_title="", yaxis_title="Amount")
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("No transaction data available")

with col_r:
    st.markdown("#### Transaction Channel Breakdown")
    type_counts = stats["channel_counts"]
    if not type_counts.empty:
        fig2 = px.pie(
            type_counts,
            values="count",
            names="type",
            hole=0.58,
            color_discrete_sequence=["#2563eb", "#14b8a6", "#f59e0b", "#ef4444", "#8b5cf6", "#06b6d4", "#64748b"],
        )
        ui.style_plotly(fig2, height=290)
        fig2.update_traces(
            textposition="inside",
            textinfo="percent+label",
            marker=dict(line=dict(color="#111827", width=2)),
            hovertemplate="<b>%{label}</b><br>Count: %{value:,} (%{percent})<extra></extra>",
        )
        st.plotly_chart(fig2, use_container_width=True)

st.markdown("---")

# ─── Bottom panels ───
col_logs, col_alerts = st.columns([3, 2])

with col_logs:
    st.markdown("#### Recent Investigation Activity")
    if not logs_df.empty:
        display_logs = logs_df[["timestamp", "action", "details", "user"]].copy()
        display_logs["timestamp"] = pd.to_datetime(display_logs["timestamp"]).dt.strftime("%Y-%m-%d %H:%M")
        st.dataframe(
            display_logs,
            use_container_width=True,
            hide_index=True,
            height=248,
            column_config={
                "timestamp": "Time",
                "action": "Action",
                "details": "Details",
                "user": "User",
            },
        )
    else:
        st.markdown(
            "<div class='st-panel' style='color:#94a3b8; text-align:center;'>No activity logged yet.</div>",
            unsafe_allow_html=True,
        )

with col_alerts:
    st.markdown("#### Active Account Alerts")
    alert_df = stats["alert_accounts"]
    if not alert_df.empty:
        for _, row in alert_df.head(6).iterrows():
            acc_id = row["account_id"]
            name = row.get("account_holder", acc_id)
            bank = row.get("bank_name", "")
            risk = str(row.get("risk_status", "HIGH"))
            variant = "critical" if risk == "CRITICAL" else "warning"
            badge_html = ui.status_badge(risk, variant)
            st.markdown(
                f"""
                <div style="background:#111827;border:1px solid #1e293b;border-radius:8px;
                     padding:9px 13px;margin-bottom:7px;display:flex;justify-content:space-between;align-items:center;">
                    <div>
                        <div style="color:#f1f5f9;font-size:0.82rem;font-weight:700;font-family:'JetBrains Mono',monospace;">{acc_id}</div>
                        <div style="color:#94a3b8;font-size:0.74rem;margin-top:1px;">{name}{f' · {bank}' if bank else ''}</div>
                    </div>
                    {badge_html}
                </div>
                """,
                unsafe_allow_html=True,
            )
    else:
        st.info("No flagged accounts found in current dataset.")

# ─── Complaint / Cluster summary table ───
if not cmp_df.empty:
    st.markdown("---")
    st.markdown("#### Active Investigation Cases / Clusters")
    display_cmp = cmp_df.copy()
    display_cmp["reported_amount"] = display_cmp["reported_amount"].apply(lambda x: f"{x:,.2f}")
    st.dataframe(
        display_cmp[["complaint_id", "victim_id", "reported_amount", "report_date", "status", "description"]],
        use_container_width=True,
        hide_index=True,
        height=215,
    )
