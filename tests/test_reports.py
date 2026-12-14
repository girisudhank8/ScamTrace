"""
Unit tests for forensic reports, network graph snapshots, and Section 102 CrPC legal freeze orders.
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
import pandas as pd
from modules.reports import (
    generate_graph_snapshot,
    generate_pdf_report,
    get_account_ifsc,
    build_freeze_order_data,
    generate_freeze_order_text,
    generate_freeze_order_pdf
)
from modules.database import DatabaseManager

SAMPLE_TRAILS = [
    {
        'path': ['ACC_V001', 'ACC_M001', 'ACC_M003', 'ACC_M007', 'ACC_L050'],
        'edges': [
            {'from': 'ACC_V001', 'to': 'ACC_M001', 'amount': 50000.0, 'timestamp': '2024-02-15 10:00:00'},
            {'from': 'ACC_M001', 'to': 'ACC_M003', 'amount': 45000.0, 'timestamp': '2024-02-15 11:30:00'},
            {'from': 'ACC_M003', 'to': 'ACC_M007', 'amount': 40000.0, 'timestamp': '2024-02-15 14:00:00'},
            {'from': 'ACC_M007', 'to': 'ACC_L050', 'amount': 35000.0, 'timestamp': '2024-02-15 17:00:00'},
        ],
        'depth': 4
    }
]


def test_generate_graph_snapshot_valid():
    """Verify high-resolution PNG snapshot generation from money trails."""
    png_bytes = generate_graph_snapshot(SAMPLE_TRAILS)
    assert png_bytes is not None
    assert isinstance(png_bytes, bytes)
    assert len(png_bytes) > 1000
    # PNG signature check: \x89PNG\r\n\x1a\n
    assert png_bytes[:8] == b'\x89PNG\r\n\x1a\n'


def test_generate_graph_snapshot_empty():
    """Empty trails must return None without raising exceptions."""
    assert generate_graph_snapshot([]) is None
    assert generate_graph_snapshot(None) is None


def test_generate_pdf_report_with_embedded_graph():
    """Verify PDF dossier contains embedded money trail network graph snapshot."""
    graph_img = generate_graph_snapshot(SAMPLE_TRAILS)
    case_data = {
        'case_id': 'CASE-TEST-001',
        'investigator': 'Unit Tester',
        'money_trails': SAMPLE_TRAILS,
        'graph_image': graph_img,
        'evidence_hashes': [{'evidence_id': 'EVD-01', 'filename': 'test.csv', 'sha256_hash': 'abcdef'*10, 'upload_timestamp': '2024-01-01', 'file_size': 1024}],
        'transactions_summary': {'total': 10, 'total_amount': 500000.0, 'flagged': 5, 'unique_accounts': 8},
        'suspicious_accounts': [{'account_id': 'ACC_M001', 'account_holder': 'Mule One', 'risk_score': 85.0, 'risk_level': 'HIGH', 'contributing_factors': 'Velocity; Withdrawal'}],
        'risk_explanations': [{'account_id': 'ACC_M001', 'account_holder': 'Mule One', 'risk_score': 85.0, 'risk_level': 'HIGH', 'contributing_factors': 'Velocity; Withdrawal'}],
        'processing_logs': ['Log line 1', 'Log line 2']
    }
    pdf_bytes = generate_pdf_report(case_data)
    assert pdf_bytes is not None
    assert isinstance(pdf_bytes, bytes)
    assert pdf_bytes.startswith(b'%PDF')
    assert len(pdf_bytes) > 5000


def test_get_account_ifsc():
    """Verify standard Indian IFSC code generation."""
    sbi_ifsc = get_account_ifsc('State Bank of India')
    assert sbi_ifsc == 'SBIN0001428'
    assert len(sbi_ifsc) == 11
    assert sbi_ifsc[4] == '0'

    hdfc_ifsc = get_account_ifsc('HDFC Bank')
    assert hdfc_ifsc == 'HDFC0000456'

    icici_ifsc = get_account_ifsc('ICICI')
    assert icici_ifsc == 'ICIC0000892'


def test_build_freeze_order_data_and_generate_notice(tmp_path):
    """Verify auto-population of Target Mule ID, Bank Name, IFSC, UTRs, Complaints, and Inflow."""
    db = DatabaseManager(db_path=str(tmp_path / "test_freeze.db"))
    db.load_synthetic_data()

    # Target mule account M001
    freeze_data = build_freeze_order_data('ACC_M001', db, case_id='CASE-TEST-MULE')
    assert freeze_data['account_id'] == 'ACC_M001'
    assert 'bank_name' in freeze_data and len(freeze_data['bank_name']) > 0
    assert 'ifsc' in freeze_data and len(freeze_data['ifsc']) == 11
    assert freeze_data['ifsc'][4] == '0'
    assert freeze_data['total_illicit_inflow'] > 0
    assert len(freeze_data['transaction_utrs']) > 0
    assert 'linked_complaints' in freeze_data and len(freeze_data['linked_complaints']) > 0

    # Generate text notice
    notice_text = generate_freeze_order_text(freeze_data)
    assert 'SECTION 102' in notice_text
    assert 'SECTION 91' in notice_text
    assert 'ACC_M001' in notice_text
    assert freeze_data['ifsc'] in notice_text
    assert str(freeze_data['bank_name']) in notice_text

    # Generate PDF notice
    notice_pdf = generate_freeze_order_pdf(freeze_data)
    assert notice_pdf.startswith(b'%PDF')
    assert len(notice_pdf) > 2000
