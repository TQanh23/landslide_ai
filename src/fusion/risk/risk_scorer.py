"""Calculates integrated hazard risk score [0, 1]."""
def calculate_composite_risk(susceptibility_prob: float, trigger_prob: float, w_spatial: float = 0.4, w_temporal: float = 0.6) -> float:
    return float(w_spatial * susceptibility_prob + w_temporal * trigger_prob)
