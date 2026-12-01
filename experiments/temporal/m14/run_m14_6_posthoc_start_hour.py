"""m14_6 post hoc, descriptive (written after CONFIRM was seen; changes no verdict): when in the UTC day do the detecting
alarms start? The GPM day is spread evenly over its 24 hours, so rain_1h of the first hour already carries the whole
day's total. Reads results/m14_6/m14_6_episodes.csv only; writes m14_6_posthoc_start_hour.csv (one row per series and
detector) and m14_6_posthoc_start_hour_24h.csv (all 24 UTC hours) next to it.

    python experiments/temporal/m14/run_m14_6_posthoc_start_hour.py
"""
import pandas as pd

SRC, DST = "results/m14_6/m14_6_episodes.csv", "results/m14_6/m14_6_posthoc_start_hour.csv"
DST24 = "results/m14_6/m14_6_posthoc_start_hour_24h.csv"


def start_hour(t_end):
    """t_end: end of the 10-min bin. UTC hour h of the bin, i.e. bins ending in (h:00, h+1:00]; the hourly models decide
    hour h at h+1:00."""
    return (t_end - pd.Timedelta(minutes=10)).dt.hour


def tables(e):
    """Summary and 24-hour distribution of the alarm-start hour of the detections, per series and detector."""
    rows, rows24 = [], []
    for (mode, d), g in e.groupby(["mode", "detector"], sort=False):
        x = g[g["detected"]]
        h = start_hour((pd.to_datetime(x["t_fs_utc"]) - pd.to_timedelta(x["lead_h"], unit="h")).dt.round("10min"))
        f, early = h == 0, x["lead_h"] >= 12 - 1e-9
        rows.append({"mode": mode, "detector": d, "n_episode_nodes": len(g), "n_detected": len(x),
                     "share_detected_start_in_first_utc_hour": f.mean(), "uniform_share": 1 / 24,
                     "n_early12": int(early.sum()), "share_early12_start_in_first_utc_hour": f[early].mean(),
                     "E_12": early.sum() / len(g), "E_12_without_first_utc_hour_starts": (early & ~f).sum() / len(g),
                     "D": len(x) / len(g), "D_without_first_utc_hour_starts": (~f).sum() / len(g)})
        rows24 += [{"mode": mode, "detector": d, "utc_hour": k, "n_detected": int((h == k).sum()),
                    "share_detected": (h == k).mean(), "n_early12": int((early & (h == k)).sum())} for k in range(24)]
    return pd.DataFrame(rows), pd.DataFrame(rows24)


def main():
    assert start_hour(pd.Series(pd.to_datetime(["2024-09-08 00:00", "2024-09-08 00:10", "2024-09-08 01:00",
                                                "2024-09-08 01:10"]))).tolist() == [23, 0, 0, 1]
    t, t24 = tables(pd.read_csv(SRC))
    t.to_csv(DST, index=False, lineterminator="\n")
    t24.to_csv(DST24, index=False, lineterminator="\n")
    print(t.round(3).to_string())
    print(t24.pivot_table(index=["mode", "detector"], columns="utc_hour", values="n_detected", sort=False).astype(int)
          .to_string())


if __name__ == "__main__":
    main()
