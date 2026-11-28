# DEVYN — VPS Ubuntu + worker Windows + web Cloudflare Pages

Phiên bản: **2026.11.21-vps-windows-cloudflare1**, database `0022`.

## 1. Mô hình đã chuẩn bị

```text
Trình duyệt Windows/điện thoại
        │ HTTPS + WebSocket
        ▼
Cloudflare Pages (dashboard, mã nguồn trên GitHub)
        │ HTTPS /api/*, /health/*
        ▼
VPS Ubuntu: Nginx + FastAPI + PostgreSQL
        ▲
        │ HTTPS, worker chủ động kết nối ra ngoài
Windows: Python + Telegram worker ──► Telegram
```

- **VPS:** giữ database, tài khoản quản trị, session đã mã hóa, lịch/cụm và API. Không cần Docker, Redis hay Node.js.
- **Windows:** chỉ chạy worker bằng Python. Không cần Docker, PostgreSQL hay Node.js; không cần mở cổng/router Windows.
- **Cloudflare Pages:** giao diện web và proxy API. Database/session không được đưa lên GitHub hay lưu vào Pages.
- Đóng trình duyệt không dừng worker. **Tắt/ngủ Windows hoặc đóng worker sẽ dừng xử lý của các SS gán cho máy đó.** API trên VPS không thay thế worker Windows. Muốn chạy 24/7, giữ Windows hoạt động hoặc dùng worker Linux theo mục 9.
- Logic fix3 được giữ: mỗi SS đi hết danh sách nhóm theo thứ tự ngẫu nhiên không lặp trong vòng; hết vòng thì tiếp tục đến khi bấm **Dừng**. Các SS trong cùng cụm tránh gửi đồng thời vào nhóm đang bận. Lỗi từng tài khoản/nhóm được ghi lại và xử lý theo trạng thái; vẫn tôn trọng FloodWait, quyền gửi và khóa tài khoản. `admin_required` không thể khắc phục bằng việc bỏ kiểm tra quyền Telegram.

Đây là bộ mã và bộ cài. Việc tạo DNS, cài lên VPS thật và deploy trong tài khoản Cloudflare của bạn cần thực hiện theo các bước bên dưới.

## 2. Chuẩn bị

1. VPS **Ubuntu 24.04 LTS 64-bit**, tài khoản SSH có `sudo`. Gợi ý khởi điểm cho vài SS: 1–2 vCPU, RAM 2 GB; mức dùng thực tế phụ thuộc số SS, tác vụ và dữ liệu. Bộ cài cần Python 3.11+, Ubuntu 24.04 có Python 3.12. Ubuntu 22.04 mặc định Python 3.10 chưa phù hợp; nâng cấp hệ điều hành trước khi dùng bộ cài.
2. Một tên miền API, ví dụ `api.example.com`. Tạo DNS **A** trỏ đến IPv4 VPS; chỉ tạo AAAA nếu IPv6 hoạt động. Nên để **DNS only** cho tên miền API, đặc biệt lúc cấp HTTPS.
3. Cổng **80, 443 và cổng SSH đang dùng** được cho phép trong firewall của nhà cung cấp/VPS. Không mở 5432 hay 8000 ra Internet. Nếu bật UFW, cho phép cổng SSH của bạn trước; không sao chép lệnh reset firewall.
4. Tài khoản Cloudflare có quyền tạo **Pages** và kết nối repo GitHub `reapertalkative1-create/assssss`.
5. Windows 10/11 64-bit, Python **3.12 64-bit** từ https://www.python.org/downloads/windows/ (bản installer có pip). Chọn **Add python.exe to PATH** và Python Launcher khi cài.

Trong hướng dẫn, thay `api.example.com`, `YOUR_PROJECT.pages.dev`, `you@example.com`, `VPS_IP`, `ubuntu` bằng giá trị thật. URL API phải là gốc `https://api.example.com`, **không thêm `/api`**.

## 3. Đưa dashboard từ GitHub lên Cloudflare Pages

Mã nguồn dashboard nằm tại:
https://github.com/reapertalkative1-create/assssss/tree/main/dashboard

1. Vào Cloudflare → **Workers & Pages** → tạo **Pages** → **Connect to Git / Import an existing Git repository**. Chọn repo trên. Nếu Cloudflare hỏi quyền GitHub, cấp quyền đọc repo này.
2. Chọn branch production **main**. Đặt tên project, ví dụ `devyn-dashboard-cua-ban`.
3. Cấu hình build:

| Mục | Giá trị |
|---|---|
| Framework | Vite hoặc None |
| Root directory | `dashboard` |
| Build command | `npm run build` |
| Build output directory | `dist` |
| Node version (biến build) | `NODE_VERSION=22` |
| Runtime environment variable | `API_ORIGIN=https://api.example.com` |

4. Tạo deployment. Nếu màn hình tạo project chưa cho đặt biến runtime, vào **Settings → Variables and Secrets / Environment variables → Production** sau đó thêm `API_ORIGIN` và **Redeploy**. Không chỉ đặt biến này ở Preview. Đây là biến của Pages Function; không đổi tên thành `VITE_API_ORIGIN`.
5. Ghi lại URL production chính xác, ví dụ `https://devyn-dashboard-cua-ban.pages.dev`. Dùng URL đó cho bước cài VPS. Có thể deploy dashboard trước khi API sẵn sàng; lúc này đăng nhập sẽ báo API chưa kết nối.
6. Nếu dùng custom domain, thêm vào **Custom domains** của Pages, rồi cập nhật danh sách URL được phép trên VPS ở mục 6. Không dùng URL preview ngẫu nhiên để vận hành production.

`public/_worker.js` được Vite chép vào `dist/_worker.js`; đây là Pages **advanced mode**. File này chuyển tiếp cookie HttpOnly, CSRF, tải file và WebSocket. Pages tự dùng `index.html` cho route SPA khi không có `404.html`; không cần `_redirects`. `_routes.json` chỉ gọi Function cho `/api` và `/health`; tài nguyên tĩnh được Pages phục vụ trực tiếp. Không xóa các file này và không dùng GitHub Pages thay cho Cloudflare Pages.

API proxy sử dụng hạn mức **Pages Functions/Workers** của tài khoản Cloudflare; polling trên dashboard cũng tính request. Worker Windows kết nối trực tiếp API VPS nên không tiêu hao hạn mức Pages cho các lần polling của worker. Kiểm tra Usage khi vận hành lâu dài; các giới hạn/gói Cloudflare có thể thay đổi.

## 4. Cài API và database trên VPS

SSH vào VPS, tải và giải nén bản mới:

```bash
sudo apt-get update
sudo apt-get install -y curl unzip
mkdir -p ~/devyn-native
cd ~/devyn-native
curl -fL https://github.com/reapertalkative1-create/assssss/raw/refs/heads/main/devyn-vps-windows-cloudflare1.zip -o devyn.zip
curl -fL https://github.com/reapertalkative1-create/assssss/raw/refs/heads/main/devyn-vps-windows-cloudflare1.zip.sha256 -o devyn.zip.sha256
# File checksum ghi tên gốc; đổi tên archive trước khi kiểm tra.
mv devyn.zip devyn-vps-windows-cloudflare1.zip
sha256sum -c devyn.zip.sha256
unzip devyn-vps-windows-cloudflare1.zip -d source
cd source
sudo bash deploy/ubuntu/install.sh \
  --api-host api.example.com \
  --dashboard-origin https://YOUR_PROJECT.pages.dev \
  --email you@example.com
```

Bộ cài tạo user dịch vụ `devyn`, database `devyn`, role `devyn_app`, tự sinh mật khẩu DB/khóa mã hóa, chạy migration, cài systemd/Nginx và cấp chứng chỉ Let's Encrypt. Hãy đọc/kiểm tra script trước khi chạy quyền `sudo`. Certbot cần DNS trỏ đúng VPS và cổng 80 truy cập được. Nếu cấp chứng chỉ lỗi, sửa DNS/firewall rồi chạy lại cùng lệnh.

Các vị trí:

| Dữ liệu | Đường dẫn |
|---|---|
| Mã API/migrations | `/opt/devyn/app` |
| Python runtime | `/opt/devyn/venv` |
| Cấu hình và khóa bí mật | `/etc/devyn/api.env` (root, mode 600) |
| Ảnh/file đã tải lên | `/var/lib/devyn/media` |
| Bản sao lưu | `/var/backups/devyn` |
| Dịch vụ | `devyn-api.service` |

API chỉ nghe `127.0.0.1:8000`, Nginx nhận HTTPS. Chạy **một** process API vì scheduler chạy trong process; không tăng `--workers` tùy ý. PostgreSQL cài native dùng truy cập nội bộ, không sửa `listen_addresses` thành `*`.

Kiểm tra:

```bash
sudo systemctl status devyn-api --no-pager
curl --fail https://api.example.com/health/ready
sudo certbot renew --dry-run
```

Tạo tài khoản quản trị nếu đây là cài mới:

```bash
sudo /opt/devyn/bin/devyn create-admin myadmin
```

Nhập mật khẩu ít nhất 12 ký tự, không chứa tên đăng nhập. Mật khẩu được ẩn khi gõ. Không có user/password mặc định. Nếu chuyển dữ liệu bản cũ, làm **mục 10** trước và dùng tài khoản cũ thay vì tạo trùng.

## 5. Kết nối worker Windows

1. Mở dashboard Cloudflare, đăng nhập tài khoản quản trị.
2. Vào **Worker & máy chủ → Thêm worker**. Đặt tên, ví dụ `windows-home`. Chọn hệ điều hành **Windows**, rồi tạo.
3. Sao chép credential hiển thị một lần. **Không đưa credential lên GitHub, không dán vào Pages và không gửi công khai.**
4. Tải bản Windows gọn:
   https://github.com/reapertalkative1-create/assssss/raw/refs/heads/main/devyn-windows-worker1.zip
5. Giải nén, ví dụ `C:\DEVYN`. Không chạy trực tiếp trong cửa sổ ZIP.
6. Bấm `setup.cmd`. Lần đầu cần Internet để tạo Python runtime và cài thư viện worker. Nhập:
   - API VPS: `https://api.example.com`
   - Dashboard: `https://YOUR_PROJECT.pages.dev`
   - Credential vừa tạo. Dán bằng chuột phải hoặc Ctrl+V; credential không hiện ký tự khi nhập.
7. Bấm `run.cmd`, giữ cửa sổ này chạy. Dashboard phải hiện worker **Online**. Chỉ mở một `run.cmd` trên cùng Windows user; launcher chặn mở trùng.
8. Vào **Cài đặt**, nhập Telegram API ID/API Hash hợp lệ nếu ứng dụng yêu cầu; nhập/gán tài khoản Telegram cho worker Windows. SS đã gán worker cũ phải đổi gán sang worker mới.
9. Vào cụm làm việc, kiểm tra danh sách SS/nhóm/bài, rồi bấm **Chạy**. Bấm **Dừng** trên web để dừng cụm; Ctrl+C trong cửa sổ worker để dừng toàn worker.

Các nút/file:

| File | Công dụng |
|---|---|
| `setup.cmd` | Cài mới/nâng cấp worker; dừng `run.cmd` trước |
| `configure-worker.cmd` | Đổi API, dashboard hoặc credential; khởi động lại worker sau khi đổi |
| `run.cmd` | Chạy worker |
| `doctor.cmd` | Kiểm tra cấu hình và HTTPS/database readiness; không kiểm chứng credential đã được API chấp nhận |
| `open-dashboard.cmd` | Mở web trong trình duyệt mặc định |

Runtime và cấu hình nằm ở `%LOCALAPPDATA%\DEVYN`. `worker.json` có credential; giữ riêng tư, không chép vào repo. Không cần chạy các `.cmd` bằng Administrator. Nếu chuyển sang user Windows khác, hãy cài/cấu hình dưới user đó. Windows phải tắt Sleep trong lúc muốn chạy liên tục; màn hình có thể tắt bình thường.

Tự mở worker khi đăng nhập Windows: nhấn Win+R → `shell:startup` → tạo shortcut đến `C:\DEVYN\run.cmd`. Cách này chỉ chạy **sau khi đăng nhập**, không phải dịch vụ Windows chạy trước đăng nhập. Không tạo thêm lịch tự chạy nếu đã dùng Startup.

## 6. Đổi tên miền dashboard/API

Cho phép cả Pages domain và custom domain trên API:

```bash
sudo /opt/devyn/bin/devyn set-dashboard \
  https://YOUR_PROJECT.pages.dev \
  https://dashboard.example.com
```

Lệnh thay thế toàn bộ danh sách origin hiện tại và khởi động lại API. Không dùng `*`. WebSocket cần origin này khớp chính xác với trang đang mở.

Nếu API đổi tên miền, phải cấu hình DNS/HTTPS/Nginx cho tên mới, đổi `API_ORIGIN` trong Pages rồi redeploy, và chạy `configure-worker.cmd` trên Windows. Bộ cài không tự đổi hostname của một VPS đã cài để tránh làm hỏng site/certificate hiện có.

## 7. Cập nhật và sao lưu

Trước khi cập nhật API: bấm **Dừng** các cụm, Ctrl+C dừng worker Windows/Linux đang xử lý, rồi:

```bash
sudo systemctl stop devyn-api
sudo /opt/devyn/bin/devyn backup
```

Sao lưu gồm `database.dump` và `config-media.tar.gz`; file tar chứa khóa bí mật, **không đưa lên GitHub**. Sao chép cả thư mục backup tới nơi lưu trữ riêng. Thiếu khóa mã hóa thì không thể đọc lại session cũ.

Giải nén bản mới vào **thư mục mới**, chạy lại `install.sh` với hostname/Pages URL cũ. Bộ cài giữ database và khóa, tự backup trước cập nhật và chạy migration. Nếu lỗi, API có thể đang dừng; xem log, sửa lỗi rồi chạy lại. Không tự quay về bản cũ có schema không tương thích; khôi phục đồng bộ code, database, khóa và media từ backup khi cần rollback.

Worker Windows: dừng `run.cmd`, giải nén bản worker mới, chạy `setup.cmd` rồi `run.cmd`. Cấu hình ở LocalAppData được giữ lại. Dashboard: commit mới trong `dashboard/` được Pages build/deploy qua Git; thay biến runtime cần redeploy.

Lệnh quản trị:

```bash
sudo journalctl -u devyn-api -n 100 --no-pager
sudo systemctl restart devyn-api
sudo /opt/devyn/bin/devyn verify-keys
sudo nginx -t
```

Không chia sẻ file env, token hoặc log có dữ liệu riêng tư. Khi đổi credential trên dashboard, phải cập nhật worker tương ứng.

## 8. Lỗi thường gặp

| Hiện tượng | Kiểm tra |
|---|---|
| Trang trắng/route refresh 404 | Root `dashboard`, output `dist`, `index.html` có trong build và không thêm `404.html`; xem build log |
| `api_not_configured` | `API_ORIGIN` ở môi trường Production; HTTPS gốc, không có `/api`; redeploy |
| `api_unreachable` / 502 | API/domain/TLS, `systemctl status devyn-api`, Nginx, firewall, `curl .../health/ready` |
| API readiness 503 | PostgreSQL có chạy không, migration thành công chưa, xem journal |
| Login thành công nhưng web quay về login | Truy cập dashboard bằng HTTPS; kiểm tra proxy `_worker.js` và cookie; không đổi SameSite/Secure để chữa tạm |
| Nhật ký trực tiếp không cập nhật / WebSocket 1008 | `set-dashboard` có đúng origin đang mở; Nginx có cấu hình Upgrade; dùng production URL |
| Worker Offline | Windows đang ngủ/tắt, `run.cmd` đã đóng, URL/credential sai; xem cửa sổ worker |
| `platform mismatch` | Worker được tạo là Linux nhưng đang chạy Windows (hoặc ngược lại); tạo worker đúng platform rồi gán lại SS |
| `unauthorized` | Credential sai/thu hồi; xoay credential và chạy configure lại |
| `admin_required` / thiếu quyền gửi | Kiểm tra quyền thành viên/nhóm/nguồn; cấp quyền cần thiết hoặc bỏ nhóm không gửi được. Không có bản vá vượt quyền Telegram |
| `FloodWait` | Chờ thời gian Telegram yêu cầu, giữ khoảng nghỉ; không xoay tài khoản để vượt giới hạn |
| SS không làm gì | Worker Online, SS gán đúng worker, session đăng nhập hợp lệ, cụm chưa Dừng; xem lỗi cụ thể ở nhật ký |

Hiện Nginx ghi IP của kết nối proxy Cloudflare cho request từ web; nhiều người dùng có thể chung IP trong audit/rate limit. Đây không ảnh hưởng credential worker trực tiếp. Không tự tin cậy `X-Forwarded-For` do client gửi để sửa vấn đề này.

## 9. Tùy chọn: worker chạy trên VPS để Windows có thể tắt

Chỉ làm nếu bạn muốn VPS xử lý Telegram. Trong dashboard tạo **worker Linux** riêng; không dùng credential Windows. Dừng worker đang giữ các SS trước khi đổi gán.

```bash
sudo /opt/devyn/venv/bin/pip install /opt/devyn/app/workers/telegram-worker
sudo /opt/devyn/venv/bin/python /opt/devyn/app/deploy/ubuntu/configure_worker.py
sudo systemctl enable --now devyn-worker
sudo systemctl status devyn-worker --no-pager
```

Script hỏi credential ẩn, lưu `/etc/devyn/worker.env` root-only và cài dịch vụ systemd; dùng API loopback trên cùng VPS. Sau đó gán SS sang worker Linux trong dashboard. Không gán một SS chạy ở hai nơi cùng lúc. Dừng bằng `sudo systemctl stop devyn-worker`, xem log bằng `sudo journalctl -u devyn-worker -n 80 --no-pager`.

Khi cập nhật bản mới và có dùng worker Linux: dừng `devyn-worker` trước bộ cài, cài lại package worker từ đường dẫn trên rồi `sudo systemctl start devyn-worker`. VPS cần thêm RAM/CPU tương ứng số SS.

## 10. Chuyển dữ liệu từ bản Docker cũ (tùy chọn)

**Chỉ dùng quy trình này để chuyển vào VPS mới, chưa có dữ liệu cần giữ.** Restore thay thế database VPS. Nếu VPS đã có dữ liệu riêng, không nhập chồng; cần kế hoạch gộp dữ liệu riêng. Giữ nguyên bản cũ/backup để có thể quay lại.

Trong dashboard cũ, bấm Dừng các cụm. Ở PowerShell, chuyển vào **thư mục bản Docker cũ** (có `.env.docker`), rồi:

```powershell
docker compose --env-file .env.docker --profile telegram stop worker api
docker compose --env-file .env.docker exec -T db pg_dump -U tfcc -d tfcc -Fc -f /tmp/devyn-move.dump
docker compose --env-file .env.docker cp db:/tmp/devyn-move.dump ./devyn-move.dump
docker compose --env-file .env.docker cp api:/app/data/media ./devyn-media
```

Dùng `docker compose cp` cho file dump nhị phân; không dùng `>` trong Windows PowerShell 5 để xuất binary. Không chạy `docker compose down -v`. Nếu bản cũ dùng cấu hình database khác, thay user/database theo cấu hình thật.

Chuyển `devyn-move.dump`, `.env.docker` và thư mục `devyn-media` qua SCP/SFTP tới thư mục riêng trên VPS; không commit chúng. Ví dụ:

```powershell
ssh ubuntu@VPS_IP "mkdir -m 700 -p ~/devyn-import"
scp devyn-move.dump .env.docker ubuntu@VPS_IP:~/devyn-import/
scp -r devyn-media ubuntu@VPS_IP:~/devyn-import/
```

Trên VPS **mới**, sau khi đã chạy bộ cài:

```bash
sudo systemctl stop devyn-api
sudo /opt/devyn/bin/devyn backup
sudo /opt/devyn/bin/devyn import-keys ~/devyn-import/.env.docker
# Copy dump vào chỗ postgres đọc được, không mở quyền file env.
sudo install -o postgres -g postgres -m 600 ~/devyn-import/devyn-move.dump /var/lib/postgresql/devyn-move.dump
# LỆNH SAU THAY THẾ các bảng trong database VPS mới:
sudo -u postgres pg_restore --exit-on-error --clean --if-exists --no-owner --no-privileges \
  --role=devyn_app -d devyn /var/lib/postgresql/devyn-move.dump
sudo cp -a ~/devyn-import/devyn-media/. /var/lib/devyn/media/
sudo chown -R devyn:devyn /var/lib/devyn/media
sudo /opt/devyn/bin/devyn migrate
sudo /opt/devyn/bin/devyn verify-keys
sudo systemctl start devyn-api
```

Chỉ tiếp tục nếu restore/migration/verify-keys thành công; nếu có `sessions_failed` hoặc lỗi giải mã, giữ API dừng và kiểm tra đúng khóa cũ. File `.env.docker` phải chứa `TFCC_SECRET_KEY` và `TFCC_SESSION_ENCRYPTION_KEY`; cách dùng key-file riêng cần nhập đúng khóa đang dùng trước khi restore. `import-keys` chỉ nhập hai khóa đó, không mang theo database URL/cookie không an toàn từ bản Docker cũ.

Mở dashboard mới bằng tài khoản cũ, tạo worker Windows/Linux đúng platform, gán lại SS, kiểm tra Online và chạy thử một cụm. Không chạy đồng thời hệ thống cũ và mới trên cùng session. Sau khi xác nhận chuyển thành công, lưu backup an toàn rồi xóa các file nhập tạm khỏi hai máy theo nhu cầu.

## 11. Kiểm thử của bản phát hành

Đã qua **157 bài kiểm tra web/proxy**, **46 bài kiểm tra Python chọn lọc**, build production và build wheel cho API/worker. Runtime Cloudflare Wrangler cục bộ đã kết nối với FastAPI/SQLite thật: readiness, route SPA, đăng nhập, cookie Secure/HttpOnly, CSRF, WebSocket hello và đăng xuất đều qua. Kiểm thử Python gồm launcher/config native và hồi quy vòng gửi; PostgreSQL integration không chạy trong môi trường này. Không thay thế việc thử thật trên VPS/Windows của bạn: môi trường phát triển hiện không có Windows, PostgreSQL hệ thống hay tài khoản Cloudflare của bạn. Không có tin nhắn Telegram thật được gửi trong quá trình kiểm thử.
