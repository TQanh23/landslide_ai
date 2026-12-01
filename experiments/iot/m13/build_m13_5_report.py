import argparse
import json
import os
import sys
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.abspath("."))
sys.path.insert(0, os.path.abspath("experiments/iot/m13"))
import m13_3_box_reimpl as BOX
import m13_5_edge as E

D = "artifacts/results/m13_5/m13_5_"
ap = argparse.ArgumentParser()
ap.add_argument("--out", default=D + "report.md")
out = ap.parse_args().out
g = json.load(open(D + "gate_result.json", encoding="utf-8"))
air = pd.read_csv(D + "airtime.csv")
ret = pd.read_csv(D + "retention.csv", keep_default_na=False)
up = pd.read_csv(D + "uplinks.csv")
plan = open("artifacts/decisions/m13_5_plan.md", encoding="utf-8").read()
limits = plan.split("## 8. Giới hạn (chép nguyên vào báo cáo)")[1].strip()
r = g["recommendation_rule"]
G3 = g["G3"]

# post hoc sensitivity: B before encoding; A over every sample of the stream instead of one instant
raw = BOX.m4_raw(seed=42)
acc = raw[["ax_raw", "ay_raw", "az_raw"]].to_numpy().astype(float)
gyro = raw[["gx_raw", "gy_raw", "gz_raw"]].to_numpy().astype(float)
b = [E.uplink_block(acc[k * 6000:(k + 1) * 6000], gyro[k * 6000:(k + 1) * 6000])["dyn_rms_max_g"] for k in range(24)]
st = up[up.scheme == "A"].state.to_numpy()
b = pd.Series(b)
rb = {s: b[st == s].median() / b[st == "STABLE"].median() for s in ("DEFORMATION", "SLIDING")}
am = np.abs(np.linalg.norm(acc / E.LSB_ACC, axis=1) - 1)
ss = raw["state"].to_numpy()
ra = {s: np.median(am[ss == s]) / np.median(am[ss == "STABLE"]) for s in ("DEFORMATION", "SLIDING")}


def md(head, rows):
    head, rows = [*head, "provenance"], [[*x, "SIMULATED_SENSOR"] for x in rows]
    return "\n".join("| " + " | ".join(map(str, x)) + " |" for x in (head, ["---"] * len(head), *rows))


vi = lambda x, d=3: f"{float(x):.{d}f}" if str(x) != "" else "-"
yn = lambda x: "đạt" if x else "không"
rows = []
for sf in range(7, 13):
    q = {s: air[(air.scheme == s) & (air.sf == sf)].iloc[0] for s in "ABC"}
    rows.append([f"SF{sf}", *(f"{q[s].airtime_ms:.1f} ({'cả hai' if q[s].both_ok else 'chỉ dwell' if q[s].dwell_400ms_ok else 'chỉ 1 %' if q[s].duty_1pct_ok else 'không'})" for s in "ABC")])
t1 = md(["SF", "A: 32 byte, ms (đạt ràng buộc)", "B: 42 byte, ms (đạt ràng buộc)", "C: 120 byte, ms (đạt ràng buộc)"], rows)
t1b = md(["SF", "A + 13 byte, ms", "B + 13 byte, ms", "C + 13 byte, ms", "A, s/giờ", "B, s/giờ", "C, s/giờ"],
         [[f"SF{sf}", *(f"{air[(air.scheme == s) & (air.sf == sf)].iloc[0].airtime_with_13B_overhead_ms:.1f}" for s in "ABC"),
           *(f"{air[(air.scheme == s) & (air.sf == sf)].iloc[0].airtime_s_per_h:.2f}" for s in "ABC")] for sf in range(7, 13)])
t2 = md(["phương án", "trạng thái", "số lần gửi", "RMSE góc (°)", "đại diện động, trung vị (g)", "tỉ số so STABLE",
         "đại diện động sau giải mã (g)", "tỉ số sau giải mã"],
        [[x.scheme, x.state, x.n_uplinks, vi(x.tilt_rmse_deg), vi(x.dyn_median_g, 5), vi(x.dyn_ratio_to_stable, 2),
          vi(x.dyn_median_after_decode_g, 5),
          ("không xác định" if x.scheme == "A" else vi(x.dyn_ratio_to_stable_after_decode, 2))] for x in ret.itertuples()])
t3 = md(["phương án", "lần gửi đầu tiên sau phút 180 vượt 3 × trung vị STABLE", "sau giải mã"],
        [[x.scheme, f"trễ {vi(x.first_visible_latency_min, 0)} phút", x.first_visible_latency_min_after_decode if x.scheme == "A" else f"trễ {vi(x.first_visible_latency_min_after_decode, 0)} phút"]
         for x in ret.itertuples() if x.state == "ALL" and x.scheme != "C"])
t4 = md(["trạng thái", "số cửa sổ", "lệch góc lớn nhất (°)", "dyn_rms trên nút, trung vị (g)", "dyn_rms của m4_features, trung vị (g)", "lệch dyn_rms lớn nhất (g)"],
        [[s, v["n_windows"], vi(v["tilt_abs_diff_max_deg"], 4), vi(v["dyn_rms_edge_median_g"], 6), vi(v["dyn_rms_m4_median_g"], 6), vi(v["dyn_rms_abs_diff_max_g"], 6)] for s, v in G3.items()])
R = lambda s, st: ret[(ret.scheme == s) & (ret.state == st)].iloc[0]
txt = f"""**Kết luận: `{g["verdict"]}`** (G1–G4 đều đạt). **Khuyến nghị theo quy tắc mục 5: giữ payload v2 (A)**, không thêm khối đặc trưng (B) ở bước này.

Đây là kiểm thử phần mềm, không phải kiểm chứng khoa học.

Phương trình, hằng số và kịch bản gốc của hộp đất là của Hoàng Khắc Anh Nhật.

# m13_5: IMU 10 Hz, đặc trưng trên nút, gói LoRa

- Mọi bản ghi là `SIMULATED_SENSOR`. Không sửa `src/`, `config/` hay hợp đồng v2. Không có firmware.
- Plan: `artifacts/decisions/m13_5_plan.md` (SHA256 `{g["plan_sha256"]}`). Deviation D1–D7: `artifacts/decisions/m13_5_deviations.md` (D1–D6 ghi trước khi chạy).
- IMU chạy theo lịch thời gian của M4, không theo vật lý: các con số "thấy được" chỉ cho biết tín hiệu còn lại sau khi nén, không nói gì về khả năng phát hiện sạt lở.

## Gate

| gate | nội dung | kết quả |
| --- | --- | --- |
| G1 | vòng mã hóa: sai lớn nhất / nửa bước = {g["G1"]["payload_max_err_over_half_step"]:.3f} (payload v2), {g["G1"]["block_max_err_over_half_step"]:.3f} (khối B), đều ≤ 1; {g["G1"]["parsed"]}/24 gói qua `parse_lora_packet`, không có quarantine | {yn(g["G1_pass"])} |
| G2 | thời gian phát: 3 giá trị tính tay, đơn điệu theo SF và theo byte | {yn(g["G2_pass"])} |
| G3 | góc ước lượng trong STABLE lệch tối đa {G3["STABLE"]["tilt_abs_diff_max_deg"]:.4f}° (ngưỡng 0,1°) | {yn(g["G3_pass"])} |
| G4 | chạy lại trùng từng ô | {yn(g["G4_pass"])} |

## Thời gian phát (SX127x, BW 125 kHz, CR 4/5, preamble 8, header tường minh, CRC)

{t1}

- Trong ngoặc: ràng buộc đạt được. Hai ràng buộc chỉ là giả định tham chiếu (1 % chu kỳ phát, tức 36 s/giờ; 400 ms mỗi gói). Báo cáo **không** khẳng định đây là quy định pháp lý ở Việt Nam.
- SF lớn nhất còn đạt cả hai: A = SF{r["max_sf_both_ok"]["A"]}, B = SF{r["max_sf_both_ok"]["B"]}, C = không SF nào. C (120 byte mỗi giây) không đạt 1 % ở bất kỳ SF nào.
- A và B gửi 6 gói mỗi giờ nên ràng buộc 1 % luôn đạt; ràng buộc bó là 400 ms.
- Phương án C, 72 000 byte mỗi 10 phút, cần {g["C_packets_per_10min"]["51"]} / {g["C_packets_per_10min"]["115"]} / {g["C_packets_per_10min"]["222"]} gói nếu mỗi gói tối đa 51 / 115 / 222 byte.

Thêm 13 byte overhead LoRaWAN (báo riêng, không dùng trong ràng buộc) và tổng thời gian phát mỗi giờ (phần ứng dụng):

{t1b}

## Lượng thông tin còn lại (24 lần gửi)

{t2}

{t3}

- STABLE và SLIDING chỉ có **một** lần gửi mỗi loại (phút 10 và phút 240), nên trung vị STABLE là trung vị của một số. Các tỉ số rất nhiễu.
- **A sau giải mã:** bước 0,01 g của payload v2 lớn hơn biên độ rung của STABLE (cỡ 0,0003 g), nên |‖a‖ − 1 g| sau giải mã bằng đúng 0 trong STABLE và trung vị WATER_ACCUMULATION; tỉ số không xác định. Trong DEFORMATION giá trị sau giải mã là **cùng một số** 0,002447 g ở cả 5 lần gửi: đó là làm tròn của góc nghiêng (0,07; 0; 1,00), không phải rung. Quy tắc dùng mẫu chưa mã hóa (D2).
- **B:** `tilt_mean_deg` là trung bình 10 phút nên trễ khi góc đang đổi (RMSE DEFORMATION {vi(R("B", "DEFORMATION").tilt_rmse_deg, 2)}° so với {vi(R("A", "DEFORMATION").tilt_rmse_deg, 2)}° của A). B vẫn mang cả payload v2 nên không mất `rotation_x`.

## Đặc trưng trên nút so với M4 (G3 và phần báo cáo)

{t4}

Góc nghiêng ước lượng từ trung bình gia tốc của cửa sổ; M4 dùng góc thật. Năm cửa sổ lệch `dyn_rms` nhiều nhất đều nằm ở phút 230,4–231,1, tức đoạn dốc đầu SLIDING của M4.

## Quy tắc khuyến nghị (mục 5 của plan, chốt trước)

| điều kiện | kết quả |
| --- | --- |
| 1. B vừa một gói (42 byte) và đạt cả hai ràng buộc ở SF ≤ 10, đọc là **mọi** SF 7–10 (D1) | **không**: SF10 là 534,5 ms, vượt 400 ms |
| 1'. đọc là **ít nhất một** SF ≤ 10 | đạt (SF7–SF9) |
| 2. tỉ số nhìn thấy của B ≥ A ở cả DEFORMATION lẫn SLIDING | **không**: DEFORMATION {vi(R("B", "DEFORMATION").dyn_ratio_to_stable, 2)} so với {vi(R("A", "DEFORMATION").dyn_ratio_to_stable, 2)}; SLIDING {vi(R("B", "SLIDING").dyn_ratio_to_stable, 1)} so với {vi(R("A", "SLIDING").dyn_ratio_to_stable, 1)} |

**Khuyến nghị: giữ payload v2.** Kết quả này không đổi theo cách đọc điều kiện 1, vì điều kiện 2 cũng không đạt. Lý do ghi theo plan: (1) ở SF10, B vượt 400 ms; (2) tỉ số nhìn thấy của B không lớn hơn A.

**Nên đọc kết quả này thế nào:**
- Điều kiện 1 theo cách chặt cũng loại chính A (SF10: 452,6 ms). Nó không phân biệt B với A: cả hai cùng có SF lớn nhất là 9.
- Điều kiện 2 chênh rất ít ở DEFORMATION và phụ thuộc vào **một** mẫu STABLE của A, cùng bước làm tròn 0,0001 g của B (STABLE của B là 0,0005 g). Khi đổi cách lấy số, so sánh hậu kiểm (không thuộc quy tắc): B trước khi mã hóa cho tỉ số {rb["DEFORMATION"]:.2f} (DEFORMATION) và {rb["SLIDING"]:.1f} (SLIDING); A tính trên mọi mẫu của chuỗi 10 Hz thay vì một mẫu thì tỉ số trung vị là {ra["DEFORMATION"]:.2f} và {ra["SLIDING"]:.1f}.
- Cả hai phương án đều nhìn thấy lần gửi đầu sau phút 180 (trễ 10 phút) trên mẫu chưa mã hóa. Với A, sau giải mã thì không xác định được.
- Quy tắc và kết quả giữ nguyên như đã đăng ký. Muốn so A với B công bằng hơn cần nhiều lần gửi STABLE và một quy tắc mới, ở bước riêng.

## Giới hạn

{limits}
"""
open(out, "w", encoding="utf-8", newline="\n").write(txt)
for w in ("dự báo", "triển khai", "kiểm chứng", "validated"):
    for i, line in enumerate(txt.splitlines(), 1):
        if w in line.lower():
            print(w, i, line[:160])
print(txt)
print("hậu kiểm, không dùng trong quy tắc:", f"B trước mã hóa {rb['DEFORMATION']:.2f} (DEFORMATION), {rb['SLIDING']:.1f} (SLIDING);",
      f"A trên mọi mẫu {ra['DEFORMATION']:.2f} (DEFORMATION), {ra['SLIDING']:.1f} (SLIDING)")
