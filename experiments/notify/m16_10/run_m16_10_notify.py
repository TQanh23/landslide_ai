"""m16_10 gates G1-G3 (artifacts/decisions/m16_10_plan.md section 2): dry-run replay of the alert events.

Run from the repo root: python experiments/notify/m16_10/run_m16_10_notify.py
Writes results/m16_10/ (events, counts, gate result, environment, report) and mirrors them to
artifacts/results/m16_10/, the gate result to artifacts/gates/ and the report to reports/. Never sends anything (DryRunChannel, no log of sends).
G4 (a real send through Zalo Bot or SMS Gateway for Android) is manual on Quynh's machine: MANUAL_PENDING here.
"""
import json
import os
import platform
import shutil
import subprocess
import sys
from importlib import metadata

import pandas as pd

sys.path.insert(0, os.getcwd())
from src.dashboard import data  # noqa: E402
from src.notify import channels as ch  # noqa: E402
from src.notify import events as evm  # noqa: E402
from src.notify import notifier as nt  # noqa: E402
from src.notify.__main__ import pack_levels  # noqa: E402

P = "m16_10_"
OUT = os.path.join("results", "m16_10")
MIRROR = os.path.join("artifacts", "results", "m16_10")
BASE = "4407dff"
QC, RULE = "CALIBRATED_THIRD_PARTY_M12_30", "wsr"
SCENARIOS = ("MCC_S1", "TT_2017")
PROTECTED = ["src/fusion", "src/iot", "src/temporal", "src/dashboard", "config/warning_config.yaml", "db/"]


def path(name):
    return os.path.join(OUT, P + name)


def write_text(p, text):
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def write_json(name, obj):
    write_text(path(name), json.dumps(obj, indent=2, ensure_ascii=False, default=str) + "\n")


def git(*a):
    return subprocess.run(["git", *a], capture_output=True, text=True).stdout.strip()


def raw_crossings(lv, min_level):
    """Upward crossings to >= min_level per (node, site), counted directly with pandas (G3 reference)."""
    out = {}
    m = evm.RANK[min_level]
    for (n, s), g in lv.sort_values("timestamp").groupby(["node_id", "site_id"]):
        r = g["level"].astype(object).map(evm.rank)
        out[(n, s)] = int(((r >= m) & ~(r.shift(fill_value=-1) >= m)).sum())
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    cfg = nt.load_config()
    data.verify()
    all_ev, rows, g3_ok = [], [], True
    for sc in SCENARIOS:
        lv = pack_levels(sc, QC, RULE)
        raw = raw_crossings(lv, cfg["min_level"])
        ev0 = evm.alert_events(lv, cfg["min_level"], 0, False)
        ev = evm.alert_events(lv, cfg["min_level"], cfg["cooldown_h"], False)
        evd = evm.alert_events(lv, cfg["min_level"], cfg["cooldown_h"], True)
        all_ev.append(ev)
        for (n, s), k in raw.items():
            def cnt(e, **kw):
                sel = (e["node_id"] == n) & (e["site_id"] == s)
                for c, v in kw.items():
                    sel &= e[c] == v
                return int(sel.sum())
            r0 = cnt(ev0, kind="RAISE")
            g3_ok &= r0 == k
            rows.append({"scenario": sc, "node_id": n, "site_id": s, "raw_crossings": k, "raise_cooldown0": r0,
                         "notify": cnt(ev, decision="NOTIFY"), "notify_raise": cnt(ev, kind="RAISE", decision="NOTIFY"),
                         "notify_escalate": cnt(ev, kind="ESCALATE"), "held_cooldown": cnt(ev, decision="COOLDOWN"),
                         "degraded_notify_if_on": cnt(evd, kind="DEGRADED", decision="NOTIFY")})
    events = pd.concat(all_ev, ignore_index=True)
    events.to_csv(path("events.csv"), index=False, lineterminator="\n")
    counts = pd.DataFrame(rows)
    counts.to_csv(path("counts.csv"), index=False, lineterminator="\n")

    # text check on every NOTIFY event of the replay (no send, no log)
    n_sms = nt.Notifier(ch.AndroidSmsGatewayChannel("http://dry", "u", "p", ["+84000000000"]), send=False, echo=False)
    n_zalo = nt.Notifier(ch.ZaloBotChannel("dry", ["dry"]), send=False, echo=False)
    todo = events[events["decision"] == "NOTIFY"].to_dict("records")
    sms = [n_sms.text(e) for e in todo]
    zalo = [n_zalo.text(e) for e in todo]
    from src.notify import message as msg
    text_ok = all(t.isascii() and (msg.gsm7_length(t) or 999) <= msg.SMS_MAX and t.endswith(msg.NOT_OFFICIAL_SMS)
                  for t in sms) and all(t.endswith(msg.NOT_OFFICIAL_VI) for t in zalo)

    tests = subprocess.run([sys.executable, "-m", "pytest", "tests/notify", "-q", "-p", "no:cacheprovider"],
                           capture_output=True, text=True)
    last = (tests.stdout.strip().splitlines() or [""])[-1]
    diff = git("diff", "--stat", BASE, "--", *PROTECTED)
    tot_raw, tot_notify = int(counts["raw_crossings"].sum()), int(counts["notify"].sum())
    gates = {
        "G1_unit_tests": {"status": "PASS" if tests.returncode == 0 else "FAIL", "pytest": last},
        "G2_no_logic_change": {"status": "PASS" if diff == "" else "FAIL", "base": BASE, "paths": PROTECTED,
                               "diff_stat": diff, "m16_1_pack_verify": "PASS"},
        "G3_replay_dry_run": {"status": "PASS" if g3_ok and text_ok else "FAIL",
                              "raise_cooldown0_equals_raw_crossings": bool(g3_ok), "texts_ok": bool(text_ok),
                              "n_notify_events": len(todo), "raw_crossings_total": tot_raw,
                              "notify_total_cooldown_h": cfg["cooldown_h"], "notify_total": tot_notify,
                              "reduction_vs_raw": round(1 - tot_notify / tot_raw, 3) if tot_raw else None,
                              "sms_max_gsm7_units": max((msg.gsm7_length(t) for t in sms), default=0)},
        "G4_real_send": {"status": "MANUAL_PENDING",
                         "how": "python -m src.notify test --channel zalo --send (LEWS_NOTIFY_SEND=1 in .env)"},
    }
    auto = [g["status"] for k, g in gates.items() if k != "G4_real_send"]
    write_json("gate_result.json", {"milestone": "m16_10", "qc": QC, "rule": RULE, "config": cfg, "gates": gates,
                                    "overall_status": "PASS" if all(s == "PASS" for s in auto) else "FAIL",
                                    "note": "G4 manual; overall covers G1-G3"})
    write_json("environment.json", {"python": sys.version, "platform": platform.platform(),
                                    "packages": {q: metadata.version(q) for q in ("pandas", "pyarrow", "pyyaml")},
                                    "git_head": git("rev-parse", "HEAD")})
    rep = report(cfg, counts, gates, zalo[:1], sms[:1])
    write_text(path("report.md"), rep)
    os.makedirs(MIRROR, exist_ok=True)
    os.makedirs("reports", exist_ok=True)
    for f in ("events.csv", "counts.csv", "gate_result.json", "environment.json", "report.md"):
        shutil.copyfile(path(f), os.path.join(MIRROR, P + f))
    shutil.copyfile(path("report.md"), os.path.join("reports", P + "report.md"))
    shutil.copyfile(path("gate_result.json"), os.path.join("artifacts", "gates", P + "gate_result.json"))
    print(json.dumps({k: g["status"] for k, g in gates.items()}, indent=1))


def report(cfg, counts, gates, zalo, sms):
    g3 = gates["G3_replay_dry_run"]
    cols = list(counts.columns)
    tab = "\n".join(["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)] +
                    ["| " + " | ".join(str(v) for v in r) + " |" for r in counts.itertuples(index=False)])
    lines = [
        "# m16_10: thông báo thử nghiệm khi mức ghép tăng (Zalo Bot / SMS Gateway for Android)", "",
        "Prototype thử nghiệm trên dữ liệu mô phỏng. Tin gửi cho người vận hành, không phải cảnh báo cho người dân; "
        "phát tin cảnh báo thiên tai cho cộng đồng do cơ quan có thẩm quyền thực hiện (Quyết định 18/2021/QĐ-TTg). "
        "Plan: `artifacts/decisions/m16_10_plan.md`.", "",
        f"Cấu hình: `min_level` {cfg['min_level']}, `cooldown_h` {cfg['cooldown_h']}, `notify_degraded` "
        f"{cfg['notify_degraded']}, QC {QC}, rule `{RULE}`.", "",
        "## Gate", "",
        *(f"- **{k}**: {g['status']}" for k, g in gates.items()), "",
        f"Replay dry-run: {g3['raw_crossings_total']} lần chuyển thô lên ≥ {cfg['min_level']}, "
        f"{g3['notify_total']} tin với cooldown {cfg['cooldown_h']} h (giảm {g3['reduction_vs_raw']:.0%}). "
        f"Tin SMS dài nhất {g3['sms_max_gsm7_units']} đơn vị GSM-7 (≤ 160, 1 tin).", "",
        "## Số sự kiện theo nút × vị trí", "", tab, "",
        "`degraded_notify_if_on`: số tin NODE_DEGRADED nếu bật `notify_degraded` (mặc định tắt).", "",
        "## Ví dụ nội dung", "", "Zalo:", "", f"> {zalo[0] if zalo else ''}", "", "SMS:", "",
        f"> {sms[0] if sms else ''}", "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    main()
