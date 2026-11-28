# Dựng DEVYN GO để thử nghiệm

Nhánh `backend-golang` có binary Go cho Windows AMD64 và Ubuntu AMD64. API, worker và bộ cài v5 vẫn có nghiệp vụ Python. Thử trên database mới hoặc một bản sao cách ly. Bộ cài một lần bấm trên `main` là phiên bản hiện đang vận hành.

## Lấy chương trình

1. Mở [GitHub Actions](https://github.com/reapertalkative1-create/spam-golang/actions/workflows/backend-go.yml), chọn lần chạy thành công đúng commit của nhánh và tải artifact. GitHub có thể yêu cầu đăng nhập để tải.
2. Chọn ZIP có chữ STAGING cho đúng hệ điều hành. Kiểm tra SHA256SUMS ở ngoài ZIP rồi giải nén vào thư mục riêng. Trên Windows, chạy `Get-FileHash .\DEVYN-GO-WINDOWS.exe -Algorithm SHA256`. Trên Ubuntu, chạy `sha256sum -c SHA256SUMS` trong thư mục binary. Đối chiếu tệp checksum của cùng lần build.
3. Hai gói STAGING đã chứa dashboard build sẵn, migration và Python tương thích tại build/go-compat/app. Nếu dùng gói ZIP, bỏ qua lệnh prepare_compat.py và chỉ cài package API trong thư mục đã giải nén. Nếu build lại từ mã nguồn, tải source của đúng commit. Xem [hướng dẫn khôi phục](GO_ROLLBACK.md) trước khi dùng bản sao có dữ liệu.

## Chuẩn bị API tương thích

Dùng Python 3.12 hoặc 3.13, Git và PostgreSQL 16. Lệnh dưới đây chạy từ thư mục gốc của source. Tạo virtual environment riêng và kích hoạt. Trên Ubuntu có thể dùng `python3 -m venv .venv` và `source .venv/bin/activate`. Trên Windows dùng `py -3.12 -m venv .venv` và `.\.venv\Scripts\Activate.ps1`.

```sh
python tools/migration/prepare_compat.py
python -m pip install "./build/go-compat/app/apps/api"
```

Đặt `TFCC_DATABASE_URL` trong môi trường riêng của cả Go và Python. Với Python dùng dạng `postgresql+asyncpg://USER@HOST:PORT/DB_STAGING`. Go chấp nhận cả dạng này và `postgresql://`. Dùng cơ chế mật khẩu PostgreSQL của máy hoặc tệp cấu hình bảo vệ bằng ACL. Để Go xử lý media, đặt TFCC_MEDIA_DIR trên cả hai tiến trình tới cùng thư mục tuyệt đối của bản sao, cấp quyền đọc/ghi cho tài khoản dịch vụ. Với systemd, thêm ReadWritePaths cho thư mục đó vì unit dùng ProtectSystem=strict. Nếu dùng đường dẫn tương đối hoặc bỏ trống, FastAPI tiếp tục xử lý media. Giữ nguyên secret key, khóa Fernet và đường dẫn media **của bản sao** nếu cần đọc dữ liệu v5. Dừng worker kết nối Telegram trên bản sao khi diễn tập.

1. Trong `build/go-compat/app`, đặt `PYTHONPATH=apps/api` rồi chạy `python -m alembic upgrade head`. Khi phục hồi DB đã có dữ liệu phải kiểm tra revision là `0022`.
2. Từ thư mục gốc, trỏ trình khách psql tới đúng database staging rồi chạy `psql -X -v ON_ERROR_STOP=1 -f backend-go/migrations/001_target_review.sql`. Kiểm tra tên DB bằng `SELECT current_database();` trước bước này.
3. Từ `build/go-compat/app` khởi động `python -m uvicorn app.main:app --host 127.0.0.1 --port 8787`. Cấu hình `DEVYN_LEGACY_ORIGIN=http://127.0.0.1:8787` cho Go. Đặt `TFCC_ALLOWED_ORIGINS` bằng origin HTTPS chính xác của dashboard thử nghiệm trên cả hai tiến trình.
4. Khởi động Go trên cổng 8788. Mở `http://127.0.0.1:8788/health/ready`. Go trả 200 khi PostgreSQL và companion trả lời. Trang quản trị cần tài khoản trên DB staging.
5. Trên dashboard vào **Cụm làm việc → Danh sách nhóm**. Đọc từng trang, bỏ nhóm chưa đồng ý qua **Sửa**, rồi xác nhận lại danh sách đã lưu. Sau khi thành công mới bấm **Chạy**. Có thể mở lại danh sách để thu hồi.

## Windows

Trong PowerShell, `$env:DEVYN_LEGACY_ORIGIN='http://127.0.0.1:8787'` đặt biến cho tiến trình con của cửa sổ hiện tại. Chạy thử bằng `.\DEVYN-GO-WINDOWS.exe -listen 127.0.0.1:8788`. Để nghiệm thu chế độ nền, CI đăng ký dịch vụ `DEVYNGO` bằng Windows Service Control Manager, bấm Start/Stop hai lượt và truy vấn liveness. Xem [kịch bản Windows](https://github.com/reapertalkative1-create/spam-golang/blob/main/tools/migration/windows-service.ps1). Kịch bản dùng DB giả và tự dọn dịch vụ CI. Cấu hình dịch vụ staging với đường dẫn tuyệt đối có dấu ngoặc kép, thư mục chỉ quản trị viên được ghi, biến môi trường riêng của dịch vụ và tài khoản ít quyền. Biến trong PowerShell cá nhân không tự chuyển sang dịch vụ.

Dùng `Get-Service DEVYNGO`, `Start-Service DEVYNGO` và `Stop-Service DEVYNGO` để thao tác. Nhật ký sự kiện Service Control Manager cho biết lỗi khởi động dịch vụ. Chạy foreground để xem JSON chẩn đoán. Vòng đời của PostgreSQL, companion, worker và cloudflared hiện cần được quản lý riêng. Đóng terminal chỉ an toàn cho các thành phần đã đăng ký chạy nền.

## Ubuntu 24.04

File mẫu ở [devyn-go.service](../backend-go/deploy/devyn-go.service). Tạo user hệ thống `devyn`, đặt binary đã kiểm checksum ở `/opt/devyn-go/DEVYN-GO-LINUX-amd64`, cấp quyền thực thi, đặt cấu hình vào `/etc/devyn/go-staging.env` do root quản lý, quyền 0600. Cài unit vào `/etc/systemd/system/devyn-go.service`. Thực hiện trên máy staging:

```sh
sudo systemctl daemon-reload
sudo systemctl enable --now devyn-go
systemctl status devyn-go
journalctl -u devyn-go -n 50
sudo systemctl restart devyn-go
```

Đặt giới hạn dung lượng và thời gian lưu của journald theo ổ đĩa. Binary chỉ mở cổng loopback. Với Cloudflare, tạo Pages preview hoặc project thử riêng, dùng thư mục `dashboard`, lệnh `npm ci && npm run build`, đầu ra `dist`. Biến `API_ORIGIN` của Pages trỏ đến hostname HTTPS của **Tunnel staging**. Cổng local của Tunnel là 8788. Truy cập cùng URL Pages từ PC và điện thoại. Quy trình này chưa được chạy trên tài khoản Cloudflare thật của người dùng. Máy Windows cần luôn bật nếu đặt backend tại đó.

### Tạo quản trị viên trên database staging mới

Trong cùng môi trường Python và cùng DSN đã dùng khi chạy Alembic, chạy `python -m app.cli create-admin --help` để thấy các tùy chọn của bản tải. Dùng `python -m app.cli create-admin admin` rồi nhập mật khẩu ở lời nhắc ẩn. Khi khôi phục DB cũ thì đăng nhập bằng tài khoản có sẵn. Trong PowerShell, dùng `$env:PYTHONPATH='apps/api'` ở thư mục `build/go-compat/app`; trên Ubuntu dùng `export PYTHONPATH=apps/api`. Với các gói staging đã giải nén, thư mục `dashboard/dist` chứa sẵn web tĩnh và Pages proxy.
