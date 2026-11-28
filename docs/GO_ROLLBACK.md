# Sao lưu và phục hồi

Trước khi thử cập nhật, ghi lại commit, phiên bản binary, revision Alembic, đường dẫn media và các dịch vụ đang chạy. Dừng nhận việc mới. Chờ công việc đang gửi kết thúc và ghi nhận các receipt còn đang chờ. Sao lưu cấu hình Pages/Tunnel, file môi trường, khóa Fernet (đúng thứ tự), media và trạng thái worker theo cùng mốc vận hành. Mã hóa bản sao lưu, giữ riêng khóa giải mã và giới hạn người đọc. Dùng tài khoản có quyền đọc database, tránh đưa mật khẩu vào lịch sử lệnh.

```sh
pg_dump --format=custom --file=devyn-before-go.dump DB_SOURCE
pg_restore --list devyn-before-go.dump
createdb DB_RESTORE_NEW
pg_restore --exit-on-error --dbname=DB_RESTORE_NEW devyn-before-go.dump
```

Tên trong ví dụ là placeholder. Chạy trên Windows bằng các chương trình cùng tên trong thư mục bin PostgreSQL. Hãy kiểm tra dung lượng và quyền đọc file trên cả hai hệ điều hành. Đối chiếu `alembic_version`, số người dùng, web session, worker, tài khoản, cụm, receipt và quyền đăng nhập bằng bản phục hồi; thử giải mã một bản ghi giả trong diễn tập.

Diễn tập PostgreSQL 16.2 đã phục hồi vào database khác bằng pg_dump/pg_restore. Cả nguồn và đích đều ở 0022, có 16 người dùng giả, 20 phiên web, 6 cụm và 3 bản ghi xác nhận. Chưa thử khôi phục toàn bộ credential, media và Windows service từ một máy người dùng.

Để quay về v5, dừng worker staging trước rồi dừng Go và companion. Đưa Tunnel staging về backend trước đó và kiểm tra health, đăng nhập và hàng đợi. Giữ DB staging cùng bản ghi xác nhận để đối soát. Bộ cài v5 chưa đọc các xác nhận này, nên phải kiểm tra lại danh sách đã thu hồi trước khi cho worker v5 nhận việc. Nếu môi trường thử đã có thao tác giao dịch sau mốc backup, đối soát các giao dịch đó trước khi chọn snapshot để phục hồi. Main, nhánh backup và release được quản lý riêng với bản thử.

## Diễn tập phục hồi từ gói tải

Bài thử tạo một database 0022 và các tệp giả trong thư mục tạm, đăng nhập bằng Python, lưu cấu hình đã mã hóa, tải lên một ảnh, tạo worker rồi xác nhận một danh sách nhóm và thu hồi danh sách khác. Sau khi tắt cả hai API, bài thử dùng pg_dump, sao chép media và bộ khóa Fernet có hai khóa. Nó dùng pg_restore vào database trống thứ hai, khởi động lại hai API bằng bộ tệp đã phục hồi và kiểm tra cookie đăng nhập cũ, khóa worker, khả năng đọc cài đặt, nội dung ảnh theo từng byte và trạng thái của hai danh sách.

Từ source đã chạy `prepare_compat.py`, đặt `TFCC_TEST_DATABASE_URL` tới PostgreSQL thử cho phép tạo database. Đặt `PG_BINDIR` tới thư mục bin PostgreSQL cùng phiên bản major với server. Dùng môi trường Python thử có dependency của API, httpx và websockets. Lệnh trên Ubuntu là `python tools/migration/restore_check.py build/go/DEVYN-GO-LINUX-amd64`. Trên Windows thay đối số cuối bằng đường dẫn tới EXE. Script tự tạo hai database tên ngẫu nhiên và chỉ dọn các fixture do chính nó tạo. Dịch vụ Tunnel, quyền NTFS của máy người dùng và phiên Telegram thực nằm ngoài bài thử này.
