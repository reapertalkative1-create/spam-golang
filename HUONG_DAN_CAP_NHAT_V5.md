# Cập nhật v5: Dừng rồi Chạy lại

## Windows đã cài v3/v4

1. Bấm **Dừng** các cụm trên dashboard.
2. Tải `DEVYN_CAP_NHAT_WINDOWS.zip` tại trang Releases của repo và **giải nén toàn bộ**.
3. Mở **CAP_NHAT_WINDOWS.cmd** bằng đúng Windows user đã cài DEVYN. Không cần Run as administrator.
4. Chờ thông báo cập nhật thành công và bảng điều khiển DEVYN mở ra. Bộ cập nhật tự dừng backend nền, cập nhật cả API/worker thực sự được Python sử dụng, rồi khởi động lại.
5. Mở dashboard, kiểm tra worker Online, bấm Chạy cụm. Không cần deploy lại Cloudflare.

Nếu đang dùng cửa sổ CMD của v3, nhấn **Ctrl+C** trong cửa sổ đó, chờ dừng xong rồi mở file cập nhật. Đóng dấu X không thay cho bước dừng an toàn.

Bộ cập nhật giữ nguyên PostgreSQL, session Telegram, admin, khóa mã hóa và Cloudflare Tunnel token. Không xóa `%LOCALAPPDATA%\DEVYN-Full`. Bản sao các file mã được thay lưu trong thư mục `update-backups` ở đó. Bản sửa này không đổi schema database hoặc cài thêm thư viện.

## Cài mới Windows hoặc VPS Ubuntu

Dùng `DEVYN_1CLICK_WINDOWS.zip` → `CAI_WINDOWS.cmd`, hoặc `DEVYN_1CLICK_VPS.zip` → `CAI_VPS.cmd` từ PC Windows. Hướng dẫn chi tiết nằm trong `HUONG_DAN_1_CLICK.md`.

VPS đã cài bằng bộ 1-click: dừng cụm trên web, chạy lại `CAI_VPS.cmd` của v5 với cùng VPS, URL và admin hiện có. Bộ cài giữ cấu hình/database hiện có và cập nhật API/worker; không chọn máy chủ hoặc tài khoản admin khác. Chờ bộ cài báo API và worker hoạt động trước khi chạy cụm.

## Bản sửa xử lý gì?

- Dừng thu hồi cả việc đã nhận nhưng chưa bắt đầu gửi; lượt cũ không giữ chỗ nhóm/SS.
- Việc chưa gửi bị hủy không tạo khoảng nghỉ gửi giả. Khoảng nghỉ sau một lần đã gửi và FloodWait của Telegram vẫn được giữ.
- Worker kiểm tra lại từng việc ngay trước khi gửi, giới hạn chờ Telegram 45 giây và xử lý các SS riêng. Tác vụ Telegram bị hủy không làm chết vòng gửi.
- Kết quả gửi không chắc chắn được ghi nhận để tránh tự thử lại ngay cùng lượt. Tin đã tới Telegram không thể thu hồi bằng nút Dừng.

Các kiểm thử dùng PostgreSQL/SQLite và Telegram giả lập; không dùng session của bạn. Nếu vẫn đứng sau cập nhật, xem `logs/worker.log` và `logs/api.log` trong `%LOCALAPPDATA%\DEVYN-Full`; cung cấp đoạn lỗi đã che thông tin riêng, không gửi token/session/database.
