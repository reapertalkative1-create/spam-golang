# DEVYN GO • migration từ restart5

Điểm xuất phát a670a65 trên backend-golang trùng main tại lúc kiểm tra. Backup e3f198c nằm trước commit dọn 47 file. SHA-256 của ZIP nguồn đã khớp. Cấu hình phát hành là 2026.11.25-restart5, phiên bản giao thức API là 0.6.0, Alembic head là 0022. Đã nâng một PostgreSQL trống từ base tới 0022.

Bản dựng hiệu lực đi từ ZIP qua native-full/overlay rồi oneclick/overlay và các phép biến đổi launcher trong oneclick/package.py. Mã Go phải so sánh với đầu ra của bước prepare. Danh mục [HTTP và WebSocket](migration/contract.tsv), [schema](migration/schema.tsv) và [OpenAPI](migration/openapi.json) được tạo từ ứng dụng đã ráp bằng tools/migration/inventory.py.

1. Đo baseline trên PostgreSQL độc lập, giữ binary Python, khóa Fernet và lịch sử Alembic.
2. Port health và các truy vấn có thể kiểm tra song song. Dùng cùng schema, tiến trình nghe cổng loopback riêng.
3. Kiểm tra tương thích đăng nhập, thời hạn phiên, audit, quyền, CSRF và thu hồi trước khi chuyển quyền ghi. Kiểm tra stream, worker lease, kết quả đến muộn và Dừng/Chạy lại bằng backend Telegram giả lập.
4. Chỉ chuyển bộ cập nhật sau khi hai hệ có thể mở lại cùng dữ liệu, đã chạy soak và phục hồi bản sao trên cả hai OS. Mỗi hành vi ghi chỉ có một implementation đang hoạt động.

Số liệu kiểm tra health không dùng để dự đoán mức RAM khi toàn bộ worker hoạt động.

## Phạm vi đã xác minh

Bản gốc có 127 HTTP endpoint, một WebSocket và 20 bảng nghiệp vụ. Mỗi đường dẫn trong bảng có một bên xử lý thực tế. Go xử lý trực tiếp 33 contract cũ (gồm WebSocket) và hai endpoint xác nhận nhóm mới. Bốn contract media chạy bằng Go khi hai API dùng chung thư mục tuyệt đối TFCC_MEDIA_DIR. 91 contract cũ còn chạy bằng Python khi đã bật cấu hình media. Lệnh `python tools/migration/ownership.py` tạo lại bảng sau khi thay đổi mux. [Đối chiếu từng API](migration/ownership.tsv)

| Phase | Đã thực hiện | Phần còn mở |
|---|---|---|
| 1–2 | Dựng v5 từ ZIP đã kiểm checksum và hai overlay, lập danh mục schema/API, nhận diện các menu và nghiệp vụ trùng | Cần số liệu sản xuất đã ẩn danh nếu muốn giải thích các sự cố chỉ xuất hiện trên máy người dùng |
| 3–4 | Go HTTP/WebSocket, auth theo cookie và worker bearer, account lease, cài đặt mã hóa, dashboard, nhóm tài khoản, kiểm soát nhóm nhận | Chuyển phần còn lại của queue, tài khoản, lịch và runtime Telethon, giữ định dạng phiên cũ |
| 5–6 | Đo dashboard và readiness, profile CPU/heap, EXPLAIN, race, integration với PostgreSQL, thử dừng và chạy lại | Soak toàn bộ stack trên máy 4 GB, thử tải upload, tài khoản bị mất quyền và các tình huống worker chạy lâu |
| 7–8 | Tạo gói staging theo OS, script kiểm tra ZIP, tài liệu và dọn hai manifest đã mất toàn bộ đích | Nghiệm thu nâng cấp/rollback một lần bấm và đầy đủ chức năng trước khi thay backend v5 |

Các thay đổi được chia commit theo nhóm. Nhánh làm việc chỉ xuất artifact phát triển.
