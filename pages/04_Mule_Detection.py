"""
ScamTrace — Page 4: Mule Account Detection
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import config
from modules.database import DatabaseManager
from modules.fraud_detection import FraudDetector, RISK_DISCLAIMER
from modules.reports import build_freeze_order_data, generate_freeze_order_text, generate_freeze_order_pdf
from modules import ui

st.set_page_config(page_title="Mule Detection — SCAMTRACE", layout="wide", page_icon="🎯")


@st.cache_resource
def get_db():
    db = DatabaseManager()
    db.ensure_default_dataset()
    return db


@st.cache_data(ttl=300)
def load_mule_scope():
    d = get_db()
    return d.get_analytical_sample(max_rows=20000)


db = get_db()

ui.init_page(
    db=db,
    module_tag="MODULE 04 · MULE DETECTION",
    title="Mule Account Detection & Risk Scoring",
    subtitle="Explainable 6-factor behavioral scoring, Isolation Forest anomaly detection, SHAP attribution & Sec 102 CrPC notices.",
    show_risk_disclaimer=True,
    risk_disclaimer_text=RISK_DISCLAIMER,
)

tx_df, acc_df, is_sampled = load_mule_scope()

if tx_df.empty:
    st.warning("No data loaded. Load a dataset from Home or Data Ingestion.")
    st.stop()

if is_sampled:
    total_cnt = db.get_table_counts().get("transactions", len(tx_df))
    st.info(
        f"Large dataset active ({total_cnt:,} total transactions): analyzing all flagged/laundering transfers "
        f"+ contextual baseline ({len(tx_df):,} transactions) for responsive ML scoring."
    )

# ─── Configuration ───
with st.expander("⚙️ Detection Configuration", expanded=False):
    cfg_c1, cfg_c2, cfg_c3 = st.columns(3)
    with cfg_c1:
        risk_threshold = st.slider("Risk Score Threshold (flag above)", 0, 100, 60)
        use_iso_forest = st.toggle("Enable Isolation Forest", value=True)
    with cfg_c2:
        w_velocity = st.slider("Velocity Weight", 0, 50, 25)
        w_ratio = st.slider("IO Ratio Weight", 0, 50, 20)
    with cfg_c3:
        w_withdrawal = st.slider("Rapid Withdrawal Weight", 0, 50, 20)
        w_counterparties = st.slider("Counterparty Weight", 0, 30, 15)

custom_weights = {
    'velocity': w_velocity, 'ratio': w_ratio, 'withdrawal': w_withdrawal,
    'counterparties': w_counterparties, 'holding_time': 10, 'large_tx': 10,
}

# ─── Run Detection ───
run_btn = st.button("▶️ Run Detection Analysis", type="primary")

if run_btn or 'risk_scores' in st.session_state:
    if run_btn:
        with st.spinner("Computing account features and risk scores..."):
            detector = FraudDetector()
            features = detector.compute_account_features(tx_df, acc_df)
            risk_scores = detector.compute_risk_scores(features, custom_weights)

            if use_iso_forest and not features.empty:
                features = detector.run_isolation_forest(features)
                risk_scores['is_anomaly'] = features.set_index('account_id').reindex(
                    risk_scores['account_id'])['is_anomaly'].values if 'is_anomaly' in features.columns else False

            st.session_state['risk_scores'] = risk_scores
            st.session_state['features'] = features

            # Update DB risk statuses for top flagged accounts (bounded for large datasets)
            flagged_updates = risk_scores[risk_scores['risk_score'] >= risk_threshold].head(100)
            for _, row in flagged_updates.iterrows():
                db.update_account_risk(row['account_id'], row['risk_level'])

            db.log_investigation("MULE_DETECTION", f"Analyzed {len(risk_scores)} accounts, {len(detector.flag_mule_accounts(risk_scores, risk_threshold))} flagged above threshold {risk_threshold}")

    risk_scores = st.session_state.get('risk_scores', pd.DataFrame())
    features = st.session_state.get('features', pd.DataFrame())

    if risk_scores.empty:
        st.error("Detection produced no results.")
        st.stop()

    # ─── Summary metrics ───
    flagged = risk_scores[risk_scores['risk_score'] >= risk_threshold]
    critical = risk_scores[risk_scores['risk_level'] == 'CRITICAL']
    high = risk_scores[risk_scores['risk_level'] == 'HIGH']
    anomalies = risk_scores[risk_scores.get('is_anomaly', pd.Series(False, index=risk_scores.index))].shape[0] if 'is_anomaly' in risk_scores.columns else 0

    m1, m2, m3, m4 = st.columns(4)
    with m1: st.metric("Accounts Analyzed", len(risk_scores))
    with m2: st.metric("⚠️ Flagged (≥threshold)", len(flagged), delta=f"threshold: {risk_threshold}")
    with m3: st.metric("🔴 Critical Risk", len(critical))
    with m4: st.metric("🤖 IF Anomalies", anomalies)

    st.markdown("---")

    tab_results, tab_dist, tab_scatter, tab_explain, tab_iso = st.tabs(
        ["📋 Results Table", "📊 Score Distribution", "🔵 Feature Scatter", "🔎 Account Explainer", "🤖 Isolation Forest"])

    def create_waterfall_plot(acc_row, score):
        """Creates a Plotly Waterfall plot showing transparent feature attribution."""
        score_cols = ['velocity_score', 'ratio_score', 'withdrawal_score',
                      'counterparty_score', 'holding_score', 'large_tx_score']
        score_labels = ['Velocity', 'IO Ratio', 'Withdrawal Ratio', 'Counterparties', 'Holding Time', 'Large Tx']
        score_vals = [float(acc_row.get(c, 0.0)) for c in score_cols]

        wf = go.Figure(go.Waterfall(
            name="Score Contribution",
            orientation="v",
            measure=["relative"] * len(score_vals) + ["total"],
            x=score_labels + ["Final Risk Score"],
            textposition="outside",
            text=[f"+{v:.1f}" if v > 0 else "0" for v in score_vals] + [f"{score:.1f}"],
            y=score_vals + [0],
            connector={"line": {"color": "#8b949e", "width": 1, "dash": "dot"}},
            increasing={"marker": {"color": "#f85149"}},
            totals={"marker": {"color": "#1f6feb"}},
        ))
        ui.style_plotly(wf, height=270, title=f"Feature Contribution Waterfall (Risk Score: {score}/100)")
        wf.update_layout(yaxis_title="Points Added")
        return wf

    def render_freeze_order_section(acc_id: str, key_suffix: str = ""):
        """Renders interactive Section 102 CrPC Legal Debit-Freeze requisition block."""
        notice_data = build_freeze_order_data(acc_id, db)
        st.markdown("##### ⚖️ Section 102 & 91 Cr.P.C. Legal Debit-Freeze Requisition")
        st.caption("Statutory requisition order for service to bank nodal officer to freeze illicit proceeds.")

        fo_c1, fo_c2, fo_c3 = st.columns(3)
        with fo_c1:
            st.markdown(f"**Target Account:** `{notice_data['account_id']}`")
            st.markdown(f"**Bank Name:** `{notice_data['bank_name']}`")
        with fo_c2:
            st.markdown(f"**IFSC Code:** `{notice_data['ifsc']}`")
            st.markdown(f"**Total Illicit Inflow:** `₹{notice_data['total_illicit_inflow']:,.2f}`")
        with fo_c3:
            st.markdown(f"**Linked Complaints:** `{notice_data['linked_complaints']}`")
            st.markdown(f"**Transaction UTRs:** `{len(notice_data['transaction_utrs'])} traced`")

        notice_text = generate_freeze_order_text(notice_data)
        pdf_bytes = generate_freeze_order_pdf(notice_data)

        btn_c1, btn_c2, btn_c3 = st.columns([1, 1, 1])
        with btn_c1:
            st.download_button(
                label="⬇️ Download Freeze Order PDF",
                data=pdf_bytes,
                file_name=f"ScamTrace_Freeze_Notice_{acc_id}.pdf",
                mime="application/pdf",
                key=f"dl_fo_pdf_{acc_id}_{key_suffix}",
                use_container_width=True
            )
        with btn_c2:
            st.download_button(
                label="⬇️ Download Notice Text (.txt)",
                data=notice_text,
                file_name=f"ScamTrace_Freeze_Notice_{acc_id}.txt",
                mime="text/plain",
                key=f"dl_fo_txt_{acc_id}_{key_suffix}",
                use_container_width=True
            )
        with btn_c3:
            show_notice = st.toggle("👁️ View Full Legal Text", key=f"tog_fo_{acc_id}_{key_suffix}")

        if show_notice:
            st.text_area("Legal Freeze Requisition Notice (Sec 102/91 CrPC)", notice_text, height=220, key=f"ta_fo_{acc_id}_{key_suffix}")

    with tab_results:
        st.markdown("#### Risk-Sorted Account List")
        st.caption("Sorted by risk score (highest first). Expand an account to view visual feature attribution waterfall and generate legal freeze orders.")

        for _, row in risk_scores.head(30).iterrows():
            score = row['risk_score']
            level = row['risk_level']
            acc_id = row['account_id']
            bar_color = {'CRITICAL': '#f85149', 'HIGH': '#d29922', 'MEDIUM': '#58a6ff', 'LOW': '#3fb950'}.get(level, '#3fb950')
            bar_pct = int(score)

            with st.expander(f"{acc_id} — {row.get('account_holder', '')} | Score: {score}/100 | {level}"):
                top_c1, top_c2 = st.columns([2, 1])
                with top_c1:
                    st.markdown(f"""
                    <div style="margin-bottom:8px;">
                        <div style="color:#8b949e;font-size:11px;margin-bottom:4px;">RISK SCORE</div>
                        <div style="background:#21262d;border-radius:4px;height:12px;overflow:hidden;">
                            <div style="background:{bar_color};width:{bar_pct}%;height:100%;transition:width .3s;"></div>
                        </div>
                        <div style="color:{bar_color};font-size:20px;font-weight:700;margin-top:4px;">{score}/100</div>
                    </div>
                    """, unsafe_allow_html=True)
                    
                    factors = str(row.get('contributing_factors', ''))
                    for f in factors.split(';'):
                        if f.strip():
                            st.markdown(f"• {f.strip()}")

                with top_c2:
                    st.metric("Tx Count", int(row.get('tx_count', 0)))
                    st.metric("Total Received", f"₹{float(row.get('total_received', 0)):,.0f}")
                    st.metric("Total Sent", f"₹{float(row.get('total_sent', 0)):,.0f}")

                st.markdown("---")

                # Visual Feature Attribution Waterfall
                attr_tab1, attr_tab2 = st.tabs(["📊 Heuristic Waterfall Attribution", "🤖 SHAP Anomaly Attribution"])
                with attr_tab1:
                    wf_fig = create_waterfall_plot(row, score)
                    st.plotly_chart(wf_fig, use_container_width=True, key=f"wf_chart_{acc_id}")

                with attr_tab2:
                    if not features.empty and len(features) >= 5:
                        det = FraudDetector()
                        shap_info = det.compute_shap_attribution(features, acc_id)
                        if shap_info and 'shap_values' in shap_info:
                            s_names = list(shap_info['shap_values'].keys())
                            s_vals = list(shap_info['shap_values'].values())
                            shap_fig = go.Figure(go.Bar(
                                x=s_vals, y=s_names, orientation='h',
                                marker_color=['#f85149' if v > 0 else '#58a6ff' for v in s_vals],
                                text=[f"{v:+.3f}" for v in s_vals], textposition='outside'
                            ))
                            ui.style_plotly(shap_fig, height=250, title=f"SHAP Anomaly Attribution for {acc_id} (Base: {shap_info['base_value']})")
                            shap_fig.update_layout(xaxis_title="SHAP Value (Positive pushes toward anomaly)")
                            st.plotly_chart(shap_fig, use_container_width=True, key=f"shap_chart_{acc_id}")
                        else:
                            st.info("SHAP attribution is available when statistical features are computed.")
                    else:
                        st.info("Enable Isolation Forest to view machine learning SHAP attribution.")

                st.markdown("---")

                # Legal Account Freeze Requisition Order
                render_freeze_order_section(acc_id, key_suffix="table")

                st.caption(f"⚠️ {RISK_DISCLAIMER}")

    with tab_dist:
        st.markdown("#### Risk Score Distribution")
        fig = px.histogram(risk_scores, x='risk_score', nbins=20,
                           color_discrete_sequence=['#2563eb'])
        fig.add_vline(x=risk_threshold, line_dash="dash", line_color="#ef4444",
                      annotation_text=f"Threshold: {risk_threshold}", annotation_position="top right")
        ui.style_plotly(fig, height=300)
        fig.update_layout(xaxis_title='Risk Score', yaxis_title='Number of Accounts')
        st.plotly_chart(fig, use_container_width=True)

        # Score by level donut
        level_counts = risk_scores['risk_level'].value_counts().reset_index()
        level_counts.columns = ['level', 'count']
        fig2 = px.pie(level_counts, values='count', names='level', hole=0.58,
                      color='level', color_discrete_map={'CRITICAL': '#ef4444', 'HIGH': '#f59e0b', 'MEDIUM': '#3b82f6', 'LOW': '#14b8a6'})
        ui.style_plotly(fig2, height=260)
        fig2.update_traces(marker=dict(line=dict(color='#111827', width=2)))
        st.plotly_chart(fig2, use_container_width=True)

    with tab_scatter:
        st.markdown("#### Feature Scatter — Velocity vs Withdrawal Ratio")
        if not features.empty:
            merged = features.merge(risk_scores[['account_id', 'risk_score', 'risk_level']], on='account_id', how='left')
            fig3 = px.scatter(merged, x='tx_velocity_24h', y='rapid_withdrawal_ratio',
                              color='risk_score', size='unique_counterparties',
                              hover_data=['account_id'] + (['account_holder'] if 'account_holder' in merged.columns else []),
                              color_continuous_scale='Tealrose',
                              labels={'tx_velocity_24h': 'Max Tx Velocity (24h)',
                                      'rapid_withdrawal_ratio': 'Rapid Withdrawal Ratio'})
            ui.style_plotly(fig3, height=360)
            st.plotly_chart(fig3, use_container_width=True)

    with tab_explain:
        st.markdown("#### Account Risk Explainer")
        selected_acc = st.selectbox("Select Account", risk_scores['account_id'].tolist(),
                                     format_func=lambda x: f"{x} — {risk_scores[risk_scores['account_id']==x]['risk_level'].values[0] if len(risk_scores[risk_scores['account_id']==x]) > 0 else ''}")

        if selected_acc:
            acc_row = risk_scores[risk_scores['account_id'] == selected_acc].iloc[0]
            feat_row = features[features['account_id'] == selected_acc].iloc[0] if not features.empty and selected_acc in features['account_id'].values else None

            expl_c1, expl_c2 = st.columns([1, 2])
            with expl_c1:
                score = acc_row['risk_score']
                level = acc_row['risk_level']
                bar_color = {'CRITICAL': '#f85149', 'HIGH': '#d29922', 'MEDIUM': '#58a6ff', 'LOW': '#3fb950'}.get(level, '#3fb950')
                st.markdown(f"""
                <div class="st-kpi-card" style="text-align:center;margin-bottom:12px;">
                    <div class="st-kpi-accent" style="background:{bar_color};"></div>
                    <div class="st-kpi-label">COMPOSITE RISK SCORE</div>
                    <div style="color:{bar_color};font-size:2.8rem;font-weight:800;font-variant-numeric:tabular-nums;margin:6px 0;">{score}</div>
                    <span style="background:{bar_color};color:white;padding:3px 12px;border-radius:999px;font-size:0.75rem;font-weight:700;letter-spacing:0.05em;">{level}</span>
                </div>""", unsafe_allow_html=True)

                if feat_row is not None:
                    st.markdown("**Key Metrics:**")
                    st.metric("Tx Velocity 24h", f"{feat_row.get('tx_velocity_24h', 0):.0f} tx/24h")
                    st.metric("Rapid Withdrawal", f"{feat_row.get('rapid_withdrawal_ratio', 0)*100:.1f}%")
                    st.metric("IO Ratio", f"{feat_row.get('incoming_outgoing_ratio', 0):.2f}")
                    st.metric("Counterparties", f"{feat_row.get('unique_counterparties', 0)}")

            with expl_c2:
                # Waterfall attribution chart
                wf_fig2 = create_waterfall_plot(acc_row, score)
                st.plotly_chart(wf_fig2, use_container_width=True, key=f"wf_expl_{selected_acc}")

                st.markdown("**Contributing Factors:**")
                factors = str(acc_row.get('contributing_factors', ''))
                for f in factors.split(';'):
                    if f.strip():
                        st.markdown(f"⚠️ {f.strip()}")

            st.markdown("---")
            render_freeze_order_section(selected_acc, key_suffix="explainer")
            st.warning(RISK_DISCLAIMER)

    with tab_iso:
        st.markdown("#### 🤖 Isolation Forest Anomaly Detection")
        st.info("**Note:** Anomaly = statistically unusual transaction behavior. NOT evidence of criminal activity.")

        if 'is_anomaly' in risk_scores.columns:
            iso_counts = risk_scores['is_anomaly'].value_counts()
            n_anomalies = int(iso_counts.get(True, 0))
            n_normal = int(iso_counts.get(False, 0))

            ic1, ic2 = st.columns(2)
            with ic1: st.metric("🔴 Statistical Anomalies", n_anomalies, help="Statistically unusual accounts")
            with ic2: st.metric("🔵 Normal Behavior", n_normal)

            if 'if_score' in risk_scores.columns:
                fig5 = px.scatter(risk_scores, x='risk_score', y='if_score',
                                  color='is_anomaly',
                                  color_discrete_map={True: '#ef4444', False: '#2563eb'},
                                  hover_data=['account_id'],
                                  labels={'risk_score': 'Heuristic Risk Score', 'if_score': 'IF Anomaly Score'})
                ui.style_plotly(fig5, height=310, title='Isolation Forest vs Heuristic Score')
                st.plotly_chart(fig5, use_container_width=True)

            anomaly_accs = risk_scores[risk_scores.get('is_anomaly', False)]
            if not anomaly_accs.empty:
                st.markdown("**Statistically Anomalous Accounts:**")
                st.dataframe(anomaly_accs[['account_id', 'account_holder', 'risk_score', 'risk_level', 'tx_count']].head(20),
                             use_container_width=True, hide_index=True)
        else:
            st.info("Enable Isolation Forest in configuration and re-run detection.")
