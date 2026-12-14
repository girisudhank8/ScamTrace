"""
ScamTrace — Page 3: Money Trail Investigation
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import streamlit as st
import streamlit.components.v1 as components
import pandas as pd
import config
from modules.database import DatabaseManager
from modules.graph_analytics import TransactionGraph
from modules import ui

st.set_page_config(page_title="Money Trail — SCAMTRACE", layout="wide", page_icon="🔍")


@st.cache_resource
def get_db():
    db = DatabaseManager()
    db.ensure_default_dataset()
    return db


@st.cache_data(ttl=300)
def load_trail_controls():
    d = get_db()
    priority_accs = d.get_priority_accounts(limit=300)
    stats = d.get_overview_stats()
    alerts = d._read_sql(
        "SELECT account_id, risk_status FROM accounts WHERE risk_status IN ('CRITICAL', 'HIGH') LIMIT 100"
    )
    return priority_accs, stats.get("min_ts", ""), stats.get("max_ts", ""), alerts


db = get_db()
priority_accounts, min_ts_str, max_ts_str, alerts_df = load_trail_controls()
critical_ids = set(alerts_df[alerts_df["risk_status"] == "CRITICAL"]["account_id"].tolist()) if not alerts_df.empty else set()
high_ids = set(alerts_df[alerts_df["risk_status"] == "HIGH"]["account_id"].tolist()) if not alerts_df.empty else set()

ui.init_page(
    db=db,
    module_tag="MODULE 03 · FUND TRACING",
    title="Money Trail Investigation",
    subtitle="Indexed multi-hop BFS/DFS reconstruction of outgoing layering chains and incoming funding sources.",
)

if not priority_accounts:
    st.warning("No transaction data loaded. Go to Data Ingestion or load the configured dataset on Home.")
    st.stop()


def node_color(acc_id, acc_risk_map):
    r = acc_risk_map.get(acc_id, "NORMAL")
    if acc_id in critical_ids or r == "CRITICAL":
        return "#ef4444"
    if acc_id in high_ids or r in ("HIGH", "MEDIUM"):
        return "#f59e0b"
    return "#3b82f6"


col_ctrl, col_graph = st.columns([1, 3])

with col_ctrl:
    st.markdown("#### ⚙️ Trace Controls")

    selected_dropdown = st.selectbox(
        "Priority Account",
        priority_accounts,
        help="Flagged/high-priority accounts shown first",
        format_func=lambda x: f"{'🔴' if x in critical_ids else '🟠' if x in high_ids else '🔵'} {x}",
    )
    custom_acc = st.text_input("Or Enter Any Account ID", value="", placeholder="e.g. 10042B660").strip().upper()
    selected_account = custom_acc if custom_acc else selected_dropdown

    direction = st.radio(
        "Direction",
        ["Outgoing (Follow the Money)", "Incoming (Trace Sources)", "Both"],
        help="Outgoing traces where money goes; Incoming traces where it came from",
    )

    max_depth = st.slider("Max Hops", 1, 8, 3)
    min_amount = st.number_input("Min Amount", min_value=0, value=0, step=1000)

    min_ts = pd.to_datetime(min_ts_str, errors="coerce") if min_ts_str else pd.Timestamp("2022-01-01")
    max_ts = pd.to_datetime(max_ts_str, errors="coerce") if max_ts_str else pd.Timestamp.today()
    if pd.isna(min_ts):
        min_ts = pd.Timestamp("2022-01-01")
    if pd.isna(max_ts):
        max_ts = pd.Timestamp.today()
    min_date, max_date = min_ts.date(), max_ts.date()
    date_range = st.date_input("Date Range", value=(min_date, max_date), min_value=min_date, max_value=max_date)

    trace_btn = st.button("🔍 Trace Money Trail", type="primary", use_container_width=True)

    # Quick presets dynamically sourced from DB
    st.markdown("---")
    st.markdown("**Quick Flagged Accounts:**")
    for preset_acc in priority_accounts[:3]:
        if st.button(f"🔴 Trace {preset_acc}", key=f"preset_{preset_acc}", use_container_width=True):
            st.session_state["quick_account"] = preset_acc

if "quick_account" in st.session_state:
    selected_account = st.session_state["quick_account"]
    trace_btn = True

with col_graph:
    if trace_btn:
        with st.spinner(f"Tracing indexed SQL neighborhood from {selected_account}..."):
            dr = None
            if isinstance(date_range, (list, tuple)) and len(date_range) == 2:
                dr = (str(date_range[0]), str(date_range[1]))

            sub_tx_df, sub_acc_df = db.trace_account_transactions(
                selected_account,
                max_depth=max_depth,
                direction=direction,
                min_amount=min_amount,
                date_range=dr,
                max_edges=400,
            )

            if sub_tx_df.empty:
                st.warning(f"No transaction paths found for **{selected_account}** with current filters.")
                st.stop()

            tg = TransactionGraph(sub_tx_df, sub_acc_df)
            acc_risk_map = (
                dict(zip(sub_acc_df["account_id"], sub_acc_df["risk_status"]))
                if not sub_acc_df.empty
                else {}
            )

            paths_out, paths_in = [], []
            if "Outgoing" in direction or direction == "Both":
                paths_out = tg.trace_money_trail(selected_account, max_depth, min_amount, dr)
            if "Incoming" in direction or direction == "Both":
                paths_in = tg.trace_incoming(selected_account, max_depth)

            all_paths = paths_out + paths_in

            if not all_paths:
                st.warning(f"No multi-hop paths found from **{selected_account}** with current filters.")
            else:
                try:
                    from pyvis.network import Network

                    net = Network(height="480px", width="100%", bgcolor="#0a0f1a", font_color="#e2e8f0", directed=True)
                    net.set_options(
                        """
                        {
                          "edges": {"arrows": {"to": {"enabled": true, "scaleFactor": 0.8}},
                                    "color": {"color": "#334155", "highlight": "#14b8a6"},
                                    "smooth": {"type": "curvedCW", "roundness": 0.2}},
                          "physics": {"enabled": true, "stabilization": {"iterations": 100}},
                          "interaction": {"hover": true, "tooltipDelay": 100}
                        }
                        """
                    )

                    added_nodes = set()
                    all_edges = []
                    for p in all_paths[:40]:
                        for e in p.get("edges", []):
                            all_edges.append(e)

                    for e in all_edges:
                        for acc in [e.get("from", ""), e.get("to", "")]:
                            if acc and acc not in added_nodes:
                                acc_info = sub_acc_df[sub_acc_df["account_id"] == acc] if not sub_acc_df.empty else pd.DataFrame()
                                label = acc
                                title = acc
                                if not acc_info.empty:
                                    name = acc_info.iloc[0].get("account_holder", acc)
                                    bank = acc_info.iloc[0].get("bank_name", "")
                                    label = f"{acc}\n{str(name)[:12]}"
                                    title = f"{acc}\n{name}\n{bank}"
                                color = node_color(acc, acc_risk_map)
                                size = 30 if acc == selected_account else 20
                                net.add_node(acc, label=label, title=title, color=color, size=size)
                                added_nodes.add(acc)

                        frm, to_ = e.get("from", ""), e.get("to", "")
                        if frm and to_:
                            amt = float(e.get("amount", 0))
                            is_complaint = bool(e.get("complaint_id", ""))
                            edge_color = "#ef4444" if is_complaint else "#334155"
                            net.add_edge(
                                frm,
                                to_,
                                title=f"{amt:,.2f}\n{str(e.get('timestamp', ''))[:16]}\n{e.get('transaction_id', '')}",
                                label=f"{amt/1000:.0f}K" if amt >= 1000 else f"{amt:.0f}",
                                color=edge_color,
                                width=max(1, min(5, amt / 10000)),
                            )

                    tmp_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "temp_trail.html")
                    net.save_graph(tmp_path)
                    with open(tmp_path, "r", encoding="utf-8") as f:
                        html_content = f.read()
                    components.html(html_content, height=500, scrolling=True)

                    st.markdown(
                        """
                        <div class="st-panel" style="display:flex;gap:18px;font-size:0.78rem;color:#94a3b8;padding:10px 14px;margin-top:8px;flex-wrap:wrap;">
                            <span><span style="color:#ef4444;">●</span> Critical / Seeded Node</span>
                            <span><span style="color:#f59e0b;">●</span> Flagged Account</span>
                            <span><span style="color:#3b82f6;">●</span> Standard Account</span>
                            <span><span style="color:#ef4444;">━━</span> Laundering / Flagged Flow</span>
                            <span><span style="color:#475569;">━━</span> Standard Flow</span>
                        </div>""",
                        unsafe_allow_html=True,
                    )
                except ImportError:
                    st.warning("PyVis not installed. Showing text-based path view.")

                st.markdown("---")
                st.markdown(f"#### 📋 Path Details ({len(all_paths)} path(s) found)")

                for idx, p in enumerate(all_paths[:10]):
                    path_str = " → ".join(p["path"])
                    with st.expander(f"Path {idx+1}: {path_str} ({p['depth']} hops)"):
                        edges = p.get("edges", [])
                        if edges:
                            edge_rows = []
                            for hop_i, e in enumerate(edges):
                                amt = float(e.get("amount", 0))
                                edge_rows.append(
                                    {
                                        "Hop": hop_i + 1,
                                        "From": e.get("from", ""),
                                        "To": e.get("to", ""),
                                        "Amount": f"{amt:,.2f}",
                                        "Timestamp": str(e.get("timestamp", ""))[:19],
                                        "Tx ID": e.get("transaction_id", ""),
                                        "Case/Cluster": e.get("complaint_id", "") or "—",
                                    }
                                )
                            st.dataframe(pd.DataFrame(edge_rows), use_container_width=True, hide_index=True)

                max_hops = max(p["depth"] for p in all_paths)
                all_edge_data = [e for p in all_paths for e in p.get("edges", [])]
                source_amt = all_edge_data[0]["amount"] if all_edge_data else 0
                dest_amt = all_edge_data[-1]["amount"] if all_edge_data else 0
                retention = (dest_amt / source_amt * 100) if source_amt > 0 else 0

                st.markdown("---")
                st.markdown("#### 📊 Path Summary")
                s1, s2, s3, s4 = st.columns(4)
                with s1:
                    st.metric("Max Hops", max_hops)
                with s2:
                    st.metric("Source Amount", f"{source_amt:,.2f}")
                with s3:
                    st.metric("Final Amount", f"{dest_amt:,.2f}")
                with s4:
                    st.metric("Amount Retained", f"{retention:.1f}%")

                if all_edge_data:
                    export_df = pd.DataFrame(all_edge_data)
                    st.download_button(
                        "⬇️ Export Path Data as CSV",
                        export_df.to_csv(index=False).encode(),
                        file_name=f"money_trail_{selected_account}.csv",
                        mime="text/csv",
                    )

                db.log_investigation("MONEY_TRAIL", f"Traced {selected_account}, {len(all_paths)} paths, max depth {max_hops}")
    else:
        st.markdown(
            """
            <div class="st-empty-state">
                <div style="font-size:2.4rem;margin-bottom:12px;">🔍</div>
                <div style="font-size:1rem;font-weight:600;margin-bottom:6px;color:#f1f5f9;">Select an Account & Trace Money Flow</div>
                <div style="font-size:0.82rem;color:#94a3b8;">Select a flagged priority account or enter any account ID and click <b>Trace Money Trail</b>.</div>
            </div>""",
            unsafe_allow_html=True,
        )
