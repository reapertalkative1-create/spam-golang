DEVYN v5 — sửa Dừng → Chạy lại và vòng gửi bị kẹt dù worker Online.

Đã cài Windows v3/v4: tải DEVYN_CAP_NHAT_WINDOWS.zip, giải nén toàn bộ rồi mở CAP_NHAT_WINDOWS.cmd. Dừng cụm trên web trước khi cập nhật. Backend nền sẽ tự dừng/cập nhật/khởi động lại. Nếu còn chạy CMD v3, nhấn Ctrl+C và chờ dừng trước. Giữ nguyên database, session, admin, khóa và Tunnel token; không cần deploy lại Cloudflare.

Bản cập nhật thay cả mã API/worker đã cài trong Python runtime. Không thay schema database và không cần tải thêm thư viện.

Sửa hàng đợi: thu hồi việc đã nhận nhưng chưa gửi khi Dừng; không tính việc chưa gửi bị hủy thành khoảng nghỉ; kiểm tra từng việc ngay trước khi gửi. Tin đang gửi được phép trả kết quả, không ghi vào lượt mới. Giữ khoảng nghỉ sau gửi và FloodWait.

Sửa worker: giới hạn chờ Telegram 45 giây, xử lý độc lập giữa các SS, không để một Telegram future bị hủy làm thoát vòng gửi. Gửi không chắc chắn được ghi lỗi delivery_uncertain, không tự thử lại ngay trong cùng lượt.

Cài mới: DEVYN_1CLICK_WINDOWS.zip hoặc DEVYN_1CLICK_VPS.zip. VPS có API + PostgreSQL + worker qua systemd. Đọc HUONG_DAN_CAP_NHAT_V5.md và HUONG_DAN_1_CLICK.md.

CI kiểm tra trên Ubuntu/PostgreSQL thật và Windows: Stop/Run lặp lại, claim cũ, kết quả đến muộn, FloodWait, Telegram bị treo/hủy giả lập, cập nhật mã runtime, giữ cấu hình và chạy nền. Không dùng Telegram hay Tunnel token thật.
