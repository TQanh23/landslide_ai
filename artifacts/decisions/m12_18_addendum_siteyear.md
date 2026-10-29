# m12_18 addendum: bootstrap theo cụm điểm-năm mưa

Ngày 2026-10-26. Addendum này được commit trước khi viết code và không sửa plan gốc (`d9a2c66`). Nó **đặt ra sau khi xem kết quả** m12_18 (`40da52f`), theo phản biện bài AI4CONS bản `08ce5f6`. Lý do: trong mỗi nhóm TEST, 24 nút dùng chung 15 điểm-năm mưa GPM, nên bootstrap theo nút coi là độc lập những nút thực ra không độc lập.

## Thay đổi duy nhất

Đơn vị lấy mẫu lại đổi từ nút sang **cụm điểm-năm**:
- Mỗi seed được gán cụm `(site, year)` theo cửa sổ mưa GPM của nút đó trong `artifacts/results/m12_10/m12_10_rain_windows.csv` (`rain_split = -`, tức một dòng cho mỗi nút).
- Nút Markov (m12_8) cùng seed được gán vào cùng cụm.
- Mỗi lần bootstrap rút có hoàn lại 15 cụm trong nhóm; mọi seed của một cụm được lấy, kể cả lặp lại khi cụm được rút nhiều lần. Cùng một lần rút được dùng cho cả hai kịch bản.

Các phần sau giữ nguyên như plan gốc: thống kê L, F, T, ΔL, ΔF, ΔT; 2000 lần rút; `default_rng(17)` khởi tạo lại cho mỗi phương án ngưỡng; QV1 là phép so sánh chính; cách đọc "WORSE / NOT_DISTINGUISHABLE / BETTER" và bảng diễn giải ở plan mục 2.

## Diễn giải (chốt trước)

- Bài báo dùng **kết quả theo cụm** làm kết quả chính của thí nghiệm 1c, vì kết quả theo nút có thể có KTC quá hẹp. Kết quả theo nút giữ lại để mô tả.
- Chữ "rõ" (tóm tắt, Kết luận, Bảng 3) chỉ được giữ cho chỉ số nào có KTC theo cụm loại 0 đúng hướng. Chỉ số nào không đạt điều này thì viết "có xu hướng" và nêu KTC.
- Các tỷ lệ Q2′ đạt trên số lần rút (70–84% / 0%) được thay bằng giá trị theo cụm.

## Gate

- G1–G4 như plan gốc. Thêm **G5:** mỗi nhóm có đúng 15 cụm, mọi seed thuộc đúng một cụm, và các ước lượng điểm (toàn bộ nhóm) bằng kết quả của `40da52f`.

## Đầu ra

- Code: `experiments/iot/m12/run_m12_18_interaction.py`, thêm cờ `--cluster siteyear`; mặc định vẫn là theo nút, cho ra đúng kết quả cũ.
- `results/m12_18/m12_18_interaction_siteyear.csv` và `m12_18_gate_result_siteyear.json`.
- Một mục mới trong `m12_18_report.md`.
- Bản sao trong `artifacts/` như plan gốc.
