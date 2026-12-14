"""
ScamTrace Database Module - SQLite + SQLAlchemy persistence layer
"""
import os
import sys
import logging
import pandas as pd
from datetime import datetime
from typing import Optional
from sqlalchemy import create_engine, Column, String, Float, DateTime, Integer, Text, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session

logger = logging.getLogger(__name__)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class Base(DeclarativeBase):
    pass


class Transaction(Base):
    __tablename__ = 'transactions'
    transaction_id = Column(String, primary_key=True)
    timestamp = Column(DateTime)
    sender_account = Column(String, index=True)
    receiver_account = Column(String, index=True)
    amount = Column(Float)
    transaction_type = Column(String)
    payment_reference = Column(String)
    complaint_id = Column(String, nullable=True)
    description = Column(Text)


class Account(Base):
    __tablename__ = 'accounts'
    account_id = Column(String, primary_key=True)
    account_holder = Column(String)
    account_type = Column(String)
    bank_name = Column(String)
    account_opening_date = Column(String, nullable=True)
    risk_status = Column(String, default='NORMAL')
    upi_id = Column(String)
    phone_number = Column(String)
    state = Column(String)


class Complaint(Base):
    __tablename__ = 'complaints'
    complaint_id = Column(String, primary_key=True)
    victim_id = Column(String)
    reported_amount = Column(Float)
    report_date = Column(String)
    originating_account = Column(String)
    description = Column(Text)
    status = Column(String)


class EvidenceRecord(Base):
    __tablename__ = 'evidence_records'
    evidence_id = Column(String, primary_key=True)
    filename = Column(String)
    sha256_hash = Column(String)
    upload_timestamp = Column(DateTime)
    file_size = Column(Integer)
    processing_status = Column(String)
    original_path = Column(String)


class InvestigationLog(Base):
    __tablename__ = 'investigation_logs'
    id = Column(Integer, primary_key=True, autoincrement=True)
    timestamp = Column(DateTime, default=datetime.utcnow)
    action = Column(String)
    details = Column(Text)
    user = Column(String, default='investigator')


class DatabaseManager:
    def __init__(self, db_path=None):
        if db_path is None:
            try:
                import config
                db_path = config.DB_PATH
            except ImportError:
                db_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'scamtrace.db')
        self.db_path = db_path
        self.engine = create_engine(f'sqlite:///{db_path}', echo=False, connect_args={"check_same_thread": False})
        self.init_db()

    def init_db(self):
        Base.metadata.create_all(self.engine)
        logger.info("Database initialized.")

    def is_data_loaded(self):
        import sqlite3
        try:
            conn = sqlite3.connect(self.db_path)
            row = conn.execute("SELECT 1 FROM transactions LIMIT 1").fetchone()
            conn.close()
            return row is not None
        except Exception:
            return False

    def ensure_default_dataset(self):
        """Load configured dataset (LI-Small_Trans.csv) when DB is empty. Never auto-loads demo data."""
        if self.is_data_loaded():
            return
        try:
            import config
            default_path = getattr(config, "DEFAULT_DATASET_PATH", "")
            if default_path and os.path.exists(default_path):
                self.load_csv_dataset(default_path)
        except Exception as e:
            logger.error(f"Default dataset load error: {e}")

    def load_synthetic_data(self, data_dir=None):
        if data_dir is None:
            base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            data_dir = os.path.join(base, 'data')
        logs = []

        # Accounts
        acc_path = os.path.join(data_dir, 'synthetic_accounts.csv')
        if os.path.exists(acc_path):
            df = pd.read_csv(acc_path)
            with Session(self.engine) as session:
                inserted = 0
                for _, row in df.iterrows():
                    if not session.get(Account, str(row['account_id'])):
                        session.add(Account(
                            account_id=str(row['account_id']),
                            account_holder=str(row.get('account_holder', '')),
                            account_type=str(row.get('account_type', 'SAVINGS')),
                            bank_name=str(row.get('bank_name', '')),
                            account_opening_date=str(row.get('account_opening_date', '')),
                            risk_status=str(row.get('risk_status', 'NORMAL')),
                            upi_id=str(row.get('upi_id', '')),
                            phone_number=str(row.get('phone_number', '')),
                            state=str(row.get('state', ''))
                        ))
                        inserted += 1
                session.commit()
            logs.append(f"✓ Loaded {inserted} accounts")

        # Transactions
        tx_path = os.path.join(data_dir, 'synthetic_transactions.csv')
        if os.path.exists(tx_path):
            df = pd.read_csv(tx_path)
            df['timestamp'] = pd.to_datetime(df['timestamp'])
            with Session(self.engine) as session:
                inserted = 0
                for _, row in df.iterrows():
                    if not session.get(Transaction, str(row['transaction_id'])):
                        session.add(Transaction(
                            transaction_id=str(row['transaction_id']),
                            timestamp=row['timestamp'].to_pydatetime(),
                            sender_account=str(row['sender_account']),
                            receiver_account=str(row['receiver_account']),
                            amount=float(row['amount']),
                            transaction_type=str(row.get('transaction_type', 'UPI')),
                            payment_reference=str(row.get('payment_reference', '')),
                            complaint_id=str(row['complaint_id']) if pd.notna(row.get('complaint_id')) else None,
                            description=str(row.get('description', ''))
                        ))
                        inserted += 1
                session.commit()
            logs.append(f"✓ Loaded {inserted} transactions")

        # Complaints
        cmp_path = os.path.join(data_dir, 'synthetic_complaints.csv')
        if os.path.exists(cmp_path):
            df = pd.read_csv(cmp_path)
            with Session(self.engine) as session:
                inserted = 0
                for _, row in df.iterrows():
                    if not session.get(Complaint, str(row['complaint_id'])):
                        session.add(Complaint(
                            complaint_id=str(row['complaint_id']),
                            victim_id=str(row['victim_id']),
                            reported_amount=float(row['reported_amount']),
                            report_date=str(row['report_date']),
                            originating_account=str(row['originating_account']),
                            description=str(row.get('description', '')),
                            status=str(row.get('status', 'OPEN'))
                        ))
                        inserted += 1
                session.commit()
            logs.append(f"✓ Loaded {inserted} complaints")

        self.log_investigation("LOAD_DEMO_DATA", "Synthetic dataset loaded into database")
        return logs

    def _read_sql(self, query: str, params: tuple = ()) -> pd.DataFrame:
        """pandas 3.x + SQLAlchemy 2.x compatible SQL read using raw sqlite3 DBAPI connection."""
        import sqlite3
        try:
            raw_conn = sqlite3.connect(self.db_path)
            df = pd.read_sql(query, raw_conn, params=params if params else None)
            raw_conn.close()
            return df
        except Exception as e:
            logger.error(f"SQL read error: {e}")
            return pd.DataFrame()

    def clear_investigation_data(self):
        """Remove all transactions, accounts, and complaints (preserving evidence vault)."""
        import sqlite3
        conn = sqlite3.connect(self.db_path)
        try:
            cur = conn.cursor()
            cur.execute("DELETE FROM transactions")
            cur.execute("DELETE FROM accounts")
            cur.execute("DELETE FROM complaints")
            cur.execute("CREATE TABLE IF NOT EXISTS kv_cache (key TEXT PRIMARY KEY, value TEXT)")
            cur.execute("DELETE FROM kv_cache")
            cur.execute("DROP TABLE IF EXISTS flagged_transactions")
            conn.commit()
        finally:
            conn.close()

    def _save_summary_cache(self, payload: dict):
        import json, sqlite3
        conn = sqlite3.connect(self.db_path)
        try:
            conn.execute("CREATE TABLE IF NOT EXISTS kv_cache (key TEXT PRIMARY KEY, value TEXT)")
            conn.execute(
                "INSERT OR REPLACE INTO kv_cache (key, value) VALUES (?, ?)",
                ("overview_stats", json.dumps(payload)),
            )
            conn.commit()
        finally:
            conn.close()

    def _load_summary_cache(self) -> Optional[dict]:
        import json, sqlite3
        try:
            conn = sqlite3.connect(self.db_path)
            conn.execute("CREATE TABLE IF NOT EXISTS kv_cache (key TEXT PRIMARY KEY, value TEXT)")
            row = conn.execute("SELECT value FROM kv_cache WHERE key = 'overview_stats'").fetchone()
            conn.close()
            if row and row[0]:
                return json.loads(row[0])
        except Exception:
            pass
        return None

    def _invalidate_summary_cache(self):
        import sqlite3
        try:
            conn = sqlite3.connect(self.db_path)
            conn.execute("CREATE TABLE IF NOT EXISTS kv_cache (key TEXT PRIMARY KEY, value TEXT)")
            conn.execute("DELETE FROM kv_cache WHERE key = 'overview_stats'")
            conn.commit()
            conn.close()
        except Exception:
            pass

    def ensure_indexes(self):
        """Ensure lightweight partial index exists on suspicious accounts."""
        import sqlite3
        conn = sqlite3.connect(self.db_path)
        try:
            cur = conn.cursor()
            cur.execute(
                "CREATE INDEX IF NOT EXISTS idx_acc_risk_partial ON accounts (risk_status) "
                "WHERE risk_status IN ('CRITICAL', 'HIGH', 'MEDIUM')"
            )
            conn.commit()
        finally:
            conn.close()

    def load_csv_dataset(self, csv_path: str, chunk_size: int = 250_000, clear_existing: bool = True) -> list:
        """
        Stream a large CSV dataset (supports IBM AML LI-Small_Trans.csv and standard ScamTrace CSV)
        into SQLite without excessive memory overhead.
        """
        import sqlite3
        from modules.ingestion import is_ibm_aml_columns, convert_ibm_aml_chunk, TransactionIngester

        if not os.path.exists(csv_path):
            raise FileNotFoundError(f"Dataset not found: {csv_path}")

        if clear_existing:
            self.clear_investigation_data()

        logs = []
        ingester = TransactionIngester()
        header_df = pd.read_csv(csv_path, nrows=0)
        ibm_mode = is_ibm_aml_columns(header_df.columns.tolist())

        conn = sqlite3.connect(self.db_path)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA temp_store=MEMORY")
        conn.execute("PRAGMA cache_size=-200000")

        total_tx = 0
        total_amt = 0.0
        flagged_tx = 0
        flagged_frames = []
        min_ts = None
        max_ts = None
        daily_agg = {}
        channel_agg = {}
        account_banks = {}
        launder_counts = {}
        complaint_agg = {}

        insert_tx_sql = (
            "INSERT OR REPLACE INTO transactions "
            "(transaction_id, timestamp, sender_account, receiver_account, amount, "
            "transaction_type, payment_reference, complaint_id, description) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)"
        )

        try:
            cur = conn.cursor()
            for chunk in pd.read_csv(csv_path, chunksize=chunk_size):
                chunk = chunk.reset_index(drop=True)
                if ibm_mode:
                    norm = convert_ibm_aml_chunk(chunk, start_idx=total_tx)
                else:
                    norm, _ = ingester._process_dataframe(chunk, None)

                if norm.empty:
                    continue

                norm = norm.dropna(subset=['timestamp', 'sender_account', 'receiver_account', 'amount'])
                norm = norm[norm['amount'] > 0]
                if norm.empty:
                    continue

                if ibm_mode:
                    if 'From Bank' in chunk.columns:
                        banks_s = chunk.loc[norm.index, 'From Bank']
                        for acc, bnk in zip(norm['sender_account'], banks_s):
                            if acc and acc not in account_banks:
                                account_banks[acc] = f"Bank {str(bnk).strip()}"
                    if 'To Bank' in chunk.columns:
                        banks_r = chunk.loc[norm.index, 'To Bank']
                        for acc, bnk in zip(norm['receiver_account'], banks_r):
                            if acc and acc not in account_banks:
                                account_banks[acc] = f"Bank {str(bnk).strip()}"
                else:
                    for acc in norm['sender_account']:
                        if acc:
                            account_banks.setdefault(acc, "Unknown Bank")
                    for acc in norm['receiver_account']:
                        if acc:
                            account_banks.setdefault(acc, "Unknown Bank")

                # Aggregate complaint / laundering cases
                flagged = norm[norm['complaint_id'].notna()]
                if not flagged.empty:
                    flagged_frames.append(flagged[['transaction_id','timestamp','sender_account','receiver_account','amount','transaction_type','payment_reference','complaint_id','description']].copy())
                    for cid, grp in flagged.groupby('complaint_id'):
                        entry = complaint_agg.setdefault(
                            cid,
                            {
                                'reported_amount': 0.0,
                                'min_date': None,
                                'originating_account': str(grp.iloc[0]['sender_account']),
                                'tx_count': 0,
                            },
                        )
                        entry['reported_amount'] += float(grp['amount'].sum())
                        entry['tx_count'] += len(grp)
                        g_min = str(grp['timestamp'].min())[:10]
                        if entry['min_date'] is None or g_min < entry['min_date']:
                            entry['min_date'] = g_min

                    for acc in flagged['sender_account']:
                        launder_counts[acc] = launder_counts.get(acc, 0) + 1
                    for acc in flagged['receiver_account']:
                        launder_counts[acc] = launder_counts.get(acc, 0) + 1

                ts_strs = pd.to_datetime(norm['timestamp']).dt.strftime('%Y-%m-%d %H:%M:%S.%f')
                rows = list(
                    zip(
                        norm['transaction_id'].astype(str),
                        ts_strs,
                        norm['sender_account'].astype(str),
                        norm['receiver_account'].astype(str),
                        norm['amount'].astype(float),
                        norm['transaction_type'].fillna('TRANSFER').astype(str),
                        norm['payment_reference'].fillna('').astype(str),
                        [None if pd.isna(x) else str(x) for x in norm['complaint_id']],
                        norm['description'].fillna('').astype(str),
                    )
                )
                cur.executemany(insert_tx_sql, rows)
                conn.commit()
                total_tx += len(rows)
                total_amt += float(norm['amount'].sum())
                flagged_tx += int(len(flagged))

                ts_col = pd.to_datetime(norm['timestamp'])
                c_min = str(ts_col.min())[:19]
                c_max = str(ts_col.max())[:19]
                if min_ts is None or c_min < min_ts:
                    min_ts = c_min
                if max_ts is None or c_max > max_ts:
                    max_ts = c_max

                for d_key, d_val in norm.groupby(ts_col.dt.strftime('%Y-%m-%d'))['amount'].sum().items():
                    daily_agg[d_key] = daily_agg.get(d_key, 0.0) + float(d_val)
                for ch_key, ch_cnt in norm['transaction_type'].fillna('TRANSFER').value_counts().items():
                    channel_agg[str(ch_key)] = channel_agg.get(str(ch_key), 0) + int(ch_cnt)

            # Insert accounts in batches
            acc_rows = []
            for acc_id, bank in account_banks.items():
                lc = launder_counts.get(acc_id, 0)
                risk = 'CRITICAL' if lc >= 5 else ('HIGH' if lc >= 1 else 'NORMAL')
                acc_rows.append((acc_id, f"Account {acc_id}", "BANK_ACCOUNT", bank, None, risk, "", "", ""))

            cur.executemany(
                "INSERT OR REPLACE INTO accounts "
                "(account_id, account_holder, account_type, bank_name, account_opening_date, risk_status, upi_id, phone_number, state) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                acc_rows,
            )

            # Insert complaints / laundering clusters
            cmp_rows = []
            for idx, (cid, info) in enumerate(sorted(complaint_agg.items()), start=1):
                cmp_rows.append(
                    (
                        cid,
                        f"CLUSTER_{idx:03d}",
                        round(info['reported_amount'], 2),
                        info['min_date'] or "",
                        info['originating_account'],
                        f"IBM AML Laundering Cluster ({cid}): {info['tx_count']:,} flagged transactions",
                        "OPEN",
                    )
                )
            if cmp_rows:
                cur.executemany(
                    "INSERT OR REPLACE INTO complaints "
                    "(complaint_id, victim_id, reported_amount, report_date, originating_account, description, status) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    cmp_rows,
                )
            conn.commit()
        finally:
            conn.close()

        if flagged_frames:
            f_all = pd.concat(flagged_frames, ignore_index=True)
            f_all['timestamp'] = pd.to_datetime(f_all['timestamp']).dt.strftime('%Y-%m-%d %H:%M:%S.%f')
            import sqlite3 as _sq
            _c = _sq.connect(self.db_path)
            try:
                f_all.to_sql('flagged_transactions', _c, if_exists='replace', index=False)
                _c.commit()
            finally:
                _c.close()

        self.ensure_indexes()
        suspicious_count = sum(1 for v in launder_counts.values() if v >= 1)
        self._save_summary_cache({
            'total_tx': int(total_tx),
            'total_amt': float(total_amt),
            'flagged_tx': int(flagged_tx),
            'total_accounts': int(len(account_banks)),
            'suspicious_accs': int(suspicious_count),
            'active_cmp': int(len(complaint_agg)),
            'min_ts': min_ts or '',
            'max_ts': max_ts or '',
            'daily_volume': [{'date': k, 'amount': v} for k, v in sorted(daily_agg.items())],
            'channel_counts': [{'type': k, 'count': v} for k, v in sorted(channel_agg.items(), key=lambda x: -x[1])],
        })
        fname = os.path.basename(csv_path)
        logs.append(f"✓ Loaded {total_tx:,} transactions from {fname}")
        logs.append(f"✓ Indexed {len(account_banks):,} accounts ({len(launder_counts):,} laundering-linked)")
        logs.append(f"✓ Created {len(complaint_agg)} AML investigation clusters")
        self.log_investigation(
            "LOAD_DATASET",
            f"Loaded {total_tx:,} transactions, {len(account_banks):,} accounts from {fname}",
        )
        return logs

    def get_table_counts(self) -> dict:
        """Return fast row counts across core tables (uses summary cache for multi-million-row DBs)."""
        import sqlite3
        counts = {'transactions': 0, 'accounts': 0, 'complaints': 0, 'evidence': 0}
        try:
            conn = sqlite3.connect(self.db_path)
            cur = conn.cursor()
            counts['evidence'] = int(cur.execute("SELECT COUNT(*) FROM evidence_records").fetchone()[0])
            counts['complaints'] = int(cur.execute("SELECT COUNT(*) FROM complaints").fetchone()[0])
            conn.close()

            cached = self._load_summary_cache()
            if cached is not None:
                counts['transactions'] = int(cached.get('total_tx', 0))
                counts['accounts'] = int(cached.get('total_accounts', 0))
                return counts

            conn = sqlite3.connect(self.db_path)
            cur = conn.cursor()
            counts['transactions'] = int(cur.execute("SELECT COUNT(*) FROM transactions").fetchone()[0])
            counts['accounts'] = int(cur.execute("SELECT COUNT(*) FROM accounts").fetchone()[0])
            conn.close()
        except Exception as e:
            logger.error(f"Count query error: {e}")
        return counts

    def get_overview_stats(self) -> dict:
        """Compute or return cached full-dataset overview statistics and chart aggregates."""
        import sqlite3
        stats = {
            'total_tx': 0,
            'total_amt': 0.0,
            'flagged_tx': 0,
            'total_accounts': 0,
            'suspicious_accs': 0,
            'active_cmp': 0,
            'min_ts': '',
            'max_ts': '',
            'daily_volume': pd.DataFrame(columns=['date', 'amount']),
            'channel_counts': pd.DataFrame(columns=['type', 'count']),
            'alert_accounts': pd.DataFrame(),
        }
        try:
            cached = self._load_summary_cache()
            conn = sqlite3.connect(self.db_path)
            if cached is not None:
                stats['total_tx'] = int(cached.get('total_tx', 0))
                stats['total_amt'] = float(cached.get('total_amt', 0.0))
                stats['flagged_tx'] = int(cached.get('flagged_tx', 0))
                stats['total_accounts'] = int(cached.get('total_accounts', 0))
                stats['suspicious_accs'] = int(cached.get('suspicious_accs', 0))
                stats['active_cmp'] = int(cached.get('active_cmp', 0))
                stats['min_ts'] = cached.get('min_ts', '')
                stats['max_ts'] = cached.get('max_ts', '')
                stats['daily_volume'] = pd.DataFrame(cached.get('daily_volume', []))
                stats['channel_counts'] = pd.DataFrame(cached.get('channel_counts', []))
            else:
                cur = conn.cursor()
                row = cur.execute(
                    "SELECT COUNT(*), COALESCE(SUM(amount), 0), "
                    "COALESCE(SUM(CASE WHEN complaint_id IS NOT NULL AND complaint_id != '' THEN 1 ELSE 0 END), 0), "
                    "MIN(timestamp), MAX(timestamp) "
                    "FROM transactions"
                ).fetchone()
                stats['total_tx'] = int(row[0] or 0)
                stats['total_amt'] = float(row[1] or 0.0)
                stats['flagged_tx'] = int(row[2] or 0)
                stats['min_ts'] = str(row[3] or '')
                stats['max_ts'] = str(row[4] or '')

                stats['total_accounts'] = int(cur.execute("SELECT COUNT(*) FROM accounts").fetchone()[0])
                stats['suspicious_accs'] = int(
                    cur.execute("SELECT COUNT(*) FROM accounts WHERE risk_status IN ('HIGH', 'CRITICAL', 'MEDIUM')").fetchone()[0]
                )
                stats['active_cmp'] = int(cur.execute("SELECT COUNT(*) FROM complaints").fetchone()[0])

                stats['daily_volume'] = pd.read_sql(
                    "SELECT substr(timestamp, 1, 10) AS date, SUM(amount) AS amount "
                    "FROM transactions GROUP BY substr(timestamp, 1, 10) ORDER BY date",
                    conn,
                )
                stats['channel_counts'] = pd.read_sql(
                    "SELECT transaction_type AS type, COUNT(*) AS count "
                    "FROM transactions GROUP BY transaction_type ORDER BY count DESC",
                    conn,
                )
                if stats['total_tx'] > 50_000:
                    self._save_summary_cache({
                        'total_tx': stats['total_tx'],
                        'total_amt': stats['total_amt'],
                        'flagged_tx': stats['flagged_tx'],
                        'total_accounts': stats['total_accounts'],
                        'suspicious_accs': stats['suspicious_accs'],
                        'active_cmp': stats['active_cmp'],
                        'min_ts': stats['min_ts'],
                        'max_ts': stats['max_ts'],
                        'daily_volume': stats['daily_volume'].to_dict('records'),
                        'channel_counts': stats['channel_counts'].to_dict('records'),
                    })

            stats['alert_accounts'] = pd.read_sql(
                "SELECT account_id, account_holder, bank_name, risk_status "
                "FROM accounts WHERE risk_status IN ('CRITICAL', 'HIGH', 'MEDIUM') "
                "ORDER BY CASE risk_status WHEN 'CRITICAL' THEN 1 WHEN 'HIGH' THEN 2 ELSE 3 END "
                "LIMIT 8",
                conn,
            )
            conn.close()
        except Exception as e:
            logger.error(f"Overview stats error: {e}")
        return stats

    def get_priority_accounts(self, limit: int = 300) -> list:
        """Return flagged/suspicious accounts first using partial index, plus active accounts up to limit."""
        df = self._read_sql(
            f"SELECT account_id FROM accounts "
            f"WHERE risk_status IN ('CRITICAL', 'HIGH', 'MEDIUM') "
            f"ORDER BY CASE risk_status WHEN 'CRITICAL' THEN 1 WHEN 'HIGH' THEN 2 ELSE 3 END, account_id "
            f"LIMIT {int(limit)}"
        )
        res = df['account_id'].tolist() if not df.empty else []
        if len(res) < limit:
            more = self._read_sql(f"SELECT account_id FROM accounts LIMIT {int(limit - len(res))}")
            if not more.empty:
                for a in more['account_id'].tolist():
                    if a not in res:
                        res.append(a)
        if not res:
            df2 = self._read_sql(f"SELECT DISTINCT sender_account AS account_id FROM transactions LIMIT {int(limit)}")
            res = df2['account_id'].tolist() if not df2.empty else []
        return res

    def get_analytical_sample(self, max_rows: int = 25_000) -> tuple:
        """
        Return (transactions_df, accounts_df, is_sampled) sized safely for in-memory
        NetworkX / FraudDetector execution while preserving 100% of flagged/laundering records.
        """
        total = self.get_table_counts().get('transactions', 0)
        if total <= max_rows:
            return self.get_transactions(), self.get_accounts(), False

        flagged_df = self._read_sql(f"SELECT * FROM flagged_transactions LIMIT {int(max_rows)}")
        if flagged_df.empty:
            flagged_df = self._read_sql(
                f"SELECT * FROM transactions WHERE complaint_id IS NOT NULL AND complaint_id != '' LIMIT {int(max_rows)}"
            )
        remaining = max(0, max_rows - len(flagged_df))
        if remaining > 0:
            bg_df = self._read_sql(f"SELECT * FROM transactions LIMIT {int(remaining)}")
            tx_df = pd.concat([flagged_df, bg_df], ignore_index=True).drop_duplicates(subset=['transaction_id'])
        else:
            tx_df = flagged_df

        if not tx_df.empty:
            tx_df['timestamp'] = pd.to_datetime(tx_df['timestamp'], errors='coerce')
            accs = sorted(set(tx_df['sender_account'].tolist() + tx_df['receiver_account'].tolist()))
            acc_df = self.get_accounts_by_ids(accs)
        else:
            acc_df = pd.DataFrame()
        return tx_df, acc_df, True

    def get_accounts_by_ids(self, account_ids: list) -> pd.DataFrame:
        """Fetch account rows matching the given list of account IDs."""
        if not account_ids:
            return pd.DataFrame()
        import sqlite3
        conn = sqlite3.connect(self.db_path)
        dfs = []
        try:
            for i in range(0, len(account_ids), 500):
                chunk = account_ids[i:i + 500]
                placeholders = ",".join("?" for _ in chunk)
                dfs.append(
                    pd.read_sql(
                        f"SELECT * FROM accounts WHERE account_id IN ({placeholders})",
                        conn,
                        params=chunk,
                    )
                )
        finally:
            conn.close()
        return pd.concat(dfs, ignore_index=True) if dfs else pd.DataFrame()

    def trace_account_transactions(
        self,
        account_id: str,
        max_depth: int = 4,
        direction: str = "Outgoing",
        min_amount: float = 0,
        date_range=None,
        max_edges: int = 500,
    ) -> tuple:
        """
        SQL-indexed multi-hop neighborhood fetch for Money Trail so multi-million-row DBs trace instantaneously.
        Returns (tx_df, acc_df).
        """
        import sqlite3
        conn = sqlite3.connect(self.db_path)
        visited = {account_id}
        frontier = {account_id}
        collected = []
        seen_tx = set()

        try:
            for _ in range(max_depth):
                if not frontier or len(seen_tx) >= max_edges:
                    break
                f_list = list(frontier)[:150]
                placeholders = ",".join("?" for _ in f_list)

                clauses = []
                params = []
                if "Outgoing" in direction or direction == "Both":
                    clauses.append(f"sender_account IN ({placeholders})")
                    params.extend(f_list)
                if "Incoming" in direction or direction == "Both":
                    clauses.append(f"receiver_account IN ({placeholders})")
                    params.extend(f_list)

                where_parts = [f"({' OR '.join(clauses)})"]
                if min_amount and min_amount > 0:
                    where_parts.append("amount >= ?")
                    params.append(float(min_amount))
                if date_range and len(date_range) == 2 and date_range[0] and date_range[1]:
                    where_parts.append("timestamp >= ? AND timestamp <= ?")
                    params.extend([f"{date_range[0]} 00:00:00", f"{date_range[1]} 23:59:59"])

                sql = (
                    f"SELECT * FROM transactions WHERE {' AND '.join(where_parts)} "
                    f"LIMIT {int(max_edges - len(seen_tx))}"
                )
                hop_df = pd.read_sql(sql, conn, params=params)
                if hop_df.empty:
                    break

                hop_df = hop_df[~hop_df['transaction_id'].isin(seen_tx)]
                if hop_df.empty:
                    break
                seen_tx.update(hop_df['transaction_id'].tolist())
                collected.append(hop_df)

                next_nodes = set(hop_df['sender_account'].tolist()) | set(hop_df['receiver_account'].tolist())
                frontier = next_nodes - visited
                visited |= frontier
        finally:
            conn.close()

        if not collected:
            return pd.DataFrame(), pd.DataFrame()

        tx_df = pd.concat(collected, ignore_index=True)
        tx_df['timestamp'] = pd.to_datetime(tx_df['timestamp'], errors='coerce')
        acc_df = self.get_accounts_by_ids(list(visited))
        return tx_df, acc_df

    def get_transactions(self, filters=None, limit: int = None):
        clauses = []
        params = []
        if filters:
            if filters.get('account_id'):
                acc = filters['account_id']
                clauses.append("(sender_account = ? OR receiver_account = ?)")
                params.extend([acc, acc])
            if filters.get('complaint_id'):
                clauses.append("complaint_id = ?")
                params.append(filters['complaint_id'])
            if filters.get('min_amount', 0) > 0:
                clauses.append("amount >= ?")
                params.append(float(filters['min_amount']))
            if filters.get('date_range'):
                s, e = filters['date_range']
                clauses.append("timestamp >= ? AND timestamp <= ?")
                params.extend([str(pd.Timestamp(s)), str(pd.Timestamp(e))])

        sql = "SELECT * FROM transactions"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        if limit is not None:
            sql += f" LIMIT {int(limit)}"

        df = self._read_sql(sql, tuple(params))
        if df.empty:
            return df
        df['timestamp'] = pd.to_datetime(df['timestamp'], errors='coerce')
        return df

    def get_accounts(self, limit: int = None):
        sql = "SELECT * FROM accounts"
        if limit is not None:
            sql += f" LIMIT {int(limit)}"
        return self._read_sql(sql)

    def get_complaints(self):
        return self._read_sql("SELECT * FROM complaints")

    def upsert_transaction(self, data: dict):
        with Session(self.engine) as session:
            existing = session.get(Transaction, data['transaction_id'])
            if existing:
                for k, v in data.items():
                    setattr(existing, k, v)
            else:
                session.add(Transaction(**data))
            session.commit()
        self._invalidate_summary_cache()

    def log_investigation(self, action: str, details: str, user: str = 'investigator'):
        try:
            with Session(self.engine) as session:
                session.add(InvestigationLog(
                    timestamp=datetime.utcnow(),
                    action=action,
                    details=details,
                    user=user
                ))
                session.commit()
        except Exception as e:
            logger.error(f"Log error: {e}")

    def get_investigation_logs(self, limit=50):
        return self._read_sql(
            f"SELECT * FROM investigation_logs ORDER BY timestamp DESC LIMIT {limit}"
        )

    def insert_evidence(self, evidence_data: dict):
        with Session(self.engine) as session:
            rec = EvidenceRecord(**evidence_data)
            session.add(rec)
            session.commit()

    def get_evidence_records(self):
        return self._read_sql("SELECT * FROM evidence_records")

    def update_account_risk(self, account_id: str, risk_status: str):
        with Session(self.engine) as session:
            acc = session.get(Account, account_id)
            if acc:
                acc.risk_status = risk_status
                session.commit()
