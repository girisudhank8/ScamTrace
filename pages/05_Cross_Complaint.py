"""
ScamTrace — Page 5: Cross-Complaint Correlation
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import streamlit as st
import streamlit.components.v1 as components
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import config
from modules.database import DatabaseManager
from modules.graph_analytics import TransactionGraph
from modules import ui

st.set_page_config(page_title="Cross-Complaint — SCAMTRACE", layout="wide", page_icon="🔗")


@st.cache_resource
def get_db():
    db = DatabaseManager()
    db.ensure_default_dataset()
    return db


@st.cache_data(ttl=300)
def load_correlation_scope():
    d = get_db()
    tx_s, acc_s, is_sampled = d.get_analytical_sample(max_rows=25000)
    cmp_df = d.get_complaints()
    return tx_s, acc_s, cmp_df, is_sampled


db = get_db()

ui.init_page(
    db=db,
    module_tag="MODULE 05 · CORRELATION",
    title="Cross-Complaint Nexus Correlation",
    subtitle="Identify shared mule recipients, overlapping laundering intermediaries, and synchronized timeframes across cases.",
)

tx_df, acc_df, cmp_df, is_sampled = load_correlation_scope()

if tx_df.empty or cmp_df.empty:
    st.warning("No complaint/case clusters loaded. Load a dataset from Home or Data Ingestion.")
    st.stop()

if is_sampled:
    st.info(f"Analyzing 100% of flagged/laundering case transactions across {len(cmp_df):,} active clusters ({len(tx_df):,} scoped records).")

# ─── Complaint selection ───
st.markdown("#### Select Complaints to Correlate")
cmp_ids = cmp_df['complaint_id'].tolist()

col_sel, col_info = st.columns([1, 2])
with col_sel:
    selected_cmps = st.multiselect("Complaint IDs", cmp_ids, default=cmp_ids[:3],
                                    help="Select 2+ complaints to find shared accounts and patterns")
    correlate_btn = st.button("🔗 Correlate Selected Complaints", type="primary", use_container_width=True)

with col_info:
    if selected_cmps:
        for cid in selected_cmps:
            row = cmp_df[cmp_df['complaint_id'] == cid]
            if not row.empty:
                r = row.iloc[0]
                st.markdown(f"""
                <div style="background:#111827;border:1px solid #1e293b;border-left:3px solid #3b82f6;border-radius:8px;padding:10px 14px;margin-bottom:7px;">
                    <div style="display:flex;justify-content:space-between;align-items:center;">
                        <span style="color:#93c5fd;font-weight:700;font-family:'JetBrains Mono',monospace;font-size:0.84rem;">{cid}</span>
                        <span style="color:#94a3b8;font-size:0.75rem;">{r.get('victim_id','')} · <b style="color:#f1f5f9;">₹{float(r.get('reported_amount',0)):,.0f}</b> · {r.get('report_date','')}</span>
                    </div>
                    <div style="color:#cbd5e1;font-size:0.78rem;margin-top:4px;">{str(r.get('description',''))[:100]}</div>
                </div>""", unsafe_allow_html=True)

if len(selected_cmps) < 2:
    st.info("Select at least 2 complaints to find correlations.")

elif correlate_btn or 'correlation_result' in st.session_state:
    if correlate_btn:
        with st.spinner("Analyzing complaint correlations..."):
            tg = TransactionGraph(tx_df, acc_df)
            result = tg.find_common_accounts(selected_cmps, cmp_df, tx_df)
            st.session_state['correlation_result'] = result
            st.session_state['correlation_cmps'] = selected_cmps
            db.log_investigation("CROSS_COMPLAINT", f"Correlated {selected_cmps}, {len(result.get('shared_accounts', {}))} shared accounts found")

    result = st.session_state.get('correlation_result', {})
    selected_cmps = st.session_state.get('correlation_cmps', selected_cmps)
    shared = result.get('shared_accounts', {})
    complaint_accounts = result.get('complaint_accounts', {})

    # ─── Summary ───
    st.markdown("---")
    sm1, sm2, sm3 = st.columns(3)
    with sm1: st.metric("Complaints Analyzed", len(selected_cmps))
    with sm2: st.metric("🔗 Shared Accounts", len(shared))
    with sm3:
        total_shared_amt = sum(v.get('total_amount', 0) for v in shared.values())
        st.metric("Volume Through Shared", f"₹{total_shared_amt:,.0f}")

    st.markdown("---")

    tab_shared, tab_graph, tab_why, tab_timeline = st.tabs(
        ["📋 Shared Accounts", "🌐 Correlation Graph", "💡 Why Connected", "📅 Timeline"])

    with tab_shared:
        st.markdown("#### Accounts Appearing in Multiple Complaints")
        if shared:
            shared_rows = []
            for acc_id, info in shared.items():
                acc_info = acc_df[acc_df['account_id'] == acc_id] if not acc_df.empty else pd.DataFrame()
                name = acc_info.iloc[0]['account_holder'] if not acc_info.empty else acc_id
                bank = acc_info.iloc[0]['bank_name'] if not acc_info.empty else ''
                shared_rows.append({
                    'Account ID': acc_id,
                    'Holder': name,
                    'Bank': bank,
                    'Appears In': ', '.join(info['appears_in']),
                    'Complaint Count': info['complaint_count'],
                    'Total Amount (₹)': f"{info['total_amount']:,.2f}"
                })
            shared_df = pd.DataFrame(shared_rows).sort_values('Complaint Count', ascending=False)
            
            # Highlight multi-complaint accounts
            st.dataframe(shared_df, use_container_width=True, hide_index=True,
                         column_config={'Complaint Count': st.column_config.NumberColumn(format="%d",
                                        help="Accounts in 2+ complaints are key suspects")})

            # Bar chart of shared accounts by complaint count
            fig = px.bar(shared_df.head(15), x='Account ID', y='Complaint Count',
                         color='Complaint Count',
                         color_continuous_scale='Teal')
            ui.style_plotly(fig, height=290, title='Shared Accounts — Complaint Frequency')
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("No shared accounts found across selected complaints with current data.")

    with tab_graph:
        st.markdown("#### Complaint Correlation Network")
        try:
            from pyvis.network import Network
            net = Network(height="480px", width="100%", bgcolor="#0a0f1a",
                           font_color="#e2e8f0", directed=False)
            net.set_options('{"physics": {"stabilization": {"iterations": 100}}, "interaction": {"hover": true}}')

            # Add complaint nodes
            for cid in selected_cmps:
                cmp_row = cmp_df[cmp_df['complaint_id'] == cid]
                amt = float(cmp_row.iloc[0]['reported_amount']) if not cmp_row.empty else 0
                net.add_node(cid, label=f"{cid}\n₹{amt/1000:.0f}K",
                             color='#f85149', size=35, shape='box', title=f"Complaint: {cid}\nAmount: ₹{amt:,.0f}")

            # Add shared account nodes and edges
            for acc_id, info in shared.items():
                acc_info = acc_df[acc_df['account_id'] == acc_id] if not acc_df.empty else pd.DataFrame()
                name = acc_info.iloc[0]['account_holder'] if not acc_info.empty else acc_id
                size = 15 + info['complaint_count'] * 10
                color = '#f85149' if info['complaint_count'] >= 3 else '#d29922' if info['complaint_count'] >= 2 else '#1f6feb'
                net.add_node(acc_id, label=f"{acc_id}\n{name[:10]}",
                             color=color, size=size, title=f"{acc_id}\n{name}\nIn {info['complaint_count']} complaints\n₹{info['total_amount']:,.0f}")
                for cid in info['appears_in']:
                    net.add_edge(cid, acc_id, color='#d29922', width=2 if info['complaint_count'] >= 2 else 1)

            # Add non-shared accounts (smaller)
            already_shown = set(shared.keys()) | set(selected_cmps)
            for cid, accs in complaint_accounts.items():
                for acc in list(accs)[:5]:
                    if acc not in already_shown:
                        net.add_node(acc, label=acc[:8], color='#30363d', size=8, title=acc)
                        net.add_edge(cid, acc, color='#21262d', width=0.5)
                        already_shown.add(acc)

            tmp = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'temp_corr.html')
            net.save_graph(tmp)
            with open(tmp, 'r', encoding='utf-8') as f:
                html = f.read()
            components.html(html, height=490, scrolling=True)

            st.markdown("""<div class="st-panel" style="display:flex;gap:16px;font-size:0.78rem;color:#94a3b8;padding:10px 14px;margin-top:8px;flex-wrap:wrap;">
            <span><span style="color:#f85149;">■</span> Complaint Node</span>
            <span><span style="color:#f59e0b;">●</span> Shared Intermediary (2+ complaints)</span>
            <span><span style="color:#3b82f6;">●</span> Single-Complaint Account</span></div>""",
            unsafe_allow_html=True)

        except ImportError:
            st.warning("PyVis not installed. Install with: pip install pyvis")
            if shared:
                for acc_id, info in shared.items():
                    st.markdown(f"**{acc_id}** appears in: {', '.join(info['appears_in'])}")

    with tab_why:
        st.markdown("#### 💡 Why These Cases Are Connected")
        if shared:
            # Auto-generate connection analysis
            high_shared = {k: v for k, v in shared.items() if v['complaint_count'] >= 2}
            
            st.markdown("<div style='color:#2dd4bf;font-weight:700;font-size:0.9rem;margin-bottom:10px;'>Connection Analysis</div>", unsafe_allow_html=True)

            for acc_id, info in list(high_shared.items())[:5]:
                cmps_str = ' and '.join(info['appears_in'])
                acc_info = acc_df[acc_df['account_id'] == acc_id] if not acc_df.empty else pd.DataFrame()
                name = acc_info.iloc[0]['account_holder'] if not acc_info.empty else acc_id

                # Get timing from transactions
                acc_txs = tx_df[(tx_df['sender_account'] == acc_id) | (tx_df['receiver_account'] == acc_id)]
                acc_txs['timestamp'] = pd.to_datetime(acc_txs['timestamp'])

                st.markdown(f"""
                <div style="background:#111827;border:1px solid #1e293b;border-left:3px solid #f59e0b;padding:12px 14px;margin-bottom:8px;border-radius:8px;">
                    <div style="color:#fbbf24;font-weight:700;font-size:0.86rem;font-family:'JetBrains Mono',monospace;">{acc_id} — {name}</div>
                    <div style="color:#cbd5e1;font-size:0.81rem;margin-top:4px;line-height:1.45;">
                        Common intermediary across <b>{cmps_str}</b>.
                        Processed <b>₹{info['total_amount']:,.0f}</b> across {len(acc_txs)} transactions.
                        {"Repeated reuse across multiple victim complaints indicates coordinated mule infrastructure." if info['complaint_count'] >= 2 else ""}
                    </div>
                </div>""", unsafe_allow_html=True)

            # Specific evidence
            st.markdown("**Specific Evidence:**")
            evidence_items = []
            for acc_id, info in high_shared.items():
                evidence_items.append(f"✓ **{acc_id}** is a shared node across {info['complaint_count']} complaints: {', '.join(info['appears_in'])}")
            
            # Check timing overlap
            for cid1 in selected_cmps:
                for cid2 in selected_cmps:
                    if cid1 >= cid2:
                        continue
                    txs1 = tx_df[tx_df['complaint_id'] == cid1]
                    txs2 = tx_df[tx_df['complaint_id'] == cid2]
                    if not txs1.empty and not txs2.empty:
                        txs1['timestamp'] = pd.to_datetime(txs1['timestamp'])
                        txs2['timestamp'] = pd.to_datetime(txs2['timestamp'])
                        t1_range = (txs1['timestamp'].min(), txs1['timestamp'].max())
                        t2_range = (txs2['timestamp'].min(), txs2['timestamp'].max())
                        # Check overlap
                        if t1_range[0] <= t2_range[1] and t2_range[0] <= t1_range[1]:
                            evidence_items.append(f"✓ **{cid1}** and **{cid2}** have overlapping transaction timeframes")

            for item in evidence_items:
                st.markdown(item)
        else:
            st.info("No shared accounts found — complaints appear independent.")

    with tab_timeline:
        st.markdown("#### 📅 Transaction Timeline by Complaint")
        all_complaint_txs = tx_df[tx_df['complaint_id'].isin(selected_cmps)].copy()
        if not all_complaint_txs.empty:
            all_complaint_txs['timestamp'] = pd.to_datetime(all_complaint_txs['timestamp'])
            all_complaint_txs['label'] = all_complaint_txs['sender_account'] + ' → ' + all_complaint_txs['receiver_account']
            
            fig_tl = px.scatter(all_complaint_txs, x='timestamp', y='complaint_id',
                                size='amount', color='complaint_id', hover_data=['sender_account', 'receiver_account', 'amount'],
                                color_discrete_sequence=ui.PLOTLY_PALETTE,
                                labels={'timestamp': 'Date/Time', 'complaint_id': 'Complaint'})
            ui.style_plotly(fig_tl, height=310, title='Complaint Transaction Timeline')
            st.plotly_chart(fig_tl, use_container_width=True)

            # Detailed complaint tx table
            st.dataframe(all_complaint_txs[['complaint_id', 'transaction_id', 'timestamp', 'sender_account',
                                             'receiver_account', 'amount', 'transaction_type']].sort_values('timestamp'),
                         use_container_width=True, hide_index=True)
        else:
            st.info("No complaint-linked transactions found for selected complaints.")
