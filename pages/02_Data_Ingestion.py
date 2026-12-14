"""
ScamTrace — Page 2: Data Ingestion
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import streamlit as st
import pandas as pd
import io
import config
from modules.database import DatabaseManager
from modules.ingestion import TransactionIngester
from modules import ui

st.set_page_config(page_title="Data Ingestion — SCAMTRACE", layout="wide", page_icon="📥")


@st.cache_resource
def get_db():
    db = DatabaseManager()
    db.ensure_default_dataset()
    return db


db = get_db()
ingester = TransactionIngester()

ui.init_page(
    db=db,
    module_tag="MODULE 02 · INGESTION",
    title="Data Ingestion & Normalization",
    subtitle="Upload CSV, Excel, or PDF bank/UPI statements with schema auto-mapping, validation, and deduplication.",
)

REQUIRED_COLS = ['transaction_id', 'timestamp', 'sender_account', 'receiver_account', 'amount']

tab1, tab2, tab3 = st.tabs(["📤 Upload Files", "🗂️ Column Mapping", "📊 Ingestion Results"])

with tab1:
    st.markdown("#### Upload Transaction Files")
    st.markdown(f"<small style='color:#94a3b8;'>Supported: CSV, Excel (.xlsx), PDF (with tables), including IBM AML CSVs. Max {config.MAX_FILE_SIZE_MB} MB (1 GB) per file.</small>", unsafe_allow_html=True)

    uploaded_files = st.file_uploader(
        "Drop files here or click to browse",
        type=['csv', 'xlsx', 'xls', 'pdf'],
        accept_multiple_files=True,
        help=f"Upload bank statements, UPI logs, or IBM AML exports (up to {config.MAX_FILE_SIZE_MB} MB / 1 GB)"
    )

    if uploaded_files:
        st.markdown("#### Uploaded Files")
        for uf in uploaded_files:
            size_mb = len(uf.getvalue()) / (1024 * 1024)
            badge_html = (
                ui.status_badge("TOO LARGE", "critical")
                if size_mb > config.MAX_FILE_SIZE_MB
                else ui.status_badge("READY", "success")
            )
            st.markdown(f"""
            <div style="background:#111827;border:1px solid #1e293b;border-radius:8px;padding:10px 14px;margin-bottom:6px;display:flex;justify-content:space-between;align-items:center;">
                <div>
                    <span style="color:#f1f5f9;font-weight:600;font-size:0.86rem;">{uf.name}</span>
                    <span style="color:#94a3b8;font-size:0.76rem;margin-left:12px;font-family:'JetBrains Mono',monospace;">{size_mb:.2f} MB</span>
                </div>
                {badge_html}
            </div>
            """, unsafe_allow_html=True)

    # Load from local file path (fast streaming for large datasets)
    st.markdown("---")
    st.markdown("#### 📂 Load Large Dataset Directly from Disk")
    local_path = st.text_input(
        "Local CSV Path",
        value=getattr(config, "DEFAULT_DATASET_PATH", ""),
        help="Stream large CSV files (up to 1 GB+) directly from local disk into SQLite",
    )
    replace_existing = st.checkbox("Replace existing dataset on disk load", value=True)
    if st.button("⚡ Stream Local CSV into Database", type="secondary"):
        if not local_path or not os.path.exists(local_path):
            st.error(f"File not found: `{local_path}`")
        elif os.path.getsize(local_path) > config.MAX_FILE_SIZE_BYTES:
            st.error(f"File exceeds {config.MAX_FILE_SIZE_MB} MB (1 GB) limit.")
        else:
            with st.spinner(f"Streaming {os.path.basename(local_path)} into SQLite..."):
                logs = db.load_csv_dataset(local_path, clear_existing=replace_existing)
                st.cache_resource.clear()
                st.cache_data.clear()
                for lg in logs:
                    st.success(lg)
                st.rerun()

    # Sample template download
    st.markdown("---")
    st.markdown("#### 📋 Download Sample CSV Template")
    template_csv = ingester.get_sample_template()
    st.download_button(
        "⬇️ Download Template CSV",
        data=template_csv.encode('utf-8'),
        file_name="scamtrace_transaction_template.csv",
        mime="text/csv"
    )

    # Also download sample data
    sample_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data', 'synthetic_transactions.csv')
    if os.path.exists(sample_path):
        with open(sample_path, 'rb') as f:
            st.download_button(
                "⬇️ Download Sample Transaction Data (Synthetic)",
                data=f.read(),
                file_name="synthetic_transactions_sample.csv",
                mime="text/csv"
            )

with tab2:
    st.markdown("#### Column Mapping")

    if not uploaded_files:
        st.info("👆 Upload files in the first tab to configure column mapping.")
    else:
        for uf in uploaded_files:
            if uf.size > config.MAX_FILE_SIZE_BYTES:
                st.error(f"❌ {uf.name} exceeds {config.MAX_FILE_SIZE_MB}MB (1 GB) limit")
                continue

            st.markdown(f"**Mapping for: `{uf.name}`**")
            file_bytes = uf.getvalue()

            try:
                if uf.name.endswith('.csv'):
                    preview_df = pd.read_csv(io.BytesIO(file_bytes), nrows=5)
                elif uf.name.endswith(('.xlsx', '.xls')):
                    preview_df = pd.read_excel(io.BytesIO(file_bytes), nrows=5)
                else:
                    st.warning(f"PDF column mapping not supported — will auto-extract")
                    continue

                file_cols = ['(auto-detect)'] + list(preview_df.columns)
                auto_map = ingester.auto_detect_mapping(preview_df.columns.tolist())

                col1, col2 = st.columns(2)
                mapping_key = f"mapping_{uf.name}"
                if mapping_key not in st.session_state:
                    st.session_state[mapping_key] = {}

                for i, req_col in enumerate(REQUIRED_COLS):
                    with (col1 if i % 2 == 0 else col2):
                        default_col = auto_map.get(req_col, '(auto-detect)')
                        idx = file_cols.index(default_col) if default_col in file_cols else 0
                        selected = st.selectbox(f"→ {req_col}", file_cols, index=idx, key=f"{uf.name}_{req_col}")
                        if selected != '(auto-detect)':
                            st.session_state[mapping_key][req_col] = selected

                if auto_map:
                    st.success(f"✓ Auto-detected {len(auto_map)} column(s): {list(auto_map.keys())}")

                with st.expander("Preview (first 5 rows)"):
                    st.dataframe(preview_df, use_container_width=True)

            except Exception as e:
                st.error(f"Cannot preview {uf.name}: {e}")

with tab3:
    st.markdown("#### Process & Ingest")

    if not uploaded_files:
        st.info("👆 Upload files first.")
    else:
        if st.button("▶️ Process & Ingest All Files", type="primary"):
            all_dfs = []
            use_fast_count = db.get_table_counts().get('transactions', 0)

            for uf in uploaded_files:
                if uf.size > config.MAX_FILE_SIZE_BYTES:
                    st.error(f"⏭ Skipping {uf.name} (exceeds {config.MAX_FILE_SIZE_MB}MB / 1 GB)")
                    continue

                st.markdown(f"**Processing `{uf.name}`...**")

                # Large CSV files (> 20 MB): stream directly to disk and chunk-load into SQLite
                if uf.name.lower().endswith('.csv') and uf.size > 20 * 1024 * 1024:
                    import tempfile
                    with st.spinner(f"Streaming large CSV {uf.name} ({uf.size/(1024*1024):.1f} MB) into SQLite..."):
                        with tempfile.NamedTemporaryFile(delete=False, suffix='.csv') as tmp_f:
                            tmp_f.write(uf.getvalue())
                            tmp_csv_path = tmp_f.name
                        try:
                            logs = db.load_csv_dataset(tmp_csv_path, clear_existing=False)
                            st.cache_resource.clear()
                            st.cache_data.clear()
                            for lg in logs:
                                st.success(lg)
                        finally:
                            if os.path.exists(tmp_csv_path):
                                os.remove(tmp_csv_path)
                    continue

                file_bytes = uf.getvalue()
                mapping = st.session_state.get(f"mapping_{uf.name}", None)

                with st.spinner(f"Ingesting {uf.name}..."):
                    if uf.name.endswith('.csv'):
                        df, logs = ingester.ingest_csv_bytes(file_bytes, mapping if mapping else None)
                    elif uf.name.endswith(('.xlsx', '.xls')):
                        df, logs = ingester.ingest_excel_bytes(file_bytes, mapping if mapping else None)
                    elif uf.name.endswith('.pdf'):
                        df, logs = ingester.ingest_pdf_bytes(file_bytes)
                    else:
                        st.warning(f"Unsupported file type: {uf.name}")
                        continue

                # Show logs
                log_html = '<br>'.join([
                    f"<span style='color:{'#3fb950' if '✓' in l else '#d29922' if '⚠' in l else '#f85149'};'>{l}</span>"
                    for l in logs
                ])
                st.markdown(f"<div style='background:#0b1120;border:1px solid #1e293b;border-radius:8px;padding:12px 14px;font-family:\"JetBrains Mono\",monospace;font-size:11px;line-height:1.6;'>{log_html}</div>", unsafe_allow_html=True)

                if not df.empty:
                    existing_tx = db.get_transactions(limit=50000) if use_fast_count > 50000 else db.get_transactions()
                    dupes = ingester.detect_duplicates(df, existing_tx)
                    if not dupes.empty:
                        st.warning(f"⚠ {len(dupes)} duplicate transaction(s) found and skipped")

                    df_new = df[~df['transaction_id'].isin(existing_tx['transaction_id'] if not existing_tx.empty else [])]

                    inserted = 0
                    for _, row in df_new.iterrows():
                        try:
                            record = {
                                'transaction_id': str(row['transaction_id']),
                                'timestamp': pd.Timestamp(row['timestamp']).to_pydatetime(),
                                'sender_account': str(row['sender_account']),
                                'receiver_account': str(row['receiver_account']),
                                'amount': float(row['amount']),
                                'transaction_type': str(row.get('transaction_type', 'UPI')),
                                'payment_reference': str(row.get('payment_reference', '')),
                                'complaint_id': str(row['complaint_id']) if pd.notna(row.get('complaint_id')) else None,
                                'description': str(row.get('description', ''))
                            }
                            db.upsert_transaction(record)
                            inserted += 1
                        except Exception:
                            pass

                    st.success(f"✓ Inserted {inserted} new records from {uf.name}")
                    db.log_investigation("INGEST_FILE", f"Ingested {inserted} records from {uf.name}")
                    all_dfs.append(df)

            if all_dfs:
                combined = pd.concat(all_dfs, ignore_index=True)
                st.markdown("---")
                st.markdown(f"#### Preview — {len(combined)} records processed")
                st.dataframe(combined.head(20), use_container_width=True)

                summary = ingester.get_ingestion_summary(combined)
                sc1, sc2, sc3, sc4 = st.columns(4)
                with sc1: st.metric("Total Rows", summary.get('total', 0))
                with sc2: st.metric("Unique Senders", summary.get('unique_senders', 0))
                with sc3: st.metric("Unique Receivers", summary.get('unique_receivers', 0))
                with sc4: st.metric("Total Amount", f"₹{summary.get('total_amount', 0):,.0f}")
