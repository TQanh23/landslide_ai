# m14_8 plan: kết quả m14_7 theo khuôn bảng của GVHD, thêm luật một biến và mức cảnh báo cao

Ngày 2026-12-02. Plan được commit trước khi viết code và không sửa sau khi commit. Deviation ghi vào `artifacts/decisions/m14_8_deviations.md` và commit trước khi chạy tiếp. Base: `main` tại `c37ee27` (đã có m14_7). Prototype thử nghiệm, không tuyên bố vận hành (invariant 5). Không có nội dung LSA. Sự thật là FS < 1 của mô hình HYDRUS, không phải sạt lở thật.

Không sửa: `src/`; `config/`; plan, script, kết quả và mô hình của m14_1–m14_7 (`results/m14_7/`, `artifacts/results/m14_7/`); gói m16_1 và m16_5. **Không huấn luyện mô hình nào, không thêm đặc trưng, không đổi τ của H7/R7 (mức sớm = τ Q14_7a), không đổi WSR (κ = 1, r = 80).** Verdict Q14_7a/Q14_7b của m14_7 giữ nguyên; m14_8 không thay chúng.

Provenance: như m14_7 (HYDRUS `SIMULATED`, nút ảo `SIMULATED_SENSOR`, mưa IMERG `HISTORICAL_REMOTE_SENSING`, dải nhiễu `THIRD_PARTY_SENSOR`). Điểm AI là đầu ra mô hình.

## 0. Vì sao có m14_8, và đã thấy gì

Ngày 2/12 GVHD gửi một ví dụ mô phỏng (hội thoại ChatGPT và file HTML "Landslide Lab, v1.1"). Ví dụ báo kết quả theo một khuôn: Recall, Precision, F1, AUROC theo mẫu; Event Recall, thời gian báo trước, số ca ổn định bị báo nhầm theo kịch bản; hai mức cảnh báo AI (sớm và cao); so với một luật mưa. Đối chiếu đầy đủ: `/mnt/project-files/datn/doi_chieu_vi_du_mo_phong_thay.md` (ngoài repo). Trong ví dụ, luật một biến được chọn ngưỡng theo F1 nên yếu giả tạo; khi chọn ngưỡng cùng tiêu chí với AI, khoảng cách ở mức sự kiện gần như mất.

m14_8 trình bày lại kết quả m14_7 theo khuôn đó, cho đúng các bộ báo đã chốt, và thêm hai thứ ví dụ có mà m14_7 không có: **luật một biến chọn ngưỡng cùng tiêu chí với AI** và **mức AI cao**.

**Đã thấy trước khi viết plan:** mọi report, CSV, verdict của m14_7 trên CONFIRM (WSR, H7, R7, H5 ở τ đã chốt); `m14_7_select_grid.csv` (E_12, D, FA, H trên SELECT của H7, R7 ở 60 giá trị τ).
**Chưa xem:** bất kỳ chỉ số theo mẫu (AUROC, PR-AUC, Precision, Recall theo giờ) nào; luật một biến ở bất kỳ tập nào; H7/R7 ở τ khác τ Q14_7a trên CONFIRM.

Câu hỏi:
- **Q14_8a (verdict):** WSR, H7, R7 có hơn luật một biến tốt nhất (chọn trên SELECT cùng quy tắc với AI) trên CONFIRM, chuỗi đo, không?
- **Q14_8b (mô tả):** bảng theo khuôn của GVHD cho mọi bộ báo ở mục 2, gồm mức AI sớm và cao.

## 1. Tái chấm (không huấn luyện)

- Dùng lại code m14_7 bằng import (`score_run`, `Models7`, `context7`, `obs_of`, `runs_of`, `M6.Scorer6`, `M6.make_alarms`, `Strata7`, `restore`, `confirm_spec`), không chép lại. Mô hình đọc từ `results/m14_7/models/`, SHA256 so với `m14_7_model_manifest.json`, `feature_names_in_` so với 21 tên (invariant 7).
- Chấm lại SELECT (chỉ cho luật một biến) và CONFIRM (mọi bộ báo), chuỗi đo và chuỗi không nhiễu như m14_7. Lần chạy bị bỏ ở m14_7 (`m14_7_run_status.csv`) bị bỏ y như vậy.
- Lưu thêm theo giờ cho CONFIRM: `run`, `mode`, `node_k`, giờ, điểm của H7 và R7, giá trị bốn biến của luật, alarm WSR. Nhãn theo mẫu tính từ `danger_starts` của từng ô (mục 3).

## 2. Bộ báo (chốt trước)

| Mã | Bộ báo | τ / ngưỡng |
| --- | --- | --- |
| WSR | κ = 1, r = 80 | không đổi |
| H7-S, R7-S | H7, R7 mức sớm | τ Q14_7a của `m14_7_selected.json` (không đổi) |
| H7-C, R7-C | H7, R7 mức cao | chọn từ `m14_7_select_grid.csv` có sẵn: FA ≤ FA_WSR / 2 và H ≤ H_WSR + 2 h / 30 ngày (SELECT), tối đa D, hòa thì τ lớn hơn; τ_C ≥ τ_S, nếu không có ứng viên thì `NO_CANDIDATE` |
| RAIN6 | mưa 6 h (mm) ≥ θ | chọn trên SELECT, quy tắc dưới |
| RAIN24 | `rain_24h` ≥ θ | như trên |
| RAIN72 | `rain_72h` ≥ θ | như trên |
| M60 | `x_60` (độ ẩm đo 60 cm, %) ≥ θ | như trên |

- Luật đi qua đúng đường alarm của AI (điểm ≥ ngưỡng ở ô cuối giờ, h = 0, `Scorer6`), mưa 6 h là tổng 6 giờ trước (nhân quả) từ cùng chuỗi mưa giờ mà `rain_24h` dùng.
- Lưới θ của mỗi luật: 60 phân vị của biến đó trên TRAIN m14_7, chuỗi đo, mọi nút, tại q = 1 − geomspace(0,5; 1e−5; 60). Quy tắc chọn: **đúng quy tắc a của m14_7** (FA ≤ FA_WSR, H ≤ H_WSR + 2 h / 30 ngày trên SELECT, tối đa E_12, hòa thì θ lớn hơn). Luật tốt nhất B* = luật có E_12 SELECT cao nhất trong các luật có ứng viên; hòa thì D cao hơn.
- `m14_8_selected.json` (θ của 4 luật, B*, τ_C của H7, R7) ghi trước khi dựng bảng điểm CONFIRM, bộ đếm log như m14_7. Gate G3.

## 3. Chỉ số (chốt trước)

Theo sự kiện (như m14_7, cùng code): E_12, D (= Event Recall), FA / 30 ngày, H / 30 ngày, lead trung vị (p10–p90), KTC 97,5 % theo lần chạy và theo ô (`Strata7`). Thêm **tỷ lệ nút-mùa ổn định bị báo nhầm**: trong các (lần chạy, ô, nút) không có đợt FS < 1 nào, tỷ lệ có ≥ 1 báo sai.

Theo mẫu (khuôn của GVHD, chỉ số phụ):
- Mẫu = (lần chạy, ô, nút, giờ) trên CONFIRM. Nhãn y_H = 1 nếu có điểm bắt đầu đợt FS < 1 của ô đó trong (t, t + H]. Bỏ mẫu từ lúc bắt đầu đợt đến hết đợt, và H giờ cuối mùa. H ∈ {6, 12, 24} h; **chính là H = 12** (khớp E_12), 6 h để so với ví dụ.
- AUROC và PR-AUC (average precision) cho H7, R7 và 4 biến của luật (điểm liên tục); Precision, Recall, F1 tại τ/θ đã chốt cho mọi bộ báo ở mục 2 (WSR chỉ có nhị phân).
- Nếu bộ nhớ không đủ gộp mẫu, AUROC/PR-AUC tính bằng histogram 10 000 khoảng trên [0, 1] (hoặc trên dải phân vị TRAIN của biến luật), ghi sai số lớn nhất ước lượng trên một lần chạy so với tính đúng.

Report ghi rõ: chỉ số theo mẫu không thay kết luận theo sự kiện; mẫu trong cùng đợt và cùng lần chạy phụ thuộc nhau nên không có KTC cho chỉ số theo mẫu.

## 4. Verdict Q14_8a (chốt trước)

Với mỗi X ∈ {WSR, H7-S, R7-S}, so với B* trên CONFIRM, chuỗi đo:
- `BEATS_RULES` nếu cận dưới KTC 97,5 % theo lần chạy của ΔD > 0 **và** ΔFA điểm ≤ +0,10 / 30 ngày.
- `NOT_BETTER_THAN_RULES` nếu không.
- `NO_RULE_CANDIDATE` nếu không luật nào có ứng viên trên SELECT (khi đó không có verdict, chỉ bảng mô tả).

Dự đoán ghi trước: WSR và R7-S `BEATS_RULES`; H7-S không chắc. Kết quả nào cũng báo cáo.

Câu được phép viết sau m14_8 (tùy nhãn): "AI và WSR hơn luật một biến chọn cùng tiêu chí" hoặc ngược lại. **Không** được viết "AI hơn WSR" từ m14_8; so AI với WSR vẫn theo m14_7.

## 5. Gate

- **G1 tái lập:** điểm đếm theo (lần chạy, chế độ, nút, ô, bộ báo) của WSR, H7, R7 ở τ Q14_7a khi tái chấm CONFIRM trùng `results/m14_7/score/CONFIRM/*.parquet` từng giá trị. Không trùng thì dừng.
- **G2 mô hình:** SHA256 file mô hình và 21 tên đặc trưng khớp manifest m14_7 (invariant 7).
- **G3 thứ tự:** `m14_8_selected.json` có số log nhỏ hơn số log của lần dựng điểm CONFIRM đầu tiên cho luật hoặc mức cao.
- **G4 nhân quả:** `causality_check` của m14_5 trên 3 nút CONFIRM cho cả mưa 6 h; không giá trị nào đổi khi cắt tương lai.
- **G5 kiểm thử:** `pytest tests/temporal` đạt; thêm `tests/temporal/test_m14_8_rules.py` (mưa 6 h nhân quả, nhãn y_H trên chuỗi đồ chơi, lưới θ đơn điệu).

## 6. Đầu ra

`results/m14_8/` với tiền tố `m14_8_`: `selected.json`, `event_table.csv`, `sample_table.csv` (H = 6, 12, 24), `stable_false.csv`, `delta_rules.csv`, `verdict.json`, `gate_result.json`, `environment.json`, `experiment_config.json`, `run_log.txt`, `report.md` (≤ 2 trang, tiếng Việt, có bảng theo khuôn của GVHD: Chỉ tiêu × {WSR, H7-S, H7-C, R7-S, R7-C, B*}). Report cũng chép vào `reports/m14_8_report.md`, mirror vào `artifacts/results/m14_8/` (parquet chỉ ghi hash), gate vào `artifacts/gates/`.

## 7. Giới hạn ghi trong report

Mọi kết quả là in-silico; sự thật FS < 1 của HYDRUS. CONFIRM là các mùa đã dùng ở m14_6/m14_7. Mức cao chọn từ lưới SELECT đã thấy (tiêu chí chốt trước khi xem CONFIRM ở τ đó). Luật một biến chỉ là mốc dưới; WSR vẫn là luật chính, AI chỉ chạy song song.
