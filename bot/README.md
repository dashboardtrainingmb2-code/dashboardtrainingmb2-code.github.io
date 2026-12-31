# MB2_Bot

Bot DingTalk trả KPI riêng cho team Training MB2, số lấy từ Trainer Hub.

- **Máy Windows** chạy `app_stream.py`: trả lời tin nhắn, đọc bản số liệu mã hóa ở nhánh `bot-data`.
- **GitHub Actions**: `bot-kpi-snapshot.yml` cập nhật số liệu, `bot-kpi-daily.yml` gửi báo cáo riêng lúc 08:00.
- Công thức trong `hub_kpi.py` giống hàm `hScore` của `TrainerHub/dashboard/index.html`. **Sửa công thức trên web thì phải sửa cả file này.**

## Secret cần có
`DINGTALK_CLIENT_SECRET`, `SUPABASE_URL`, `SUPABASE_SERVICE_KEY` (hai khóa sau dùng chung với các lượt đồng bộ của dashboard).

Mọi dữ liệu bot đặt trên repo (`config.enc`, `ledger.enc`, `snapshot.enc`) đều mã hóa bằng khóa suy ra từ `DINGTALK_CLIENT_SECRET`. Đổi Client Secret: chạy `11_DOI_KHOA.bat` rồi bấm copy khóa mới, cập nhật secret trên GitHub, đưa `config.enc` mới lên repo, đổi tên nhánh sổ gửi trong `git_store.py` (hiện là `kpi-state-2`), chạy workflow cập nhật số KPI rồi `init-ledger` và `dry-run`; trên điện thoại chạy lại lệnh cài.

## Phân quyền
`config.json` chỉ nằm trên máy bot. Sửa xong chạy `5_DONG_GOI_QUYEN.bat` và đưa `config.enc` mới lên repo.
`environment` là `test` thì chỉ người trong `allowed_test_staff_ids` nhận tin 08:00.

## Vận hành
- `giu_bot.py` giữ bot chạy ngầm không cửa sổ, tự bật lại khi bot tắt hoặc treo 4 phút; nhật ký ở `runtime/giu_bot.log`.
- Khởi động lại: `9_KHOI_DONG_LAI.bat` hoặc tạo file `runtime/khoi_dong_lai.txt`. Tắt bot: `10_TAT_BOT.bat`. Bật, tắt tự chạy: `7_`, `8_`.
- Tắt gửi 08:00: Actions → Ollie KPI daily → Disable workflow.
- Đủ người nhận khi `failed`, `uncertain`, `outstanding` đều bằng 0. Tin `sending`/`unknown` không tự gửi lại.
- Gửi lại cho một người: chế độ `resend`, `resend_no` là số thứ tự trainer trong `config.json`.
- Ngày 1 hằng tháng gửi số chốt của tháng trước.
- Kiểm thử: `python -m pytest -q` trong thư mục `bot`.

## Chạy trên điện thoại Android (Termux)
- Cài hoặc sửa: `curl -fsSLO https://dashboardtrainingmb2-code.github.io/bot/android/cai.sh && bash cai.sh`
- Lệnh trong Termux: `bot` (trạng thái), `bot chay`, `bot dung`, `bot capnhat`, `bot go` (gỡ và xóa khóa).
- Điện thoại không có `config.json`, tự tải `config.enc` mới từ nhánh main mỗi 5 phút.
- Điện thoại và máy tính chạy song song được: DingTalk cho một ứng dụng mở nhiều kết nối Stream.
