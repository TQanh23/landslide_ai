# m14_6 deviations

SHA256 (LF) của các văn bản đăng ký trước:

| File | SHA256 |
| --- | --- |
| `artifacts/decisions/m14_6_plan.md` | `f9024b5f52b2bdc91e68b827b06e65a5428e0a947aba61e06263e9ca1a913ed7` |
| `artifacts/decisions/m14_6_plan_amendment_A1.md` | `77ce6d7443823e5cda3fa00b863680c485129885f117ef535b24721511290028` |
| `artifacts/decisions/m14_6_plan_amendment_A2.md` | `e341a48d1f418b9cf5be5a56b744798a122f6705bcc35b005284e033d8ab83c9` |
| `artifacts/decisions/m14_6_plan_amendment_A3.md` (bản trên `main`) | `4011fe26d70192cf9f91baaefcdccee653f9de7ac2b1d33917d83ea6eb7e9618` |
| `artifacts/decisions/m14_6_plan_amendment_A3_local.md` (bản agent viết, D18) | `13dddf5ca92c0a7a88cf84275bceb6aee6a82d0ee0efd4a5a44281e0cbc47b33` |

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

## Bước `extend` (chạy chính thức một lần, 2026-12-01): G2 FAIL, dừng

- **D12. G2 FAIL vì 3 lần chạy `SATURATED`.** Plan mục 7 yêu cầu mọi lần chạy CONFIRM `OK`. Kết quả:

  | Kiểm | Kết quả |
  | --- | --- |
  | SHA256 đầu vào | 94/94 khớp |
  | Mưa | 2001–2009 và 2024–2025 tải ở lần thử đầu; đủ ngày ở cả 11 mùa; SHA256 LF `gpm_MCC.csv` `5b1fd933…a3cd`, `gpm_TT.csv` `58c41b0b…a40f` |
  | Tái lập MCC 2017 Rosetta Ks × 1 B1 | trùng `m14_2_hydrus_obs.parquet`, 5136 giờ, max \|Δ\| = 0 |
  | Cân bằng nước, mưa (G3 của m14_2) | PASS; max \|WatBalR\| 0,015 %; sai số mưa ≤ 5e−12 mm |
  | Trạng thái 198 lần chạy | 195 `OK`, **3 `SATURATED`** |

  | r | Lần chạy | Bão hòa từ (giờ địa phương) | HYDRUS |
  | --- | --- | --- | --- |
  | 42 | `TT_ROSETTA3_Ks1_B2p_150_ET0_2024` | 8/9/2024 03:00 | chạy hết mùa, mã trả về 0, `OK` |
  | 43 | `TT_ROSETTA3_Ks1_B2p_150_ET0_2025` | 30/9/2025 02:00 | chạy hết mùa, mã trả về 0, `OK` |
  | 174 | `TT_CARSEL_PARRISH_CL_Ks10_B2p_150_ET0_2024` | 8/9/2024 04:00 | chạy hết mùa, mã trả về 0, `OK` |

  - Đây không phải lỗi hội tụ. `SATURATED` là quy tắc của m14_2 D16: h ≥ 0 ở mọi điểm quan trắc trong lớp đất ≥ 24 h liền; `execute` cắt chuỗi tại giờ đầu của đoạn bão hòa. Trong 2010–2023 không lần chạy nào của B1, B2′(150), B2′(300) với ET = 0 mà m14_3–m14_5 dùng bị như vậy, nên plan không có quy tắc cho trường hợp này.
  - r = 42 là cấu hình chính của m14_2 ở TT trong bão Yagi, nên cách xử lý ảnh hưởng cả hình Yagi.
  - Dừng trước `count`. Chưa tính FS, đợt nguy hiểm, chuỗi nút, đặc trưng hay báo động nào của CONFIRM. `m14_6_run_status.csv` và `m14_6_hydrus_obs_confirm.parquet` giữ nguyên (chuỗi của ba lần chạy dài đến giờ bão hòa). Chờ Quynh quyết định; không tự đổi G2.
  - Các cách xử lý có thể:
    1. **Nhận `SATURATED`, dùng chuỗi đến giờ bão hòa** (đúng m14_2 D16 và cách m14_3 xử lý cột B2). Không chạy lại HYDRUS, giữ 11 mùa và 22 lần chạy mỗi tầng. Mất phần mùa sau giờ bão hòa của 3 lần chạy, kể cả đợt nguy hiểm, báo sai và giờ bật ở phần đó; đường FS của TT trên hình Yagi dừng ở 8/9 03:00.
    2. **Dùng cả chuỗi HYDRUS** của ba lần chạy (`Obs_Node.out` đủ 214 ngày). Giữ trọn mùa, nhưng bỏ quy tắc cắt của m14_2 D16, khác mọi bước m14 trước.
    3. **Bỏ mùa 2024 và 2025 ở cả hai vị trí.** Còn 9 mùa (≥ 6), 18 lần chạy mỗi tầng; mất thời kỳ IMERG 2024–2025 và hình Yagi.
  - Agent đề nghị cách 1, vì theo quy tắc đã có và không chọn bớt dữ liệu. Cần amendment commit trước khi chạy tiếp.
- **D13. Kiểm đường code (D11) chưa xong.** Driver bắt đầu trong lúc `extend` chạy (sớm hơn "sau `dev`" ghi ở D11), chỉ đọc bảng TRAIN và SELECT. Phần `train_new` (RF 16 cây, XGB và LGBM 40 cây) chạy xong; `select` bị dừng ở 20/36 lần chạy vì giới hạn 590 s của lệnh; `confirm` và `report` chưa được kiểm. Kết quả đã xóa. Thời gian đo được (máy đang chạy HYDRUS): chấm lưới SELECT khoảng 17 s mỗi lần chạy, tức khoảng 20 phút cho cả 72 lần; RF 16 cây 89 s.

## Sau amendment A3 (2026-12-01)

- **D14. Amendment A3** (`artifacts/decisions/m14_6_plan_amendment_A3.md`, SHA256 LF `13dddf5ca92c0a7a88cf84275bceb6aee6a82d0ee0efd4a5a44281e0cbc47b33`): Quynh chọn cách 1 của D12. Script thêm bước `g2_a3` (chấm lại G2 từ kết quả đã lưu, chỉ nhận đúng ba lần chạy đã ghi tên) và hình Yagi có vạch ở giờ bão hòa. Driver kiểm đường code (D11, D13) được chạy lại trên SELECT đổi nhãn, có hai lần chạy bị cắt ngắn như ba lần chạy `SATURATED`.
- **D15. Kết quả trước `train_new`.**

  | Bước | Kết quả |
  | --- | --- |
  | `g2_a3` | PASS; số giờ dùng của ba lần chạy `SATURATED`: 3836, 4363, 3837 trên 5136 |
  | `count` | 1063 đợt nguy hiểm theo ô (≥ 50), 84 ô, 469 sự kiện mưa (vị trí × ngày); TT 834, MCC 229 |
  | dev G1 | PASS: SHA256 94/94; scikit-learn 1.8.0; A1 và WSR trùng `m14_5_cell_metrics.csv` trên EVAL (5832 dòng, ≤ 4e−15), gộp 0,6226 / 0,48; LR, GRU, HGB-60R cũng trùng; KTC bootstrap theo lần chạy trùng `m14_5_paired.csv` |
  | dev G3 | PASS: 990 seed 160000–161974, không trùng |
  | dev G4 | PASS: 21 tên; 40 giờ nhân quả trên SELECT, 0 thay đổi; fit thử RF 0,9 s, XGB 0,5 s, LGBM 0,6 s (9210 dòng); `Scorer6` rút gọn bằng bản đầy đủ |

  - Kiểm đường code (D11) chạy lại trọn vẹn một lần: `select` trên SELECT 2017, "confirm" trên SELECT 2019, 2021, 2023 đổi nhãn với mô hình nhỏ và seed 170000+, hai lần chạy bị cắt ở 3836 giờ; `confirm` 227 s, không lỗi. Kết quả bỏ đi; không sửa code sau lần kiểm này. Agent đã thấy các chỉ số của lần kiểm này (chỉ SELECT, mô hình nhỏ).
  - Bộ nhớ đỉnh 3,5 GB khi fit trên toàn bảng TRAIN.
- **D16. Kết quả `train_new` và `select` (mỗi bước chạy chính thức một lần), ghi trước `confirm`.**
  - `train_new`: RF 808 s, XGB 168 s (5 seed), LGBM 88 s (5 seed). Cả ba có đủ 21 tên đặc trưng.
  - `select`: WSR trên SELECT E_12 0,160, D 0,376, FA 0,330, H 5,89 giờ / 30 ngày. A1 E_12 0,294, FA 0,318, H 3,38. FA_WSR và báo sai của A1 trùng m14_5.
  - **A2 chọn h = 0, τ = 0,006768750009458534, nên A2 trùng A1.** Đây là kết quả của quy tắc plan mục 3, không phải lỗi: mọi cặp có h > 0 đạt ràng buộc đều có E_12 không cao hơn. Vẫn giữ ba nhánh và KTC 98,33 % như amendment A2.
  - RF τ 0,0079 (E_12 0,321), XGB τ 0,0079 (0,276), LGBM τ 0,0079 (0,307). **A3 = RF.**
  - SHA256 LF `m14_6_selected.json`: `99968c83be2f4d1ea9cc7bdff2b206a9fd7372d7e19d409f37806be92853fa49`; số thứ tự log 53.

## Sau `confirm` (2026-12-01)

- **D17. Lần chạy, hậu kiểm, report.**
  - `confirm` chạy chính thức một lần (chấm 198 lần chạy khoảng 9 phút), `report` một lần; mọi gate PASS sau A3. Verdict: Q14_6a `AI_EARLIER_CONFIRMED` (A1, A2 trùng A1), Q14_6b `REPLICATED`.
  - **Hậu kiểm, chỉ mô tả, không đổi verdict:** sau khi thấy lead trung vị 20 h của mọi mô hình và giờ bật 01:00 UTC trên hình Yagi, agent viết `experiments/temporal/m14/run_m14_6_posthoc_start_hour.py` (chỉ đọc `m14_6_episodes.csv`, ra `m14_6_posthoc_start_hour.csv`). 67,5 % lần phát hiện của A1 có đợt báo bắt đầu ở giờ đầu ngày UTC (WSR 5,3 %, đều là 4,2 %). Nguyên nhân có khả năng nhất: mưa GPM ngày chia đều theo giờ nên `rain_1h` giờ đầu ngày mang tổng mưa của cả ngày. Plan mục 11 có ghi mưa chia đều nhưng chưa nêu hệ quả này; report đưa lên ngay sau dòng verdict. Chưa chạy lại mô hình hay bước nào.
  - Phần văn của `m14_6_report.md` viết tay; các bảng chép từ `m14_6_report_tables.md` và CSV, giới hạn chép nguyên văn từ plan mục 11 và A3 mục 3. Script một lần ghép report không nằm trong repo.
- **D18. Hai bản amendment A3 (lỗi quy trình của agent).**
  - `main` đã có A3 (commit `c42ce4e`, 08:02 UTC; PR #80 merge 08:07 UTC). Khi Quynh bảo viết A3 và chạy tiếp, agent không `git fetch` lại và viết một bản A3 khác (commit `d7c9014`, 08:15 UTC), rồi chạy `g2_a3` đến `report` theo bản đó. Chỉ phát hiện khi PR #82 báo xung đột.
  - Cả hai bản chọn cách 1 và cùng cách chấm (chuỗi dừng ở giờ s cho mọi bộ báo). G2 của `main` rộng hơn (nhận mọi `SATURATED`); với 198 lần chạy này kết quả giống nhau. Vì vậy verdict chính không đổi.
  - Bản của `main` được giữ nguyên ở `m14_6_plan_amendment_A3.md` và là hợp đồng. Bản agent giữ ở `m14_6_plan_amendment_A3_local.md`, vì SHA256 của nó nằm trong `m14_6_experiment_config.json` và D14.
  - **Làm bù sau `confirm`, tức sau khi đã thấy CONFIRM** (A3 đăng ký chúng trước, cách tính cố định trong A3):
    - S1, S2: `experiments/temporal/m14/run_m14_6_a3_sensitivity.py`, chạy một lần. Chuỗi đo của CONFIRM được chấm lại với đúng cấu hình chính thức (không đổi gì) vì `confirm` không lưu số đếm theo lần chạy; kết quả trùng `m14_6_cell_metrics.csv`. Bootstrap theo lần chạy của S1 rút chỉ số lần lượt theo tầng từ một `rng(17)`, vì các tầng có 20, 21, 22 lần chạy.
    - `tests/temporal/test_m14_6_saturated.py` (A3 mục 3) viết sau `confirm`; PASS.
    - Kiểm điểm cắt giả trên SELECT (A3 mục 6.3) đã có trong lần kiểm đường code của D15 (hai lần chạy cắt ở giờ 3836), chạy trước `select` chính thức, nhưng không nằm trong bước `dev`.
    - Hình Yagi vẽ lại từ dữ liệu đã lưu với nhãn "SATURATED from here (m14_2 D16)".
  - Kết quả: S1 giữ nhãn của cả ba nhánh (A1, A2 `EARLY_BETTER`, A3 `EARLY_NOT_BETTER`); S2: 21/27 ô mỗi lần chạy có FS bão hòa < 1, trong đó 4–5 ô chưa < 1 tại giờ cắt.
  - **Sửa D14 (ghi thêm 2026-12-01, chữ của D14 giữ nguyên):** SHA256 `13dddf5c…` ghi ở D14 là của `m14_6_plan_amendment_A3_local.md`; bản A3 trên `main` là `4011fe26…`.
- **D19. Hậu kiểm bổ sung, sau khi đã thấy CONFIRM (chỉ mô tả, không đổi verdict).** Theo yêu cầu của Quynh sau khi PR #82 merge, `run_m14_6_posthoc_start_hour.py` thêm cột `D`, `D_without_first_utc_hour_starts` và bảng phân bố giờ bắt đầu theo 24 giờ UTC cho mọi bộ báo (`m14_6_posthoc_start_hour_24h.csv`). Chỉ đọc `m14_6_episodes.csv`; các cột cũ trùng bản đã commit. Chuỗi đo, D bỏ giờ đầu ngày UTC: WSR 0,426, HGB 0,183, RF 0,145, LR 0,080. Thêm một câu về Q14_6b vào đoạn cảnh báo đầu report, và `artifacts/errata/m14_rain_shortcut.md`.
