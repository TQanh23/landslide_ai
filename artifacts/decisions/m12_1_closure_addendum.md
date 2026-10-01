# m12_1 closure addendum: caller của hai hàm đã đổi chữ ký

Ngày: 2026-10-01. Addendum này bổ sung cho `m12_1_plan.md` (`61679c8`) và `m12_1_deviations.md` (`87a5e5f`), không sửa hai file đó. Bản port m12_1 (`85d3de6`) đã đổi chữ ký của `check_stuck_sensor` (`src/iot/quality/qc_checks.py`) và `evaluate_node_health` (`src/iot/health/node_health.py`).

## Tìm kiếm

Chạy `grep -rnI` với mẫu `check_stuck_sensor|evaluate_node_health` trên toàn repo, không lọc theo đuôi file. Phạm vi gồm notebooks/ (.ipynb đọc như văn bản JSON), experiments/, archive/, scratch/, src/, tests/, các file .py ở root, các thư mục legacy ở root (HN_data/, LSA_ensemble/, sapa_data/, satelite_data/, wsn_data/, trained_models/, shap_outputs/, prepared_data/, manifests/, ...), cùng data/, results/ và reports/. Loại trừ: .venv/, .git/, .agent/, .agents/, \_\_pycache\_\_/.

**Kết quả: ngoài smoke test và tests/, không có caller nào.** Không notebook, script M11, file .py ở root hay thư mục legacy nào tham chiếu hai hàm này. Không script M11 nào định nghĩa hàm cùng tên.

## Phân loại

| File | Dòng | Phân loại | Hành động |
|---|---|---|---|
| `src/iot/quality/qc_checks.py` | 68 | DEFINITION (bản port, chữ ký mới) | không |
| `src/iot/quality/qc_checks.py` | 110 | CALLS_SRC_NEW_OK (gọi trong `_qc_one_stream`) | không |
| `src/iot/health/node_health.py` | 42 | DEFINITION (bản port, chữ ký mới) | không |
| `scratch/test_src_imports.py` | 39, 40 | CALLS_SRC_NEW_OK (chỉ import, không gọi) | không |
| `tests/iot/golden_compare.py` | 11, 62 | CALLS_SRC_NEW_OK | không |
| `tests/iot/test_health_transitions.py` | 7, 13, 78 | CALLS_SRC_NEW_OK | không |
| `tests/iot/test_provenance_mixing_rejected.py` | 7, 28 | CALLS_SRC_NEW_OK | không |
| `tests/iot/test_sampling_period_param.py` | 7, 32 | CALLS_SRC_NEW_OK | không |
| `tests/iot/test_stuck_detection.py` | 6, 53 | CALLS_SRC_NEW_OK | không |
| `tests/iot/test_window_absolute_time.py` | 10, 11, 24, 34, 42, 50 | CALLS_SRC_NEW_OK | không |
| `archive/legacy/test_src_imports.py` | 39, 40 | CALLS_SRC_NEW_OK (chỉ import, không gọi; legacy) | không (archive) |
| `scratch/create_src_modules.py` | 292, 303 | DEFINITION (stub cũ, nằm trong chuỗi của script sinh src/) | không; xem rủi ro |
| `archive/legacy/create_src_modules.py` | 292, 303 | DEFINITION (stub cũ, trong chuỗi; giống hệt từng byte bản scratch/) | không (archive); xem rủi ro |

Bảng không liệt kê các chỗ chỉ nhắc tên hàm trong tài liệu và report (`artifacts/decisions/m12_1_plan.md`, `reports/m12_1_report.md`, `results/m12_1/m12_1_report.md`, chuỗi template report trong `experiments/iot/m12/run_m12_1_port_verification.py`), vì đó không phải code.

Không tìm thấy CALLS_SRC_OLD_SIGNATURE nào, nên không sửa file code nào.

## Rủi ro (chưa xử lý trong task này)

`scratch/create_src_modules.py` và bản sao giống hệt `archive/legacy/create_src_modules.py` ghi đè mọi module `src/` mà không kiểm tra (`open(filepath, "w")`, dòng 367–370), kể cả stub QC/health cũ. Chạy một trong hai script này sẽ thay bản port m12_1 bằng stub. Khi đó G1 (`tests/iot/test_golden_equivalence.py`) và `test_health_transitions.py` sẽ fail, nên việc ghi đè sẽ bị phát hiện. Đề xuất (chưa làm): xóa hoặc thêm chốt chặn cho script trong scratch/ ở một bước dọn dẹp sau.
