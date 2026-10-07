# lsa2_7 deviations

Plan: `artifacts/decisions/lsa2_7_plan.md` (`2662f2b`). Each deviation is committed before the run continues.

## D1: TRAIN/test overlap check uses (event, point_id), not point_id alone

Date: 2026-10-07. Found on the first run, which stopped at the overlap assertion before the raster check and before any model was fitted. No metric had been computed.

- **Plan / task text.** "No row in both TRAIN and TT or MCC (assert by `point_id` and by coordinates)."
- **What was found.** `point_id` is unique within one lsa2_3 dataset but not across events: negatives are numbered `neg_00001`, `neg_00002`, … in each event, so 3,408 `point_id` strings occur in both the 2018-06-23 and the 2017-10-10 dataset for different points. An assertion on the bare `point_id` therefore fails for TRAIN (2018-06-23 negatives) against TT (2017-10-10 negatives) although no row is shared.
- **Change.** The identity assertion uses the pair (event, `point_id`), with event 2017-08-02 for the MCC rows. The coordinate assertion (x, y in EPSG:32648 rounded to 0.01 m) is unchanged and remains the check that no location is shared.
- **Not changed.** Splits, buffer, features, models, metrics and interpretation rules.

## D2: console print line replaced after the run

D2 (ghi sau khi chạy): sau khi mọi file kết quả đã ghi, lệnh in report ra console lỗi encoding trên Windows. Dòng đó được thay bằng một dòng in trạng thái đơn giản trong script đã commit (`8c8d498`). Script không chạy lại sau thay đổi này; dòng này không ảnh hưởng tới file kết quả nào.
