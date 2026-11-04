# m14_3 report: chấm W1 và WS trên cảm biến ảo với sự thật FS < 1 của m14_2

**Q14_3a là `W1_BLIND`. Q14_3b là `WS_NOT_SELECTED`: không κ nào đạt báo sai ≤ 1,0 lần / 30 ngày trên SELECT (`NO_CANDIDATE`), nên không có κ được chọn.**

**Chọn κ trên SELECT** (51 ô, chuỗi đo; phát hiện / báo sai mỗi 30 ngày, trung vị qua ô): κ = 0: 0,60 / 1,70; κ = 1: 1,00 / 2,88; κ = 2: 1,00 / 3,97.

**EVAL** (2018, 2020, 2022): 52 ô được chấm (cột B1, B2′), 310 đợt nguy hiểm theo ô, 5 nút mỗi lần chạy. Trung vị qua ô, KTC 95 % bootstrap theo ô. WS chỉ là mô tả vì không có κ được chọn.

| Bộ báo | Chuỗi | Phát hiện (KTC 95 %) | Lead trung vị (h) | Báo sai / 30 ngày |
| --- | --- | --- | --- | --- |
| W1 ρ = 10 | đo | 0,00 (0,00–0,01) | 14 (25/1550 đợt × nút) | 0,03 |
| W1 ρ = 10 | không nhiễu | 0,00 (0,00–0,00) | — | 0,00 |
| WS κ = 0 | đo / không nhiễu | 0,60 (0,57–0,70) / 0,80 (0,73–0,83) | 17 / 20 | 1,59 / 1,01 |
| WS κ = 1 | đo / không nhiễu | 0,74 (0,64–0,80) / 1,00 (0,83–1,00) | 23 / 25 | 2,65 / 1,66 |
| WS κ = 2 | đo / không nhiễu | 0,80 (0,73–0,83) / 0,75 (0,67–0,83) | 26 / 27 | 3,87 / 1,74 |

- **Q14_3c:** với W1, chênh "không nhiễu − đo" có trung vị 0,00 (−0,01; 0,00). W1 không bật trên θ₆₀ không nhiễu; 25 lần bắt được trên chuỗi đo là do nhiễu. Trong 72 h trước t_FS, 11,6 % ô 60 cm có nhãn `AMBIGUOUS_100` hay `FAULT_*`.
- **Vì sao W1 không bật:** max của x̃₆₀ − nền 7 ngày trong 72 h trước t_FS có trung vị 4,4 (p10–p90: 1,3–6,5) trên chuỗi không nhiễu và 5 (2–7) trên chuỗi đo, đều dưới ρ = 10. Với WS, max của x̃₆₀ − M(t) có trung vị 1,0 (−2,0–3,4) và 0 (−4–3).
- **W1 mô tả (đo):** ρ = 5 cho 0,80 / 1,12 báo sai; ρ = 3 cho 1,00 / 3,79 báo sai.
- **Theo cột** (W1 / WS κ = 0, đo; số ô): B1 (8) 0,02 / 0,37; B2′(150) (35) 0,00 / 0,70; B2′(300) (9) 0,00 / 0,36.
- **Theo vị trí:** MCC (28 ô) 0,00 / 0,80; TT (52 ô) 0,00 / 0,60.
- **B2 nền Ks/100** (trước giờ dừng `SATURATED`, mô tả): W1 đo 0,00 ở B2(150) (58 ô) và 0,04 ở B2(300) (60 ô); W1 không nhiễu 0,00.

**Cấu hình chính m14_2** (B2′(150), Rosetta Ks × 1, c′ = 5, φ′ = 30, β p50; giờ địa phương). W1 ρ = 10 không bật ở cả 4 đợt, cả không nhiễu lẫn 5 nút. Lead của WS κ = 0/1/2 là trên chuỗi không nhiễu:

- TT 11/10/2017 05:00 (SELECT): WS bật, lead 16 / 17 / 19 h; 5/5 nút ở cả ba κ.
- TT 25/6/2018 07:00: WS lead 26 / 33 / 38 h; 5/5 nút.
- TT 30/8/2018 23:00: WS lead 10 / 13 / 17 h; 5/5 nút.
- TT 26/8/2022 07:00: WS κ = 0, 1 lead 17 / 56 h. κ = 2 không tính là phát hiện, vì đợt báo bắt đầu sớm hơn 72 h. Số nút: 3/5, 2/5, 2/5.

Hình: `m14_3_fig_episodes.png`.

**Gate và căn cứ:**

- G1–G5 PASS:
  - SHA256 m14_2 khớp; FS tính lại trùng 346 chuỗi (max |Δ| = 0); số lần cắt khớp 675 ô;
  - seed 140000–142094 không trùng; chuỗi đo tái lập;
  - W1 tái lập 4 `NOT_ON`;
  - κ ghi trước EVAL;
  - `pytest` 199 PASS.
- Lần chạy: dev 1 lần, chính thức 1 lần (179 s, 1030 nút).
- Plan `d373556`; deviation D1–D8 (`2203e5d`).
- Nhãn dữ liệu: `SIMULATED` (h, θ, FS của HYDRUS), `SIMULATED_SENSOR` (chuỗi nút), dải nhiễu `THIRD_PARTY_SENSOR`.

**Giới hạn** (plan mục 7, nguyên văn):

- Sự thật là FS < 1 của một mô hình với đất và c′, φ′ giả định (m14_2). m14_3 đo bộ báo bắt được "phá hủy của mô hình" tốt đến đâu, không đo khả năng báo sạt lở thật.
- Nhiều ô lưới dùng chung một chuỗi đo, nên các ô không độc lập; KTC theo ô lạc quan.
- Mưa GPM ngày chia đều; cường độ giờ bị làm phẳng như m14_2.
- θ HYDRUS theo giờ được lặp thành ô 10 phút; nhiễu ngắn hạn thật có thể khác.
- Dải nhiễu từ hai nút Pukrongta mùa khô (tháng 3–4); hành vi cảm biến lúc đất bão hòa là ngoại suy.
- Không áp QC, health hay fusion. Độ nghiêng không được chấm.

Prototype thử nghiệm, không tuyên bố vận hành. **Sự thật ở đây là FS < 1 của mô hình, không phải sạt lở thật.**
