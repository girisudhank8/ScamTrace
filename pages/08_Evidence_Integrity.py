"""
ScamTrace — Page 8: Evidence Integrity
SHA-256 hashing, chain-of-custody, and verification.
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import streamlit as st
import pandas as pd
from datetime import datetime
import config
from modules.database import DatabaseManager
from modules.evidence import EvidenceManager
from modules import ui

st.set_page_config(page_title="Evidence Integrity — SCAMTRACE", layout="wide", page_icon="🔐")


@st.cache_resource
def get_db():
    db = DatabaseManager()
    db.ensure_default_dataset()
    return db


db = get_db()
em = EvidenceManager(db_manager=db)

ui.init_page(
    db=db,
    module_tag="MODULE 08 · EVIDENCE VAULT",
    title="Evidence Integrity & Chain of Custody",
    subtitle="Immutable raw evidence preservation with SHA-256 cryptographic hashing, verification, and audit logging.",
)

tab_register, tab_registry, tab_verify, tab_custody = st.tabs(
    ["📤 Register Evidence", "📋 Evidence Registry", "✅ Verify Integrity", "🔗 Chain of Custody"])

# ─── Tab 1: Register ───
with tab_register:
    st.markdown("#### Register New Evidence File")
    st.markdown(
        "<small style='color:#8b949e;'>Files are stored with SHA-256 cryptographic hash. "
        "Original files are <b>never modified</b>.</small>", unsafe_allow_html=True)

    up_file = st.file_uploader("Upload file to register as evidence",
                                type=['csv','xlsx','pdf','txt','json'],
                                help=f"Supported: CSV, Excel, PDF, TXT, JSON. Max {config.MAX_FILE_SIZE_MB}MB (1 GB).")

    if up_file:
        file_bytes = up_file.getvalue()
        size_mb = len(file_bytes) / (1024*1024)
        sha_preview = EvidenceManager.compute_sha256_bytes(file_bytes)

        st.markdown(f"""
        <div class="st-panel">
          <div style="color:#94a3b8;font-size:0.72rem;font-weight:700;text-transform:uppercase;letter-spacing:.06em;margin-bottom:8px;">File Cryptographic Fingerprint</div>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;">
            <div><span style="color:#64748b;font-size:0.75rem;">Filename:</span>
                 <span style="color:#f1f5f9;font-size:0.82rem;font-weight:600;margin-left:6px;">{up_file.name}</span></div>
            <div><span style="color:#64748b;font-size:0.75rem;">Size:</span>
                 <span style="color:#f1f5f9;font-size:0.82rem;font-family:'JetBrains Mono',monospace;margin-left:6px;">{size_mb:.3f} MB ({len(file_bytes):,} B)</span></div>
          </div>
          <div style="margin-top:10px;">
            <div style="color:#64748b;font-size:0.74rem;margin-bottom:4px;">SHA-256 Digest:</div>
            <div style="font-family:'JetBrains Mono',monospace;font-size:0.76rem;color:#2dd4bf;background:#0b1120;
                 border:1px solid #1e293b;padding:9px 11px;border-radius:6px;word-break:break-all;">{sha_preview}</div>
          </div>
        </div>""", unsafe_allow_html=True)

        if size_mb > config.MAX_FILE_SIZE_MB:
            st.error(f"File exceeds {config.MAX_FILE_SIZE_MB}MB limit.")
        else:
            if st.button("🔒 Register as Evidence", type="primary"):
                record = em.register_evidence(up_file.name, file_bytes, len(file_bytes))
                st.success(f"✅ Evidence registered: **{record['evidence_id']}**")
                st.markdown(f"""
                <div style="background:#111827;border:1px solid #10b981;border-left:4px solid #10b981;border-radius:8px;padding:14px 16px;margin-top:8px;">
                  <div style="color:#34d399;font-weight:700;margin-bottom:8px;">✓ Evidence Preserved in Immutable Vault</div>
                  <div style="font-size:0.82rem;line-height:1.9;color:#cbd5e1;">
                    <b>Evidence ID:</b> <code>{record['evidence_id']}</code><br>
                    <b>Filename:</b>    {record['filename']}<br>
                    <b>SHA-256:</b>     <span style="font-family:'JetBrains Mono',monospace;font-size:0.74rem;color:#2dd4bf;">{record['sha256_hash']}</span><br>
                    <b>Registered:</b>  {str(record['upload_timestamp'])[:19]} UTC<br>
                    <b>File Size:</b>   {record['file_size']:,} bytes
                  </div>
                </div>""", unsafe_allow_html=True)

    # Hash any text inline
    st.markdown("---")
    st.markdown("#### 🧮 Compute SHA-256 of Text / Data")
    test_text = st.text_area("Enter text to hash", value="ScamTrace evidence integrity demo", height=80)
    if st.button("Compute Hash"):
        h = EvidenceManager.compute_sha256_bytes(test_text.encode('utf-8'))
        st.code(h, language=None)

# ─── Tab 2: Registry ───
with tab_registry:
    st.markdown("#### Registered Evidence Files")
    ev_records = em.get_evidence_records()
    if ev_records:
        df = pd.DataFrame(ev_records)
        # Format for display
        display_df = df.copy()
        if 'sha256_hash' in display_df.columns:
            display_df['sha256_hash'] = display_df['sha256_hash'].apply(
                lambda h: f"{str(h)[:20]}…{str(h)[-8:]}" if len(str(h)) > 28 else str(h))
        if 'upload_timestamp' in display_df.columns:
            display_df['upload_timestamp'] = pd.to_datetime(
                display_df['upload_timestamp'], errors='coerce').dt.strftime('%Y-%m-%d %H:%M')
        if 'file_size' in display_df.columns:
            display_df['file_size'] = display_df['file_size'].apply(
                lambda s: f"{int(s):,} B" if pd.notna(s) else '—')

        keep_cols = [c for c in ['evidence_id','filename','sha256_hash','upload_timestamp',
                                  'file_size','processing_status'] if c in display_df.columns]
        st.dataframe(display_df[keep_cols], use_container_width=True, hide_index=True)

        # Full hashes expandable
        with st.expander("🔍 Full SHA-256 Hashes"):
            for ev in ev_records:
                st.markdown(f"**{ev.get('evidence_id','')} — {ev.get('filename','')}:**")
                st.code(ev.get('sha256_hash',''), language=None)
    else:
        st.info("No evidence files registered yet. Register a file in the first tab.")
        st.markdown("""
        <div class="st-empty-state" style="min-height:200px;padding:28px;">
          <div style="font-size:2rem;margin-bottom:8px;">📂</div>
          <div style="color:#e2e8f0;font-weight:600;">No Evidence Files Registered</div>
          <div style="font-size:0.8rem;color:#94a3b8;margin-top:4px;">Upload files above or register the synthetic dataset below to start the chain of custody.</div>
        </div>""", unsafe_allow_html=True)

    # Auto-register configured dataset
    st.markdown("---")
    st.markdown("#### ⚡ Quick Action: Register Active Dataset as Evidence")
    ds_path = getattr(config, "DEFAULT_DATASET_PATH", "")
    if ds_path and os.path.exists(ds_path):
        ds_name = os.path.basename(ds_path)
        if st.button(f"🔒 Register {ds_name} Hash in Vault", use_container_width=False):
            with st.spinner(f"Computing SHA-256 of {ds_name}..."):
                fhash = EvidenceManager.compute_sha256(ds_path)
                fsize = os.path.getsize(ds_path)
                import uuid as _uuid
                ev_id = f"EVD-{_uuid.uuid4().hex[:8].upper()}"
                rec = {
                    'evidence_id': ev_id,
                    'filename': ds_name,
                    'sha256_hash': fhash,
                    'upload_timestamp': datetime.utcnow(),
                    'file_size': fsize,
                    'processing_status': 'REGISTERED',
                    'original_path': ds_path,
                }
                db.insert_evidence(rec)
                db.log_investigation('EVIDENCE_REGISTERED', f"File: {ds_name}, Hash: {fhash[:16]}..., ID: {ev_id}")
                st.success(f"✓ {ds_name} → {ev_id} | SHA-256: `{fhash}`")
                st.rerun()

# ─── Tab 3: Verify ───
with tab_verify:
    st.markdown("#### Verify Evidence Integrity")
    st.markdown("<small style='color:#8b949e;'>Upload a file and compare its SHA-256 hash against a registered record to confirm it has not been tampered with.</small>", unsafe_allow_html=True)

    ev_records_list = em.get_evidence_records()
    if not ev_records_list:
        st.info("No evidence registered yet. Register files first.")
    else:
        ev_df     = pd.DataFrame(ev_records_list)
        ev_ids    = ev_df['evidence_id'].tolist()
        sel_ev_id = st.selectbox("Select Evidence Record to Verify",
                                  ev_ids,
                                  format_func=lambda x: f"{x} — {ev_df[ev_df['evidence_id']==x]['filename'].values[0]}")

        sel_row = ev_df[ev_df['evidence_id'] == sel_ev_id].iloc[0]
        stored_hash = sel_row['sha256_hash']
        st.markdown(f"**Stored Hash:** `{stored_hash}`")

        verify_file = st.file_uploader("Upload file to verify (should match the registered original)",
                                        key="verify_uploader")
        if verify_file:
            fbytes = verify_file.getvalue()
            if st.button("🔍 Verify Integrity", type="primary"):
                result = em.verify_evidence(sel_ev_id, fbytes, stored_hash)
                if result['verified']:
                    st.markdown(f"""
                    <div style="background:rgba(16,185,129,0.08);border:1px solid rgba(16,185,129,0.45);border-left:4px solid #10b981;border-radius:10px;padding:22px;text-align:center;">
                      <div style="font-size:2rem;">✅</div>
                      <div style="color:#34d399;font-size:1.15rem;font-weight:700;margin-top:6px;">INTEGRITY VERIFIED</div>
                      <div style="color:#cbd5e1;font-size:0.82rem;margin-top:6px;">
                        File digest matches the registered evidence record. No tampering detected.
                      </div>
                      <div style="font-family:'JetBrains Mono',monospace;font-size:0.72rem;color:#94a3b8;margin-top:10px;background:#0b1120;padding:8px;border-radius:6px;word-break:break-all;">
                        {result['computed_hash']}
                      </div>
                    </div>""", unsafe_allow_html=True)
                else:
                    st.markdown(f"""
                    <div style="background:rgba(239,68,68,0.08);border:1px solid rgba(239,68,68,0.45);border-left:4px solid #ef4444;border-radius:10px;padding:22px;text-align:center;">
                      <div style="font-size:2rem;">❌</div>
                      <div style="color:#f87171;font-size:1.15rem;font-weight:700;margin-top:6px;">HASH MISMATCH — POSSIBLE TAMPERING</div>
                      <div style="color:#cbd5e1;font-size:0.82rem;margin-top:6px;">
                        The uploaded file digest does NOT match the registered original.
                      </div>
                      <div style="margin-top:12px;text-align:left;background:#0b1120;padding:10px 12px;border-radius:6px;">
                        <div style="color:#94a3b8;font-size:0.74rem;word-break:break-all;">Stored:   <span style="font-family:'JetBrains Mono',monospace;color:#34d399;">{result['stored_hash']}</span></div>
                        <div style="color:#94a3b8;font-size:0.74rem;margin-top:4px;word-break:break-all;">Computed: <span style="font-family:'JetBrains Mono',monospace;color:#f87171;">{result['computed_hash']}</span></div>
                      </div>
                    </div>""", unsafe_allow_html=True)

# ─── Tab 4: Chain of Custody ───
with tab_custody:
    st.markdown("#### 🔗 Chain of Custody Log")
    st.markdown(
        "<small style='color:#8b949e;'>Complete audit trail of all evidence-related events.</small>",
        unsafe_allow_html=True)

    logs_df = db.get_investigation_logs(limit=100)
    if not logs_df.empty:
        ev_actions = ['EVIDENCE_REGISTERED', 'INTEGRITY_VERIFIED', 'INTEGRITY_FAILED',
                      'LOAD_DEMO_DATA', 'INGEST_FILE']
        custody_logs = logs_df[logs_df['action'].isin(ev_actions)].copy()
        if not custody_logs.empty:
            custody_logs['timestamp'] = pd.to_datetime(custody_logs['timestamp'], errors='coerce').dt.strftime('%Y-%m-%d %H:%M:%S')
            st.dataframe(custody_logs[['timestamp','action','details','user']],
                         use_container_width=True, hide_index=True,
                         column_config={
                             'timestamp': 'Timestamp (UTC)',
                             'action': 'Action',
                             'details': 'Details',
                             'user': 'User',
                         })
        else:
            st.info("No custody events recorded yet.")
    else:
        st.info("No logs found.")

    # Disclaimer box
    st.markdown("---")
    st.info(
        "🔐 **Evidence Integrity Guarantee:** Original files are stored unchanged in the "
        "`uploads/` directory. SHA-256 hashes are computed at registration time and preserved "
        "in the database. Any subsequent modification of a file will produce a different hash, "
        "detectable via the Verify tab.\n\n"
        "**This system is for demonstration purposes only and uses synthetic data.**"
    )

    # SHA-256 education
    with st.expander("📚 What is SHA-256?"):
        st.markdown("""
**SHA-256 (Secure Hash Algorithm 256-bit)** is a one-way cryptographic hash function that:

- Produces a fixed 64-character hexadecimal string from any input
- Is **deterministic**: the same file always produces the same hash
- Is **collision-resistant**: two different files are astronomically unlikely to share a hash
- Is **tamper-evident**: even a single byte change produces a completely different hash

**How ScamTrace uses it:**
1. When a file is uploaded, its SHA-256 hash is computed and stored in the database
2. The original file is preserved unchanged in `uploads/`
3. At any future point, the file can be re-hashed and compared to the stored value
4. A match confirms the file is identical to the registered original (**integrity verified**)
5. A mismatch signals that the file has been altered (**potential evidence tampering**)

This provides a basic **digital chain of custody** for forensic evidence management.
        """)
