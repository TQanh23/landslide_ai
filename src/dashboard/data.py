"""Read the m16_1 data pack for the m16_2 test dashboard (artifacts/decisions/m16_2_plan.md).

The dashboard only reads this pack: no detector, level or threshold is computed here. Default source is the committed
mirror artifacts/results/m16_1/ (every file < 10 MB); M16_1_DATA_DIR switches to another copy (e.g. results/m16_1).
Every file is checked against m16_1_mirror_manifest.json before it is read. Functions are pure (no Streamlit needed);
the readers are wrapped in st.cache_data when Streamlit is importable, so each slice is read once per process.
m16_4: the table readers (options, timeline, sites, truth, milestones, durations) go through repository.py; with
LEWS_DB_URL set they read the PostgreSQL copy of the pack, otherwise the pack files as before. Static files (map,
bounds, experiment config, reports) are always read from the pack folder.
m16_5: model_scores() (through the repository), model_milestones(), model_summary() and model_card() read the m16_5
pack of the HGB shadow run (artifacts/results/m16_5/, M16_5_DATA_DIR); HGB never enters the levels.
Experimental prototype: the levels are display states, not warnings; the truth is model FS < 1, not a real landslide.
"""
import hashlib
import json
import os
from pathlib import Path

import pandas as pd
import yaml

REPO = Path(__file__).resolve().parents[2]
MIRROR = REPO / "artifacts" / "results" / "m16_1"
MANIFEST = MIRROR / "m16_1_mirror_manifest.json"
ENV_DIR = "M16_1_DATA_DIR"
P = "m16_1_"
WARNING_CONFIG = REPO / "config" / "warning_config.yaml"
REPORTS = {k: REPO / "artifacts" / "results" / k / f"{k}_report.md" for k in ("m14_4", "m15_2", "m12_30", "m16_1")}

BANNER = ("Prototype thử nghiệm. Mức hiển thị không phải cảnh báo. Sự thật trong các kịch bản là FS < 1 của mô hình, "
          "không phải sạt lở thật.")
SCENARIOS = ("TT_2017", "MCC_S1", "PUKRONGTA")
QC_DEFAULT = "CALIBRATED_THIRD_PARTY_M12_30"
RULE_DEFAULT = "wsr"
SCENARIO_LABEL = {"TT_2017": "TT_2017 · phát lại HYDRUS, Trạm Tấu 2017",
                  "MCC_S1": "MCC_S1 · nút mô phỏng S1, Mù Cang Chải 2017",
                  "PUKRONGTA": "PUKRONGTA · dữ liệu Pukrongta (Thái Lan) phát lại"}
DEFAULT_T = {"TT_2017": "2017-10-10 21:50", "MCC_S1": "2017-08-02 00:00"}  # else the first bin
ORDERED = ("NORMAL", "ADVISORY", "WATCH", "WARNING", "DANGER")
MILESTONE_TEXT = {
    "T_FS_MINUS_72H": "Đầu cửa sổ 72 h trước t_FS.",
    "R72_GE_80MM_FIRST": "Mưa 72 h (GPM) lần đầu ≥ 80 mm trong cửa sổ.",
    "WSR_ON_FIRST": "WSR bật lần đầu trong cửa sổ (alarm thô, trước khi xét health).",
    "LEVEL_GE_ADVISORY_FIRST": "Mức ghép lần đầu ≥ ADVISORY ở vị trí {site}.",
    "T_FS": "FS < 1 của mô hình m14_2 (t_FS); ô 10 phút mang trạng thái cuối giờ có nhãn t_FS − 10 phút.",
}


def cache(fn):
    try:
        import streamlit as st
    except ImportError:  # pure use without Streamlit
        return fn
    return st.cache_data(show_spinner=False)(fn)


def pack_dir() -> Path:
    d = os.environ.get(ENV_DIR)
    if not d:
        return MIRROR
    p = Path(d)
    return p if p.is_absolute() else REPO / p


def sha256(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


@cache
def verify(d: str = None) -> dict:
    """SHA256 of every manifest file in the pack folder; ValueError on a missing file or a mismatch."""
    d = Path(d) if d else pack_dir()
    files = json.loads(MANIFEST.read_text(encoding="utf-8"))["files"]
    out = {}
    for f, v in files.items():
        p = d / f
        if not p.exists():
            raise ValueError(f"m16_1 pack file missing: {p}")
        got = sha256(p)
        if got != v["sha256"]:
            raise ValueError(f"SHA256 mismatch for {p}: {got} != {v['sha256']} (m16_1_mirror_manifest.json)")
        out[f] = got
    return out


def repo():
    """Table source (m16_4): the pack, or its PostgreSQL copy when LEWS_DB_URL is set (src/dashboard/repository.py)."""
    from src.dashboard.repository import get_repository  # repository imports this module
    return get_repository()


def path(name: str) -> Path:
    verify(str(pack_dir()))
    return pack_dir() / f"{P}{name}"


@cache
def levels() -> dict:
    """{code: {name, color, level}} from config/warning_config.yaml, in file order."""
    cfg = yaml.safe_load(WARNING_CONFIG.read_text(encoding="utf-8"))["warning_engine"]["levels"]
    return {lv["code"]: {"name": lv["name"], "color": lv["color"], "level": lv["level"]} for lv in cfg}


@cache
def options() -> dict:
    """Per scenario: QC dicts, rules, nodes and the time range of the timeline."""
    return repo().options()


@cache
def timeline(scenario: str, qc: str, rule: str, node: str) -> pd.DataFrame:
    """Rows of one scenario x QC dict x rule x node (every site), sorted by site and time."""
    return repo().timeline(scenario, qc, rule, node)


def node_series(tl: pd.DataFrame) -> pd.DataFrame:
    """One row per bin with the node columns (identical at every site): the rows of the first site."""
    first = tl["site_id"].iloc[0]
    sel = tl["site_id"].isna() if pd.isna(first) else tl["site_id"] == first
    return tl[sel].reset_index(drop=True)


def site_levels(tl: pd.DataFrame) -> pd.DataFrame:
    """timestamp x site_id table of the fused level (empty for PUKRONGTA)."""
    g = tl[tl["site_id"].notna()]
    if g.empty:
        return pd.DataFrame()
    w = g.pivot(index="timestamp", columns="site_id", values="level")
    rank = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}  # class 1, 2, 3
    return w[sorted(w.columns, key=lambda c: rank.get(c.rsplit("_", 1)[-1], 9))]


def levels_at(tl: pd.DataFrame, t) -> dict:
    """{site_id: level} at bin t (the last bin <= t)."""
    sl = site_levels(tl)
    if sl.empty:
        return {}
    k = max(0, sl.index.searchsorted(pd.Timestamp(t), side="right") - 1)
    return sl.iloc[k].to_dict()


@cache
def sites(scenario: str) -> list:
    return repo().sites(scenario)


@cache
def map_bounds() -> dict:
    return json.loads(path("map_bounds.json").read_text(encoding="utf-8"))


def map_png() -> Path:
    return path("map.png")


@cache
def truth() -> pd.DataFrame:
    return repo().truth()


@cache
def milestones() -> pd.DataFrame:
    return repo().milestones()


@cache
def durations() -> pd.DataFrame:
    return repo().durations()


@cache
def experiment_config() -> dict:
    return json.loads(path("experiment_config.json").read_text(encoding="utf-8"))


def num(x, d=1) -> str:
    """Vietnamese decimal comma, thin grouping as the reports (4 705,7)."""
    s = f"{x:,.{d}f}"
    return s.replace(",", " ").replace(".", ",")


def season_share(dur, scenario, qc, rule, level, site_id) -> tuple:
    """(hours, total hours, share) of one level at one site over the whole scenario (node ALL)."""
    r = dur[(dur["scenario"] == scenario) & (dur["qc_thresholds"] == qc) & (dur["rule"] == rule)
            & (dur["node_id"] == "ALL") & (dur["site_id"] == site_id) & (dur["level"] == level)].iloc[0]
    return float(r["hours"]), float(r["n_bins_total"]) / 6.0, float(r["share"])


def replay_steps(ms: pd.DataFrame) -> list:
    """Milestone steps in file order of the first QC dict: [(milestone, site_id or None)]."""
    q = ms["qc_thresholds"].iloc[0]
    g = ms[ms["qc_thresholds"] == q]
    return [(m, None if pd.isna(s) else s) for m, s in zip(g["milestone"], g["site_id"])]


def replay_row(ms: pd.DataFrame, qc: str, step) -> dict:
    """Display strings of one milestone for one QC dict (what the replay page shows)."""
    m, site = step
    g = ms[(ms["qc_thresholds"] == qc) & (ms["milestone"] == m)]
    r = (g[g["site_id"] == site] if site else g).iloc[0]
    found = pd.notna(r["bin"])
    val = r["value"]
    if pd.isna(val):
        val = ""
    try:
        val = num(float(val), 3 if m == "T_FS" else 1)
    except (TypeError, ValueError):
        val = "" if pd.isna(val) else str(val)
    return {"milestone": m, "site_id": site or "", "text": MILESTONE_TEXT[m].format(site=site),
            "bin": int(r["bin"]) if found else None,
            "time_utc": pd.Timestamp(r["bin_timestamp_utc"]).strftime("%d/%m/%Y %H:%M") if found else "không có",
            "lead_h": num(float(r["lead_h"])) if found else "", "value": val,
            "health_ok": "" if pd.isna(r["health_ok_at_bin"]) else ("đúng" if str(r["health_ok_at_bin"]) == "True"
                                                                      else "sai"),
            "t_fs_utc": str(r["t_fs_utc"])}


# ----------------------------------------------------------------------------- m16_5: HGB in shadow mode
# The m16_5 pack (artifacts/decisions/m16_5_plan.md section 2) is read only for display next to WSR; nothing in it
# enters timeline(), the levels or the milestones above. No pack -> the functions return empty and the pages are m16_2.
MIRROR5 = REPO / "artifacts" / "results" / "m16_5"
MANIFEST5 = MIRROR5 / "m16_5_mirror_manifest.json"
ENV_DIR5 = "M16_5_DATA_DIR"
P5 = "m16_5_"
SHADOW_SCENARIO = "TT_2017"
SHADOW_NAME = "HGB · chạy song song"
SHADOW_CAPTION = ("HGB chạy song song để so sánh, không dùng cho mức hiển thị. Học trên cảm biến ảo của HYDRUS "
                  "(m14_5); 2017 là năm dùng để chọn ngưỡng.")  # plan section 3, verbatim
SHADOW_REASON = {"MCC_S1": "HGB không chạy ở MCC_S1: nút của simulator bể chứa m13_1 nằm ngoài miền huấn luyện của "
                           "m14_5 (HYDRUS-1D, cảm biến ảo m14_3).",
                 "PUKRONGTA": "HGB không chạy ở PUKRONGTA: không có mưa mm nên không dựng được 3 đặc trưng mưa."}
MODEL_COLUMNS = ("scenario", "node_id", "timestamp", "hour_k", "model", "tau", "p", "score", "alarm", "output_type",
                 "input_provenance", "role")


def model_dir() -> Path:
    d = os.environ.get(ENV_DIR5)
    if not d:
        return MIRROR5
    p = Path(d)
    return p if p.is_absolute() else REPO / p


def model_available() -> bool:
    """The m16_5 manifest and every file it lists are present (not cached: G4 switches the folder)."""
    if not MANIFEST5.exists():
        return False
    files = json.loads(MANIFEST5.read_text(encoding="utf-8"))["files"]
    return all((model_dir() / f).exists() for f in files)


@cache
def verify_model(d: str = None) -> dict:
    """SHA256 of every m16_5 pack file against m16_5_mirror_manifest.json; ValueError on a mismatch."""
    d = Path(d) if d else model_dir()
    out = {}
    for f, v in json.loads(MANIFEST5.read_text(encoding="utf-8"))["files"].items():
        got = sha256(d / f)
        if got != v["sha256"]:
            raise ValueError(f"SHA256 mismatch for {d / f}: {got} != {v['sha256']} (m16_5_mirror_manifest.json)")
        out[f] = got
    return out


def model_path(name: str) -> Path:
    verify_model(str(model_dir()))
    return model_dir() / f"{P5}{name}"


@cache
def model_scores(scenario: str, node: str) -> pd.DataFrame:
    """HGB rows (one per 10-min bin) of one node; empty without the m16_5 pack."""
    if not model_available():
        return pd.DataFrame(columns=list(MODEL_COLUMNS))
    return repo().model_scores(scenario, node)


@cache
def model_milestones() -> pd.DataFrame:
    if not model_available():
        return pd.DataFrame()
    return pd.read_csv(model_path("milestones.csv"), float_precision="round_trip")


@cache
def model_summary() -> pd.DataFrame:
    if not model_available():
        return pd.DataFrame()
    return pd.read_csv(model_path("season_summary.csv"), float_precision="round_trip")


@cache
def model_card() -> dict:
    if not model_available():
        return {}
    return json.loads(model_path("model_card.json").read_text(encoding="utf-8"))


def limits(name: str) -> list:
    """The bullets under **Giới hạn** of a mirrored report, verbatim."""
    lines = REPORTS[name].read_text(encoding="utf-8").splitlines()
    k = next(i for i, x in enumerate(lines) if x.startswith("**Giới hạn**"))
    out = []
    for x in lines[k + 1:]:
        if x.startswith("- "):
            out.append(x[2:])
        elif out and not x.strip():
            break
    return out

