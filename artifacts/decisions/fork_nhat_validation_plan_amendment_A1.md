# Bổ sung A1 cho plan fork_nhat: thêm bản cài đặt lại M1–M5 và phép kiểm tương đương

Ngày: 2026-11-30. A1 được viết sau khi plan `fork_nhat_validation_plan.md` (SHA256 `0d2f2e46…`, merge vào `main` của landslide_ai qua PR #69) đã commit, và trước khi đụng tới bản fork. Lý do: Quynh muốn đưa sang cả những phần code đã viết khác với repo gốc.

A1 chỉ thay mục 1 ("Không đưa sang", ý thứ hai), mục 2 và mục 3 của plan, ở những chỗ ghi rõ dưới đây. Phần còn lại giữ nguyên. Trong fork, A1 được chép thành `validation/PLAN_A1.md` và commit ngay sau `validation/PLAN.md`, trước khi chép code.

## A1.1 Những gì đưa thêm sang

Đây là code ở landslide_ai khác với repo gốc và chạy được trong repo của Anh Nhật mà không cần `src/` của landslide_ai:

| File trong fork | Nguồn | Cách đưa |
|---|---|---|
| `validation/reimpl/box_reimpl.py` | `experiments/iot/m13/m13_3_box_reimpl.py` trên `main` của landslide_ai (SHA256 `338ac72a…`) | chép nguyên từng byte |
| `validation/reimpl/params_source.md` | `artifacts/results/m13_3/m13_3_box_params_source.md` (SHA256 `b17fb34a…`) | chép nguyên từng byte |
| `validation/reimpl/channels_box.csv` | 53 dòng `BOX_NHAT_REIMPL` của `artifacts/results/m13_3/m13_3_channels.csv`, cùng dòng tiêu đề | lọc dòng, không sửa ô nào |
| `validation/reimpl/compare_with_original.py` | viết mới, theo `gate_g3` của `build_m13_3_sim_dataset.py` | xem A1.2 |
| `validation/reimpl/export_tables.py` | viết mới, theo `box_tables` của script đó | xem A1.2 |

So với code gốc, những điểm khác là:
- một module duy nhất, mọi hằng số đặt ở đầu file và có nguồn ghi trong `params_source.md`;
- `run_all(seed)` chạy cả 6 kịch bản mà không ghi file nào;
- bảng đầu ra gọn, kèm từ điển kênh ghi đơn vị, cơ sở vật lý và loại nhãn;
- có phép kiểm tương đương với code gốc.

Bản này **không thay** code gốc và **không đổi** kết quả nào.

**Vẫn không đưa sang:**
- `m13_3_dataset.py` và phần còn lại của `build_m13_3_sim_dataset.py`, vì chúng phụ thuộc nút ảo, HYDRUS và `src/`;
- dữ liệu LEWS-Sim;
- code của nút ảo, HYDRUS, pwp và dashboard.

## A1.2 Hai script mới

Cả hai script chỉ dùng thư viện chuẩn, numpy, pandas và `box_reimpl`. Không có dòng `import src`.

**`compare_with_original.py`:**
- Dựng một bản `git archive HEAD` của repo vào thư mục tạm, rồi chạy code gốc trong đó theo đúng thứ tự của m13_3 D12: M1+M2, rồi M3, rồi `module_4_motion_model.py --stage ALL`.
- So với `box_reimpl.run_all()` bằng đúng các phép so của `gate_g3`:
  - θ, θ_d, wetness, PWP, các đặc trưng M4/C1/C2 và tín hiệu IMU: lệch tuyệt đối lớn nhất ≤ 1e-9;
  - số đếm thô của IMU, trạng thái M4/C2 và nhãn M5-A/M5-B: trùng hoàn toàn.
- In kết quả dạng JSON. Thoát với mã khác 0 nếu có phép so không đạt.
- Không ghi gì vào repo.

**`export_tables.py`:**
- Ghi bảng 1 phút (6 kịch bản) và bảng IMU 10 Hz ra thư mục người dùng chỉ định, dạng CSV, cùng tên cột với m13_3.
- Mọi dòng có `provenance = SIMULATED_SENSOR`.
- Không commit đầu ra.

## A1.3 Gate thêm

- **F5:** `compare_with_original.py` chạy trong fork, trên `upstream/main`, và PASS.
- **F6:** `box_reimpl.py` và `params_source.md` khớp SHA256 ở A1.1. `channels_box.csv` có đúng 53 dòng dữ liệu.
- **F7:** grep `validation/reimpl/` không có `src.` hay `landslide_ai` trong lệnh import. Cả hai script chạy được trong một venv chỉ có numpy và pandas.

## A1.4 README

Thêm mục "Bản cài đặt lại M1–M5" vào `validation/README.md`, gồm:
- danh sách điểm khác ở A1.1;
- kết quả F5;
- câu, chép nguyên: "Bản cài đặt lại cho kết quả trùng với code gốc; nó không phải một mô hình mới và không thay code gốc. Phương trình, hằng số và kịch bản là của Hoàng Khắc Anh Nhật.";
- hai giới hạn từ datasheet m13_3: PWP ở M3 là hàm của θ, nên dự đoán PWP từ θ không phải là kiểm chứng; và cả 6 kịch bản dùng chung một chuỗi IMU, nên IMU không mang thông tin về kịch bản.

Tiêu đề PR đổi thành: `validation: kiểm M3/M5 trên dữ liệu máng Quảng Đông (M6, M5-E, PARTIAL) và bản cài đặt lại M1–M5`.
