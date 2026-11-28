# DEVYN — cài bằng một file, không sửa code

Bản **2026.11.24-background4** có cửa sổ nhập thông tin bằng tiếng Việt. Bạn chỉ giải nén, mở file cài, điền thông tin rồi bấm **CÀI ĐẶT TỰ ĐỘNG**.

## Chọn đúng gói

| Bạn muốn | Gói tải | File mở trên Windows |
|---|---|---|
| Máy Windows tự chạy API + PostgreSQL + worker | [Windows 1-click](https://github.com/reapertalkative1-create/assssss/releases/download/oneclick-v5/DEVYN_1CLICK_WINDOWS.zip) | **CAI_WINDOWS.cmd** |
| VPS Ubuntu chạy API + PostgreSQL + worker 24/7 | [VPS 1-click](https://github.com/reapertalkative1-create/assssss/releases/download/oneclick-v5/DEVYN_1CLICK_VPS.zip) | **CAI_VPS.cmd** |

Cả hai file được mở **trên PC Windows 10/11 x64**. File CÀI VPS sẽ kết nối SSH và cài lên VPS của bạn; không cần tự gõ lệnh SSH/Linux. VPS cần **Ubuntu 24.04 LTS**, đăng nhập SSH bằng mật khẩu và có quyền root/sudo.

Bộ cài tự tải phần mềm từ nguồn chính thức. Lần đầu có thể tải khoảng 500 MB và cần Internet ổn định. Giải nén hết ZIP trước khi mở; không chạy ngay bên trong cửa sổ ZIP. Chạy bằng Windows user bạn sẽ dùng tool, không chọn Run as administrator cho file CMD. Riêng bước cài Microsoft Visual C++ Runtime có thể hiện cửa sổ xin quyền của **Microsoft Corporation**: bấm **Yes** hoặc nhập tài khoản quản trị Windows. Các bước còn lại chạy bằng user thường.

## Bộ cài tự làm những gì?

- Tải/cài Python riêng cho DEVYN; không yêu cầu bạn cài Python trước.
- Windows: tải PostgreSQL riêng, tạo database và mật khẩu tự động; không yêu cầu bạn cài PostgreSQL, pgAdmin hay nhập mật khẩu database.
- VPS: cài PostgreSQL, Python, Nginx, HTTPS, API và worker.
- Cài thư viện API/worker, nâng schema database, giữ khóa và dữ liệu khi chạy lại.
- Tạo admin theo tên/mật khẩu bạn nhập; tự tạo worker và gắn credential vào máy.
- Windows: tải và chạy cloudflared, tạo bảng điều khiển **DEVYN** trên Desktop, khởi động backend chạy nền và tự chạy khi đăng nhập Windows.
- VPS: bật API/worker bằng systemd, tự chạy sau khi reboot VPS.
- Mở dashboard khi hoàn tất.

**Một lần mở file không có nghĩa là không cần nhập thông tin.** Địa chỉ dashboard, tên miền, Tunnel token hoặc SSH/password phải do chủ máy cung cấp. Bộ cài không tự tạo tài khoản Cloudflare/GitHub, mua tên miền, chọn gói trả phí hay bỏ qua đăng nhập của bạn.

Không gửi mật khẩu/token cho người khác hoặc đăng lên GitHub/chat. Nhập trực tiếp trong cửa sổ bộ cài. Các ô bí mật được che, mật khẩu SSH/admin không được lưu trong bộ cài; cấu hình vận hành của máy vẫn cần lưu khóa/database credential/Tunnel token ở thư mục riêng.

## 1. Chuẩn bị dashboard Cloudflare (chỉ cần làm một lần)

Bạn có thể dùng dashboard Pages đã tạo ở bản trước. Nếu chưa có:

1. Cloudflare → **Workers & Pages → Create → Pages → Connect to Git**.
2. Chọn repo **reapertalkative1-create/assssss**, branch **main**.
3. Nhập các giá trị sau, không cần sửa code:

| Ô cấu hình | Giá trị |
|---|---|
| Root directory | dashboard |
| Build command | npm run build |
| Build output directory | dist |
| Build variable | NODE_VERSION = 22 |
| Production runtime variable | API_ORIGIN = địa chỉ API HTTPS của bạn |

4. Deploy, lấy URL ví dụ **https://devyn-cua-ban.pages.dev**.
5. Nếu thêm/sửa API_ORIGIN sau deployment, bấm **Redeploy**.

Hai backend độc lập cần hai Pages project: một trỏ API VPS của bạn, một trỏ API Windows của bạn bạn. Điện thoại và PC mở cùng URL Pages để quản lý cùng backend.

## 2. Cài bản Windows

### Chuẩn bị Cloudflare Tunnel một lần

Bạn cần domain do mình quản lý trên Cloudflare.

1. Cloudflare Zero Trust → **Networks → Connectors/Tunnels** → tạo Tunnel loại Cloudflared.
2. Sao chép **giá trị Tunnel token** ở bước hướng dẫn cài connector. Không sao chép cả câu lệnh.
3. Thêm **Published application route / Public hostname**:
   - Hostname: ví dụ **api-pc.example.com**.
   - Service type: **HTTP**.
   - Service URL: **127.0.0.1:8787**.
4. Đặt API_ORIGIN của Pages thành **https://api-pc.example.com** rồi redeploy.

Không chạy thêm lệnh cài cloudflared service từ trang Cloudflare; DEVYN sẽ tự chạy Tunnel. Không đặt màn hình đăng nhập Cloudflare Access bổ sung trước API trong cấu hình cơ bản. API đã có đăng nhập/phân quyền của DEVYN.

### Bấm cài

1. Tải và giải nén gói Windows.
2. Bấm đúp **CAI_WINDOWS.cmd**. Cửa sổ đầu tải Python; chờ tới khi cửa sổ tiếng Việt xuất hiện.
3. Điền:
   - **Địa chỉ dashboard:** URL Pages thật của bạn.
   - **Tên miền API:** URL HTTPS của Tunnel.
   - **Tên admin:** tên bạn chọn để đăng nhập DEVYN.
   - **Mật khẩu admin và nhập lại:** ít nhất 12 ký tự, không chứa username.
   - **Tunnel token:** giá trị token vừa lấy.
4. Bấm **CÀI ĐẶT TỰ ĐỘNG**, giữ Internet và cửa sổ cài mở.
5. Khi báo xong, web tự mở. Đăng nhập admin, vào **Worker & máy chủ** để kiểm tra worker Windows Online.
6. Nhập Telegram API/session và gán SS cho worker tự tạo. Bộ cài không tự có tài khoản Telegram của bạn.

Lần sau bấm shortcut **DEVYN** trên Desktop để mở bảng điều khiển. Đóng CMD, trình duyệt hoặc bảng điều khiển không dừng backend. Bấm **Dừng backend** mới dừng API/worker/Tunnel và PostgreSQL riêng. Máy vẫn cần bật, có Internet và không Sleep. Mặc định tự chạy khi đăng nhập Windows; có thể tắt tùy chọn trong bảng điều khiển. Xem [hướng dẫn chạy nền và cập nhật bản cũ](HUONG_DAN_CHAY_NEN.md).

PostgreSQL riêng chỉ nghe **127.0.0.1**, tự chọn cổng riêng; không đổi PostgreSQL đang có trên máy. Dữ liệu nằm trong **%LOCALAPPDATA%\DEVYN-Full**, trong đó **pgdata** là database riêng. Không xóa thư mục này khi cập nhật. Python bộ cài nằm trong **%LOCALAPPDATA%\DEVYN-Installer**.

Bản v2 đã có database PostgreSQL hệ thống: bộ cài giữ cấu hình đó nếu đã cài hoàn tất, không tự chuyển sang PostgreSQL riêng. Dịch vụ database cũ cần đang chạy. Không xóa cấu hình cũ để ép cài mới.

## 3. Cài VPS từ Windows

### Chuẩn bị

- VPS Ubuntu **24.04 LTS**, IP, cổng SSH (thường 22), user/password từ nhà cung cấp; user có root/sudo.
- DNS A của tên miền API trỏ tới IP VPS; để **DNS only** lúc cấp chứng chỉ. Chỉ dùng AAAA nếu IPv6 hoạt động.
- Cho phép cổng **80 và 443** trong firewall nhà cung cấp/VPS; giữ cổng SSH đang dùng. Bộ cài không reset firewall hoặc mở database ra ngoài.
- Có URL Pages và API_ORIGIN trỏ đúng tên miền HTTPS của VPS.

### Bấm cài

1. Tải/giải nén gói VPS trên PC Windows.
2. Mở **CAI_VPS.cmd**.
3. Điền IP VPS, SSH port, SSH user/password; ô sudo để trống nếu giống SSH. Nếu dùng root thì không cần mật khẩu sudo.
4. Điền email để cấp HTTPS, URL dashboard, URL API, username/password admin muốn tạo.
5. Bấm **CÀI ĐẶT TỰ ĐỘNG**.
6. Lần kết nối SSH đầu tiên, bộ cài hiện fingerprint. Đối chiếu với bảng quản lý VPS rồi xác nhận đúng máy chủ. Nếu fingerprint đã lưu thay đổi, bộ cài từ chối kết nối để tránh nhầm máy.
7. Giữ cửa sổ mở đến khi báo hoàn tất. Nếu đã có DEVYN, nhập admin/password hiện tại; bộ cài không đổi mật khẩu cũ.
8. Dashboard tự mở; worker Linux được tạo và khởi động tự động. Nhập Telegram API/session và gán SS cho worker này.

**Sau khi xong, bạn tắt PC, đóng SSH/trình duyệt vẫn chạy trên VPS.** API và worker tự chạy sau reboot. Nếu VPS mất mạng/điện, tác vụ phải chờ VPS hoạt động lại.

Bộ cài hiện hỗ trợ SSH bằng mật khẩu. Nếu VPS chỉ cho đăng nhập SSH key, dùng hướng dẫn native v2 hoặc cấu hình tài khoản SSH phù hợp với nhà cung cấp; không bật root/password login toàn hệ thống chỉ để cài tool.

## 4. Chạy lại, sao lưu và lỗi

Trước cập nhật, bấm **Dừng** các cụm, bấm Dừng backend và chờ dừng worker và sao lưu database + khóa mã hóa. Cửa sổ cài có thể chạy lại sau lỗi tải mạng; giữ nguyên thư mục dữ liệu và nhập đúng admin/password cũ.

- VPS: bộ cài native tự tạo backup trước cập nhật; backup riêng ở /var/backups/devyn có cả khóa, không đưa lên GitHub.
- Windows mới dùng PostgreSQL riêng: bấm Dừng backend, chờ dừng hoàn toàn rồi sao chép toàn bộ %LOCALAPPDATA%\DEVYN-Full tới nơi lưu trữ riêng. Kiểm tra không còn postgres.exe của DEVYN đang chạy trước khi sao chép pgdata. Không chép nóng pgdata khi database đang chạy. Với database PostgreSQL hệ thống của bản v2, dùng pg_dump theo hướng dẫn v2.
- Không xóa api.json, worker.json, postgres-admin.json, pgdata hoặc encryption key để chữa lỗi.

| Lỗi | Cách xử lý |
|---|---|
| Token không hợp lệ | Chỉ dán token, không dán cả lệnh cloudflared |
| Chưa có dashboard/Tunnel | Làm mục Cloudflare một lần; bộ cài không tự truy cập tài khoản của bạn |
| Checksum/chữ ký không khớp | Dừng tải, thử lại từ link phát hành chính thức; không bỏ kiểm tra |
| PostgreSQL bị khởi tạo dở | Giữ pgdata và cấu hình; không xóa để thử lại khi đã có dữ liệu |
| Cổng API đang bị dùng | Dừng bản DEVYN/Docker cũ trên port 8787 rồi chạy lại |
| Mật khẩu admin hiện tại sai | Nhập tài khoản cũ; bộ cài không tự đặt lại mật khẩu |
| SSH lỗi / fingerprint đổi | Kiểm tra IP, cổng, quyền SSH và đối chiếu máy chủ ở nhà cung cấp |
| Cấp HTTPS thất bại | Kiểm tra DNS A/AAAA, DNS only và cổng 80/443 |
| Tunnel 502 hoặc 1033 | Tool Windows đang chạy, token/route đúng 127.0.0.1:8787 và Internet cho phép Tunnel |
| Worker chưa Online | Xem cửa sổ tool và logs; Telegram session vẫn cần bạn nhập/gán |

Đã cài bản v3/v4: dùng CAP_NHAT_WINDOWS.cmd theo HUONG_DAN_CAP_NHAT_V5.md để cập nhật mà không nhập lại token/database. Tải lại gói mới khi cần cập nhật. Bản này không tự mua dịch vụ hoặc thay đổi quyền tài khoản Cloudflare.
