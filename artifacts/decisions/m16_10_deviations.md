# m16_10 deviations

Plan: `artifacts/decisions/m16_10_plan.md` (không sửa).

## D1: đường dẫn SMS Gateway ở chế độ Local là `/message`

- Ngày: 2026-12-15, khi chạy G4 trên máy Quynh.
- Chế độ: SMS Gateway for Android (capcom6), **Local Server**.
- Phiên bản app: chưa ghi, Quynh bổ sung sau.
- Lý do: lần gửi thật thứ nhất tới `POST {SMSGW_URL}/3rdparty/v1/messages` trả `HTTP 404`. App ở chế độ Local phục vụ API tại `/message`.
- Thay đổi: chỉ sửa một dòng trong `config/notify_config.yaml`, `sms_gateway_path: "/3rdparty/v1/messages"` thành `sms_gateway_path: "/message"`. Không sửa code hay test. `pytest tests/notify -q` sau khi đổi: 32 passed.
- Kết quả sau khi đổi: lần 2 trả `HTTP 401`, do password trong `.env` không khớp với app, không liên quan tới đường dẫn. Quynh sửa `.env`, rồi một `GET` không gửi tin xác nhận mật khẩu đúng. Lần 3 `SENT`, và Quynh xác nhận điện thoại đã nhận tin. G4 = PASS.
- Ảnh hưởng: chế độ Cloud (`https://api.sms-gate.app`) dùng `/3rdparty/v1/messages`. Muốn dùng Cloud thì phải đổi dòng này về giá trị cũ.
