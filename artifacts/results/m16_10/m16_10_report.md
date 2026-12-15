# m16_10: thông báo thử nghiệm khi mức ghép tăng (Zalo Bot / SMS Gateway for Android)

Prototype thử nghiệm trên dữ liệu mô phỏng. Tin gửi cho người vận hành, không phải cảnh báo cho người dân; phát tin cảnh báo thiên tai cho cộng đồng do cơ quan có thẩm quyền thực hiện (Quyết định 18/2021/QĐ-TTg). Plan: `artifacts/decisions/m16_10_plan.md`.

Cấu hình: `min_level` WARNING, `cooldown_h` 6, `notify_degraded` False, QC CALIBRATED_THIRD_PARTY_M12_30, rule `wsr`.

## Gate

- **G1_unit_tests**: PASS
- **G2_no_logic_change**: PASS
- **G3_replay_dry_run**: PASS
- **G4_real_send**: MANUAL_PENDING

Replay dry-run: 71 lần chuyển thô lên ≥ WARNING, 40 tin với cooldown 6 h (giảm 44%). Tin SMS dài nhất 146 đơn vị GSM-7 (≤ 160, 1 tin).

## Số sự kiện theo nút × vị trí

| scenario | node_id | site_id | raw_crossings | raise_cooldown0 | notify | notify_raise | notify_escalate | held_cooldown | degraded_notify_if_on |
|---|---|---|---|---|---|---|---|---|---|
| MCC_S1 | S1_9974 | SITE_HIGH | 11 | 11 | 7 | 7 | 0 | 4 | 46 |
| MCC_S1 | S1_9974 | SITE_LOW | 0 | 0 | 0 | 0 | 0 | 0 | 46 |
| MCC_S1 | S1_9974 | SITE_MEDIUM | 0 | 0 | 0 | 0 | 0 | 0 | 46 |
| MCC_S1 | S1_9975 | SITE_HIGH | 18 | 18 | 10 | 10 | 0 | 8 | 89 |
| MCC_S1 | S1_9975 | SITE_LOW | 1 | 1 | 1 | 1 | 0 | 0 | 89 |
| MCC_S1 | S1_9975 | SITE_MEDIUM | 1 | 1 | 1 | 1 | 0 | 0 | 89 |
| MCC_S1 | S1_9976 | SITE_HIGH | 26 | 26 | 7 | 7 | 0 | 19 | 99 |
| MCC_S1 | S1_9976 | SITE_LOW | 0 | 0 | 0 | 0 | 0 | 0 | 99 |
| MCC_S1 | S1_9976 | SITE_MEDIUM | 0 | 0 | 0 | 0 | 0 | 0 | 99 |
| TT_2017 | HYD_TT_2017_k0 | TT_SITE_HIGH | 8 | 8 | 8 | 8 | 0 | 0 | 192 |
| TT_2017 | HYD_TT_2017_k0 | TT_SITE_LOW | 3 | 3 | 3 | 3 | 0 | 0 | 192 |
| TT_2017 | HYD_TT_2017_k0 | TT_SITE_MEDIUM | 3 | 3 | 3 | 3 | 0 | 0 | 192 |

`degraded_notify_if_on`: số tin NODE_DEGRADED nếu bật `notify_degraded` (mặc định tắt).

## Ví dụ nội dung

Zalo:

> [THU NGHIEM] LEWS: nút S1_9974, vị trí SITE_HIGH lên mức WARNING (Nguy cơ cao) lúc 03/07/2017 08:30 giờ VN, trước đó WATCH. Kịch bản MCC_S1. Xem dashboard. Dữ liệu mô phỏng, không phải cảnh báo chính thức.

SMS:

> [THU NGHIEM] LEWS MCC_S1 nut S1_9974 SITE_HIGH len WARNING 03/07/17 08:30 gio VN. Du lieu mo phong, khong phai canh bao chinh thuc.
