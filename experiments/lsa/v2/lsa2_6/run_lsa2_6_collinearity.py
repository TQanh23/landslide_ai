"""lsa2_6: Spearman correlation and VIF of the LSA v2 features (descriptive only).

Plan: artifacts/decisions/lsa2_6_plan.md (committed before running). Reads the lsa2_3
datasets; fits no model, computes no AUC and changes no closed result.
Run from the repo root: .venv/Scripts/python.exe experiments/lsa/v2/lsa2_6/run_lsa2_6_collinearity.py
"""
import hashlib
import json
import platform
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

EVENTS = ["2018-06-23", "2017-10-10"]
DATA_DIR = Path("artifacts/datasets")
MANIFEST = DATA_DIR / "lsa2_3_dataset_manifest.json"
PLAN = Path("artifacts/decisions/lsa2_6_plan.md")
OUT = Path("results/lsa2_6")
MIRROR = Path("artifacts/results/lsa2_6")
REPORTS = Path("reports")
V1_PAIRS = Path("LSA_ensemble/outputs/feature_selection/high_correlation_pairs.csv")
V1_AUDIT = Path("LSA_ensemble/outputs/feature_selection/REDUCED_PHYSICAL_audit_table.csv")
CAT = "landcover_2015"
STRONG_RHO, VIF_NOTABLE, VIF_HIGH = 0.7, 5.0, 10.0
SENTENCE = ("Các số liệu này chỉ mô tả; bộ đặc trưng được chốt trước trong "
            "lsa2_3_preregistration (commit 16e0958) và không thay đổi.")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_text(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def write_csv(df, name, index=True):
    with open(OUT / name, "w", encoding="utf-8", newline="\n") as f:
        df.to_csv(f, index=index, lineterminator="\n")
    return name


def one_hot(codes, categories):
    """lsa2_4 encoding: S2 categories keep a column, every other code maps to 'other'."""
    level = np.where(codes.isin(categories), codes.astype(int).astype(str), "other")
    order = [str(c) for c in categories] + ["other"]
    counts = pd.Series(level).value_counts().reindex(order, fill_value=0)
    reference = counts.idxmax()  # first in `order` on ties
    cols, dropped_constant = {}, []
    for lv in order:
        if lv == reference:
            continue
        col = (level == lv).astype(float)
        if col.min() == col.max():
            dropped_constant.append(f"{CAT}_{lv}")
        else:
            cols[f"{CAT}_{lv}"] = col
    return pd.DataFrame(cols, index=codes.index), reference, dropped_constant, counts


def vif_table(X):
    rows = []
    for col in X.columns:
        y = X[col].to_numpy(float)
        A = np.column_stack([np.ones(len(X)), X.drop(columns=col).to_numpy(float)])
        beta, *_ = np.linalg.lstsq(A, y, rcond=None)
        ssr = float(((y - A @ beta) ** 2).sum())
        sst = float(((y - y.mean()) ** 2).sum())
        r2 = 1.0 - ssr / sst
        rows.append({"feature": col, "r2": r2, "vif": 1.0 / (1.0 - r2)})
    return pd.DataFrame(rows)


def strong_pairs(corr):
    out = []
    cols = list(corr.columns)
    for i, a in enumerate(cols):
        for b in cols[i + 1:]:
            if abs(corr.loc[a, b]) >= STRONG_RHO:
                out.append((a, b, float(corr.loc[a, b])))
    return out


def max_offdiag(corr):
    v = corr.to_numpy(float).copy()
    np.fill_diagonal(v, np.nan)
    a = pd.DataFrame(v, index=corr.index, columns=corr.columns).abs().stack().idxmax()
    return a[0], a[1], float(corr.loc[a[0], a[1]])


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    MIRROR.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    plan_commit = subprocess.run(["git", "log", "-1", "--format=%h", "--", str(PLAN)],
                                 capture_output=True, text=True).stdout.strip()
    if not plan_commit:
        sys.exit("STOP: plan is not committed")

    # v1 source values (rule 7); stop if they are not the documented ones
    pairs = pd.read_csv(V1_PAIRS)
    v1_sr = float(pairs[(pairs.feature_1 == "slope") & (pairs.feature_2 == "roughness")].pearson_r.iloc[0])
    audit = pd.read_csv(V1_AUDIT).set_index("feature")
    v1_clay_p, v1_clay_s = audit.loc["clay", "pearson_max"], audit.loc["clay", "spearman_max"]
    if round(v1_sr, 3) != 0.927 or v1_clay_p != "0.775 (sand)" or v1_clay_s != "0.771 (sand)":
        sys.exit(f"STOP: v1 source values differ: {v1_sr}, {v1_clay_p}, {v1_clay_s}")

    written, env_events, res = [], {}, {}
    pearson_rows = [{"dataset": "v1 YenBai_LSA_spatial_dataset.csv", "sample": "all 2450 rows",
                     "pair": "slope-roughness", "pearson_r": v1_sr, "n": 2450, "source": f"{V1_PAIRS.as_posix()} (pearson_r)"}]
    for event in EVENTS:
        ev = manifest["events"][event]
        path = DATA_DIR / f"lsa2_3_dataset_{event}.parquet"
        digest = sha256(path)
        if digest != ev["dataset"]["sha256"]:
            sys.exit(f"STOP: SHA256 mismatch for {path}: {digest}")
        features = ev["feature_list_ordered"]
        numeric = [f for f in features if f != CAT]
        categories = ev["s2_landcover_categories"]["categories"]
        df = pd.read_parquet(path)
        if df[features].isna().any().any():
            sys.exit(f"STOP: NaN in features of {event}")
        main_rows = df[df["ratio_set"] == "1:1"]
        samples = {"main": main_rows, "positives": df[df["label"] == 1]}
        env_events[event] = {"path": str(path).replace("\\", "/"), "sha256": digest, "samples": {}}
        res[event] = {}
        for sname, d in samples.items():
            suffix = "" if sname == "main" else "_positives"
            spearman = d[numeric].corr(method="spearman")
            sc = d[numeric].drop(columns="aspect").copy()
            sc.insert(0, "aspect_cos", np.cos(np.radians(d["aspect"])))
            sc.insert(0, "aspect_sin", np.sin(np.radians(d["aspect"])))
            spearman_sc = sc.corr(method="spearman")
            oh, reference, dropped, counts = one_hot(d[CAT], categories)
            vif = vif_table(pd.concat([d[numeric], oh], axis=1))
            vif["reference_level"] = f"{CAT}_{reference}"
            vif["dropped_constant_columns"] = ";".join(dropped)
            vif["n"] = len(d)
            written += [write_csv(spearman, f"lsa2_6_spearman_{event}{suffix}.csv"),
                        write_csv(spearman_sc, f"lsa2_6_spearman_aspect_sincos_{event}{suffix}.csv"),
                        write_csv(vif, f"lsa2_6_vif_{event}{suffix}.csv", index=False)]
            r = float(np.corrcoef(d["slope"], d["roughness"])[0, 1])
            pearson_rows.append({"dataset": f"v2 lsa2_3 {event}", "sample": sname, "pair": "slope-roughness",
                                 "pearson_r": r, "n": len(d), "source": str(path).replace("\\", "/")})
            env_events[event]["samples"][sname] = {
                "n": int(len(d)), "n_pos": int((d.label == 1).sum()), "n_neg": int((d.label == 0).sum()),
                "landcover_level_counts": {k: int(v) for k, v in counts.items()},
                "reference_level": reference, "dropped_constant_columns": dropped}
            res[event][sname] = {"spearman": spearman, "spearman_sc": spearman_sc, "vif": vif, "n": len(d),
                                 "reference": reference, "dropped": dropped, "pearson_sr": r}
    pearson = pd.DataFrame(pearson_rows)
    written.append(write_csv(pearson, "lsa2_6_pearson_slope_roughness.csv", index=False))

    env = {"milestone": "lsa2_6", "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "plan": str(PLAN).replace("\\", "/"), "plan_commit": plan_commit,
           "python": platform.python_version(), "numpy": np.__version__, "pandas": pd.__version__,
           "platform": platform.platform(), "manifest_sha256": sha256(MANIFEST),
           "provenance": "HISTORICAL_EVENT", "events": env_events,
           "v1_sources": {str(V1_PAIRS).replace("\\", "/"): sha256(V1_PAIRS),
                          str(V1_AUDIT).replace("\\", "/"): sha256(V1_AUDIT)}}
    write_text(OUT / "lsa2_6_environment.json", json.dumps(env, indent=2, ensure_ascii=False) + "\n")

    # ---- report ----
    L = ["# lsa2_6 report: Spearman correlation and VIF of the LSA v2 features (DESCRIPTIVE)", "",
         f"Date: {datetime.now(timezone.utc):%Y-%m-%d}. Plan: `{str(PLAN).replace(chr(92), '/')}` ({plan_commit}), committed before running. "
         "Deviations: none. No model was fitted and no AUC was computed; lsa2_3, lsa2_4 and lsa2_5 are unchanged. "
         "Experimental prototype; no operational claim. Labels: `HISTORICAL_EVENT`.", "",
         f"**{SENTENCE}**", "",
         "Wording: |ρ| ≥ 0.7 = strong; VIF ≥ 5 = notable; VIF ≥ 10 = high. No p-values. Main sample = `ratio_set == \"1:1\"` "
         "(both labels); sensitivity = positives only. Dataset SHA256 matched the manifest for both events.", "",
         "## Spearman (8 numeric features, aspect in degrees)", "",
         "| Event | Sample | n | Pairs with abs(ρ) ≥ 0.7 | Largest other abs(ρ) |", "|---|---|---|---|---|"]
    for event in EVENTS:
        for sname in ["main", "positives"]:
            r = res[event][sname]
            sp = strong_pairs(r["spearman"])
            rest = r["spearman"].copy()
            for a, b, _ in sp:
                rest.loc[a, b] = rest.loc[b, a] = 0.0
            a, b, v = max_offdiag(rest)
            txt = "; ".join(f"{a}–{b} {v:+.3f}" for a, b, v in sp) or "none"
            L.append(f"| {event} | {sname} | {r['n']} | {txt} | {a}–{b} {v:+.3f} |")
    L += ["", "Full main-sample matrices (ρ, lower triangle):", ""]
    for event in EVENTS:
        m = res[event]["main"]["spearman"]
        cols = list(m.columns)
        L += [f"**{event}**", "", "| | " + " | ".join(cols[:-1]) + " |", "|---|" + "---|" * (len(cols) - 1)]
        for i, a in enumerate(cols[1:], start=1):
            L.append(f"| {a} | " + " | ".join(f"{m.loc[a, b]:+.2f}" if j < i else "" for j, b in enumerate(cols[:-1])) + " |")
        L.append("")
    L += ["## Aspect as sin / cos (secondary table, main sample)", "",
          "| Event | Largest abs(ρ) of aspect_sin with another feature | Largest abs(ρ) of aspect_cos with another feature | ρ(aspect_sin, aspect_cos) | Largest abs(ρ) of aspect (degrees) |",
          "|---|---|---|---|---|"]
    for event in EVENTS:
        r = res[event]["main"]
        m = r["spearman_sc"]
        others = [c for c in m.columns if c not in ("aspect_sin", "aspect_cos")]
        cells = []
        for k in ("aspect_sin", "aspect_cos"):
            b = m.loc[k, others].abs().idxmax()
            cells.append(f"{b} {m.loc[k, b]:+.3f}")
        d = r["spearman"].loc["aspect"].drop("aspect")
        b = d.abs().idxmax()
        L.append(f"| {event} | {cells[0]} | {cells[1]} | {m.loc['aspect_sin', 'aspect_cos']:+.3f} | {b} {d[b]:+.3f} |")
    L += ["", "## VIF (8 numeric features + one-hot land cover, reference level dropped)", "",
          "| Feature | 2018-06-23 main | 2018-06-23 positives | 2017-10-10 main | 2017-10-10 positives |", "|---|---|---|---|---|"]
    allcols = []
    for event in EVENTS:
        for sname in ["main", "positives"]:
            for c in res[event][sname]["vif"]["feature"]:
                if c not in allcols:
                    allcols.append(c)
    for c in allcols:
        cells = []
        for event in EVENTS:
            for sname in ["main", "positives"]:
                v = res[event][sname]["vif"].set_index("feature")["vif"]
                if c in v.index:
                    cells.append(f"**{v[c]:.2f}**" if v[c] >= VIF_NOTABLE else f"{v[c]:.2f}")
                elif c == f"{CAT}_{res[event][sname]['reference']}":
                    cells.append("reference")
                else:
                    cells.append("constant, dropped")
        L.append(f"| {c} | " + " | ".join(cells) + " |")
    notable = []
    for event in EVENTS:
        for sname in ["main", "positives"]:
            v = res[event][sname]["vif"]
            for _, row in v[v.vif >= VIF_NOTABLE].iterrows():
                notable.append(f"{event} {sname}: {row.feature} {row.vif:.2f} ({'high' if row.vif >= VIF_HIGH else 'notable'})")
    L += ["", "VIF ≥ 5 (bold above): " + ("; ".join(notable) if notable else "none") + ".", "",
          "## Comparison with v1 (across datasets; not the same study area or negatives)", "",
          "| Pair | Statistic | v1 | v2 2018-06-23 (main / positives) | v2 2017-10-10 (main / positives) |", "|---|---|---|---|---|"]
    def pr(e):
        return f"{res[e]['main']['pearson_sr']:.3f} / {res[e]['positives']['pearson_sr']:.3f}"
    def srho(e):
        return f"{res[e]['main']['spearman'].loc['slope', 'roughness']:.3f} / {res[e]['positives']['spearman'].loc['slope', 'roughness']:.3f}"
    L += [f"| slope–roughness | Pearson | {v1_sr:.3f} | {pr(EVENTS[0])} | {pr(EVENTS[1])} |",
          f"| slope–roughness | Spearman (context, not in the planned comparison) | {audit.loc['slope', 'spearman_max']} "
          f"(audit table, `spearman_max` of slope) | {srho(EVENTS[0])} | {srho(EVENTS[1])} |",
          "| clay–sand | Pearson / Spearman | 0.775 / 0.771 | sand is not a v2 feature | sand is not a v2 feature |", "",
          f"v1 sources: `{str(V1_PAIRS).replace(chr(92), '/')}` (column `pearson_r`) and `{str(V1_AUDIT).replace(chr(92), '/')}` "
          "(columns `pearson_max`, `spearman_max`), both computed on `YenBai_LSA_spatial_dataset.csv` (2,450 rows, province-wide negatives).", "",
          "## Notes", "",
          "- Aspect in degrees is a circular variable, so its Spearman values and its VIF describe the encoding the model uses, not a monotonic relation.",
          "- VIF is computed on the one-hot design with the most frequent land-cover level as reference: "
          + "; ".join(f"{e} {s}: {res[e][s]['reference']}" + (f" (constant, dropped: {', '.join(res[e][s]['dropped'])})" if res[e][s]['dropped'] else "")
                      for e in EVENTS for s in ["main", "positives"]) + ".",
          "- The 1:1 sample mixes positives and sampled negatives, so its correlations describe that sample, not the study-area terrain.",
          "", "Outputs: `results/lsa2_6/lsa2_6_*` (mirrored to `artifacts/results/lsa2_6/`).", ""]
    report = "\n".join(L)
    write_text(OUT / "lsa2_6_report.md", report)
    write_text(REPORTS / "lsa2_6_report.md", report)
    for name in written + ["lsa2_6_report.md"]:
        shutil.copyfile(OUT / name, MIRROR / name)
    print(report)


if __name__ == "__main__":
    main()
