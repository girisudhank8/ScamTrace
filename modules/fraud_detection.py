"""
ScamTrace Fraud Detection Module - Explainable risk scoring and anomaly detection.

DISCLAIMER: Risk scores are heuristic indicators based on behavioral patterns.
They are NOT probabilities of criminal activity and do not establish guilt.
"""
import os
import sys
import logging
import pandas as pd
import numpy as np
from typing import Dict, List, Optional
from datetime import timedelta

logger = logging.getLogger(__name__)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

RISK_DISCLAIMER = (
    "⚠️ Risk scores are heuristic behavioral indicators ONLY. "
    "They are NOT evidence of criminal activity and do not establish guilt. "
    "All flagged accounts require human investigation."
)

DEFAULT_WEIGHTS = {
    'velocity': 25, 'ratio': 20, 'withdrawal': 20,
    'counterparties': 15, 'holding_time': 10, 'large_tx': 10,
}

THRESHOLDS = {
    'velocity_high': 10, 'velocity_critical': 20,
    'ratio_suspicious': 0.9,
    'withdrawal_high': 0.7, 'withdrawal_critical': 0.9,
    'counterparties_high': 15, 'holding_hours_low': 2,
}


class FraudDetector:
    def __init__(self):
        self.features_df = None
        self.risk_scores_df = None

    def compute_account_features(self, transactions_df: pd.DataFrame,
                                   accounts_df: pd.DataFrame = None) -> pd.DataFrame:
        if transactions_df.empty:
            return pd.DataFrame()

        df = transactions_df.copy()
        df['timestamp'] = pd.to_datetime(df['timestamp'], errors='coerce')
        df = df.dropna(subset=['timestamp']).sort_values('timestamp')
        if df.empty:
            return pd.DataFrame()

        # Vectorized pre-indexing by sender and receiver (avoids O(N_accounts * N_tx) scans)
        df['_ts_ns'] = df['timestamp'].astype('int64')
        df['_dow'] = df['timestamp'].dt.day_of_week
        df['_amt'] = pd.to_numeric(df['amount'], errors='coerce').fillna(0.0).astype(float)

        sent_map = {}
        for acc, grp in df.groupby('sender_account', sort=False):
            ts_arr = grp['_ts_ns'].to_numpy()
            amt_arr = grp['_amt'].to_numpy()
            cum_arr = np.concatenate(([0.0], np.cumsum(amt_arr)))
            sent_map[acc] = (
                ts_arr,
                amt_arr,
                cum_arr,
                grp['receiver_account'].to_numpy(),
                grp['_dow'].to_numpy(),
            )

        recv_map = {}
        for acc, grp in df.groupby('receiver_account', sort=False):
            recv_map[acc] = (
                grp['_ts_ns'].to_numpy(),
                grp['_amt'].to_numpy(),
                grp['sender_account'].to_numpy(),
                grp['_dow'].to_numpy(),
            )

        NS_24H = 24 * 3600 * 1_000_000_000
        NS_6H = 6 * 3600 * 1_000_000_000
        all_accounts = set(sent_map.keys()) | set(recv_map.keys())
        features = []

        for account in all_accounts:
            s_entry = sent_map.get(account)
            r_entry = recv_map.get(account)

            if s_entry is not None:
                s_ts, s_amt, s_cum, s_cp, s_dow = s_entry
                total_sent = float(s_cum[-1])
                n_sent = len(s_ts)
            else:
                s_ts = np.empty(0, dtype=np.int64)
                s_amt = np.empty(0, dtype=np.float64)
                s_cum = np.array([0.0])
                s_cp = np.empty(0, dtype=object)
                s_dow = np.empty(0, dtype=np.int64)
                total_sent = 0.0
                n_sent = 0

            if r_entry is not None:
                r_ts, r_amt, r_cp, r_dow = r_entry
                total_received = float(r_amt.sum())
                n_recv = len(r_ts)
                incoming_sources = int(len(set(r_cp)))
            else:
                r_ts = np.empty(0, dtype=np.int64)
                r_amt = np.empty(0, dtype=np.float64)
                r_cp = np.empty(0, dtype=object)
                r_dow = np.empty(0, dtype=np.int64)
                total_received = 0.0
                n_recv = 0
                incoming_sources = 0

            tx_count = n_sent + n_recv

            # 1. Max tx velocity in 24h window
            if n_sent and n_recv:
                all_ts = np.sort(np.concatenate([s_ts, r_ts]))
                all_amt = np.concatenate([s_amt, r_amt])
                all_dow = np.concatenate([s_dow, r_dow])
            elif n_sent:
                all_ts, all_amt, all_dow = s_ts, s_amt, s_dow
            else:
                all_ts, all_amt, all_dow = r_ts, r_amt, r_dow

            max_velocity = 0
            if len(all_ts) > 0:
                probe_n = min(len(all_ts), 50)
                ends = np.searchsorted(all_ts, all_ts[:probe_n] + NS_24H, side='left')
                max_velocity = int((ends - np.arange(probe_n)).max())

            # 2. IO ratio
            io_ratio = (total_sent / total_received) if total_received > 0 else 0.0

            # 3. Rapid withdrawal ratio (out within 6h of receiving) & 5. Holding time
            rapid_out = 0.0
            avg_hold = 999.0
            if n_recv > 0 and n_sent > 0 and total_received > 0:
                lo = np.searchsorted(s_ts, r_ts, side='left')
                hi = np.searchsorted(s_ts, r_ts + NS_6H, side='right')
                rapid_out = float(np.sum(s_cum[hi] - s_cum[lo]))

                nxt_idx = np.searchsorted(s_ts, r_ts, side='right')
                valid_hold = nxt_idx < n_sent
                if np.any(valid_hold):
                    avg_hold = float(np.mean((s_ts[nxt_idx[valid_hold]] - r_ts[valid_hold]) / 3.6e12))

            rwr = min(rapid_out / total_received, 1.0) if total_received > 0 else 0.0

            # 4. Unique counterparties
            unique_count = len(set(s_cp) | set(r_cp))

            # 6. Large tx ratio & 7. Weekend activity
            large_ratio = float(np.mean(all_amt > 50000)) if len(all_amt) > 0 else 0.0
            weekend_ratio = float(np.mean((all_dow == 5) | (all_dow == 6))) if len(all_dow) > 0 else 0.0

            features.append({
                'account_id': account,
                'tx_count': tx_count,
                'total_sent': total_sent,
                'total_received': total_received,
                'tx_velocity_24h': max_velocity,
                'incoming_outgoing_ratio': round(io_ratio, 4),
                'rapid_withdrawal_ratio': round(rwr, 4),
                'unique_counterparties': unique_count,
                'avg_holding_time_hours': round(avg_hold, 2),
                'large_tx_ratio': round(large_ratio, 4),
                'weekend_activity_ratio': round(weekend_ratio, 4),
                'incoming_sources': incoming_sources,
                'net_flow': total_received - total_sent,
            })

        self.features_df = pd.DataFrame(features)
        if accounts_df is not None and not accounts_df.empty:
            merge_cols = [c for c in ['account_id', 'account_holder', 'account_type', 'bank_name', 'risk_status']
                          if c in accounts_df.columns]
            self.features_df = self.features_df.merge(accounts_df[merge_cols], on='account_id', how='left')

        return self.features_df

    def compute_risk_scores(self, features_df: pd.DataFrame, weights: Dict = None) -> pd.DataFrame:
        if features_df.empty:
            return pd.DataFrame()
        if weights is None:
            weights = DEFAULT_WEIGHTS

        results = []
        for _, row in features_df.iterrows():
            score = 0.0
            factors = []

            # Velocity
            vel = row.get('tx_velocity_24h', 0)
            if vel >= THRESHOLDS['velocity_critical']:
                v_s = weights['velocity']
                factors.append(f"Very high transaction velocity: {int(vel)} tx in 24h (critical threshold: {THRESHOLDS['velocity_critical']})")
            elif vel >= THRESHOLDS['velocity_high']:
                v_s = weights['velocity'] * 0.6
                factors.append(f"High transaction velocity: {int(vel)} tx in 24h (threshold: {THRESHOLDS['velocity_high']})")
            elif vel >= 5:
                v_s = weights['velocity'] * 0.3
                factors.append(f"Moderate transaction velocity: {int(vel)} tx in 24h")
            else:
                v_s = 0
            score += v_s

            # IO ratio
            ior = row.get('incoming_outgoing_ratio', 0)
            if ior >= THRESHOLDS['ratio_suspicious']:
                r_s = weights['ratio']
                factors.append(f"High pass-through ratio: {ior:.2f} (forwards {ior*100:.0f}% of received amount)")
            elif ior >= 0.7:
                r_s = weights['ratio'] * 0.5
                factors.append(f"Moderate pass-through ratio: {ior:.2f}")
            else:
                r_s = 0
            score += r_s

            # Rapid withdrawal
            rwr = row.get('rapid_withdrawal_ratio', 0)
            if rwr >= THRESHOLDS['withdrawal_critical']:
                w_s = weights['withdrawal']
                factors.append(f"Critical rapid withdrawal: {rwr*100:.0f}% withdrawn within 6h of receiving")
            elif rwr >= THRESHOLDS['withdrawal_high']:
                w_s = weights['withdrawal'] * 0.6
                factors.append(f"High rapid withdrawal: {rwr*100:.0f}% withdrawn within 6h")
            elif rwr >= 0.5:
                w_s = weights['withdrawal'] * 0.3
                factors.append(f"Moderate rapid withdrawal: {rwr*100:.0f}%")
            else:
                w_s = 0
            score += w_s

            # Counterparties
            cp = row.get('unique_counterparties', 0)
            if cp >= THRESHOLDS['counterparties_high']:
                cp_s = weights['counterparties']
                factors.append(f"Large unique counterparty count: {cp} accounts")
            elif cp >= 8:
                cp_s = weights['counterparties'] * 0.5
                factors.append(f"Moderate counterparties: {cp}")
            else:
                cp_s = 0
            score += cp_s

            # Holding time
            ht = row.get('avg_holding_time_hours', 999)
            if 0 <= ht < THRESHOLDS['holding_hours_low']:
                ht_s = weights['holding_time']
                factors.append(f"Very short holding time: {ht:.1f}h (funds forwarded almost immediately)")
            elif 0 <= ht < 6:
                ht_s = weights['holding_time'] * 0.5
                factors.append(f"Short holding time: {ht:.1f}h before forwarding")
            else:
                ht_s = 0
            score += ht_s

            # Large tx
            ltr = row.get('large_tx_ratio', 0)
            if ltr > 0.5:
                lt_s = weights['large_tx']
                factors.append(f"High proportion of large transactions (>₹50,000): {ltr*100:.0f}%")
            elif ltr > 0.2:
                lt_s = weights['large_tx'] * 0.5
                factors.append(f"Some large transactions: {ltr*100:.0f}% above ₹50,000")
            else:
                lt_s = 0
            score += lt_s

            score = min(100.0, round(score, 1))
            if score >= 90:
                level = 'CRITICAL'
            elif score >= 60:
                level = 'HIGH'
            elif score >= 30:
                level = 'MEDIUM'
            else:
                level = 'LOW'

            if not factors:
                factors = ["No significant anomalous indicators detected"]

            results.append({
                'account_id': row['account_id'],
                'account_holder': row.get('account_holder', row['account_id']),
                'risk_score': score, 'risk_level': level,
                'contributing_factors': '; '.join(factors),
                'velocity_score': round(v_s, 1), 'ratio_score': round(r_s, 1),
                'withdrawal_score': round(w_s, 1), 'counterparty_score': round(cp_s, 1),
                'holding_score': round(ht_s, 1), 'large_tx_score': round(lt_s, 1),
                'tx_count': int(row.get('tx_count', 0)),
                'total_received': float(row.get('total_received', 0)),
                'total_sent': float(row.get('total_sent', 0))
            })

        self.risk_scores_df = pd.DataFrame(results).sort_values('risk_score', ascending=False).reset_index(drop=True)
        return self.risk_scores_df

    def run_isolation_forest(self, features_df: pd.DataFrame) -> pd.DataFrame:
        """Anomaly = statistically unusual, NOT criminal."""
        from sklearn.ensemble import IsolationForest
        if features_df.empty or len(features_df) < 5:
            features_df['if_anomaly'] = 1
            features_df['if_score'] = 0
            features_df['is_anomaly'] = False
            return features_df

        cols = ['tx_velocity_24h', 'incoming_outgoing_ratio', 'rapid_withdrawal_ratio',
                'unique_counterparties', 'large_tx_ratio', 'tx_count']
        avail = [c for c in cols if c in features_df.columns]
        X = features_df[avail].fillna(0)

        iso = IsolationForest(contamination=0.1, random_state=42, n_estimators=100)
        preds = iso.fit_predict(X)
        scores = iso.decision_function(X)

        result = features_df.copy()
        result['if_anomaly'] = preds
        result['if_score'] = scores
        result['is_anomaly'] = (preds == -1)
        return result

    def get_flag_reasons(self, account_id: str, features_df: pd.DataFrame,
                          risk_scores_df: pd.DataFrame) -> List[str]:
        if risk_scores_df is not None and not risk_scores_df.empty:
            row = risk_scores_df[risk_scores_df['account_id'] == account_id]
            if not row.empty:
                factors = row.iloc[0].get('contributing_factors', '')
                if factors:
                    return [f.strip() for f in str(factors).split(';') if f.strip()]
        return ["Insufficient data for detailed analysis"]

    def flag_mule_accounts(self, risk_scores_df: pd.DataFrame, threshold: float = 60) -> pd.DataFrame:
        if risk_scores_df.empty:
            return pd.DataFrame()
        return risk_scores_df[risk_scores_df['risk_score'] >= threshold].copy()

    def get_feature_attribution(self, account_id: str,
                                risk_scores_df: pd.DataFrame = None) -> Dict[str, float]:
        """
        Returns explainable heuristic score contributions for an account.
        Maps each contributing factor to its positive score addition (e.g. Velocity: 25.0, Withdrawal: 20.0).
        """
        if risk_scores_df is None:
            risk_scores_df = self.risk_scores_df
        if risk_scores_df is None or risk_scores_df.empty:
            return {
                'Velocity': 0.0, 'IO Ratio': 0.0, 'Rapid Withdrawal': 0.0,
                'Counterparties': 0.0, 'Holding Time': 0.0, 'Large Tx': 0.0
            }
        row = risk_scores_df[risk_scores_df['account_id'] == account_id]
        if row.empty:
            return {
                'Velocity': 0.0, 'IO Ratio': 0.0, 'Rapid Withdrawal': 0.0,
                'Counterparties': 0.0, 'Holding Time': 0.0, 'Large Tx': 0.0
            }
        r = row.iloc[0]
        return {
            'Velocity': float(r.get('velocity_score', 0.0)),
            'IO Ratio': float(r.get('ratio_score', 0.0)),
            'Rapid Withdrawal': float(r.get('withdrawal_score', 0.0)),
            'Counterparties': float(r.get('counterparty_score', 0.0)),
            'Holding Time': float(r.get('holding_score', 0.0)),
            'Large Tx': float(r.get('large_tx_score', 0.0)),
        }

    def compute_shap_attribution(self, features_df: pd.DataFrame, account_id: str) -> Optional[Dict]:
        """
        Computes SHAP feature attribution values for an account using IsolationForest TreeExplainer.
        Returns dict with 'base_value', 'shap_values' (dict of feature -> attribution), and 'total_attribution'.
        """
        if features_df.empty or len(features_df) < 5 or account_id not in features_df['account_id'].values:
            return None
        try:
            import shap
            from sklearn.ensemble import IsolationForest

            cols = ['tx_velocity_24h', 'incoming_outgoing_ratio', 'rapid_withdrawal_ratio',
                    'unique_counterparties', 'large_tx_ratio', 'tx_count']
            avail = [c for c in cols if c in features_df.columns]
            if len(avail) < 2:
                return None

            X = features_df.set_index('account_id')[avail].fillna(0)
            iso = IsolationForest(contamination=0.1, random_state=42, n_estimators=100)
            iso.fit(X)

            explainer = shap.TreeExplainer(iso)
            shap_vals = explainer.shap_values(X)

            idx = list(X.index).index(account_id)
            row_vals = shap_vals[idx]

            label_map = {
                'tx_velocity_24h': 'Velocity (24h)',
                'incoming_outgoing_ratio': 'Pass-Through IO Ratio',
                'rapid_withdrawal_ratio': 'Rapid Withdrawal Ratio',
                'unique_counterparties': 'Unique Counterparties',
                'large_tx_ratio': 'Large Tx Ratio (>50k)',
                'tx_count': 'Total Transaction Count'
            }

            base_val = float(explainer.expected_value[0]) if hasattr(explainer.expected_value, '__iter__') else float(explainer.expected_value)
            attribs = {}
            for i, col in enumerate(avail):
                name = label_map.get(col, col)
                attribs[name] = float(row_vals[i])

            return {
                'account_id': account_id,
                'base_value': round(base_val, 4),
                'shap_values': attribs,
                'total_attribution': round(float(sum(row_vals)), 4)
            }
        except Exception as e:
            logger.error(f"SHAP attribution computation error for {account_id}: {e}")
            return None

