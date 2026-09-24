"""Temporal EWS metrics: Lead time, FAR, POD."""
from typing import Dict

def compute_temporal_metrics(y_true, y_pred, lead_time_hours=None) -> Dict[str, float]:
    from sklearn.metrics import precision_score, recall_score, f1_score
    return {
        "precision": float(precision_score(y_true, y_pred, zero_division=0)),
        "recall_pod": float(recall_score(y_true, y_pred, zero_division=0)),
        "f1": float(f1_score(y_true, y_pred, zero_division=0))
    }
