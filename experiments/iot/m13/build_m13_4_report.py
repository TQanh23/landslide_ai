import argparse
import json
import re
import pandas as pd

D = "artifacts/results/m13_4/m13_4_"
ap = argparse.ArgumentParser()
ap.add_argument("--out", default=D + "report.md")
out = ap.parse_args().out
g = json.load(open(D + "gate_result.json", encoding="utf-8"))
c = pd.read_csv(D + "cases.csv", keep_default_na=False)
cov = pd.read_csv(D + "coverage.csv", keep_default_na=False)
cl = pd.read_csv(D + "clean_flags.csv", keep_default_na=False)
plan = open("artifacts/decisions/m13_4_plan.md", encoding="utf-8").read()
limits = plan.split("## 8. Giới hạn (chép nguyên vào báo cáo)")[1].strip()


def md(head, rows):
    head, rows = [*head, "provenance"], [[*r, "SIMULATED_SENSOR"] for r in rows]
    return "\n".join("| " + " | ".join(map(str, r)) + " |" for r in (head, ["---"] * len(head), *rows))


NAME = {"E1": "mất gói", "E2": "gai ngoài dải", "E3": "gai trong dải", "E4": "kẹt (soil)", "E5": "trôi",
        "E6": "kẹt và gai `rotation_x`", "E7": "hỏng gói", "E8": "trùng gói"}
t1 = md(["mã", "lỗi", "ca chạy", "khớp", "lệch", "lệch ở phút 40/150", "lệch ở ALT", "NOT_RUN"],
        [[x["code"], NAME[x["code"]], x["n_run"], x["n_match"], x["n_mismatch"],
          f'{x["plan_slots_mismatch"]}/{x["plan_slots_run"]}', f'{x["alt_mismatch"]}/{x["alt_run"]}', x["n_not_run"]]
         for x in g["by_code"]]
        + [["**tổng**", "", g["n_cases_run"], g["n_match"], g["n_mismatch"],
            f'{sum(x["plan_slots_mismatch"] for x in g["by_code"])}/{sum(x["plan_slots_run"] for x in g["by_code"])}',
            f'{sum(x["alt_mismatch"] for x in g["by_code"])}/{sum(x["alt_run"] for x in g["by_code"])}', g["n_not_run"]]])
bad = c[c["match"] == "False"]
t2 = md(["kịch bản", "ca", "slot", "t0 (phút)", "dòng lệch: oracle -> kết quả", "phân loại"],
        [[r.scenario_id, f"{r.code} {r.variant}", r.slot, r.onset_min, r.mismatch_detail, r.classification]
         for r in bad.itertuples()])
h = c[(c.code == "E4") & (c.variant == "H90") & (c.status == "RUN")]
iv = lambda x: int(float(x))
t3 = md(["kịch bản", "slot", "t0", "dòng STUCK, exact", "dòng STUCK, variance (mặc định)", "dòng variance sót", "khớp oracle (exact)"],
        [[r.scenario_id, r.slot, r.onset_min, iv(r.stuck_rows_exact), iv(r.stuck_rows_variance),
          iv(r.stuck_rows_missed_by_variance), "có" if r.match == "True" else "không"] for r in h.itertuples()])
n_all = sum(iv(x) == 0 for x in h.stuck_rows_variance)
tot_ex, tot_v = sum(map(iv, h.stuck_rows_exact)), sum(map(iv, h.stuck_rows_variance))
t4 = md(["lỗi", "ca", "kênh", "số ca", "1 phút, mặc định", "1 phút, exact", "10 phút", "kết quả 1 phút", "kết quả 10 phút"],
        [[r.code, r.variant, f"`{r.channel}`", r.n_runs, r.caught_1min_variance, r.caught_1min_exact, r.caught_10min,
          r.result_1min, r.result_10min] for r in cov.itertuples()])
r6 = cov[cov.code == "E6"]
t5 = md(["ca", "QC trong hợp đồng v2 (MISSING_ONLY)", "`apply_qc` trực tiếp, profile `tilt` (variance)"],
        [[r.variant, f"{r.caught_1min_variance}/{r.n_runs}", f"{iv(r.caught_tilt_profile_direct)}/{r.n_runs}"] for r in r6.itertuples()])
ct = []
for run in ("variance", "exact", "10min"):
    for kind in ("data", "empty"):
        s = cl[(cl.run == run) & (cl.channel == kind)]
        ct.append([run, "3 kênh có dữ liệu" if kind == "data" else "10 kênh trống", len(s), s.n_rows.astype(int).sum(),
                   *(iv(s[k].replace("", 0).astype(float).sum()) for k in ("MISSING", "OUTLIER", "STUCK"))])
t6 = md(["lần chạy", "kênh", "số chuỗi", "số dòng", "MISSING", "OUTLIER", "STUCK"], ct)
lat = c[(c.status == "RUN") & (c.latency_min != "")].assign(latency_min=lambda d: d.latency_min.astype(float))
t7 = md(["mã", "ca", "số ca có cờ", "độ trễ nhỏ nhất (phút)", "độ trễ lớn nhất (phút)"],
        [[k[0], k[1], len(d), iv(d.latency_min.min()), iv(d.latency_min.max())] for k, d in lat.groupby(["code", "variant"])])
n_out = int(c[c.status == "RUN"].n_flags_outside_window.astype(float).sum())
gone = cov[(cov.result_1min == "bắt được") & (cov.result_10min == "không bắt được")]
gone = ", ".join(dict.fromkeys(f"{a} {b}" for a, b in zip(gone.code, gone.variant)))

txt = f"""**Kết luận: `{g["verdict"]}`.** G1 {"đạt" if g["G1_pass"] else "không đạt"}, G2 {"đạt" if g["G2_pass"] else "không đạt"}, G3 {"đạt" if g["G3_pass"] else "không đạt"}. {g["n_match"]}/{g["n_cases_run"]} ca khớp oracle, {g["n_mismatch"]} ca lệch, đều ở E4 H = 90 và đều thuộc loại "luật không bao phủ"; 0 ca "lỗi code". {g["n_not_run"]} ca của plan không chạy được vì chuỗi ngắn (D1).

Đây là kiểm thử phần mềm, không phải kiểm chứng khoa học.

Phương trình, hằng số và kịch bản gốc của hộp đất là của Hoàng Khắc Anh Nhật.

# m13_4: kiểm thử QC và health bằng lỗi cảm biến cài sẵn

- Mọi bản ghi là `SIMULATED_SENSOR`, truyền kiểu `SIMULATED_REPLAY`. Ngưỡng `PLACEHOLDER_UNCALIBRATED`, không đổi. Không sửa `src/` hay `config/`.
- Plan: `artifacts/decisions/m13_4_plan.md` (SHA256 `{g["plan_sha256"]}`). Deviation D1–D7: `artifacts/decisions/m13_4_deviations.md`, ghi trước khi chạy.
- Oracle chỉ đọc bảng mục 4 của plan, không gọi `apply_qc` hay `evaluate_node_health`. Oracle không đổi sau khi chạy. Script chạy một lần; trong lần đó toàn bộ ma trận được tính hai lượt để lấy G3.

## Gate

| gate | nội dung | kết quả |
| --- | --- | --- |
| G1 | 6 lần chạy sạch đi qua cả chuỗi, nhãn nguồn giữ nguyên, số dòng mỗi bước khớp số gói | {"đạt" if g["G1_pass"] else "không đạt"} |
| G2 | mọi ca đã chạy khớp oracle từng dòng | {"đạt" if g["G2_pass"] else "không đạt"} ({g["n_match"]}/{g["n_cases_run"]}) |
| G3 | chạy lại cùng seed 42 trùng từng ô ({g["n_pipeline_runs_compared_G3"]} lần gọi `run_pipeline`) | {"đạt" if g["G3_pass"] else "không đạt"} |

## Khớp và lệch theo mã lỗi

{t1}

- "Phút 40/150" là các ca đúng chữ của plan. "ALT" là các ca thay thế khi phút 150 (hoặc trọn đoạn lỗi) vượt quá chuỗi (D1). G2 tính trên cả hai.
- Plan có 204 ca (6 kịch bản × 2 thời điểm × 17 ca): {g["n_cases_run"] - sum(x["alt_run"] for x in g["by_code"])} chạy được, {g["n_not_run"]} không; {sum(x["alt_run"] for x in g["by_code"])} ca ALT chạy thêm. E5 chỉ có 6 ca vì đoạn trôi dài 121 phút.
- Số cờ ngoài cửa sổ lỗi (kênh được so, mọi ca): {n_out}.

## Các ca lệch

{t2}

**Vì sao lệch.** Bảng oracle đếm 60 mẫu từ mẫu kẹt đầu tiên. Khi mẫu ngay trước t0 đã có cùng giá trị sau khi mã hóa 0,1 điểm, chuỗi không đổi dài hơn đoạn kẹt, nên STUCK bật sớm 1–4 phút. Luật trong code ("60 phút liền không đổi") được làm đúng: kết quả trùng `rule_reference` (bản viết lại độc lập của luật) trên mọi dòng của cửa sổ so. Ba trong 8 ca nằm ở phút 40 của plan, nên kết luận không phụ thuộc các ca ALT. Bảng mục 4 không bao phủ tình huống này, nên phân loại là "luật không bao phủ". Không sửa oracle, không sửa code.

## STUCK: `variance` (mặc định) so với `exact`, E4 H = 90

{t3}

Với mặc định `variance`, {n_all}/{len(h)} ca không có dòng STUCK nào; tổng cộng sót {tot_ex - tot_v}/{tot_ex} dòng STUCK của `exact` (dư số float, m12_28 D2). Các dòng này được báo, không tính vào G2 (plan mục 5). Đây là phát hiện lớn nhất của bước: với tín hiệu này, kẹt 90 phút thường không bị thấy ở cấu hình mặc định.

## Lần chạy sạch (6 kịch bản, không cài lỗi)

{t6}

- Cờ báo nhầm trên kênh có dữ liệu: **0** ở cả ba cách chạy. Dự đoán của plan (độ phân giải 0,1 điểm làm STUCK bật khi θ giảm chậm) **không xảy ra**: khi khô dần, giá trị mã hóa đổi ít nhất một lần trong mỗi 60 phút.
- 10 kênh trống là NaN theo thiết kế nên mọi dòng là MISSING; không phải báo nhầm.

## Độ trễ phát hiện

{t7}

Độ trễ 0 là cờ ở chính mẫu lỗi. E4 H = 90 (chạy `exact`) trễ 55–59 phút: bằng cửa sổ 60 phút trừ phần mẫu trước t0 trùng giá trị. Ca không có cờ nào không có độ trễ: E3 +3, E4 H = 30, E5, E6 và E8.

## Ma trận bao phủ (dùng cho chương 4)

{t4}

- Số trong ô là số ca bắt được trên số ca chạy. "Bắt được" = có cờ khác VALID mà lần chạy sạch không có, trong [t0, mẫu ngay sau đoạn lỗi].
- Ở E7, gói hỏng đều vào quarantine với đúng lý do, ở bước nhận gói, trước khi chia lưới nên không phụ thuộc chu kỳ; cột 10 phút chỉ nói cờ trên lưới.
- E8 không gắn cờ theo thiết kế: lưới giữ gói đến sau và `n_packets_in_bin` = 2.

**Chuỗi 1 phút không thấy:** E3 +3 điểm, E4 H = 30 (ngắn hơn cửa sổ), E5 (không có luật cho trôi), E6 (`rotation_x` không có `qc_profile`); E4 H = 90 chỉ thấy một phần với mặc định.

## Báo thêm 1: chạy lại ở chu kỳ 10 phút

- Bắt được ở 1 phút và biến mất ở 10 phút: {gone}. Mỗi ô 10 phút chỉ giữ gói cuối, nên lỗi ngắn không rơi vào gói cuối thì không để lại dấu.
- E1 D = 20 và D = 60 vẫn thấy (ô trống thành MISSING). E4 H = 90 chỉ thấy ở {int(cov[(cov.code == "E4") & (cov.variant == "H90")].caught_10min.iloc[0])}/{int(cov[(cov.code == "E4") & (cov.variant == "H90")].n_runs.iloc[0])} ca (chạy `variance`).

## Báo thêm 2: E6 nếu `rotation_x` dùng profile `tilt`

{t5}

Cùng giá trị, gọi `apply_qc` trực tiếp với sensor `tilt` (±90°, ROC 10° mỗi 10 phút). Gai +30° bị bắt ở mẫu gai và mẫu sau; kẹt 90 phút bị bắt từ mẫu thứ 60. Lần chạy sạch không có cờ nào. Hợp đồng v2 không đổi; đoạn này chỉ chạy tới phút 160, trước khi lịch của M4 chuyển sang DEFORMATION (phút 180), nên không nói gì về độ nghiêng lớn.

## Giới hạn

{limits}
"""
open(out, "w", encoding="utf-8", newline="\n").write(txt)
for w in ("dự báo", "triển khai", "kiểm chứng", "validated"):
    for i, line in enumerate(txt.splitlines(), 1):
        if w in line.lower():
            print(w, i, line[:160])
print(txt)
