"""Time manipulation and zero-lookahead checking."""
import pandas as pd

def to_utc_iso(dt) -> str:
    ts = pd.to_datetime(dt, utc=True)
    return ts.isoformat()

def is_strictly_pre_event(obs_time, event_time) -> bool:
    t_obs = pd.to_datetime(obs_time, utc=True)
    t_evt = pd.to_datetime(event_time, utc=True)
    return t_obs < t_evt
