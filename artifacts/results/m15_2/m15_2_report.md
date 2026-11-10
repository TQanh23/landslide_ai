# m15_2 report: WSR trong `src/temporal/warning` và trong lớp ghép

**G1–G5 đều PASS; Q15_2b là `WSR_VISIBLE`: WSR bật ở cả 4 đợt FS < 1 của cấu hình chính, và không đợt nào bị QC/health che hết.** Đây là bước kỹ thuật: không chấm lại WSR, không chọn lại κ = 1, r = 80 mm, không đánh giá khả năng cảnh báo.

- **Gate:**
  - **G1 port:** `ws_score` trùng m14_3 trên 12 chuỗi. `wsr` trùng alarm WSR_k1_r80 của m14_4 trên 6 chuỗi ca B, 0 ô lệch. Phát hiện và lead ở 4 đợt trùng `m14_4_episodes.csv`. Tham số config bằng `m14_4_selected.json`.
  - **G2:** ca A, quy tắc `w1`, trùng `m15_1_fused_timeline.parquet` ở 77 760 dòng, mọi cột chung; 95 test m13_1/m15_1 PASS, không sửa.
  - **G3:** 7 test mới. **G4:** 0 vi phạm thứ tự lớp; mọi ô WSR bật có `health_ok` đều ≥ `ADVISORY`. **G5:** 206 test và smoke test PASS.
- **Căn cứ:** plan `ef3893a`; deviation D1–D7 (`45107b1`) và D8 (vẽ lại hình). Dev 2 lần (lần 1 G2 lệch ở mép đoạn cắt 30 ngày, D7), kiểm đường code trên sự thật giả 1 lần, chính thức 1 lần (55 s).
- **Nhãn dữ liệu:** nút `SIMULATED_SENSOR`; mưa GPM `HISTORICAL_REMOTE_SENSING`; bản đồ lsa2_8 `HISTORICAL_EVENT`; h, θ, FS của HYDRUS là đầu ra mô hình m14_2.

**Thời lượng mỗi mức (giờ, cộng 3 nút; `w1` / `wsr`).** Ca A: S1, 4 320 h mỗi vị trí. Ca B: phát lại HYDRUS TT 2017, 2018, 2022, 15 408 h mỗi vị trí.

| Ca · vị trí | NORMAL | ADVISORY | WATCH | WARNING | DANGER | NODE_DEGRADED |
| --- | --- | --- | --- | --- | --- | --- |
| A · HIGH | 0 / 0 | 0 / 0 | 1 866,8 / 1 738,8 | 10,2 / 63,7 | 0,2 / 0,2 | 2 442,8 / 2 517,3 |
| A · MEDIUM | 0 / 0 | 1 866,8 / 1 738,8 | 10,2 / 63,7 | 0,2 / 0,2 | 0 / 0 | 2 442,8 / 2 517,3 |
| A · LOW | 1 866,8 / 1 738,8 | 10,2 / 63,7 | 0 / 0 | 0,2 / 0,2 | 0 / 0 | 2 442,8 / 2 517,3 |
| B · HIGH | 0 / 0 | 0 / 0 | 5 496,7 / 5 343,8 | 0,8 / 58,7 | 0,2 / 0,2 | 9 910,3 / 10 005,3 |
| B · MEDIUM | 0 / 0 | 5 496,7 / 5 343,8 | 0,8 / 58,7 | 0,2 / 0,2 | 0 / 0 | 9 910,3 / 10 005,3 |
| B · LOW | 5 496,7 / 5 343,8 | 0,8 / 58,7 | 0 / 0 | 0,2 / 0,2 | 0 / 0 | 9 910,3 / 10 005,3 |

- `wsr` − `w1`: mức `Medium` thêm 53,5 h (ca A) và 57,8 h (ca B).
- `NODE_DEGRADED` thêm 74,5 h và 95,0 h, toàn bộ do `rain_ok` sai trong 72 h đầu của mỗi nút (R72 chưa đủ cửa sổ).
- Ở ca A, WSR có bật (997 ô) dù S1 dùng thủy văn thùng.

**Ca B, quy tắc `wsr`, cửa sổ [t_FS − 72 h, t_FS]** (giờ UTC; nút k = 0):

| Đợt | WSR bật | Ô WSR bật / có `health_ok` | Mức cao nhất HIGH · MEDIUM · LOW | Lead ≥ `ADVISORY` ở LOW (h) |
| --- | --- | --- | --- | --- |
| TT 10/10/2017 22:00 | có | 54 / 29 | WARNING · WATCH · ADVISORY | 7,3 |
| TT 25/6/2018 00:00 | có | 50 / 14 | WARNING · WATCH · ADVISORY | 8,5 |
| TT 30/8/2018 16:00 | có | 11 / 10 | WARNING · WATCH · ADVISORY | 8,3 |
| TT 26/8/2022 00:00 | có | 48 / 19 | WARNING · WATCH · ADVISORY | 7,8 |

- Với quy tắc `w1`, cả 4 đợt chỉ lên WATCH · ADVISORY · NORMAL, tức chỉ có lớp không gian (W1 không bật có `health_ok` trong các cửa sổ).
- Lead ở HIGH và MEDIUM là 67–72 h ở cả hai quy tắc. Đó chỉ là ô `health_ok` đầu tiên của cửa sổ, vì lớp thời gian `Low` ở hai vị trí này đã cho WATCH và ADVISORY; nó không đến từ WSR.

**Health ở các ô WSR bật:** 382/997 ô có `health_ok` (38 %) ở ca A và 352/999 (35 %) ở ca B. Nhãn QC 60 cm ở các ô đó:

| Ca | `STUCK` | `VALID` | `MISSING` | `OUTLIER` |
| --- | --- | --- | --- | --- |
| A | 561 (56 %) | 382 | 53 | 1 |
| B | 593 (59 %) | 352 | 53 | 1 |

**Ngoài plan:** ở ca B (`Dv` = 0), nhiễu nghiêng một mình làm W3 bật 5 ô (|Δ nghiêng 24 h| = 0,41 ≥ τ = 0,4). Một ô có `health_ok` (HYD_TT_2022, 2/8/2022 18:50 UTC, ngoài mọi cửa sổ đợt) thành `DANGER` ở HIGH. Vì vậy câu "mức cao nhất ở HIGH là `WARNING`" của plan mục 5 sai ở 1 ô.

![Ca B: x̃₆₀, M(t), mưa 72 h, FS, wsr_alarm, health_ok và mức ghép quanh 4 đợt](m15_2_fig_episodes.png)

**Giới hạn** (plan mục 5, nguyên văn):

- Mọi giới hạn của m14_4 mục 4 và m15_1 vẫn áp dụng: sự thật là FS < 1 của mô hình; ánh xạ lớp và ma trận mang tính minh họa.
- Bốn đợt của một cấu hình là quá ít cho bất kỳ tỷ lệ nào; Q15_2b chỉ nói phần nối có để lộ WSR hay không.
- Mưa là chính mưa đầu vào của mô hình (GPM lịch sử). Một hệ chạy thật chỉ có GPM bản gần thời gian thực hoặc máy đo mưa tại chỗ, sai số khác và chưa kiểm.
- QC/health chưa hiệu chỉnh (m12_28 chưa chạy). Nếu `STUCK` che WSR lúc đất bão hòa thì đó là kết quả cần báo, không sửa trong m15_2.
- Ca B không có chuyển vị (`Dv` = 0): W3 không có vai trò; mức ghép cao nhất có thể ở lớp không gian `High` là `WARNING`.
- S1 dùng thủy văn thùng của simulator, không phải HYDRUS; WSR có thể không bật lần nào ở ca A.

Prototype thử nghiệm, không tuyên bố vận hành. **Mức ghép là trạng thái hiển thị của một prototype; sự thật ở đây là FS < 1 của mô hình, không phải sạt lở thật, và ngưỡng ghép chưa hiệu chỉnh với sự kiện thật.**
