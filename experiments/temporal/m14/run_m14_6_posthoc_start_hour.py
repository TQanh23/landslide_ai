"""m14_6 post hoc, descriptive (written after CONFIRM was seen; changes no verdict): when in the UTC day do the detecting
alarms start? The GPM day is spread evenly over its 24 hours, so rain_1h of the first hour already carries the whole
day's total. Reads results/m14_6/m14_6_episodes.csv only; writes m14_6_posthoc_start_hour.csv next to it.

    python experiments/temporal/m14/run_m14_6_posthoc_start_hour.py
"""
import pandas as pd

SRC, DST = "results/m14_6/m14_6_episodes.csv", "results/m14_6/m14_6_posthoc_start_hour.csv"


def first_hour(t_end):
    """t_end: end of the 10-min bin. True for the bins of hour 0 of the UTC day (00:00, 01:00]; the hourly models
    decide that hour at 01:00."""
    m = t_end.dt.hour * 60 + t_end.dt.minute
    return (m > 0) & (m <= 60)


def main():
    assert first_hour(pd.Series(pd.to_datetime(["2024-09-08 00:00", "2024-09-08 00:10", "2024-09-08 01:00",
                                                "2024-09-08 01:10"]))).tolist() == [False, True, True, False]
    e = pd.read_csv(SRC)
    rows = []
    for (mode, d), g in e.groupby(["mode", "detector"], sort=False):
        x = g[g["detected"]]
        f = first_hour((pd.to_datetime(x["t_fs_utc"]) - pd.to_timedelta(x["lead_h"], unit="h")).dt.round("10min"))
        early = x["lead_h"] >= 12 - 1e-9
        rows.append({"mode": mode, "detector": d, "n_episode_nodes": len(g), "n_detected": len(x),
                     "share_detected_start_in_first_utc_hour": f.mean(), "uniform_share": 1 / 24,
                     "n_early12": int(early.sum()), "share_early12_start_in_first_utc_hour": f[early].mean(),
                     "E_12": early.sum() / len(g), "E_12_without_first_utc_hour_starts": (early & ~f).sum() / len(g)})
    pd.DataFrame(rows).to_csv(DST, index=False, lineterminator="\n")
    print(pd.DataFrame(rows).round(3).to_string())


if __name__ == "__main__":
    main()
