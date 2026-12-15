# m16_10 plan: gửi thông báo thử nghiệm qua Zalo Bot hoặc SMS khi mức ghép tăng

Ngày 2026-12-15. Plan được commit trước khi viết code và không sửa sau khi commit; deviation ghi vào `artifacts/decisions/m16_10_deviations.md`. Base: `main` tại `4407dff` (sau m16_9 D1). Quynh yêu cầu ngày 15/12 ("mình muốn gửi tin về sms hoặc zalo") sau khi được báo rằng thêm code sau freeze làm số của m16_8 cũ. Prototype thử nghiệm, dữ liệu mô phỏng, không tuyên bố vận hành (invariant 5).

## 0. Vì sao và giới hạn

Hiện hệ thống chỉ hiển thị mức trên dashboard; không có bước đẩy thông báo. m16_10 thêm một module `src/notify/` gửi **thông báo thử nghiệm tới người vận hành** (Quynh, người hướng dẫn) khi mức ghép của một cặp nút × vị trí tăng lên WARNING trở lên. Không gửi cho người dân. Phát tin cảnh báo thiên tai cho cộng đồng ở Việt Nam do cơ quan có thẩm quyền thực hiện (Luật Phòng, chống thiên tai; Quyết định 18/2021/QĐ-TTg về dự báo, cảnh báo, truyền tin thiên tai); chương 6 ghi điều này là giới hạn, dashboard vẫn là kênh chính.

Thăm dò kênh (15/12, trước khi viết plan):

| Kênh | Điều kiện | Kết luận |
|---|---|---|
| Zalo ZNS / tin OA | OA đã xác thực doanh nghiệp (giấy phép kinh doanh), mẫu tin được Zalo duyệt, trả phí | Không khả thi cho sinh viên |
| **Zalo Bot Platform** (`bot-api.zaloplatforms.com/bot<TOKEN>/sendMessage`) | Tài khoản Zalo cá nhân đã eKYC, tạo bot qua OA "Zalo Bot Manager"; gói Basic miễn phí (theo bài hướng dẫn bên thứ ba: 3 bot, 50 người/bot, 3 000 tin/tháng); người nhận phải nhắn bot trước để có `chat_id` | **Kênh Zalo chọn** |
| Twilio SMS tới số VN | Nhà mạng VN chặn sender chưa đăng ký từ 25/8/2025; đăng ký sender ID cần giấy phép kinh doanh, ~5 tuần | Không khả thi |
| SMS brandname nội địa (eSMS, SpeedSMS, …) | Đăng ký brandname/mẫu tin theo doanh nghiệp | Không khả thi trước bảo vệ |
| **SMS Gateway for Android** (mã nguồn mở, capcom6) | Điện thoại Android có SIM của Quynh, app chạy server cục bộ `http://<ip>:8080` hoặc cloud `api.sms-gate.app`, Basic auth; tin gửi từ SIM, cước SIM thường | **Kênh SMS chọn** |

## 1. Thay đổi

Mới (không sửa file cũ ngoài `.env.example` và `README.md`/`CLAUDE.md` phần mô tả):

- `config/notify_config.yaml`: `min_level: WARNING`, `cooldown_h: 6`, `notify_degraded: false`, `max_messages_per_run: 20`, `default_channel: dry_run`, tiền tố tin `[THU NGHIEM]`.
- `src/notify/events.py`: hàm thuần `alert_events(levels_df, min_level, cooldown_h, notify_degraded)` trên bảng (node, site, timestamp, level) của gói m16_1 hoặc của `fuse()`:
  - **RAISE**: mức có thứ tự đi từ dưới `min_level` (kể cả NODE_DEGRADED, SPATIAL_UNKNOWN) lên ≥ `min_level`;
  - **ESCALATE**: đã ở ≥ `min_level` và lên mức cao hơn mức đã báo gần nhất (WARNING → DANGER): luôn gửi, bỏ qua cooldown;
  - **cooldown**: sau một tin ở mức L tại t, RAISE ở mức ≤ L trước t + `cooldown_h` bị bỏ (ghi lý do `COOLDOWN`), theo từng cặp nút × vị trí;
  - **DEGRADED** (tuỳ chọn, mặc định tắt): vào NODE_DEGRADED, cùng cooldown.
- `src/notify/message.py`: nội dung tin. Zalo: tiếng Việt có dấu. SMS: không dấu, ≤ 160 ký tự GSM-7 (1 tin). Mọi tin có tiền tố thử nghiệm, nút, vị trí, mức, giờ Việt Nam (UTC+7) và câu "khong phai canh bao chinh thuc".
- `src/notify/channels.py`: `DryRunChannel` (in ra màn hình, mặc định), `ZaloBotChannel` (`sendMessage`, `getUpdates` để lấy `chat_id`), `AndroidSmsGatewayChannel` (`POST {base}/3rdparty/v1/messages` hoặc đường dẫn cấu hình được, `textMessage.text` + `phoneNumbers`, Basic auth). Chỉ dùng `urllib` (không thêm thư viện). Token không bao giờ xuất hiện trong log hay lỗi (thay bằng `***`).
- `src/notify/notifier.py`: gửi từng sự kiện qua kênh, ghi **nhật ký JSONL** (`results/m16_10/m16_10_send_log.jsonl` mặc định): `event_id` (SHA256 của kịch bản, nút, vị trí, thời điểm, mức), kênh, người nhận đã che (`***1234`), trạng thái `DRY_RUN | SENT | FAILED | SKIPPED_DUPLICATE | SKIPPED_CAP`. Chạy lại không gửi trùng một `event_id` đã `SENT`.
- **Hai khoá để gửi thật**: biến môi trường `LEWS_NOTIFY_SEND=1` **và** cờ `--send` trên dòng lệnh. Thiếu một trong hai thì mọi kênh chạy dry-run. Tối đa `max_messages_per_run` tin thật mỗi lần chạy.
- `src/notify/__main__.py` (CLI `python -m src.notify`):
  - `replay --scenario MCC_S1 --node S1_9975 [--site SITE_HIGH] [--qc ...] [--rule wsr] [--channel dry_run|zalo|sms] [--send] [--limit N]`: đọc gói m16_1 qua `src.dashboard.data.timeline` (SHA256 kiểm tra như dashboard), sinh sự kiện, gửi;
  - `test --channel zalo|sms [--send]`: gửi 1 tin kiểm tra tài khoản;
  - `zalo-chat-id`: gọi `getUpdates`, in `chat_id` của người đã nhắn bot.
- Thông tin đăng nhập chỉ trong `.env` (đã gitignore): `ZALO_BOT_TOKEN`, `ZALO_CHAT_IDS`, `SMSGW_URL`, `SMSGW_USERNAME`, `SMSGW_PASSWORD`, `SMSGW_PHONES`, `LEWS_NOTIFY_SEND`. `.env.example` thêm các khoá này với giá trị giả.
- `experiments/notify/m16_10/run_m16_10_notify.py`: replay dry-run mọi cặp nút × vị trí của `MCC_S1` và `TT_2017` (QC `CALIBRATED_THIRD_PARTY_M12_30`, rule `wsr`, đúng mặc định dashboard), ghi `results/m16_10/` (`m16_10_events.csv`, `m16_10_counts.csv`, `m16_10_gate_result.json`, `m16_10_environment.json`, `m16_10_report.md`) và mirror vào `artifacts/results/m16_10/`.

**Không sửa:** QC, health, WSR, R7, `fuse()`, `node_temporal_states`, `config/warning_config.yaml`, `db/migrations/`, `src/dashboard/`, gói `artifacts/results/m16_1/`, các test hiện có. Notifier chỉ đọc mức đã tính; không tính lại detector hay ngưỡng. Không thêm bảng PostgreSQL (tránh migration 005 và thay đổi test m16_4).

## 2. Gate

- **G1 (unit test, `tests/notify/`)**: RAISE, ESCALATE, cooldown, DEGRADED tắt/bật, mức không thứ tự không bao giờ gây RAISE; tin SMS ≤ 160 ký tự và ASCII; mọi tin có tiền tố và câu "khong phai canh bao chinh thuc"; kênh HTTP kiểm bằng opener giả (URL, body, header auth đúng; token không có trong log/lỗi); dry-run mặc định không gọi mạng kể cả khi chọn kênh thật; chỉ gửi khi đủ hai khoá; giới hạn số tin; chạy lại không gửi trùng.
- **G2 (không đổi logic)**: `git diff 4407dff -- src/fusion src/iot src/temporal src/dashboard config/warning_config.yaml db/` rỗng; `data.verify()` PASS.
- **G3 (replay dry-run trên gói)**: script chạy hết, số sự kiện theo cặp nút × vị trí ghi ra; với `cooldown_h = 0` số RAISE bằng số lần chuyển lên ≥ WARNING đếm độc lập bằng pandas.
- **G4 (gửi thật)**: thủ công trên máy Quynh, ngoài PR: `python -m src.notify test --channel zalo --send` (và/hoặc `sms`), ghi `MANUAL_PENDING` trong gate cho tới khi Quynh báo kết quả.

**Dự đoán (viết trước).** Trước plan đã đếm số lần chuyển thô lên ≥ WARNING (QC M12_30, `wsr`): MCC_S1 `SITE_HIGH` 11 / 18 / 26 (3 nút), các vị trí khác 0–1; TT_2017 HIGH 8, MEDIUM 3, LOW 3; NODE_DEGRADED bật 70–258 lần mỗi nút (vì vậy mặc định tắt). Dự đoán với cooldown 6 h: tổng tin giảm 30–60 % so với số chuyển thô; G1–G3 PASS khoảng 95 %. Gửi thật qua Zalo Bot thành công lần đầu khoảng 70 % (rủi ro: eKYC, lấy `chat_id`); qua SMS Gateway khoảng 60 % (rủi ro: quyền SMS trên Android mới, máy và PC phải chung mạng nếu dùng chế độ cục bộ).

Sau khi merge: **chạy lại m16_8** trên `main` mới (`/mnt/project-files/prompts/m16_8_freeze_prompt.md`, máy Quynh); commit đó là commit freeze mới.
