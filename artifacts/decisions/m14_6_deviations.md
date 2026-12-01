# m14_6 deviations

SHA256 (LF) của các văn bản đăng ký trước:

| File | SHA256 |
| --- | --- |
| `artifacts/decisions/m14_6_plan.md` | `f9024b5f52b2bdc91e68b827b06e65a5428e0a947aba61e06263e9ca1a913ed7` |
| `artifacts/decisions/m14_6_plan_amendment_A1.md` | `77ce6d7443823e5cda3fa00b863680c485129885f117ef535b24721511290028` |
| `artifacts/decisions/m14_6_plan_amendment_A2.md` | `e341a48d1f418b9cf5be5a56b744798a122f6705bcc35b005284e033d8ab83c9` |

Nhánh `m14_6` tạo từ `origin/main` tại `08f2da5` (đã có plan, A1 và A2). Prototype thử nghiệm, không tuyên bố vận hành. Sự thật ở đây là FS < 1 của mô hình, không phải sạt lở thật.

D1–D11 do agent ghi ngày 2026-12-01, trước khi chạy bước nào của m14_6 (chưa tải mưa, chưa chạy HYDRUS, chưa có đặc trưng hay báo động nào của CONFIRM). Chưa qua duyệt. Phần lớn là chỗ phải nối mà plan chưa nói; không đổi đặc trưng, mô hình, siêu tham số, lưới, biên hay bảng verdict.

## Trước khi chạy

- **D1. Dùng lại code.** Import, không chép lại: m14_2 (`tasks`, `execute`, `season_axis`, `crossings`, `fs_infinite_slope`, `crawl`, `gate_g3`, `run_pytest`), m14_3 (`make_node`, `truth_cells` gồm `danger_starts`, `check_seeds`, `check_params`, `cell_metrics`, `scored`), m14_4 (`paired`, `rain72`), m14_5 (`run_rows`, `node_features`, `wsr_alarm`, `ai_alarm`, `Scorer`, `Models`, `duplicate`, `causality_check`), m14_5a (`TimeScorer`, `compare_cm`). Gói lại trong script m14_6, không sửa file cũ:
  - `M5.node_seed` được thay trong tiến trình m14_6: `split == "CONFIRM"` dùng 160000 + 10r + k, các tập khác dùng hàm cũ;
  - `crawl` đặt tạm khoảng ngày, thư mục và `sites()` (đọc `m14_2_sites.csv`), như m14_5 D1;
  - `pass_runs` và `run_boot` của m14_5 gắn cứng tập và 6 lần chạy mỗi tầng, nên m14_6 có `run_pass` và `Strata` riêng. `Scorer6` kế thừa `TimeScorer` và cộng thêm số đợt bắt được với lead ≥ 6, 12, 24 h; phần phát hiện, lead, báo sai, giờ bật vẫn là code của m14_5/m14_5a. G1 kiểm cả `Scorer6` (với `m14_5_cell_metrics.csv`) và bootstrap theo lần chạy (với `m14_5_paired.csv`).
- **D2. Mưa.** `crawl` được gọi hai lần, cho 2001–2009 và 2024–2025, vào `data/m14_6/2001_2009/` và `data/m14_6/2024_2025/`, rồi ghép thành `data/m14_6/gpm_{MCC,TT}.csv`. Vì `crawl` loại ngày cuối của khoảng, 31/12/2009 và 31/12/2025 là NaN (ngoài mùa). `crawl` tải kèm điểm `YenBai_001`; m14_6 không dùng. Kiểm đủ ngày áp trên cả 1/4–31/10, vì HYDRUS cần tháng 4.
- **D3. G4 trên CONFIRM.** Plan mục 7 kiểm nhân quả trên 3 nút CONFIRM, nhưng plan mục 3 và G5 cấm tạo đặc trưng CONFIRM trước `m14_6_selected.json`, và `dev` không đọc CONFIRM. Vì vậy `dev` kiểm nhân quả trên 2 nút của lần chạy SELECT; 3 nút × 20 giờ của CONFIRM được kiểm ở đầu bước `confirm`, sau khi G5 PASS và trước khi chấm. FAIL thì dừng.
- **D4. Giờ bật H.** m14_5a lấy trung vị qua **nút**; plan mục 4 ghi "trung vị qua ô". m14_6 theo plan: với mỗi ô, H = tổng giờ bật trong mùa của mọi nút và lần chạy của (đất, cột) / (số ngày nút-mùa / 30); lấy trung vị qua các ô có ≥ 1 đợt. Số giờ bật của từng nút vẫn lấy từ `TimeScorer`. Vì vậy H của WSR khác con số 5,4 và 7,8 của m14_5a.
- **D5. Giữ báo động.** Công thức (b − h giờ, b] cho h = 6 nghĩa là bật từ ô quyết định b0 của giờ có p ≥ τ đến b0 + 35, tắt đúng 6 giờ sau b0. Công thức cho tập rỗng ở h = 0; plan ghi h = 0 trùng A1, nên h = 0 dùng báo động m14_5 (bật 6 ô, tới lần quyết định sau).
- **D6. Δ của chỉ số.** Với Q14_6a, ΔE_L, ΔD, ΔFA, ΔH là hiệu của hai chỉ số (ΔFA = trung vị qua ô của AI trừ trung vị qua ô của WSR), và KTC là phân vị của hiệu đó trong cùng lần rút. Với Q14_6b, Δ là trung vị của hiệu theo cặp ô, đúng Q14_5a. Phân vị 0,833 và 99,167 dùng đúng số ghi trong A2.
- **D7. Bootstrap.**
  - Theo lần chạy: 9 tầng, `rng(17).integers(0, n, (2000, 9, n))` với n = số lần chạy mỗi tầng, cùng thứ tự tầng và lần chạy như m14_5 D8. Trong mỗi lần rút, ô không có đợt nào bị loại.
  - Theo ô: `rng(17).integers(0, C, (2000, C))` trên các ô có ≥ 1 đợt.
  - Plan chỉ yêu cầu chỉ số gộp cho bootstrap theo ô; m14_6 ghi thêm FA, H và lead trung vị cho bảng mô tả của A1.
- **D8. Hòa.** "Hòa" ở việc chọn (τ, h) là chênh ≤ 1e−9. Với A3, mô hình có E_12 thấp hơn mô hình cao nhất dưới 0,005 được coi là hòa với nó; lấy mô hình đầu tiên theo thứ tự RF, XGB, LGBM trong số đó.
- **D9. Dev.**
  - Lần chạy SELECT là `TT_ROSETTA3_Ks1_B2p_150_ET0_2017` (có một đợt của cấu hình chính), không phải `DEV_RUN` của m14_3 (không có đợt nào, nên không kiểm được E_L).
  - "Dòng dev" để fit thử RF, XGB, LGBM là 2 nút của lần chạy TRAIN nhiều đợt nhất (như m14_5 D10), đọc từ bảng TRAIN; không fit thử trên dòng SELECT.
  - G1 chấm lại toàn bộ EVAL với A1 và WSR (chuỗi đo và không nhiễu), kèm LR, GRU, HGB-60R trên chuỗi đo để kiểm đường code của A1 (không vào gate).
- **D10. Nguồn bão Yagi.** Tìm và đọc ngày 2026-12-01, ghi trong hằng `YAGI` của script; bước `select` ghi vào `m14_6_experiment_config.json` trước `confirm`.
  - Đường dọc: 9/9/2024 15:30 giờ địa phương, Tân Phượng, Lục Yên (VnExpress, 9/9/2024, https://vnexpress.net/hau-qua-bao-yagi-4790589.html).
  - Dải xám: đợt mưa 19h 6/9 đến 6h 8/9, trong đó có sạt lở ở Trạm Tấu và Mù Cang Chải, không có giờ của từng điểm (Báo Lào Cai điện tử, 8/9/2024, https://baolaocai.vn/22/328433/Yen-Bai-da-co-1-nguoi-chet-thiet-hai-tren-400-nha-tren-600-ha-cay-trong-nhieu-tuyen-giao-thong.aspx).
  - Tân Phượng không nằm gần hai vị trí MCC và TT. Đây là ngày của khu vực, không phải nhãn của từng nút.
- **D11. Đầu ra và chạy thêm.**
  - Đầu ra ngoài plan mục 9: `m14_6_confirm_counts.json`, `m14_6_confirm_episodes_truth.csv`, `m14_6_dev_result.json`, `m14_6_main_table.csv`, `m14_6_descriptive.csv`, `m14_6_fig_lead_models.png/pdf`, `m14_6_fig_stash_yagi.npz`, `m14_6_report_tables.md`.
  - A3 cũng được chạy trên chuỗi không nhiễu (mô tả).
  - Trước các bước chính thức sau `dev`, một driver trong scratchpad chạy đường code `select`, `confirm`, `report` trên tập nhỏ của SELECT (đổi nhãn), như m14_5 D13. Không đọc CONFIRM; kết quả bỏ đi.
  - `TMP`/`TEMP` đặt trên D: (ổ C: gần đầy).
