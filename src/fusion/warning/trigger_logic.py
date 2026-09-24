"""Warning engine alert state machine."""
def determine_warning_level(composite_risk: float) -> str:
    if composite_risk >= 0.8:
        return "DANGER"
    elif composite_risk >= 0.6:
        return "WARNING"
    elif composite_risk >= 0.4:
        return "WATCH"
    elif composite_risk >= 0.2:
        return "ADVISORY"
    else:
        return "NORMAL"
