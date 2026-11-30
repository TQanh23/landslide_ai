# Bổ sung A2 cho plan fork_nhat: thêm pwp4_L (AI huấn luyện trước trên mô phỏng hộp đất, `L_FAIL`)

Ngày: 30/11/2026. A2 được viết sau khi pwp4_L đã chạy xong (`L_FAIL`, PR #73 của landslide_ai, merge `db5141b`) và trước khi đụng tới bản fork. Lý do: Quynh muốn chuyển cả pwp4_L sang repo của Anh Nhật, vì bước này dùng mô phỏng M1–M3 của anh và hai thí nghiệm máng Quảng Đông.

A2 chỉ thêm, không sửa plan (`fork_nhat_validation_plan.md`, SHA256 `0d2f2e46…`) hay A1 (`6df7022c…`). Những gì đã có trong `validation/` của repo Anh Nhật (merge `d6a6775`) giữ nguyên từng byte. Trong fork, A2 được chép thành `validation/PLAN_A2.md` và commit riêng, trước khi chép code.

## A2.1 Những gì đưa thêm sang

Thư mục mới là `validation/guangdong/pwp4_L_box_pretrain/`. Mọi file lấy từ `main` của landslide_ai ở commit `db5141b`, chép nguyên từng byte:

| file trong fork | nguồn |
|---|---|
| `pwp4_L_plan.md` | `experiments/pwp/pwp4_L/pwp4_L_plan.md` (SHA256 LF `4c209aa7…`) |
| `run_pwp4_L.py` | `experiments/pwp/pwp4_L/run_pwp4_L.py` |
| `pwp4_L_report.md` | `artifacts/decisions/pwp4_L_report.md` |
| `pwp4_L_deviations.md` | `artifacts/decisions/pwp4_L_deviations.md` |
| `pwp4_L_gate_result.json` | `artifacts/gates/pwp4_L_gate_result.json` |
| `pwp4_L_per_sensor.csv` | `artifacts/gates/pwp4_L_per_sensor.csv` |
| `pwp4_L_environment.json` | `artifacts/hashes/pwp4_L_environment.json` |
| `rerun.py` | viết mới, xem A2.2 |
| `SHA256SUMS` | SHA256 của 7 file chép ở trên |

`run_pwp4_L.py` import `experiments.iot.m13.m13_3_box_reimpl`. File đó trùng từng byte với `validation/reimpl/box_reimpl.py` đã có trong fork (SHA256 `338ac72a…`, A1.1). Vì vậy không chép thêm bản thứ hai, và không sửa dòng import nào.

**Không đưa sang:**
- pwp4_0, vì nó dùng HYDRUS và số đo hiện trường, không thuộc dự án hộp đất;
- trọng số, kịch bản mô phỏng đã sinh, dự đoán, và mọi thứ trong `results/`;
- test của landslide_ai;
- dữ liệu Zenodo.

## A2.2 `rerun.py`

- Chỉ dùng thư viện chuẩn, cộng với những gì `run_pwp4_L.py` cần: numpy, pandas, scipy, scikit-learn, torch.
- **Cách chạy:** tạo một thư mục tạm ngoài repo, rồi dựng lại bố cục mà `run_pwp4_L.py` cần:
  - `experiments/pwp/pwp4_L/pwp4_L_plan.md`;
  - `experiments/pwp/pwp4_L/run_pwp4_L.py`;
  - `experiments/iot/m13/m13_3_box_reimpl.py`, chép từ `validation/reimpl/box_reimpl.py`;
  - `artifacts/gates/` và `artifacts/hashes/` để trống.
- Chạy `run_pwp4_L.py <thư mục dữ liệu>` với thư mục làm việc là thư mục tạm, rồi so `pwp4_L_gate_result.json` vừa sinh với bản đã lưu.
- **Phép so:**
  - B0, B1 và M6@1min (pooled và theo cảm biến): lệch tuyệt đối ≤ 1e-6;
  - L-Z, L-F, NoSim-L và B2: ghi độ lệch. Các mô hình này có thể lệch theo phần cứng và phiên bản torch hay sklearn;
  - `conclusion` phải là `L_FAIL`;
  - các cờ `beats_min_B0_B1_M6` và `beats_NoSim_L` phải trùng.
- In kết quả dạng JSON. Thoát với mã khác 0 nếu có phép so nào không đạt.
- Không ghi gì vào repo.

## A2.3 Gate

- **H1:** 7 file chép khớp SHA256 của blob trên `db5141b`. `validation/reimpl/box_reimpl.py` vẫn có SHA256 `338ac72a…`.
- **H2:** `rerun.py` PASS trên dữ liệu Zenodo. Nếu `conclusion` đổi, hoặc B0/B1/M6@1min lệch quá 1e-6: dừng, không mở PR, báo Quynh.
- **H3:** `git diff upstream/main --stat` chỉ có file dưới `validation/`. Mọi file đã có trong `validation/` giữ nguyên, trừ bốn file được phép thêm mục ở A2.4.
- **H4:** README có đủ phần A2.4, các câu chép nguyên đúng từng chữ. Không câu nào nói mô hình đã được kiểm chứng, dự báo được sạt lở hay dùng được ngoài thực địa.
- **H5:** PR được mở nhưng không merge, kể cả từ tài khoản của Quynh. PR #1 đã bị merge từ tài khoản Quynh, trái với plan mục 4; lần này người merge phải là Anh Nhật.

## A2.4 README, RERUN, requirements và DEVIATIONS

Bốn file `validation/README.md`, `validation/RERUN.md`, `validation/requirements.txt` và `validation/DEVIATIONS.md` chỉ được **thêm** mục, không sửa dòng nào đã có. `DEVIATIONS.md` thêm mục "A2", ghi SHA256 của A2 và mọi deviation của lần chuyển này.

**`README.md`** thêm mục "Huấn luyện trước trên mô phỏng hộp đất (pwp4_L)", gồm:
- một dòng mục đích: GRU nhỏ học trên M1–M3, giữ nguyên hằng số (160 trong 200 kịch bản mưa thêm; 6 kịch bản gốc chỉ dùng để kiểm code), fine-tune trên một sườn, rồi chuyển giao mù sang sườn kia;
- bảng RMSE gộp của hai chiều cho 7 mô hình, chép từ `pwp4_L_gate_result.json`;
- verdict `L_FAIL`, và câu chép nguyên: "Huấn luyện trước trên mô phỏng hộp đất không giúp dự đoán ΔPWP của máng thật tốt hơn mô hình vật lý 3 tham số (M6) hay các đối thủ đơn giản.";
- mục 8 ("Giới hạn") của `pwp4_L_plan.md`, chép nguyên;
- thêm một câu giới hạn, chép nguyên: "Fine-tune của L-F chạy đúng 20 epoch theo plan; ở chiều B tập sandstone nhỏ nên chỉ có khoảng 40 bước cập nhật, vì vậy kết quả này không cho biết fine-tune lâu hơn sẽ ra sao. NoSim-L, học đủ trên sandstone, vẫn thua B0 ở chiều B.";
- ghi chú cho tác giả, chép nguyên: "Mạng học trên mô phỏng dự đoán biên độ ΔPWP cao gấp 2,7 lần (sandstone) đến 9,7 lần (granite) so với số đo, cùng chiều với việc hồi quy tuyến tính ở Stage 4 dự đoán quá cao trên granite. Trên chính mô phỏng, mạng học lại gần đúng công thức M3 (RMSE 0,14 kPa); đó là kiểm code, không phải kiểm chứng.";
- câu ghi công, chép nguyên: "Phương trình, hằng số và kịch bản gốc của hộp đất là của Hoàng Khắc Anh Nhật; 200 kịch bản mưa thêm và phần pwp4_L do Quynh viết."

**`RERUN.md`** thêm mục pwp4_L, gồm: lệnh đã chạy, phiên bản Python và thư viện, và JSON của `rerun.py`.

**`requirements.txt`** thêm một dòng `torch==<phiên bản dùng khi chạy lại>`.

**Tiêu đề PR:** `validation: thêm pwp4_L (huấn luyện trước trên mô phỏng hộp đất, L_FAIL)`.
