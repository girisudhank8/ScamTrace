"""
ScamTrace Forensic Reports Module - ReportLab PDF generation, Network Graph Snapshots & Section 102 CrPC Freeze Orders
"""
import io
import logging
from datetime import datetime
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)

DISCLAIMER = "SYNTHETIC DATA — FOR DEMONSTRATION PURPOSES ONLY. NOT REAL FINANCIAL RECORDS."
RISK_DISCLAIMER = (
    "Risk scores are heuristic behavioral indicators ONLY. "
    "They are NOT evidence of criminality and require human investigation."
)

STANDARD_BANK_IFSC = {
    'sbi': 'SBIN0001428',
    'state bank': 'SBIN0001428',
    'hdfc': 'HDFC0000456',
    'icici': 'ICIC0000892',
    'axis': 'UTIB0000341',
    'kotak': 'KKBK0000215',
    'pnb': 'PUNB0000123',
    'punjab national': 'PUNB0000123',
    'yes bank': 'YESB0000045',
    'yes': 'YESB0000045',
    'paytm': 'PYTM0123456',
    'phonepe': 'YESB0PMS001',
    'gpay': 'UTIB0000999',
}


def get_account_ifsc(bank_name: str, account_id: str = "") -> str:
    """
    Returns a standard Indian IFSC code for a bank name.
    Deterministic format: 4-letter bank code + '0' + 6-digit branch identifier.
    """
    if not bank_name:
        return "SCAM0001001"
    b_lower = str(bank_name).lower()
    for b, code in STANDARD_BANK_IFSC.items():
        if b in b_lower:
            return code
    clean_bank = "".join(c for c in str(bank_name).upper() if c.isalnum())[:4].ljust(4, 'X')
    return f"{clean_bank}0001234"



def generate_graph_snapshot(money_trails: List[Dict], max_nodes: int = 35) -> Optional[bytes]:
    """
    Renders a high-resolution visual snapshot of the traced transaction subgraph
    using NetworkX and Matplotlib, returning PNG image bytes suitable for embedding in PDF.
    """
    if not money_trails:
        return None

    try:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        import matplotlib.patches as mpatches
        import networkx as nx

        G = nx.DiGraph()
        edge_labels = {}

        for trail in money_trails:
            edges = trail.get('edges', [])
            if edges:
                for e in edges:
                    u = str(e.get('from', ''))
                    v = str(e.get('to', ''))
                    amt = float(e.get('amount', 0))
                    if u and v:
                        if G.has_edge(u, v):
                            G[u][v]['amount'] += amt
                        else:
                            G.add_edge(u, v, amount=amt)
                        amt_formatted = f"₹{amt:,.0f}" if amt < 100000 else f"₹{amt/100000:.1f}L"
                        edge_labels[(u, v)] = amt_formatted
            else:
                path = trail.get('path', [])
                for i in range(len(path) - 1):
                    u, v = str(path[i]), str(path[i+1])
                    if u and v:
                        G.add_edge(u, v, amount=0)

        if G.number_of_nodes() == 0:
            return None

        # Determine node styles
        node_colors = []
        node_sizes = []
        for n in G.nodes():
            if n.startswith('ACC_V') or n.startswith('V'):
                node_colors.append('#2ea8a5')  # Victim Teal
                node_sizes.append(1800)
            elif n.startswith('ACC_M') or n.startswith('M'):
                node_colors.append('#f85149')  # Mule Red
                node_sizes.append(2200)
            elif n.startswith('ACC_L') or n.startswith('L'):
                node_colors.append('#3fb950')  # Destination / Legitimate Green
                node_sizes.append(1600)
            else:
                node_colors.append('#1f6feb')  # Neutral Blue
                node_sizes.append(1600)

        fig, ax = plt.subplots(figsize=(10, 5), dpi=300)
        fig.patch.set_facecolor('#ffffff')
        ax.set_facecolor('#ffffff')

        # Layout selection
        try:
            if nx.is_directed_acyclic_graph(G):
                pos = nx.kamada_kawai_layout(G)
            else:
                pos = nx.spring_layout(G, k=1.8, seed=42)
        except Exception:
            pos = nx.spring_layout(G, seed=42)

        # Draw nodes
        nx.draw_networkx_nodes(
            G, pos, ax=ax,
            node_color=node_colors,
            node_size=node_sizes,
            edgecolors='#21262d',
            linewidths=1.5
        )

        # Draw labels
        labels = {n: n for n in G.nodes()}
        nx.draw_networkx_labels(
            G, pos, labels=labels, ax=ax,
            font_size=7.5, font_weight='bold', font_color='#ffffff'
        )

        # Draw edges with arrows
        nx.draw_networkx_edges(
            G, pos, ax=ax,
            edge_color='#6e7681',
            arrows=True,
            arrowsize=14,
            arrowstyle='-|>',
            node_size=node_sizes,
            connectionstyle='arc3,rad=0.08',
            width=1.5
        )

        # Draw edge amount labels
        if edge_labels:
            nx.draw_networkx_edge_labels(
                G, pos, edge_labels=edge_labels, ax=ax,
                font_size=6, font_color='#0d1117',
                bbox=dict(boxstyle='round,pad=0.2', facecolor='#ffffff', edgecolor='#d0d7de', alpha=0.9)
            )

        # Legend
        legend_patches = [
            mpatches.Patch(color='#2ea8a5', label='Victim Account (Origin)'),
            mpatches.Patch(color='#f85149', label='Suspected Mule (Intermediary)'),
            mpatches.Patch(color='#3fb950', label='Destination / Beneficiary (Cash-out)')
        ]
        ax.legend(handles=legend_patches, loc='upper center', bbox_to_anchor=(0.5, -0.05),
                  ncol=3, frameon=True, fontsize=8, facecolor='#f6f8fa', edgecolor='#d0d7de')

        ax.set_title("Money Trail Topology (Traced Transaction Subgraph)", fontsize=11, fontweight='bold', color='#1f6feb', pad=12)
        ax.axis('off')
        plt.tight_layout()

        buf = io.BytesIO()
        plt.savefig(buf, format='png', dpi=300, bbox_inches='tight', facecolor=fig.get_facecolor())
        plt.close(fig)
        buf.seek(0)
        return buf.getvalue()

    except Exception as e:
        logger.error(f"Error generating graph snapshot: {e}")
        return None


def generate_pdf_report(case_data: dict) -> bytes:
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import cm
        from reportlab.lib.colors import HexColor, black, white
        from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table,
                                         TableStyle, PageBreak, HRFlowable, Image as RLImage)
        from reportlab.lib.enums import TA_CENTER, TA_LEFT

        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=A4,
            rightMargin=2*cm, leftMargin=2*cm, topMargin=2.5*cm, bottomMargin=2.5*cm)

        BLUE = HexColor('#1f6feb')
        TEAL = HexColor('#2ea8a5')
        RED = HexColor('#f85149')
        ORANGE = HexColor('#d29922')
        BORDER = HexColor('#21262d')
        SECONDARY = HexColor('#8b949e')
        LIGHT_ROW = HexColor('#f8f9fa')

        styles = getSampleStyleSheet()
        title_st = ParagraphStyle('T', parent=styles['Title'], fontSize=24, textColor=BLUE, alignment=TA_CENTER, spaceAfter=4)
        sub_st = ParagraphStyle('S', parent=styles['Normal'], fontSize=11, textColor=SECONDARY, alignment=TA_CENTER, spaceAfter=16)
        h1_st = ParagraphStyle('H1', parent=styles['Heading1'], fontSize=13, textColor=BLUE, spaceBefore=14, spaceAfter=6)
        body_st = ParagraphStyle('B', parent=styles['Normal'], fontSize=9, spaceAfter=4)
        disc_st = ParagraphStyle('D', parent=styles['Normal'], fontSize=7, textColor=ORANGE, alignment=TA_CENTER)
        mono_st = ParagraphStyle('M', parent=styles['Code'], fontSize=7, fontName='Courier')

        story = []
        case_id = case_data.get('case_id', 'CASE-UNKNOWN')
        investigator = case_data.get('investigator', 'System')
        report_date = case_data.get('date', datetime.now().strftime('%Y-%m-%d %H:%M:%S'))

        # Cover
        story += [Spacer(1, 2*cm), Paragraph("SCAMTRACE", title_st),
                  Paragraph("Financial Crime Intelligence & Investigation Platform", sub_st),
                  HRFlowable(width="100%", thickness=2, color=BLUE), Spacer(1, 0.4*cm),
                  Paragraph("FORENSIC INVESTIGATION REPORT",
                      ParagraphStyle('RT', parent=styles['Heading1'], fontSize=16, alignment=TA_CENTER)), Spacer(1, 0.8*cm)]

        ci_data = [['Case ID', case_id], ['Investigator', investigator],
                   ['Report Date', report_date], ['Classification', 'SYNTHETIC DEMONSTRATION']]
        ci_tbl = Table(ci_data, colWidths=[4*cm, 13*cm])
        ci_tbl.setStyle(TableStyle([
            ('FONTNAME', (0,0), (0,-1), 'Helvetica-Bold'), ('TEXTCOLOR', (0,0), (0,-1), BLUE),
            ('FONTSIZE', (0,0), (-1,-1), 9), ('BOTTOMPADDING', (0,0), (-1,-1), 5),
        ]))
        story += [ci_tbl, Spacer(1, 0.8*cm), HRFlowable(width="100%", thickness=1, color=BORDER),
                  Spacer(1, 0.3*cm), Paragraph(DISCLAIMER, disc_st), PageBreak()]

        # 1. Evidence Inventory
        story.append(Paragraph("1. Evidence Inventory", h1_st))
        ev = case_data.get('evidence_hashes', [])
        if ev:
            ev_data = [['Evidence ID', 'Filename', 'SHA-256 (truncated)', 'Upload Time', 'Size']]
            for e in ev:
                h = str(e.get('sha256_hash', ''))
                ev_data.append([str(e.get('evidence_id', '')), str(e.get('filename', '')),
                                 h[:24]+'...' if len(h) > 24 else h,
                                 str(e.get('upload_timestamp', ''))[:19],
                                 f"{e.get('file_size', 0):,} B"])
            ev_tbl = Table(ev_data, colWidths=[2.5*cm, 4*cm, 5*cm, 3.5*cm, 2*cm])
            ev_tbl.setStyle(TableStyle([
                ('BACKGROUND', (0,0), (-1,0), BLUE), ('TEXTCOLOR', (0,0), (-1,0), white),
                ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'), ('FONTSIZE', (0,0), (-1,-1), 7),
                ('GRID', (0,0), (-1,-1), 0.3, BORDER), ('ROWBACKGROUNDS', (0,1), (-1,-1), [white, LIGHT_ROW]),
                ('TOPPADDING', (0,0), (-1,-1), 3), ('BOTTOMPADDING', (0,0), (-1,-1), 3),
            ]))
            story.append(ev_tbl)
        else:
            story.append(Paragraph("No evidence files registered for this case.", body_st))
        story.append(Spacer(1, 0.4*cm))

        # 2. Transaction Summary
        story.append(Paragraph("2. Transaction Summary", h1_st))
        tx = case_data.get('transactions_summary', {})
        if tx:
            sum_data = [['Metric', 'Value'],
                        ['Total Transactions', str(tx.get('total', 0))],
                        ['Total Amount', f"₹{float(tx.get('total_amount', 0)):,.2f}"],
                        ['Date Range', f"{tx.get('date_from', 'N/A')} to {tx.get('date_to', 'N/A')}"],
                        ['Flagged Transactions', str(tx.get('flagged', 0))],
                        ['Unique Accounts', str(tx.get('unique_accounts', 0))]]
            sum_tbl = Table(sum_data, colWidths=[8*cm, 9*cm])
            sum_tbl.setStyle(TableStyle([
                ('BACKGROUND', (0,0), (-1,0), TEAL), ('TEXTCOLOR', (0,0), (-1,0), white),
                ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'), ('FONTNAME', (0,0), (0,-1), 'Helvetica-Bold'),
                ('FONTSIZE', (0,0), (-1,-1), 9), ('GRID', (0,0), (-1,-1), 0.3, BORDER),
                ('ROWBACKGROUNDS', (0,1), (-1,-1), [white, LIGHT_ROW]),
                ('TOPPADDING', (0,0), (-1,-1), 4), ('BOTTOMPADDING', (0,0), (-1,-1), 4),
            ]))
            story.append(sum_tbl)
        story.append(Spacer(1, 0.4*cm))

        # 3. Suspicious Accounts
        story.append(Paragraph("3. Suspicious Accounts", h1_st))
        sus = case_data.get('suspicious_accounts', [])
        if sus:
            sa_data = [['Account ID', 'Holder', 'Risk Score', 'Level', 'Primary Factor']]
            for a in sus[:20]:
                cf = str(a.get('contributing_factors', ''))
                sa_data.append([str(a.get('account_id', '')), str(a.get('account_holder', ''))[:18],
                                 str(a.get('risk_score', 0)), str(a.get('risk_level', '')),
                                 cf[:55]+'...' if len(cf) > 55 else cf])
            sa_tbl = Table(sa_data, colWidths=[3*cm, 3.5*cm, 2*cm, 2*cm, 6.5*cm])
            sa_tbl.setStyle(TableStyle([
                ('BACKGROUND', (0,0), (-1,0), RED), ('TEXTCOLOR', (0,0), (-1,0), white),
                ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'), ('FONTSIZE', (0,0), (-1,-1), 7),
                ('GRID', (0,0), (-1,-1), 0.3, BORDER), ('ROWBACKGROUNDS', (0,1), (-1,-1), [white, LIGHT_ROW]),
                ('TOPPADDING', (0,0), (-1,-1), 3), ('BOTTOMPADDING', (0,0), (-1,-1), 3),
            ]))
            story.append(sa_tbl)
        else:
            story.append(Paragraph("No suspicious accounts identified.", body_st))
        story.append(Spacer(1, 0.4*cm))

        # 4. Money Trail Topology & Analysis
        story.append(Paragraph("4. Money Trail Topology & Analysis", h1_st))
        trails = case_data.get('money_trails', [])

        # Embed Network Graph Snapshot
        graph_img = case_data.get('graph_image')
        if not graph_img and trails:
            graph_img = generate_graph_snapshot(trails)

        if graph_img:
            story.append(Paragraph("<b>Money Trail Network Topology (Traced Subgraph):</b>", body_st))
            story.append(Spacer(1, 0.15*cm))
            story.append(RLImage(io.BytesIO(graph_img), width=16*cm, height=8*cm))
            story.append(Spacer(1, 0.3*cm))

        if trails:
            for i, trail in enumerate(trails[:5]):
                path_str = ' → '.join(trail.get('path', []))
                story.append(Paragraph(f"<b>Trail {i+1}:</b> {path_str}", body_st))
                edges = trail.get('edges', [])
                if edges:
                    ed = [['From', 'To', 'Amount (₹)', 'Timestamp']]
                    for e in edges:
                        ed.append([str(e.get('from', '')), str(e.get('to', '')),
                                   f"{float(e.get('amount', 0)):,.2f}", str(e.get('timestamp', ''))[:19]])
                    et = Table(ed, colWidths=[4*cm, 4*cm, 3.5*cm, 5.5*cm])
                    et.setStyle(TableStyle([
                        ('BACKGROUND', (0,0), (-1,0), ORANGE), ('TEXTCOLOR', (0,0), (-1,0), white),
                        ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'), ('FONTSIZE', (0,0), (-1,-1), 7),
                        ('GRID', (0,0), (-1,-1), 0.3, BORDER), ('TOPPADDING', (0,0), (-1,-1), 2),
                    ]))
                    story.append(et)
                story.append(Spacer(1, 0.2*cm))
        else:
            story.append(Paragraph("No money trails traced.", body_st))
        story.append(Spacer(1, 0.4*cm))

        # 5. Risk Explanations
        story.append(Paragraph("5. Risk Score Explanations", h1_st))
        for acc in case_data.get('risk_explanations', [])[:10]:
            story.append(Paragraph(
                f"<b>{acc.get('account_id', '')} — {acc.get('account_holder', '')}</b>: "
                f"Score {acc.get('risk_score', 0)}/100 ({acc.get('risk_level', '')})", body_st))
            for f in str(acc.get('contributing_factors', '')).split(';'):
                if f.strip():
                    story.append(Paragraph(f"  • {f.strip()}",
                        ParagraphStyle('F', parent=body_st, leftIndent=15, fontSize=8)))
            story.append(Spacer(1, 0.15*cm))
        story.append(Paragraph(f"<i>{RISK_DISCLAIMER}</i>",
            ParagraphStyle('RD', parent=body_st, fontSize=7, textColor=ORANGE)))
        story.append(Spacer(1, 0.4*cm))

        # 6. Processing Logs
        story.append(Paragraph("6. Processing Logs", h1_st))
        logs = case_data.get('processing_logs', [])
        if logs:
            log_text = '<br/>'.join(str(l) for l in logs[-20:])
            story.append(Paragraph(log_text, ParagraphStyle('L', parent=mono_st, fontSize=7)))
        story.append(Spacer(1, 0.4*cm))

        # Footer
        story += [HRFlowable(width="100%", thickness=1, color=BORDER), Spacer(1, 0.2*cm),
                  Paragraph(DISCLAIMER, disc_st),
                  Paragraph(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | ScamTrace v1.0.0 | Case: {case_id}",
                      ParagraphStyle('Ft', parent=styles['Normal'], fontSize=6, textColor=SECONDARY, alignment=TA_CENTER))]

        doc.build(story)
        pdf = buffer.getvalue()
        buffer.close()
        return pdf

    except ImportError as e:
        logger.error(f"ReportLab not available: {e}")
        content = (f"SCAMTRACE FORENSIC REPORT\n{'='*50}\n"
                   f"Case: {case_data.get('case_id', 'N/A')}\n"
                   f"NOTE: Install reportlab for PDF output: pip install reportlab\n"
                   f"{DISCLAIMER}\n")
        return content.encode('utf-8')
    except Exception as e:
        logger.error(f"PDF error: {e}")
        raise


def build_freeze_order_data(account_id: str, db, case_id: str = "CASE-CYBER-2024",
                            investigator: str = "Cyber Crime Unit Investigator") -> dict:
    """
    Extracts and auto-populates legal account freeze notice data for a target mule account.
    """
    import pandas as pd
    if hasattr(db, "get_accounts_by_ids"):
        acc_df = db.get_accounts_by_ids([account_id])
    else:
        acc_df = db.get_accounts()

    try:
        tx_df = db.get_transactions(filters={"account_id": account_id})
    except TypeError:
        tx_df = db.get_transactions()
    cmp_df = db.get_complaints()

    acc_row = acc_df[acc_df['account_id'] == account_id] if not acc_df.empty else pd.DataFrame()
    if not acc_row.empty:
        r = acc_row.iloc[0]
        account_holder = str(r.get('account_holder', account_id))
        bank_name = str(r.get('bank_name', 'State Bank of India'))
        account_type = str(r.get('account_type', 'SAVINGS'))
        upi_id = str(r.get('upi_id', ''))
        phone_number = str(r.get('phone_number', ''))
        state = str(r.get('state', 'India'))
    else:
        account_holder = account_id
        bank_name = 'State Bank of India'
        account_type = 'SAVINGS'
        upi_id = ''
        phone_number = ''
        state = 'India'

    ifsc = get_account_ifsc(bank_name, account_id)

    # Inflow transactions
    inflows = tx_df[tx_df['receiver_account'] == account_id] if not tx_df.empty else pd.DataFrame()
    total_inflow = float(inflows['amount'].sum()) if not inflows.empty else 0.0

    utrs = []
    tx_records = []
    linked_complaints = set()

    if not inflows.empty:
        for _, tx in inflows.iterrows():
            cid = tx.get('complaint_id')
            if pd.notna(cid) and str(cid).strip() and str(cid) != 'None':
                linked_complaints.add(str(cid).strip())
            ref = str(tx.get('payment_reference', ''))
            tx_id = str(tx.get('transaction_id', ''))
            utr_display = ref if ref and ref != 'None' else tx_id
            utrs.append(utr_display)
            tx_records.append({
                'transaction_id': tx_id,
                'utr': utr_display,
                'sender': str(tx.get('sender_account', '')),
                'amount': float(tx.get('amount', 0)),
                'timestamp': str(tx.get('timestamp', ''))[:19],
                'complaint_id': str(cid) if pd.notna(cid) and str(cid) != 'None' else ''
            })

    if not linked_complaints and not cmp_df.empty:
        for _, c in cmp_df.iterrows():
            if str(c.get('originating_account')) == account_id or account_id in str(c.get('description', '')):
                linked_complaints.add(str(c['complaint_id']))
        if not linked_complaints:
            linked_complaints.update(cmp_df['complaint_id'].tolist()[:2])

    complaint_str = ', '.join(sorted(linked_complaints)) if linked_complaints else 'NCRP-FRAUD-2024'

    notice_ref = f"CRIME/CCPS/SEC102/2024/{account_id}"
    notice_date = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

    return {
        'notice_ref': notice_ref,
        'notice_date': notice_date,
        'case_id': case_id,
        'investigator': investigator,
        'account_id': account_id,
        'account_holder': account_holder,
        'bank_name': bank_name,
        'ifsc': ifsc,
        'account_type': account_type,
        'upi_id': upi_id,
        'phone_number': phone_number,
        'state': state,
        'total_illicit_inflow': total_inflow,
        'transaction_utrs': utrs,
        'transactions': tx_records,
        'linked_complaints': complaint_str,
    }


def generate_freeze_order_text(notice_data: dict) -> str:
    """
    Generates a pre-formatted legal debit-freeze requisition notice under
    Section 102 & Section 91 Cr.P.C. (and BNSS 2023 equivalent).
    """
    account_id = notice_data.get('account_id', 'UNKNOWN')
    account_holder = notice_data.get('account_holder', 'UNKNOWN')
    bank_name = notice_data.get('bank_name', 'Bank')
    ifsc = notice_data.get('ifsc', 'SBIN0001428')
    account_type = notice_data.get('account_type', 'SAVINGS')
    upi_id = notice_data.get('upi_id', 'N/A')
    phone_number = notice_data.get('phone_number', 'N/A')
    total_inflow = notice_data.get('total_illicit_inflow', 0.0)
    linked_cmps = notice_data.get('linked_complaints', 'N/A')
    notice_ref = notice_data.get('notice_ref', f'CCPS/SEC102/2024/{account_id}')
    notice_date = notice_data.get('notice_date', datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
    investigator = notice_data.get('investigator', 'Cyber Crime Unit Investigator')
    case_id = notice_data.get('case_id', 'CASE-CYBER-2024')

    tx_table_lines = []
    tx_table_lines.append(f"{'TX ID':<15} {'UTR / PAYMENT REF':<26} {'SENDER':<12} {'AMOUNT (INR)':<14} {'TIMESTAMP':<19}")
    tx_table_lines.append("-" * 90)
    for t in notice_data.get('transactions', [])[:10]:
        tx_table_lines.append(
            f"{t.get('transaction_id',''):<15} {t.get('utr',''):<26} {t.get('sender',''):<12} "
            f"₹{t.get('amount', 0):>10,.2f}   {t.get('timestamp',''):<19}"
        )
    if not notice_data.get('transactions'):
        tx_table_lines.append("No direct incoming transaction records located.")
    tx_table_str = "\n".join(tx_table_lines)

    text = f"""================================================================================
OFFICE OF THE INVESTIGATING OFFICER
CYBER CRIME POLICE STATION, FINANCIAL FRAUD & ANTI-MULE INVESTIGATION CELL
STATE CYBER CRIME INVESTIGATION DIVISION
================================================================================

STATUTORY REQUISITION NOTICE UNDER SECTION 102 OF CODE OF CRIMINAL PROCEDURE (Cr.P.C.), 1973
r/w SECTION 91 Cr.P.C. & SECTION 106 / 94 OF BHARATIYA NAGARIK SURAKSHA SANHITA (BNSS), 2023

NOTICE REFERENCE : {notice_ref}
DATE & TIME      : {notice_date}
PRIORITY         : URGENT / COURT COMPLIANCE / STATUTORY ORDER
CASE REF / FIR   : {case_id}
LINKED COMPLAINTS: {linked_cmps}

TO:
The Chief Nodal Officer / Law Enforcement Liaison Officer,
{bank_name},
Operations & Compliance Division, Head Office / Regional Hub.

SUBJECT: STATUTORY REQUISITION FOR IMMEDIATE TOTAL DEBIT FREEZE & LIEN MARKING ON ACCOUNT NO: {account_id}
         AND PRESERVATION / SUBMISSION OF COMPLETE KYC & AUDIT RECORDS UNDER SECTION 91 Cr.P.C.

Sir / Madam,

1. WHEREAS, a criminal investigation is being conducted by this Cyber Crime Unit regarding an organized financial fraud and money mule laundering syndicate, initiated pursuant to victim complaints registered under: {linked_cmps}.

2. AND WHEREAS, digital forensic transaction analysis reconstructed via the ScamTrace platform establishes that proceeds of financial crime totaling INR {total_inflow:,.2f} have been illicitly routed into the target mule account maintained with your bank as per the particulars below:

--------------------------------------------------------------------------------
TARGET MULE ACCOUNT PARTICULARS
--------------------------------------------------------------------------------
  • Target Account Number  : {account_id}
  • Account Holder Name    : {account_holder}
  • Bank Name              : {bank_name}
  • IFSC Code              : {ifsc}
  • Account Type           : {account_type}
  • Linked Phone Number    : {phone_number}
  • Linked UPI ID          : {upi_id}
  • Total Illicit Inflow   : INR {total_inflow:,.2f}
  • Linked Cyber Complaints: {linked_cmps}
--------------------------------------------------------------------------------

3. SCHEDULE OF TAINTED TRANSACTIONS / UTRS:
{tx_table_str}

4. STATUTORY MANDATES & DIRECTIVES (SECTION 102 & 91 Cr.P.C.):
By virtue of statutory powers conferred under Section 102 Cr.P.C. (Section 106 BNSS 2023), you are hereby directed to immediately execute the following actions:

  (a) IMMEDIATE TOTAL DEBIT FREEZE: Stop all debit facilities on Account No: {account_id} with immediate effect, including Internet Banking, UPI, ATM withdrawals, Debit Card transactions, POS, NEFT/RTGS, and branch debits.
  (b) LIEN MARKING: Mark an immediate lien of INR {total_inflow:,.2f} (or the current available balance, whichever is higher) to secure the stolen funds for court restitution.
  (c) DOCUMENT PRODUCTION UNDER SECTION 91 Cr.P.C.: Furnish within 24 hours certified copies (with Certificate under Section 65B Indian Evidence Act, 1872) of:
      (i)   Complete Account Opening Form (AOF), KYC documentation (Aadhaar, PAN, photograph).
      (ii)  Full account statement from account inception to date with detailed IP logs, MAC addresses, and IMEI numbers used for banking logins.
      (iii) Downstream transfer particulars if any funds have been forwarded.
  (d) COMPLIANCE SLA: A formal written confirmation of debit freeze MUST be transmitted to the undersigned Investigating Officer via official email within TWO (2) HOURS of receipt of this notice.

5. PENAL PROVISIONS FOR NON-COMPLIANCE:
Failure to promptly comply with this lawful order shall invite prosecution under Section 175 (omission to produce document to public servant), Section 188 (disobedience to order duly promulgated by public servant), and Section 201 (causing disappearance of evidence) of the Indian Penal Code, 1860, along with relevant sections of the Information Technology Act, 2000.

GIVEN UNDER MY HAND AND SEAL OF OFFICE.

________________________________________
({investigator.upper()})
Investigating Officer / Inspector of Police
Cyber Crime Police Station
Official Email: nodal.cybercrime@police.gov.in
Case Docket: {case_id}

[DISCLAIMER: {DISCLAIMER}]
================================================================================
"""
    return text.strip()


def generate_freeze_order_pdf(notice_data: dict) -> bytes:
    """
    Generates a formal, court-admissible legal debit-freeze order PDF under Section 102/91 CrPC.
    """
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import cm
        from reportlab.lib.colors import HexColor, black, white
        from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table,
                                         TableStyle, PageBreak, HRFlowable)
        from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT, TA_JUSTIFY

        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=A4,
            rightMargin=1.8*cm, leftMargin=1.8*cm, topMargin=1.8*cm, bottomMargin=1.8*cm)

        NAVY = HexColor('#0f2b48')
        RED = HexColor('#c53030')
        BORDER = HexColor('#2d3748')
        SECONDARY = HexColor('#4a5568')
        LIGHT_BG = HexColor('#edf2f7')

        styles = getSampleStyleSheet()
        header_st = ParagraphStyle('H', parent=styles['Normal'], fontSize=11, fontName='Helvetica-Bold', textColor=NAVY, alignment=TA_CENTER, leading=14)
        subhead_st = ParagraphStyle('SH', parent=styles['Normal'], fontSize=8.5, textColor=SECONDARY, alignment=TA_CENTER, leading=11, spaceAfter=8)
        title_st = ParagraphStyle('T', parent=styles['Heading1'], fontSize=12, fontName='Helvetica-Bold', textColor=RED, alignment=TA_CENTER, leading=15, spaceAfter=4)
        body_st = ParagraphStyle('B', parent=styles['Normal'], fontSize=8.5, textColor=black, leading=12, alignment=TA_JUSTIFY, spaceAfter=4)
        bold_st = ParagraphStyle('BB', parent=styles['Normal'], fontSize=8.5, fontName='Helvetica-Bold', textColor=black, leading=12)
        disc_st = ParagraphStyle('D', parent=styles['Normal'], fontSize=6.5, textColor=SECONDARY, alignment=TA_CENTER)

        story = []

        # Police Header
        story.append(Paragraph("CYBER CRIME POLICE STATION — FINANCIAL CRIME UNIT", header_st))
        story.append(Paragraph("ECONOMIC OFFENCES WING | STATE CYBER INVESTIGATION CELL", subhead_st))
        story.append(HRFlowable(width="100%", thickness=1.5, color=NAVY))
        story.append(Spacer(1, 0.2*cm))

        story.append(Paragraph("STATUTORY REQUISITION NOTICE FOR IMMEDIATE DEBIT FREEZE", title_st))
        story.append(Paragraph(
            "UNDER SECTION 102 & SECTION 91 OF CODE OF CRIMINAL PROCEDURE (Cr.P.C.), 1973<br/>"
            "r/w SECTION 106 & 94 OF BHARATIYA NAGARIK SURAKSHA SANHITA (BNSS), 2023",
            ParagraphStyle('SubT', parent=styles['Normal'], fontSize=8, fontName='Helvetica-Bold', textColor=NAVY, alignment=TA_CENTER, leading=10, spaceAfter=8)
        ))

        # Meta Table
        account_id = str(notice_data.get('account_id', 'UNKNOWN'))
        bank_name = str(notice_data.get('bank_name', 'Bank'))
        ifsc = str(notice_data.get('ifsc', 'SBIN0001428'))
        investigator = str(notice_data.get('investigator', 'Investigating Officer'))
        case_id = str(notice_data.get('case_id', 'CASE-CYBER-2024'))
        notice_ref = str(notice_data.get('notice_ref', f'CCPS/SEC102/2024/{account_id}'))
        notice_date = str(notice_data.get('notice_date', datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
        linked_cmps = str(notice_data.get('linked_complaints', 'CMP001'))
        total_inflow = float(notice_data.get('total_illicit_inflow', 0.0))

        meta_data = [
            ['Notice Reference:', notice_ref, 'Date of Issue:', notice_date[:19]],
            ['Case Reference:', case_id, 'Linked FIR/Complaints:', linked_cmps],
            ['Priority Level:', 'URGENT — WITHIN 2 HOURS', 'Investigating Officer:', investigator]
        ]
        meta_tbl = Table(meta_data, colWidths=[3.2*cm, 5.5*cm, 3.8*cm, 4.9*cm])
        meta_tbl.setStyle(TableStyle([
            ('FONTNAME', (0,0), (-1,-1), 'Helvetica'),
            ('FONTNAME', (0,0), (0,-1), 'Helvetica-Bold'),
            ('FONTNAME', (2,0), (2,-1), 'Helvetica-Bold'),
            ('FONTSIZE', (0,0), (-1,-1), 7.5),
            ('TEXTCOLOR', (0,0), (0,-1), NAVY),
            ('TEXTCOLOR', (2,0), (2,-1), NAVY),
            ('BOTTOMPADDING', (0,0), (-1,-1), 2),
            ('TOPPADDING', (0,0), (-1,-1), 2),
            ('LINEBELOW', (0,-1), (-1,-1), 0.5, BORDER),
        ]))
        story.append(meta_tbl)
        story.append(Spacer(1, 0.25*cm))

        # Addressee
        story.append(Paragraph(
            f"<b>TO:</b><br/>"
            f"The Chief Nodal Officer / Law Enforcement Liaison Officer,<br/>"
            f"<b>{bank_name}</b>, Operations & Legal Compliance Division.<br/>"
            f"<b>SUBJECT: REQUISITION FOR IMMEDIATE TOTAL DEBIT-FREEZE & LIEN MARKING ON ACCOUNT {account_id}</b>",
            bold_st
        ))
        story.append(Spacer(1, 0.2*cm))

        # Target Mule Table
        story.append(Paragraph("<b>1. Target Mule Account Particulars:</b>", bold_st))
        target_data = [
            ['Account Number / ID', account_id, 'Bank Name', bank_name],
            ['Account Holder Name', str(notice_data.get('account_holder', '')), 'IFSC Code', ifsc],
            ['Account Type', str(notice_data.get('account_type', 'SAVINGS')), 'Jurisdiction State', str(notice_data.get('state', 'India'))],
            ['Registered Phone', str(notice_data.get('phone_number', 'N/A')), 'Registered UPI ID', str(notice_data.get('upi_id', 'N/A'))],
            ['Total Illicit Inflow Traced', f"INR {total_inflow:,.2f}", 'Status', 'SUSPECTED MONEY MULE']
        ]
        tgt_tbl = Table(target_data, colWidths=[4*cm, 5*cm, 3.5*cm, 4.9*cm])
        tgt_tbl.setStyle(TableStyle([
            ('BACKGROUND', (0,0), (-1,-1), LIGHT_BG),
            ('FONTNAME', (0,0), (0,-1), 'Helvetica-Bold'),
            ('FONTNAME', (2,0), (2,-1), 'Helvetica-Bold'),
            ('FONTSIZE', (0,0), (-1,-1), 7.5),
            ('GRID', (0,0), (-1,-1), 0.3, BORDER),
            ('TEXTCOLOR', (0,4), (1,4), RED),
            ('FONTNAME', (0,4), (1,4), 'Helvetica-Bold'),
            ('BOTTOMPADDING', (0,0), (-1,-1), 2.5),
            ('TOPPADDING', (0,0), (-1,-1), 2.5),
        ]))
        story.append(tgt_tbl)
        story.append(Spacer(1, 0.25*cm))

        # Transactions
        txs = notice_data.get('transactions', [])
        if txs:
            story.append(Paragraph("<b>2. Schedule of Tainted Fraudulent Credits (UTRs / Transaction References):</b>", bold_st))
            tx_data = [['Transaction ID', 'Payment Ref / UTR', 'Sender Account', 'Amount (INR)', 'Timestamp']]
            for t in txs[:6]:
                tx_data.append([
                    str(t.get('transaction_id', '')),
                    str(t.get('utr', ''))[:24],
                    str(t.get('sender', '')),
                    f"₹{float(t.get('amount', 0)):,.2f}",
                    str(t.get('timestamp', ''))[:19]
                ])
            tx_tbl = Table(tx_data, colWidths=[3.2*cm, 5.2*cm, 3*cm, 3*cm, 3*cm])
            tx_tbl.setStyle(TableStyle([
                ('BACKGROUND', (0,0), (-1,0), NAVY),
                ('TEXTCOLOR', (0,0), (-1,0), white),
                ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
                ('FONTSIZE', (0,0), (-1,-1), 7),
                ('GRID', (0,0), (-1,-1), 0.3, BORDER),
                ('BOTTOMPADDING', (0,0), (-1,-1), 2),
                ('TOPPADDING', (0,0), (-1,-1), 2),
            ]))
            story.append(tx_tbl)
            story.append(Spacer(1, 0.25*cm))

        # Directives
        story.append(Paragraph("<b>3. Statutory Directives to Nodal Officer (Section 102 & 91 Cr.P.C.):</b>", bold_st))
        directives = [
            f"<b>A. TOTAL DEBIT FREEZE:</b> Immediately impose a TOTAL DEBIT-FREEZE on Account <b>{account_id}</b> across all channels (UPI, Internet Banking, Mobile App, ATM, Debit Card, POS, Branch debits, and Clearing).",
            f"<b>B. LIEN MARKING:</b> Mark a lien to the extent of <b>INR {total_inflow:,.2f}</b> (or the complete available balance if lower) to prevent dissipation of tainted proceeds.",
            f"<b>C. SECTION 91 Cr.P.C. DOCUMENT PRODUCTION:</b> Furnish within 24 hours certified copies (under Section 65B Indian Evidence Act) of: (i) Account Opening Form & KYC dossier (Aadhaar, PAN, photo); (ii) Full statement with IP access logs, device IDs, and registered mobile change history; (iii) Forwarding beneficiary details if funds were siphoned downstream.",
            f"<b>D. TWO-HOUR COMPLIANCE SLA:</b> Written confirmation of the debit freeze must be communicated to the Investigating Officer via email within <b>TWO (2) HOURS</b> of receipt of this notice."
        ]
        for d in directives:
            story.append(Paragraph(f"• {d}", ParagraphStyle('Dir', parent=body_st, leftIndent=10, fontSize=7.5, leading=10)))
        story.append(Spacer(1, 0.2*cm))

        # Penal Warning
        story.append(Paragraph(
            "<b>PENAL WARNING:</b> Non-compliance or undue delay in executing this lawful directive shall attract penal proceedings under "
            "Section 175 (omission to produce document), Section 188 (disobedience to order duly promulgated by public servant), and Section 201 "
            "of the Indian Penal Code, 1860, as well as relevant provisions of the Information Technology Act, 2000.",
            ParagraphStyle('PW', parent=body_st, fontSize=7, textColor=RED, leading=9)
        ))
        story.append(Spacer(1, 0.3*cm))

        # Signature
        sig_data = [
            ['', '________________________________________'],
            ['', f"<b>{investigator.upper()}</b>"],
            ['', 'Investigating Officer / Inspector of Police'],
            ['', 'Cyber Crime Police Station, Economic Offences Wing'],
            ['', f"Official Seal & Date: {notice_date[:10]}"]
        ]
        sig_tbl = Table(sig_data, colWidths=[9*cm, 8.4*cm])
        sig_tbl.setStyle(TableStyle([
            ('FONTSIZE', (0,0), (-1,-1), 7.5),
            ('ALIGN', (1,0), (1,-1), 'RIGHT'),
            ('BOTTOMPADDING', (0,0), (-1,-1), 1),
            ('TOPPADDING', (0,0), (-1,-1), 1),
        ]))
        story.append(sig_tbl)
        story.append(Spacer(1, 0.2*cm))

        story += [HRFlowable(width="100%", thickness=0.8, color=BORDER), Spacer(1, 0.1*cm),
                  Paragraph(DISCLAIMER, disc_st),
                  Paragraph(f"Generated via ScamTrace Anti-Money Mule Platform v1.0.0 | Case: {case_id}",
                      ParagraphStyle('Ft', parent=styles['Normal'], fontSize=6, textColor=SECONDARY, alignment=TA_CENTER))]

        doc.build(story)
        pdf = buffer.getvalue()
        buffer.close()
        return pdf

    except Exception as e:
        logger.error(f"Freeze order PDF error: {e}")
        raise
