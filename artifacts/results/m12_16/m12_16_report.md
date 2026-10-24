# m12_16 report: phân tích nhanh theo phản biện vòng 2 (M5, M6)

**Tài liệu.** Plan `artifacts/decisions/m12_16_plan.md` (`2328983`). Deviations D1–D19 commit ở `fc6aeca` trước lần chạy chính thức; D20–D21 ở `1d04d19`.

**Lần chạy.** Báo cáo dùng **lần chạy chính thức thứ hai** (2026-10-24, CPU local, 236 s). Lần thứ nhất dừng ở G1 vì đọc CSV tham chiếu sai 1 ulp, trước khi ghi bảng Q16 nào (D21). G1–G5 đều PASS. Code: `experiments/iot/m12/run_m12_16_quick_checks.py`. Code import m12_8, m12_11 và m12_15, không sửa các file đó.

**Provenance.** Nút ảo, sự kiện, lần báo: `SIMULATED_SENSOR`. Mưa: GPM IMERG V07 (`HISTORICAL_REMOTE_SENSING`) ở B-GPM, mưa Markov của m12_7 ở B-MK. Nhiễu cảm biến lấy từ nửa TRAIN Pukrongta (`THIRD_PARTY_SENSOR`); nửa TEST không được đọc để đánh giá. Đây là prototype thử nghiệm, chưa kiểm chứng ngoài thực địa, không phải hệ thống cảnh báo vận hành.

**Cần nhớ khi đọc.** Mọi câu hỏi đặt ra **sau khi xem kết quả** m12_8–m12_15 và sau phản biện. Kết quả chỉ mô tả; không ngưỡng, mô hình hay verdict cũ nào đổi.

**Hạn chót.** Kết quả có lúc khoảng 12:20 ngày 24/10, **sau hạn 12:00** của plan mục 8. Theo plan, bài giữ câu "chưa được kiểm tra", trừ khi tác giả quyết định khác.

## 1. Verdict

| Câu hỏi | Kết quả | Câu cho bài (nếu dùng) |
|---|---|---|
| **Q16a** (M5) | **`NOT_BIAS`** ở cả hai nhóm TEST của B-MK (và ở cả 4 ô báo kèm của B-GPM) | "Phần sớm hơn của W2 không phải do Δ̂ lệch dương: W1 với ngưỡng hạ đúng bằng trung bình Δ̂ trên VAL (0,26 điểm) vẫn chậm hơn W2 4,1 h (TEST-in) và 2,0 h (TEST-out), và phát hiện ít hơn." |
| **Q16b** (M5) | Cả 9 bộ học được (8 nguồn G, HGB nguồn M) **`BETTER_THAN_P0`** trên pha ướt; P1 `WORSE_THAN_P0` | "Mô hình học được giúp ở pha ướt (MAE 2,9–3,5 so với 4,1 điểm của P0), nhưng pha ướt chỉ chiếm 9,7% số cặp, phần còn lại là đoạn phẳng, nên MAE tổng không thấy." |
| **Q16c** (M6) | B-MK: W2 **`W2_DOMINATES`** ở TEST-in, `NO_DIFFERENCE` ở TEST-out. B-GPM: W2[G, HGB] `NO_DIFFERENCE` ở cả hai nhóm; W2[M, HGB] **`W1_DOMINATES`** ở TEST-in, `NO_DIFFERENCE` ở TEST-out | "So không phụ thuộc ngưỡng (pAUC, báo giả 0–1 đợt/30 ngày) cho cùng kết luận với ngưỡng chọn trên VAL: W2 nhỉnh hơn W1 trên mưa Markov, nhưng không hơn trên mưa GPM." |

## 2. Q16a: W2 so với W1s (W1 với ngưỡng ρ_W2 − μ)

μ = trung bình Δ̂ trên các ô VAL có điểm W2 (D3). Hiệu cặp = lead W2 − lead W1s trên sự kiện cả hai cùng phát hiện; KTC 95% bootstrap theo nút (D6).

| Bối cảnh, W2 | μ (điểm) | ρ_W1s | Nhóm | W2 − W1s: trung vị (KTC), số cặp | W2 − W1 (cũ) | Phát hiện W2 / W1s / W1 | Báo giả/30 ngày W2 / W1s / W1 | Nhãn |
|---|---|---|---|---|---|---|---|---|
| **B-MK, H(S1)** | 0,263 | 13,74 | TEST-in | **4,1 h (3,1; 5,5), 26** | 1,4 h | 37 / 26 / 35 trong 47 | 0,41 / 0,25 / 0,39 | `NOT_BIAS` |
| | | | TEST-out | **2,0 h (1,5; 2,3), 30** | 1,5 h | 37 / 30 / 35 trong 45 | 0,14 / 0,14 / 0,20 | `NOT_BIAS` |
| B-GPM, HGB G | 0,097 | 16,90 | TEST-in | 1,2 h (0,0; 2,7), 8 | 0,0 h | 14 / 9 / 11 trong 54 | 0,06 / 0,03 / 0,09 | `NOT_BIAS` |
| | | | TEST-out | 0,3 h (0,0; 0,7), 24 | 0,0 h | 31 / 24 / 28 trong 61 | 0,59 / 0,25 / 0,25 | `NOT_BIAS` |
| B-GPM, HGB M | 0,628 | 17,37 | TEST-in | 1,7 h (0,7; 4,3), 7 | 0,0 h | 14 / 7 / 11 trong 54 | 0,22 / 0,03 / 0,09 | `NOT_BIAS` |
| | | | TEST-out | 1,7 h (1,1; 3,7), 18 | 1,2 h | 34 / 18 / 28 trong 61 | 0,67 / 0,20 / 0,25 | `NOT_BIAS` |

- Δ̂ trung bình nhỏ (0,1–0,6 điểm), dưới bước lưới ngưỡng (1 điểm). Vì ρ_W2 > ρ_W1 ở cả ba trường hợp, W1s thực ra có ngưỡng **cao hơn** W1, nên nó phát hiện ít hơn cả W1. Vậy W2 không tương đương "W1 dời ngưỡng một lượng cố định". Phần lợi của W2 đến từ những lúc Δ̂ lớn, khớp với Q16b; đây là liên hệ mô tả, không được kiểm định.
- Ở B-GPM, W2 sớm hơn W1s nhưng báo giả nhiều hơn (TEST-out +0,34 và +0,48 đợt/30 ngày), nên verdict Q2′ của W2 so với W1s vẫn là `NOT_EARLIER`, giống so với W1.

## 3. Q16b: MAE 6 h ở 60 cm trên pha ướt (48 nút TEST của m12_11)

Pha ướt = θ₆₀ thật tăng ≥ 1 điểm trong 6 h tới: 3 314 cặp ở TEST-in (8,6%) và 5 798 cặp ở TEST-out (10,4%), tổng 9 112 / 94 098 (9,7%). MAE gộp theo cặp, điểm %:

| Bộ dự báo | Ướt, TEST-in | Ướt, TEST-out | Ướt, tổng | Còn lại, tổng | Trung vị hiệu theo nút (ướt) | p Holm | Nhãn |
|---|---|---|---|---|---|---|---|
| P0 giữ nguyên | 2,90 | 4,81 | 4,12 | **0,78** | – | – | – |
| P1 ngoại suy | 3,59 | 5,75 | 4,96 | 2,40 | +0,97 | 1·10⁻⁵ | `WORSE` |
| Ridge (G) | 2,30 | 4,13 | 3,47 | 0,94 | −0,59 | 2·10⁻¹⁰ | `BETTER` |
| RF (G) | 1,86 | 3,71 | 3,04 | 0,96 | −0,98 | 7·10⁻¹⁰ | `BETTER` |
| HGB (G) | 1,92 | 3,83 | 3,13 | 0,93 | −0,81 | 8·10⁻¹⁰ | `BETTER` |
| XGBoost (G) | 1,88 | 3,76 | 3,07 | 0,94 | −0,87 | 7·10⁻¹⁰ | `BETTER` |
| LightGBM (G) | 1,88 | 3,85 | 3,13 | 0,94 | −0,82 | 1·10⁻⁹ | `BETTER` |
| HGB-L1 (G) | 2,16 | 3,96 | 3,30 | 0,83 | −0,75 | 2·10⁻⁸ | `BETTER` |
| MLP (G) | 1,96 | 3,94 | 3,22 | 0,99 | −0,77 | 4·10⁻¹⁰ | `BETTER` |
| HGB (M) | 1,88 | **3,47** | **2,90** | 1,22 | −0,91 | 2·10⁻¹⁰ | `BETTER` |

Wilcoxon hai phía trên MAE pha ướt theo nút (mô hình − P0), 39 nút có ≥ 5 cặp pha ướt, Holm trên 9 phép (D9). Ngoài pha ướt, P0 tốt nhất (0,78) và mọi mô hình học được đều kém hơn. Điều này giải thích vì sao MAE tổng của m12_11/m12_15 nghiêng về P0. HGB nguồn M tốt nhất ở pha ướt nhưng kém nhất ở phần còn lại, khớp với Δ̂ trung bình lớn của nó (0,63 điểm, mục 2).

## 4. Q16c: phát hiện theo báo giả, quét ρ = 1–40 trên TEST

| Bối cảnh, nhóm | pAUC W1 | pAUC W2 | Hiệu W2 − W1 (KTC 95% theo nút) | Nhãn | Phát hiện ở 0,5 đợt/30 ngày: W1 / W2 (trung vị lead) |
|---|---|---|---|---|---|
| B-MK, TEST-in | 0,689 | 0,753 | +0,064 (0,005; 0,115) | `W2_DOMINATES` | 0,83 (4,7 h) / 0,81 (7,2 h) |
| B-MK, TEST-out | 0,832 | 0,875 | +0,043 (−0,033; 0,094) | `NO_DIFFERENCE` | 0,87 (2,2 h) / 0,89 (4,0 h) |
| B-GPM, TEST-in, HGB G | 0,640 | 0,593 | −0,046 (−0,109; 0,072) | `NO_DIFFERENCE` | 0,59 (6,3 h) / 0,46 (4,5 h) |
| B-GPM, TEST-out, HGB G | 0,532 | 0,471 | −0,060 (−0,116; 0,016) | `NO_DIFFERENCE` | 0,51 (1,7 h) / 0,44 (1,0 h) |
| B-GPM, TEST-in, HGB M | 0,640 | 0,453 | −0,187 (−0,284; −0,051) | `W1_DOMINATES` | 0,59 (6,3 h) / 0,48 (2,8 h) |
| B-GPM, TEST-out, HGB M | 0,532 | 0,468 | −0,063 (−0,144; 0,021) | `NO_DIFFERENCE` | 0,51 (1,7 h) / 0,46 (1,4 h) |

pAUC theo D11 (đường bậc thang trên, báo giả 0–1 đợt/30 ngày, chia cho 1); bootstrap 2000 lần, `rng(17)`, lấy lại nút (D12). W2b (chỉ mô tả, D13) có pAUC 0,17 / 0,30 ở B-GPM. Các mức 0,25 và 1,0 đợt/30 ngày ở `fixed_fa.csv`. Hình `m12_16_fig_tradeoff` (B-GPM, ô vuông = ngưỡng chọn trên VAL) cho thấy hai đường W1 và W2[G, HGB] đan nhau ở báo giả < 0,5 đợt/30 ngày; W1 cao hơn ở khoảng 0,5–1.

Như vậy, ở bối cảnh mà ngưỡng VAL cho W2 đạt Q2′ (B-MK), W2 vẫn nhỉnh hơn khi bỏ ngưỡng: ở mức 0,5 đợt/30 ngày, W2 phát hiện tương đương W1 nhưng có trung vị lead dài hơn 1,8–2,5 h. Ở B-GPM, không ước lượng điểm nào nghiêng về W2.

## 5. Đa so sánh (plan mục 4)

- **Q16b:** 9 p-value ở bảng mục 3 (`wetting_tests.csv`). Mọi p trước hiệu chỉnh < 1,1·10⁻⁵, nên Holm không đổi nhãn nào.
- **Cảnh báo m12_10–m12_15:** 64 phép so sánh theo quy tắc Q2′: m12_10 có 12, m12_11 có 10 (3 verdict), m12_12 có 21 (6 verdict), m12_13 có 1, m12_14 có 1, m12_15 có 19 (1 verdict). Verdict cảnh báo là **quy tắc quyết định chốt trước**, không phải kiểm định giả thuyết, nên không hiệu chỉnh. Nhãn Q16a và Q16c ở đây chỉ mô tả, không thêm verdict mới.

## 6. Gate

| Gate | Kết quả |
|---|---|
| G1 | PASS. Ngưỡng m12_11 khớp cả 9 bộ (W1 16, W2b 38, W2[G, HGB] 17, W2[M, HGB] 18…). `m12_11_warning_events.csv` khớp ở W1, W2b, W2_G_HGB, W2_M_HGB. MAE P0, HGB (M, G), XGB, LGBM, HGB-L1, MLP khớp m12_11/m12_15, sai lệch lớn nhất 4,4·10⁻¹⁶ |
| G2 | PASS. m12_8: phát hiện 35/47, 37/47, 35/45, 37/45; hiệu cặp W2 − W1 1,42 / 1,50 h (34 / 33 cặp); ngưỡng W1 11, W2 14; 40 294 cặp huấn luyện H(S1) |
| G3 | PASS. μ ghi ra trước dòng "TEST evaluation starts"; hàm đánh giá Pukrongta TEST bị thay bằng guard và không được gọi |
| G4 | PASS. Hai lần chạy dev: 5/6 CSV bằng hệt; `wetting_mae.csv` lệch 1,1·10⁻¹⁶ (RF `n_jobs=-1` của m12_11, dung sai 1e-12, D20) |
| G5 | PASS. Mọi CSV có `provenance` (`SIMULATED_SENSOR`) và `rain_source` |

## 7. Giới hạn

- Câu hỏi đặt ra sau khi xem kết quả và sau phản biện; dùng lại nút và năm mưa đã thấy ở m12_8 và m12_11.
- Phép quét ngưỡng trên TEST chỉ để mô tả. pAUC có thể lạc quan vì các nút dùng chung điểm-năm mưa, và bootstrap theo nút không tính đến điều đó. Mỗi nhóm chỉ có 24 nút.
- Pha ướt được định nghĩa bằng θ thật, thứ bộ cảnh báo không thấy. Đây là phân tích chẩn đoán, không phải bộ lọc dùng được ngoài thực địa.
- Q16b không có mô hình chuỗi (LSTM, GRU, TCN không fit lại).
- Ở Q16a, W1s có ngưỡng cao hơn W1, vì ρ_W2 > ρ_W1 và μ nhỏ. Phép so trả lời đúng giả thuyết của plan ("W2 ≈ W1 dời ngưỡng bằng μ"), nhưng không so W2 với mọi cách dời ngưỡng W1; mục 4 làm việc đó.
