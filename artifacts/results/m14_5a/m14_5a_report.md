# m14_5a: phụ lục mô tả của m14_5 (thời gian báo động bật, phát hiện gộp)

**Phụ lục viết sau khi đã thấy EVAL; chỉ mô tả, không phải phép thử đăng ký trước.** Verdict của m14_5 không đổi (Q14_5a `AI_BETTER`, Q14_5b `NOT_TRANSFER`). Không chọn lại τ, không huấn luyện lại, không đổi đặc trưng. Báo động được dựng lại từ các mô hình đã lưu và trùng m14_5 (A2).

**Thời gian bật** (chuỗi đo, τ chính; trung vị qua nút, p10–p90; mùa 1/5–31/10 địa phương):

| Bộ báo | Tập | Giờ bật / 30 ngày | Số đợt báo | Độ dài đợt báo, trung vị / p90 (h) | Phần thời gian bật ngoài vùng nguy hiểm |
| --- | --- | --- | --- | --- | --- |
| WSR | SELECT | 5,4 (0,4–14,1) | 847 | 17 / 40 | 0,90 |
| HGB τ 0,0068 | SELECT | 2,2 (0,0–10,1) | 806 | 7 / 28 | 0,82 |
| WSR | EVAL | 7,8 (0,4–16,1) | 778 | 17 / 43 | 0,73 |
| **HGB τ 0,0068** | EVAL | **6,9** (0,3–17,3) | 1049 | **9** / 32 | 0,68 |
| LR τ 0,0058 | EVAL | 11,7 (0,5–27,9) | 1106 | 24 / 47 | 0,74 |
| GRU τ 0,0050 | EVAL | 14,0 (3,8–19,7) | 827 | 27 / 42 | 0,71 |
| HGB-60R τ 0,0079 | EVAL | 7,5 (1,6–17,5) | 1162 | 10 / 30 | 0,68 |
| WSR, không nhiễu | EVAL | 12,2 (8,5–20,0) | 156 | 26 / 44 | 0,75 |
| HGB, không nhiễu | EVAL | 6,6 (0,0–16,6) | 142 | 21 / 36 | 0,60 |

- HGB không bật lâu hơn WSR: tổng thời gian bật bằng hoặc ít hơn, đợt báo ngắn hơn nhưng nhiều hơn.
- Vì báo sai đếm theo đợt, HGB bị tính nhiều báo sai hơn WSR (0,53 so với 0,36 lần / 30 ngày) dù bật ít giờ hơn.
- Lead dài hơn của HGB (21 h so với 11 h) không đến từ việc bật lâu hơn.
- LR và GRU bật lâu hơn rõ rệt (12–14 giờ / 30 ngày).
- "Ngoài vùng nguy hiểm": phần thời gian bật không nằm trong [t_FS − 72 h, t_FS + 24 h] của đợt nào của ô; trung vị qua các ô được chấm.

**Phát hiện gộp** (chuỗi đo, τ chính; phát hiện gộp = đợt × nút bắt được / tổng đợt × nút):

| Bộ báo | Tập | Gộp | Trung bình qua ô | Trung vị | Tỷ lệ ô bắt hết |
| --- | --- | --- | --- | --- | --- |
| WSR | SELECT | 0,38 (485 / 1290) | 0,745 | 1,00 | 0,51 |
| HGB | SELECT | 0,33 (424 / 1290) | 0,730 | 1,00 | 0,63 |
| WSR | EVAL | 0,48 (744 / 1550) | 0,63 | 0,74 | 0,12 |
| HGB | EVAL | 0,62 (965 / 1550) | 0,77 | 1,00 | 0,54 |
| LR / GRU / HGB-60R | EVAL | 0,63 / 0,62 / 0,63 | 0,78 / 0,78 / 0,78 | 1,00 | 0,67 / 0,62 / 0,60 |

- **Phần lợi chỉ thấy trên EVAL.** Trên EVAL, HGB hơn WSR ở mọi cách tổng hợp. Trên SELECT (nơi chọn τ), HGB thấp hơn WSR ở phát hiện gộp và trung bình. Phần lợi của Q14_5a không lặp lại trên SELECT.
- **Không nhiễu:** trên EVAL, gộp HGB 0,59 so với WSR 0,60. Không có phần lợi.
- **Theo cột** (EVAL, gộp, HGB / WSR): B1 0,46 / 0,37; B2′(150) 0,84 / 0,65; B2′(300) 0,34 / 0,26.

**Cùng thời gian bật (mô tả, không thay τ chính).** Trên lưới τ của plan, HGB τ = 0,0050 có thời gian bật trên SELECT gần WSR nhất (trung vị 4,7 so với 5,4 giờ / 30 ngày). Trên EVAL, τ này cho:

| Chỉ số | HGB τ 0,0050 | WSR |
| --- | --- | --- |
| Phát hiện gộp | 0,67 | 0,48 |
| Báo sai / 30 ngày | 0,83 | 0,36 |
| Giờ bật / 30 ngày | 12,2 | 7,8 |

Ở τ này, HGB bắt nhiều hơn nhưng bật lâu hơn và báo sai nhiều hơn.

**Gate:**
- A1 PASS: 61/61 file m14_5 khớp `m14_5_mirror_manifest.json`; `feature_names_in_` khớp manifest.
- A2 PASS:
  - EVAL: 29 160 dòng `m14_5_cell_metrics.csv`, mọi bộ báo;
  - SELECT: WSR 2916 dòng; τ chính của mọi mô hình so với `m14_5_selection_grid.csv`;
  - sai số ≤ 1e−16.
  - Với các mô hình AI, `m14_5_cell_metrics.csv` không có dòng SELECT. Vì vậy phía SELECT được so với bảng lưới (trung bình, trung vị phát hiện, trung vị báo sai).
- A3 PASS: `pytest` 379 PASS.

Script `experiments/temporal/m14/run_m14_5a_alarm_time.py`; định nghĩa chỉ số trong `m14_5a_gate_result.json`.

Prototype thử nghiệm, không tuyên bố vận hành. Sự thật ở đây là FS < 1 của mô hình, không phải sạt lở thật; kết quả là giới hạn trên trong mô phỏng, không phải hiệu năng trên dữ liệu đo.
