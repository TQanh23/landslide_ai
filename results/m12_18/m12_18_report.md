# m12_18 report: kiểm định tương tác mưa × bộ cảnh báo (Markov m12_8 so với GPM m12_10)

**Q18, theo hàng 2 của bảng diễn giải (plan mục 2): suy giảm khi chuyển sang mưa GPM chỉ rõ ở TEST-out, và ở đó là do báo giả, không phải do mất báo trước. Ở TEST-in, khác biệt giữa "đạt" và "không đạt" chưa phân biệt được với nhiễu ở mức nút (cận trên KTC của ΔL đúng bằng 0).**

Plan `d9a2c66`. Code được commit trước lần chạy. Có một lần chạy chính thức (2026-10-26, 5 s), không chạy mô phỏng. G1–G4 PASS. Deviations D1–D3. Mọi số liệu là `SIMULATED_SENSOR`. Đây là prototype thử nghiệm, không phải hệ thống cảnh báo vận hành.

QV1 (cùng ngưỡng W1 ρ = 11, W2 ρ = 14 ở cả hai kịch bản), 24 nút ghép theo seed mỗi nhóm, bootstrap theo nút 2000 lần:

| Nhóm | Hiệu cặp W2 − W1, Markov → GPM | ΔL (KTC 95%) | Hiệu báo giả W2 − W1 (đợt/30 ngày), Markov → GPM | ΔF (KTC 95%) | ΔT, thời gian báo giả (KTC) |
|---|---|---|---|---|---|
| TEST-in | 1,4 h (34 cặp) → 0,0 h (29) | −1,4 h [−2,8; 0,0] | 0,03 → 0,30 | +0,27 [−0,08; 0,65] | −0,012 [−0,027; 0,003] |
| TEST-out | 1,5 h (33) → 1,3 h (42) | −0,2 h [−1,0; 0,7] | −0,06 → 1,08 | **+1,14 [0,52; 1,81]** | −0,008 [−0,024; 0,001] |

QV2 (ngưỡng GPM chọn lại, chỉ để mô tả):
- ΔL: −1,4 h [−3,0; 0,0] ở TEST-in và −0,1 h [−0,6; 0,6] ở TEST-out.
- ΔF: +0,50 [0,04; 1,04] ở TEST-in và +1,01 [0,57; 1,46] ở TEST-out. Cả hai KTC đều loại 0.

**Mô tả (không vào diễn giải).** Q2′ đạt ở bao nhiêu phần lần rút bootstrap theo nút:
- Mưa Markov: 70% ở TEST-in, 84% ở TEST-out.
- Mưa GPM: 0% ở cả hai nhóm (QV2: 0,1% ở TEST-in).

Như vậy, verdict "không đạt" dưới GPM vững trước việc rút lại nút. Verdict "đạt" dưới Markov thì kém vững hơn, nhất là ở TEST-in. Hiệu thời gian báo giả W2 − W1 âm ở cả hai kịch bản, tức W2 có ít thời gian báo giả hơn W1. Hiệu này không đổi rõ khi chuyển sang mưa GPM. Báo giả mà W2 thêm vào dưới mưa GPM là nhiều đợt ngắn.

**Gate.**
- G1: tái lập L, số cặp, báo giả/30 ngày, thời gian báo giả và tỷ lệ phát hiện của m12_8 và m12_10 (QV1, QV2, triangle). Sai lệch lớn nhất 2,2e−16.
- G2: 24 seed mỗi nhóm, trùng nhau giữa hai kịch bản; `days` của W1 và W2 bằng nhau trong từng nút.
- G3: SHA256 của 6 tệp đầu vào không đổi; chỉ thêm file m12_18.
- G4: có cột provenance và rain_source.

**Giới hạn** (plan mục 5):
- Chỉ ghép được ở mức nút, không ghép được theo sự kiện.
- Mẫu nhỏ: 24 nút và 28–42 cặp mỗi nhóm.
- Chỉ áp dụng cho thí nghiệm 1.
- Lớp thủy văn chưa được kiểm chứng.
- Kiểm định đặt ra sau khi xem kết quả.

## Addendum: bootstrap theo cụm điểm-năm (`22af902`, đặt ra sau)

**Kết luận không đổi: vẫn là hàng 2. Ở TEST-out, ΔF vẫn loại 0 khi lấy mẫu lại 15 điểm-năm mưa thay vì 24 nút; ở TEST-in, cả ΔL và ΔF vẫn chưa phân biệt được với nhiễu.** Có một lần chạy, G1–G5 PASS. Ước lượng điểm bằng đúng kết quả theo nút (sai lệch lớn nhất 2,2e−16).

| QV1 | ΔL (KTC 95%, theo cụm) | ΔF đợt/30 ngày (KTC 95%, theo cụm) | Q2′ đạt: Markov / GPM |
|---|---|---|---|
| TEST-in | −1,4 h [−2,8; 0,0] | +0,27 [−0,05; 0,64] | 73% / 0% |
| TEST-out | −0,2 h [−0,7; 0,5] | **+1,14 [0,48; 1,83]** | 85% / 0% |

QV2 (chỉ để mô tả):
- TEST-in: ΔF = +0,50, KTC [−0,005; 1,06]. KTC này *chứa* 0, khác với kết quả theo nút.
- TEST-out: ΔF = +1,01, KTC [0,52; 1,48].

Lấy mẫu theo cụm gần như không làm KTC rộng thêm ở phép so sánh chính.

## Addendum 2: xác suất đạt đồng thời và KTC theo điểm-năm (27/10, plan `d88e7d5`)

Addendum này đặt ra sau khi xem kết quả, theo phản biện B–D. Nó chỉ đọc lại kết quả có sẵn và chỉ mô tả. Các gate J-G1 đến J-G4 đều PASS.

**Xác suất đạt Q2′.** Mỗi lần rút lấy chung 15 điểm-năm cho cả hai nhóm (2000 lần rút).

| Kịch bản | Đạt TEST_IN | Đạt TEST_OUT | Đạt đồng thời | Tích (nếu độc lập) |
|---|---|---|---|---|
| Markov | 0,730 | 0,839 | **0,597** | 0,612 |
| GPM QV1 (giữ ngưỡng) | 0,000 | 0,000 | 0,000 | 0,000 |
| GPM QV2 (chọn lại) | 0,002 | 0,000 | 0,000 | 0,000 |

**KTC 95% theo điểm-năm cho hiệu cặp L (h).** Ước lượng điểm không đổi.

| Thí nghiệm | Nhóm | Số cặp | L | KTC theo điểm-năm |
|---|---|---|---|---|
| m12_8 Markov | TEST_IN | 34 | 1,42 | [0,00; 2,83] |
| m12_8 Markov | TEST_OUT | 33 | 1,50 | [1,08; 1,59] |
| m12_10 GPM QV1 | TEST_IN | 29 | 0,00 | [0,00; 0,75] |
| m12_10 GPM QV1 | TEST_OUT | 42 | 1,33 | [0,67; 1,83] |
| m12_10 GPM QV2 | TEST_IN | 28 | 0,00 | [−0,17; 1,33] |
| m12_10 GPM QV2 | TEST_OUT | 36 | 1,42 | [0,67; 1,75] |
| m12_11 W2[G,HGB] | TEST_IN | 9 | 0,00 | [0,00; 1,67] (20 cụm) |
| m12_11 W2[G,HGB] | TEST_OUT | 27 | 0,00 | [−0,25; 0,00] (21 cụm) |

Không có KTC nào đổi phía so với 0 khi so với KTC theo nút. Quy tắc dưới mưa Markov đạt đồng thời ở cả hai nhóm trong 60% số lần lấy mẫu lại; dưới mưa GPM thì không lần nào đạt.

## Addendum 3: mô tả cơ chế TEST-in / TEST-out (27/10, plan `6e0ca1a`, D5)

Addendum này được đặt ra sau khi xem kết quả, theo ý G6 của phản biện vòng 2. Các số đã được xem trước khi commit plan (D5), nên toàn bộ chỉ để mô tả. Gate đạt: trung vị khớp `m12_18_interaction.csv`, sai số 2e-16.

| Kịch bản | Nhóm | Cặp | W2 sớm hơn / bằng / muộn hơn | Chạm trần | Trung vị | HL | Cặp nút chậm (trung vị) | Cặp nút nhanh (trung vị) | Phát hiện có lead > 0, W1 / W2 |
|---|---|---|---|---|---|---|---|---|---|
| Markov | TEST_IN | 34 | 22 / 6 / 6 | 5 | 1,42 | 1,75 | – | – | 25/35 / 31/37 |
| Markov | TEST_OUT | 33 | 30 / 2 / 1 | 1 | 1,50 | 1,33 | 1 (2,33) | 32 (1,42) | 32/35 / 32/37 |
| GPM QV1 | TEST_IN | 29 | 11 / 14 / 4 | 11 | 0,00 | 0,17 | – | – | 26/30 / 26/29 |
| GPM QV1 | TEST_OUT | 42 | 31 / 6 / 5 | 5 | 1,33 | 1,33 | 6 (0,00) | 36 (1,75) | 38/45 / 47/48 |
| GPM QV2 | TEST_IN | 28 | 10 / 9 / 9 | 8 | 0,00 | 0,00 | – | – | 24/29 / 25/29 |
| GPM QV2 | TEST_OUT | 36 | 29 / 5 / 2 | 3 | 1,42 | 1,46 | 4 (0,00) | 32 (1,58) | 31/41 / 41/46 |

- "Chạm trần" là số cặp mà cả hai bộ cùng có lead ≥ 24 h. Nút chậm có i = 40–43, nút nhanh có i = 44–47 (TEST_OUT).
- Khoảng tham số (`m12_18_param_ranges.csv`):
  - TRAIN: k₂₀ 0,0069–0,049, k₄₀ 0,0061–0,049, k₆₀ 0,0005–0,0048, rain_mean_mm 0,32–1,50.
  - TEST_OUT: k₂₀ 0,0011–0,098, k₄₀ 0,0011–0,100, k₆₀ 0,0001–0,0114, rain_mean_mm 0,70–2,24.
  - TEST_IN nằm trong khoảng của TRAIN.

**Đọc mô tả.**
- Lợi thế của W2 ở TEST_OUT gần như hoàn toàn đến từ các nút thoát nước nhanh. Dưới cả hai kiểu mưa, 32/33 và 36/42 cặp thuộc nút nhanh.
- Ở TEST_IN dưới mưa GPM, 11/29 cặp chạm trần: W1 và W2 đều đã bật từ trước t_c − 24 h, nên W2 không còn chỗ để sớm hơn.
