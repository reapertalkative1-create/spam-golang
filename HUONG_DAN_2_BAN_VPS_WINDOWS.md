# DEVYN — VPS 24/7 và Windows đầy đủ

Phiên bản **2026.11.22-dual-backend2**, database **0022**.

## 1. Hai bản độc lập

| Thành phần | Bản VPS của bạn | Bản Windows của bạn bạn |
|---|---|---|
| API | Ubuntu VPS | Máy Windows |
| PostgreSQL | Ubuntu VPS | Máy Windows |
| Telegram worker | Ubuntu VPS, systemd chạy tự động | Máy Windows, chạy cùng tool |
| Dashboard | Cloudflare Pages, PC/điện thoại | Cloudflare Pages, PC/điện thoại |
| Kết nối API | HTTPS tới VPS | HTTPS qua Cloudflare Tunnel |
| Khi tắt PC | VPS vẫn chạy | Backend trên Windows dừng |
| Docker | Không cần | Không cần |

**Windows full có cả API + PostgreSQL + worker**, khác gói worker-only lần trước. Hai bản có database, admin, worker và session riêng; không tự đồng bộ dữ liệu.

VPS: PC/điện thoại → Pages → API VPS → database + worker VPS.

Windows: PC/điện thoại ở mọi mạng → Pages → Cloudflare Tunnel → API + database + worker Windows.

Không mở PostgreSQL ra Internet. Windows không cần mở cổng router.

## 2. Tải về

- [VPS 24/7](https://github.com/reapertalkative1-create/assssss/releases/download/native-full-v2/devyn-vps-24h2.zip)
- [Windows đầy đủ](https://github.com/reapertalkative1-create/assssss/releases/download/native-full-v2/devyn-windows-full2.zip)
- [Trang phát hành và checksum](https://github.com/reapertalkative1-create/assssss/releases/tag/native-full-v2)
- [Mã dashboard](https://github.com/reapertalkative1-create/assssss/tree/main/dashboard)

Release chỉ được tạo sau khi kiểm thử Windows và Ubuntu của workflow Native full backends thành công. Gói devyn-windows-worker1.zip cũ không phải backend đầy đủ.

## 3. Dashboard trên PC và điện thoại

Tạo **hai Pages project** nếu dùng cả hai backend. Cùng repo/mã nguồn nhưng cấu hình API khác nhau:

| Pages project ví dụ | Biến API_ORIGIN |
|---|---|
| devyn-vps-cua-ban.pages.dev | https://api-vps.example.com |
| devyn-windows-cua-ban.pages.dev | https://api-pc.example.com |

Cloudflare → Workers & Pages → tạo **Pages** → kết nối GitHub → chọn repo reapertalkative1-create/assssss.

- Branch: main.
- Root directory: dashboard.
- Build command: npm run build.
- Output directory: dist.
- Build variable: NODE_VERSION=22.
- **Production runtime variable:** API_ORIGIN theo bảng, không thêm /api.

Sửa biến sau deployment thì **Redeploy**. Giữ public/_worker.js, _routes.json và _headers để proxy cookie/upload/WebSocket. Không thêm 404.html vì Pages tự xử lý route SPA.

Dùng cùng URL dashboard trên PC và điện thoại để điều khiển một backend. Có thể thêm shortcut bằng trình duyệt điện thoại. Không cần app Android/iOS.

Không đưa worker credential, Tunnel token, PostgreSQL password hay session lên Pages/GitHub. Pages chỉ cần URL API. Theo dõi hạn mức Pages Functions theo gói Cloudflare.

## 4. VPS chạy API + PostgreSQL + worker 24/7

### Chuẩn bị

Ubuntu **24.04 LTS x64**, SSH có sudo. Khởi điểm tham khảo cho vài SS: RAM 2 GB, theo dõi thêm CPU/RAM theo tác vụ.

Tạo DNS A api-vps.example.com → IPv4 VPS, DNS only lúc cấp chứng chỉ. Chỉ tạo AAAA khi IPv6 hoạt động. Mở 80/443 và giữ cổng SSH đang dùng; không mở 5432/8000.

### Cài đặt

Thay domain/email bằng giá trị của bạn:

~~~bash
sudo apt-get update
sudo apt-get install -y curl unzip
mkdir -p ~/devyn-vps-v2
cd ~/devyn-vps-v2
curl -fLO https://github.com/reapertalkative1-create/assssss/releases/download/native-full-v2/devyn-vps-24h2.zip
curl -fLO https://github.com/reapertalkative1-create/assssss/releases/download/native-full-v2/devyn-vps-24h2.zip.sha256
sha256sum -c devyn-vps-24h2.zip.sha256
unzip devyn-vps-24h2.zip -d source
cd source
sudo bash setup-vps.sh \
  --api-host api-vps.example.com \
  --dashboard-origin https://devyn-vps-cua-ban.pages.dev \
  --email you@example.com
~~~

Bộ cài cài cả API + PostgreSQL + package worker, Nginx/HTTPS và systemd. Không cần Docker, Redis hay Node.js trên VPS.

Tạo admin lần đầu:

~~~bash
sudo /opt/devyn/bin/devyn create-admin myadmin
~~~

Mật khẩu ít nhất 12 ký tự, không chứa username, ẩn khi nhập. Nếu đã chuyển database cũ có admin thì dùng tài khoản cũ.

### Kích hoạt worker VPS

1. Mở dashboard VPS và đăng nhập.
2. **Worker & máy chủ → Thêm worker → Linux**, tên ví dụ vps-main.
3. Sao chép credential hiển thị một lần.
4. Trong SSH chạy:

~~~bash
sudo /opt/devyn/venv/bin/python /opt/devyn/app/deploy/ubuntu/configure_worker.py
~~~

Dán credential Linux. Script lưu riêng /etc/devyn/worker.env, **khởi động worker ngay và bật tự chạy sau khi VPS reboot**.

~~~bash
sudo systemctl status devyn-api devyn-worker --no-pager
sudo systemctl is-enabled devyn-api devyn-worker
curl --fail https://api-vps.example.com/health/ready
sudo certbot renew --dry-run
~~~

Dashboard phải hiện worker **Online**. Nhập Telegram API/session, gán SS cho worker Linux và chạy cụm.

**Bạn có thể đóng SSH, tắt Windows, tắt trình duyệt: VPS vẫn chạy.** Sau reboot, chờ PostgreSQL/API khởi động và worker kết nối lại. Mất điện/mạng VPS vẫn làm tác vụ phải chờ máy hoạt động lại.

Dừng cụm bằng nút **Dừng** trên web. Quản lý toàn worker:

~~~bash
sudo systemctl stop devyn-worker
sudo systemctl start devyn-worker
sudo journalctl -u devyn-worker -n 100 --no-pager
sudo journalctl -u devyn-api -n 100 --no-pager
~~~

## 5. Windows đầy đủ và Cloudflare Tunnel

### Cài phần mềm cần thiết

Windows 10/11 **x64**, dùng một Windows user cố định. Không cần chạy các file .cmd bằng Administrator.

1. Cài **Python 3.12 64-bit** từ https://www.python.org/downloads/windows/. Chọn pip, Python Launcher và Add Python to PATH.
2. Cài **PostgreSQL 16 x64** từ https://www.postgresql.org/download/windows/ (installer EDB).
   - Giữ PostgreSQL Server và Command Line Tools.
   - Có thể bỏ pgAdmin/Stack Builder để nhẹ hơn.
   - Ghi nhớ mật khẩu user postgres.
   - Giữ port 5432 nếu chưa bị chiếm.
   - PostgreSQL chạy như Windows service. Không bật truy cập công khai cho cổng này.
3. Tải bản Windows đầy đủ, giải nén vào thư mục mới, ví dụ C:\DEVYN-Full. Không chạy từ trong ZIP.

DEVYN tự tạo Python runtime, cài API/worker và tải cloudflared từ release chính thức có kiểm tra SHA-256. Không phải cài Node.js/Docker. Tổng dung lượng sau cài lớn hơn ZIP vì phải có Python, PostgreSQL và cloudflared.

### Tạo Tunnel

Cần một domain bạn quản lý trên Cloudflare.

1. Cloudflare Zero Trust → **Networks → Connectors/Tunnels** → tạo Tunnel loại Cloudflared, ví dụ devyn-pc.
2. Lấy **Tunnel token** ở bước cài connector. Chỉ sao chép giá trị token, không chép cả lệnh cloudflared.
3. Thêm **Published application route / Public hostname**:
   - Hostname: api-pc.example.com.
   - Service type: HTTP.
   - Service URL: 127.0.0.1:8787.
4. Lưu route và DNS theo giao diện Cloudflare.

**run.cmd quản lý cloudflared**, nên không cài thêm cloudflared service bằng lệnh trong trang hướng dẫn Cloudflare trên cùng máy. Nếu đã có connector/service cũ, dừng/quản lý nó trước để tránh chạy trùng.

Cấu hình cơ bản không đặt màn hình Cloudflare Access đăng nhập bổ sung trước API, vì Pages proxy/worker cần gọi API trực tiếp. API vẫn có đăng nhập/phân quyền riêng. Lớp Access bổ sung cần service authentication tương ứng.

Tunnel cần outbound Internet, thường TCP/UDP 7844 theo yêu cầu Cloudflare. Không mở cổng inbound router.

### Chạy setup

Bấm **setup.cmd**, nhập:

- Dashboard: https://devyn-windows-cua-ban.pages.dev.
- Public API: https://api-pc.example.com.
- PostgreSQL port: 5432 hoặc port thực tế.
- Local API port: 8787, khớp route Tunnel.
- PostgreSQL admin user: postgres.
- Mật khẩu PostgreSQL admin.
- Tunnel token.

Mật khẩu/token được ẩn. Mật khẩu admin PostgreSQL chỉ dùng lúc tạo database/role, **không được lưu**. Database/role DEVYN có tên ngẫu nhiên riêng; không xóa database khác.

Bấm **create-admin.cmd**, tạo username/password admin lần đầu. Cập nhật giữ database/khóa và tài khoản cũ.

### Chạy tool

1. Bấm **run.cmd**: API và Tunnel khởi động.
2. Bấm **open-dashboard.cmd** hoặc mở URL Pages.
3. Đăng nhập bằng admin vừa tạo.
4. **Worker & máy chủ → Thêm worker → Windows**.
5. Sao chép credential, mở **configure-worker.cmd** và dán vào.
6. run.cmd tự nhận credential mới và bật worker. Xác nhận **Online** trên dashboard.
7. Nhập Telegram API/session, gán SS cho worker Windows và chạy cụm.

Điện thoại mở dashboard qua 4G/5G hay Wi-Fi khác đều được. Đóng trình duyệt không dừng backend.

**Giữ run.cmd mở, PC bật và không Sleep.** Ctrl+C dừng API/worker/Tunnel; PostgreSQL service vẫn chạy. Nếu API hoặc Tunnel thoát bất thường, launcher dừng các thành phần còn lại và báo lỗi; sửa lỗi rồi chạy lại. Worker thoát được thử khởi động lại sau khoảng nghỉ, vẫn giữ hạn chế Telegram.

### Các file và dữ liệu

| File | Chức năng |
|---|---|
| setup.cmd | Cài/nâng cấp API + worker, cấu hình DB/Tunnel |
| create-admin.cmd | Tạo admin bằng mật khẩu nhập ẩn |
| run.cmd | Chạy API + worker + Tunnel |
| configure-worker.cmd | Đổi worker credential, run đang mở tự nhận |
| configure-tunnel.cmd | Đổi token; khởi động lại run sau khi đổi |
| open-dashboard.cmd | Mở dashboard Pages |
| doctor.cmd | Kiểm tra API local/public và sự có mặt của cấu hình |

Trạng thái lưu tại **%LOCALAPPDATA%\DEVYN-Full**:

- api.json: database credential, khóa mã hóa.
- worker.json: worker credential.
- tunnel.token: Tunnel token.
- media: nội dung tải lên.
- logs: api.log, worker.log, tunnel.log.
- runtime: Python environment riêng.

Giữ riêng tư các file cấu hình. Database PostgreSQL nằm trong data directory của PostgreSQL service; sao chép LocalAppData **chưa đủ** để backup database.

Tự chạy sau đăng nhập: Win+R → shell:startup → tạo shortcut đến run.cmd. Đây là chạy **sau đăng nhập**, chưa phải Windows service trước đăng nhập. Không tạo lịch/shortcut trùng. Tắt Sleep nếu muốn giữ tool hoạt động.

## 6. Backup, cập nhật và chuyển bản cũ

### VPS

Dừng cụm trước, rồi:

~~~bash
sudo systemctl stop devyn-worker
sudo systemctl stop devyn-api
sudo /opt/devyn/bin/devyn backup
~~~

Backup ở /var/backups/devyn gồm database + config/media. Giữ khóa mã hóa cùng database để đọc lại session. Giải nén bản mới vào thư mục mới, chạy lại setup-vps.sh với domain cũ; kiểm tra API/worker Online trước khi bấm Chạy lại cụm.

VPS v1 đã cài có thể kích hoạt worker theo mục 4. Bản v2 đưa worker vào luồng cài mặc định và tự enable/restart sau cấu hình.

Chuyển Docker cũ lên VPS: xem mục 10 của HUONG_DAN_VPS_WINDOWS_CLOUDFLARE.md trong gói/repo. Không xóa Docker volume trước khi xác nhận chuyển thành công.

### Windows

Dừng cụm, Ctrl+C dừng run trước cập nhật. Backup database và toàn bộ %LOCALAPPDATA%\DEVYN-Full; cấu hình chứa bí mật, lưu riêng tư.

Đọc db_name trong api.json trên máy của bạn; không đăng nội dung file lên mạng. Trong Command Prompt, thay tên database, phiên bản và port thực tế:

~~~bat
"C:\Program Files\PostgreSQL\16\bin\pg_dump.exe" -h 127.0.0.1 -p 5432 -U postgres -Fc -f "%USERPROFILE%\devyn-backup.dump" TEN_DATABASE_CUA_BAN
~~~

Nhập mật khẩu PostgreSQL khi được hỏi. Dùng -f ghi binary, không dùng dấu > trong PowerShell 5. Kiểm tra dump bằng pg_restore -l.

Giải nén bản mới vào thư mục mới, chạy setup.cmd rồi run.cmd. Cùng Windows user thì cấu hình LocalAppData được giữ. Setup bị gián đoạn có thể chạy lại; không xóa api.json để chữa lỗi vì có thể mất khóa session.

Windows full v2 hỗ trợ cài mới. Chuyển database Docker cũ vào Windows full hoặc gộp dữ liệu cần quy trình riêng; không nhập đè tự động. Bản worker-only không có database API riêng để tự chuyển.

## 7. Lỗi thường gặp

| Hiện tượng | Kiểm tra |
|---|---|
| PostgreSQL setup failed: InvalidPasswordError | Sai password/user postgres; chạy lại setup, không xóa config |
| ConnectionRefusedError khi setup | PostgreSQL service chưa chạy hoặc sai port |
| InsufficientPrivilegeError | User setup chưa có quyền tạo role/database |
| API local chưa ready | logs/api.log, PostgreSQL service, migration |
| Tunnel 502 | Route HTTP 127.0.0.1:8787 phải khớp API đang chạy |
| Cloudflare 1033 / Tunnel Offline | run.cmd, token, Internet/outbound firewall |
| Pages api_not_configured | Production API_ORIGIN và redeploy |
| Đăng nhập/WebSocket lỗi | HTTPS, đúng origin Pages, giữ proxy _worker.js |
| Worker platform mismatch | VPS tạo Linux; Windows tạo Windows; đúng backend |
| SS không gửi | Gán worker, session, quyền nhóm, chờ Telegram; xem nhật ký |
| Tắt Windows làm tool dừng | Backend ở Windows; dùng VPS nếu cần độc lập PC |

Không thể vượt quyền Telegram bằng bản vá. Nhóm phải cho phép SS gửi; giữ FloodWait/khoảng nghỉ và các xử lý hạn chế đã có.

## 8. Kiểm chứng

Workflow Native full backends chạy trên GitHub-hosted Windows Server 2022 và Ubuntu, với PostgreSQL thật, migration, API, worker không có tài khoản Telegram, cookie bảo mật, CSRF và WebSocket. Windows runner dùng PostgreSQL 14; người dùng được khuyến nghị PostgreSQL 16. Ubuntu CI dùng PostgreSQL 16.

cloudflared được đối chiếu SHA-256 release chính thức. CI không dùng Tunnel token thật, không gửi Telegram và không deploy vào VPS/Cloudflare của bạn. Sau cài cần xác nhận domain/Tunnel, đăng nhập từ điện thoại và worker Online trên máy thật.
