"""pwp1_2 (PA-2) rain preparation for D2 (amendments A3, A4). Rain only: no pressure, no VWC, no model.

A4: main result uses the original rain at every station (the PA-1 COEF_ERROR correction of Lares is dropped);
sensitivity multiplies by 0.254/0.2 every positive 5-min value that is a 0.2 mm multiple (not 0.254) in every
0.2 mm period of results/pwp1_1/pwp1_1_rain_periods.csv (UNRESOLVED, NO_SWITCH_02 and Lares 2022-09..2024-04).
A3: station-months with 0 mm while the other D2 stations with >= 80% coverage average >= 30 mm -> RAIN_DEAD, set NaN.
Rebuilt from the 5-min clean rain of pwp1_0 (the 10-min sums of pwp1_1 cannot undo a per-value correction).
Run from the repo root: .venv/Scripts/python.exe experiments/pwp/pwp1_2/prep_pwp1_2_rain.py
"""
import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from experiments.pwp.common import splits as SP  # noqa: E402

_spec = importlib.util.spec_from_file_location("pwp1_1", "experiments/pwp/pwp1_1/run_pwp1_1_dataset.py")
B = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(B)

OUT = Path("results/pwp1_2")
PERIODS = Path("results/pwp1_1/pwp1_1_rain_periods.csv")
SCHEMA = pa.schema([("dataset", pa.string()), ("station", pa.string()), ("deployment", pa.string()),
                    ("timestamp_utc", pa.timestamp("ns", tz="UTC")), ("column", pa.string()),
                    ("rain_mm", pa.float64()), ("rain_mm_x127", pa.float64()), ("n_samples", pa.int32()),
                    ("tip_period_mm", pa.string()), ("rain_dead", pa.bool_()), ("provenance", pa.string())])


def tip_period(per, ts):
    mon = ts.tz_localize(None).to_period("M")
    tip = np.full(len(ts), per.iloc[0]["tip_mm"], dtype=object)
    for _, r in per.iterrows():
        tip[(mon >= pd.Period(r.first_month, "M")) & (mon <= pd.Period(r.last_month, "M"))] = r.tip_mm
    tip[mon > pd.Period(per.iloc[-1]["last_month"], "M")] = per.iloc[-1]["tip_mm"]
    return tip.astype(float)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    periods = pd.read_csv(PERIODS)
    grids = {}
    for st in sorted(periods["station"].unique()):
        r = B.read("D2", st, ["rain"])
        per = periods[periods.station == st].sort_values("first_month")
        for dep, d in r.groupby("deployment"):
            vals, masks = B.wide(d, "value_clean"), B.wide(d, "mask").fillna(0).astype(np.int64)
            col = vals.columns[0]
            v = vals[col].to_numpy(float)
            _k254, k2 = B.tip_kind(np.nan_to_num(v))
            x = v.copy()
            fix = (tip_period(per, vals.index) == 0.2) & (v > 0) & k2
            x[fix] *= 0.254 / 0.2
            both = pd.DataFrame({"p": v, "x": x}, index=vals.index)
            g, n, _m = B.grid10(both, pd.DataFrame({"p": masks[col], "x": masks[col]}), ["p", "x"], ["p", "x"])
            grids[(st, dep)] = (col, g, n["p"], tip_period(per, g.index))
    # A3 monthly totals and coverage on the 10-min primary rain, per station (all deployments)
    tot, cov = {}, {}
    for st in sorted({k[0] for k in grids}):
        s = pd.concat([grids[k][1]["p"] for k in grids if k[0] == st]).sort_index()
        mon = s.index.tz_localize(None).to_period("M")
        tot[st] = s.groupby(mon).sum()
        cov[st] = s.groupby(mon).count() / (s.groupby(mon).size().index.days_in_month * 144)
    totals, coverage = pd.DataFrame(tot), pd.DataFrame(cov).fillna(0.0)
    dead = pd.DataFrame(SP.rain_dead_months(totals, coverage),
                        columns=["station", "month", "total_mm", "coverage", "n_others", "others_mean_mm"])
    dead.to_csv(OUT / "pwp1_2_rain_dead.csv", index=False, lineterminator="\n")
    dead_set = {(r.station, r.month) for r in dead.itertuples()}
    w = pq.ParquetWriter(OUT / "pwp1_2_d2_rain_10min.parquet", SCHEMA, compression="zstd")
    for (st, dep), (col, g, n, tip) in sorted(grids.items()):
        months = g.index.tz_localize(None).to_period("M").astype(str)
        is_dead = np.array([(st, m) in dead_set for m in months])
        df = pd.DataFrame({"dataset": "D2", "station": st, "deployment": dep, "timestamp_utc": g.index, "column": col,
                           "rain_mm": np.where(is_dead, np.nan, g["p"]), "rain_mm_x127": np.where(is_dead, np.nan, g["x"]),
                           "n_samples": n.to_numpy(np.int32), "tip_period_mm": np.where(tip == 0.2, "0.2", "0.254"),
                           "rain_dead": is_dead, "provenance": B.PROV})
        w.write_table(pa.Table.from_pandas(df, preserve_index=False).cast(SCHEMA))
    w.close()
    print(dead.to_string())


if __name__ == "__main__":
    main()
