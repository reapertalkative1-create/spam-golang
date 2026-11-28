# Kiểm thử DEVYN GO

Các kiểm thử dưới đây dùng fixture sinh riêng. Hai ứng dụng thực giao tiếp với PostgreSQL qua TCP hoặc Unix socket. Không dùng phiên Telegram, tunnel token hay mật khẩu của người dùng.

| Hạng mục | Kết quả đã quan sát |
|---|---|
| Windows service | GitHub Windows Server 2022 chạy binary như service, gọi liveness, dừng, khởi động lại và dừng lần hai. Kiểm thử vòng đời dịch vụ dùng DSN giả. Một bài thử riêng khởi động PostgreSQL thật, nâng schema đến 0022 và chạy kiểm thử tương thích với EXE cùng FastAPI lấy từ gói Windows. Cả hai bài thử đã qua trên Windows Server 2022. Windows 10/11 với toàn bộ stack vẫn cần nghiệm thu. [Lượt chạy](https://github.com/reapertalkative1-create/assssss/actions/runs/45863466015) |
| Linux AMD64 | Build Go, go vet và go test -race đã chạy; PostgreSQL 16 qua Alembic từ base tới 0022. |
| API, quyền và cookie | Đăng nhập bằng Argon2id, hai vai trò, cookie do Python cấp dùng ở Go, cookie Go thu hồi có hiệu lực ở Python, yêu cầu thiếu CSRF bị từ chối. Đã kiểm tra danh sách worker, user, jobs, nhóm tài khoản, metrics và nhật ký. |
| Mã hóa | Cài đặt Telegram giả lưu bằng Python đọc được ở Go và ngược lại. Test phân biệt owner/purpose, đúng thứ tự key và hạn chế quyền file khóa trên POSIX. |
| WebSocket | Handshake có cookie, hello đúng vai trò, nhận sự kiện thêm sau kết nối và lọc sự kiện admin khỏi operator. |
| Xác nhận nhóm | Quản trị viên có thể xác nhận, xác nhận lặp, thu hồi. Sửa danh sách vô hiệu bản cũ. Operator, thiếu CSRF và token xác nhận cũ bị từ chối. Kiểm tra lại đích ở nhánh giao việc/lệnh. |
| Dừng và chạy lại | Worker giả đã giữ lease, lấy việc cũ, dừng cụm, mở lượt mới. Job cũ bị từ chối khi gửi yêu cầu start muộn. Worker lấy và bắt đầu job mới thành công. |
| Sự cố database | Trên PostgreSQL thử riêng, tắt DB làm readiness trả 503, liveness vẫn 200. Mở lại DB giúp readiness trở lại 200. Thử trùng cổng, dừng tiến trình và mở lại thành công. |
| Frontend / Pages | TypeScript và Vite build thành công; 160 test, gồm 11 test riêng về proxy Cloudflare. |
| Bộ cài cũ | 23 pytest pass và 4 skip theo môi trường. Kết quả chỉ bao phủ các test đã chạy. |
| Kiểm tra thư viện | npm audit và govulncheck không báo lỗ hổng áp dụng ở lần chạy đã ghi. Phạm vi Go và npm chưa thay thế đánh giá tất cả dependency Python và runtime hệ điều hành. |
| Backup | pg_dump và pg_restore vào DB khác, đối chiếu số lượng đối tượng. Diễn tập riêng đã khôi phục khóa mã hóa, quyền nhận bài, cookie, worker và byte thực của media trên fixture Linux. [Chi tiết](GO_ROLLBACK.md) |

```sh
(cd backend-go && go vet ./... && go test -race ./...)
npm --prefix dashboard ci
npm --prefix dashboard run build
npm --prefix dashboard test -- --maxWorkers=2
python tools/migration/compat.py build/go/DEVYN-GO-LINUX-amd64
python tools/migration/lifecycle.py build/go/DEVYN-GO-LINUX-amd64
```

`compat.py` cần `prepare_compat.py`, các dependency Python, PostgreSQL và biến `TFCC_TEST_DATABASE_URL`. `lifecycle.py` dùng initdb, pg_ctl và một thư mục tạm độc lập. Chỉ chạy script lifecycle dưới user thường trên Linux. Có thể đặt `PG_BINDIR` để chọn bộ công cụ PostgreSQL. [Workflow theo commit](https://github.com/reapertalkative1-create/assssss/actions/workflows/backend-go.yml)

Chưa nghiệm thu worker Telegram bằng Go, tương thích của toàn bộ API ghi, nâng cấp từ một máy đang gửi, khôi phục cài đặt dịch vụ và quyền hệ thống từ máy người dùng, soak với worker thực, Windows 10/11, hoặc truy cập Pages/Tunnel của người dùng. Không có log lần cụm đứng ở máy người dùng để đối chiếu nguyên nhân với fixture.

Phép thử của gói Ubuntu giải nén vào thư mục tạm, đối chiếu checksum binary, chạy Alembic cùng FastAPI lấy từ ZIP và nhắm các kiểm thử phiên/worker vào binary đi kèm. Windows CI tải artifact Ubuntu build chéo, kiểm SHA-256 của ZIP và EXE rồi dùng chính EXE này để chạy bài thử Service Control Manager.

Đã kiểm tra đổi mật khẩu, tạo và khóa người dùng giả, phiên cũ sau khi đặt lại mật khẩu, và quyền tự sửa admin. Upload PNG từ Python đọc được bằng Go và ngược lại trên thư mục media chung. Đọc theo Range trả 206. Tệp vượt 20 MiB bị từ chối, dữ liệu cũ vẫn đọc được. Test CORS bao gồm origin và header được cấp phép cũng như bị từ chối.

Bài thử quản trị worker tạo worker giả, kiểm tra quyền admin và CSRF, đổi tên và tắt báo cáo tài nguyên. Hai runtime kiểm tra khóa hiện tại, khóa cũ trong thời gian cho phép, thu hồi tức thì và thu hồi lặp. Bài thử dùng các khóa ngẫu nhiên tạo trong DB thử.
