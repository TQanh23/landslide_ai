"""Combines spatial susceptibility and temporal triggering."""
def fuse_spatial_temporal(spatial_class: str, temporal_risk_class: str) -> str:
    matrix = {
        ("Low", "Low"): "NORMAL",
        ("Low", "Medium"): "ADVISORY",
        ("Low", "High"): "WATCH",
        ("Medium", "Low"): "ADVISORY",
        ("Medium", "Medium"): "WATCH",
        ("Medium", "High"): "WARNING",
        ("High", "Low"): "WATCH",
        ("High", "Medium"): "WARNING",
        ("High", "High"): "DANGER",
        ("VeryHigh", "Low"): "WATCH",
        ("VeryHigh", "Medium"): "WARNING",
        ("VeryHigh", "High"): "DANGER",
    }
    return matrix.get((spatial_class, temporal_risk_class), "NORMAL")
