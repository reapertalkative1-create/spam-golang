# Bắt đầu lại với DEVYN GO

Mở bộ cài trên **PC Windows 10/11 64-bit có Internet**. Nếu muốn treo 24/7 và tắt PC, chọn **Cài lên VPS Ubuntu**. Nếu chạy trên Windows, PC đó cần bật và tránh Sleep. Chọn **một máy** làm nơi chạy backend, worker và Tunnel cho cùng một địa chỉ web. [Tải Cai-DEVYN-GO.exe](https://github.com/reapertalkative1-create/spam-golang/releases/download/devyn-go-preview-4c32232/Cai-DEVYN-GO.exe)

## 1. Tắt bản đang chạy

Nếu đây là lần đầu dùng DEVYN trên máy, chuyển thẳng đến bước 2. Nếu dashboard cũ còn mở được, vào **Cụm làm việc**, bấm **Dừng** ở các cụm đang chạy và chờ công việc đang xử lý kết thúc.

**Trên Windows**

1. Mở biểu tượng **DEVYN GO** trên Desktop. Với bản cũ có tên **DEVYN**, mở bảng điều khiển mang tên đó.
2. Bỏ chọn **Tự chạy khi đăng nhập Windows**, đợi nút hoạt động trở lại, rồi bấm **Dừng backend**. Chờ dòng **Backend đã dừng**. Nút **×** chỉ đóng bảng điều khiển.
3. Nếu trước đây có cửa sổ CMD ghi *Ctrl+C để dừng API, worker và Tunnel*, chọn cửa sổ đó, nhấn **Ctrl+C** rồi chờ dừng xong.
4. Nếu từng tự cài **cloudflared** thành dịch vụ Windows riêng cho DEVYN, nhấn **Windows + R**, nhập `services.msc`, mở dịch vụ **Cloudflared**, chọn **Stop** và đổi **Startup type** thành **Manual**. Chỉ làm bước này nếu đã xác định dịch vụ dành riêng cho bản DEVYN cũ. Tunnel do bộ cài DEVYN GO quản lý sẽ dừng cùng backend.

**Trên VPS đã cài DEVYN GO**

Mở **Console** của VPS từ trang nhà cung cấp. Với bản GO cài qua file EXE, chạy các lệnh sau để dừng ứng dụng và tắt tự khởi động. Lệnh thứ hai hiển thị trạng thái từng dịch vụ. Sau khi dừng, kết quả mong đợi là `inactive`.

```sh
sudo systemctl disable --now devyn-go-preview-worker devyn-go-preview-tunnel devyn-go-preview-api devyn-go-preview-companion
systemctl is-active devyn-go-preview-worker devyn-go-preview-tunnel devyn-go-preview-api devyn-go-preview-companion
```

Với bản cũ có dịch vụ `devyn-worker` và `devyn-api`, kiểm tra bằng `systemctl list-unit-files 'devyn*'` rồi dừng đúng hai dịch vụ đó bằng `sudo systemctl disable --now devyn-worker devyn-api`. PostgreSQL có thể đang phục vụ ứng dụng khác. Chỉ dừng các dịch vụ DEVYN của bạn. Nếu từng cài riêng `cloudflared.service` dành riêng cho DEVYN cũ, có thể dừng nó bằng `sudo systemctl disable --now cloudflared.service`.

## 2. Chọn dữ liệu cho lần cài này

- **Muốn dùng lại tài khoản và dữ liệu cũ trên Windows.** giữ thư mục dữ liệu, mở bảng điều khiển **DEVYN GO** và bấm **Chạy nền**. Nếu lần cài trước bị gián đoạn, mở file EXE mới và dùng lại mật khẩu dashboard lần đầu. Nếu chỉ cần thay Tunnel, tiếp tục đến bước 4.
- **Muốn cài Windows với dữ liệu trống.** sau khi đã dừng toàn bộ DEVYN, đóng bảng điều khiển và bộ cài. Nhấn **Windows + R**, nhập `%LOCALAPPDATA%`. Nếu có thư mục **DEVYN-GO-ThuNghiem**, đổi tên nó thành **DEVYN-GO-ThuNghiem-ban-cu** hoặc một tên chưa dùng. Giữ riêng thư mục này vì có database, phiên đăng nhập và khóa mã hóa. Khi mở lại EXE, bộ cài sẽ cho đặt mật khẩu mới. Nếu Windows báo thư mục đang được sử dụng, quay lại bước 1.
- **Muốn cài VPS với dữ liệu trống.** dùng VPS Ubuntu 24.04 x64 mới. Trên VPS đã có bản GO, bộ cài nhận diện bản hiện có. Chạy lại EXE trên VPS đó sẽ kiểm tra dịch vụ hiện có. Nếu muốn dùng lại dữ liệu và chỉ đổi Tunnel trên VPS đang dùng, xem bước 5.

## 3. Cài và thử ngay trên Windows

Nếu chọn chạy trên VPS, **bỏ qua bước 3**, tạo Tunnel ở bước 4 rồi chọn VPS ở bước 5.

1. Mở **Cai-DEVYN-GO.exe** rồi chọn **Cài trên máy Windows này**. Nếu Windows hỏi quyền cài Microsoft Visual C++ Runtime, kiểm tra nhà phát hành Microsoft rồi xác nhận.
2. Đặt và nhập lại mật khẩu dashboard dài 12–128 ký tự, gồm ít nhất 5 ký tự khác nhau và tránh chữ `admin`. Bỏ chọn **Dùng cả trên điện thoại qua Cloudflare**, sau đó bấm **Cài đặt**.
3. Trên chính PC vừa cài, mở **http://localhost:8788**. Đăng nhập bằng **admin** và mật khẩu vừa đặt. Vào **Worker & máy chủ** và kiểm tra worker hiển thị **Online**. Nếu chỉ dùng trên PC, có thể chuyển thẳng đến bước 6.

## 4. Tạo lại Cloudflare Tunnel cho điện thoại

Bạn cần tài khoản Cloudflare quản lý DNS của tên miền định dùng. Dashboard đã đi kèm bộ cài và có thể mở trực tiếp qua Tunnel. Nếu trước đây bạn dùng trang Pages có đuôi `.pages.dev`, lần cài này có thể dùng ngay địa chỉ HTTPS của Tunnel bên dưới.

1. Mở **Networking → Tunnels** trong Cloudflare, chọn tạo Tunnel mới, chọn **Cloudflared** nếu giao diện hỏi loại, đặt tên dễ nhận biết như **devyn-vps** hoặc **devyn-pc**. Trong giao diện Zero Trust cũ, đường dẫn là **Networks → Connectors → Cloudflare Tunnels**. [Mở danh sách Tunnel](https://dash.cloudflare.com/?to=/:account/tunnels)
2. Đến màn hình cài connector. Sao chép **Tunnel token**. Nếu Cloudflare chỉ hiện câu lệnh kết thúc bằng `service install MÃ_DÀI` hoặc `--token MÃ_DÀI`, lấy riêng chuỗi mã dài. DEVYN sẽ tự cài và chạy connector trên máy đã chọn. Dán token trực tiếp vào bộ cài ở bước 5 và giữ mã này riêng tư. Trước bước 5, Tunnel mới có thể hiện **Inactive**.
3. Trong Tunnel mới, mở **Routes → Add route → Published application**. Ở giao diện cũ, mục này có thể tên **Published application routes** hoặc **Public Hostnames**.
4. Chọn tên miền của bạn trong **Domain**. Muốn dùng chính tên miền đã chọn thì để trống **Subdomain** và **Path**. Chọn **Type = HTTP**, nhập **URL = 127.0.0.1:8788**, rồi lưu. Ví dụ, nếu **Domain** là `example.com` và **Subdomain** để trống, địa chỉ điền vào DEVYN là `https://example.com`. [Hướng dẫn chính thức của Cloudflare](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/get-started/create-remote-tunnel/)
5. **Nếu Cloudflare báo hostname đã tồn tại.** kiểm tra **Routes** của Tunnel cũ và vào **DNS → Records** tìm đúng tên miền đó. Nếu đây là địa chỉ dành riêng cho DEVYN cũ, ghi lại đích hiện tại, gỡ route cũ và kiểm tra lại DNS. Nếu bản ghi cũ trỏ tới Tunnel cũ vẫn còn, chỉ gỡ bản ghi đó rồi lưu route mới. Nếu tên miền đang phục vụ website khác hoặc bạn chưa rõ bản ghi nào thuộc DEVYN, chọn một subdomain chưa dùng để thử. Chỉ dọn Tunnel cũ khi địa chỉ mới đã hoạt động và bạn đã kiểm tra các route khác trên Tunnel đó.

## 5. Nối DEVYN với Tunnel

| Trường trong bộ cài | Bạn điền gì |
|---|---|
| **Địa chỉ web HTTPS** | Địa chỉ công khai của route vừa tạo, bắt đầu bằng `https://` |
| **Mã Cloudflare Tunnel** | Chuỗi token của chính Tunnel vừa tạo |

**Nếu chạy trên Windows.** mở lại EXE trên PC đã cài, chọn **Cài trên máy Windows này**, bật **Dùng cả trên điện thoại qua Cloudflare**, điền hai ô trên rồi bấm **Kết nối**. Khi đổi địa chỉ, dịch vụ có thể khởi động lại trong giây lát.

**Nếu cài lên VPS mới.** mở EXE trên PC, chọn **Cài lên VPS Ubuntu**. Điền IP, cổng SSH, tài khoản và mật khẩu VPS có quyền sudo hoặc root. Đặt mật khẩu dashboard, nhập địa chỉ HTTPS và token rồi bấm **Cài đặt**. Đối chiếu mã nhận dạng SSH với nhà cung cấp VPS khi được hỏi. Sau khi cài xong, VPS tiếp tục chạy khi bạn tắt PC.

**Nếu đã cài GO trên VPS và muốn giữ dữ liệu.** với bản đã có dịch vụ `devyn-go-preview-tunnel`, mở Console của VPS. Chạy `sudoedit /etc/devyn-go-preview/tunnel.env`, thay giá trị sau `TUNNEL_TOKEN=` bằng token mới và lưu. Nếu đổi cả địa chỉ web, mở `sudoedit /etc/devyn-go-preview/api.env` và chỉ đổi giá trị `TFCC_ALLOWED_ORIGINS` thành địa chỉ HTTPS mới. Giữ nguyên các khóa và thông tin database. Nếu trình soạn thảo là nano, nhấn **Ctrl+O**, **Enter**, **Ctrl+X** để lưu và thoát. Sau đó bật lại các dịch vụ và nạp cấu hình vừa sửa.

```sh
sudo systemctl enable --now devyn-go-preview-companion devyn-go-preview-api devyn-go-preview-worker devyn-go-preview-tunnel
sudo systemctl restart devyn-go-preview-companion devyn-go-preview-api devyn-go-preview-tunnel
```

## 6. Kiểm tra và sử dụng lần đầu

1. Trong Cloudflare, mở Tunnel và kiểm tra trạng thái **Healthy**. Tắt Wi-Fi trên điện thoại, dùng 4G/5G và mở **địa chỉ HTTPS đã khai báo ở bước 4**. Đăng nhập bằng cùng tài khoản **admin**.
2. Trên dashboard, mở **Worker & máy chủ** và kiểm tra **Online**. Vào **Tài khoản Telegram → Thêm tài khoản** để kết nối tài khoản của bạn và gán cho worker đang Online.
3. Trong **Cụm làm việc**, chọn cụm cần dùng. Mở **Danh sách nhóm**, kiểm tra và xác nhận các nhóm đã đồng ý nhận bài. Thử với một nhóm của bạn, kiểm tra **Nhật ký trực tiếp**, rồi bấm **Dừng** để kết thúc lần thử.
4. Để tắt toàn bộ DEVYN, làm lại bước 1. Để mở lại trên Windows, bấm **Chạy nền** trong bảng điều khiển và chọn **Tự chạy khi đăng nhập Windows** nếu muốn. Trên VPS, dùng lệnh `enable --now` ở bước 5.

| Hiện tượng | Kiểm tra đầu tiên |
|---|---|
| Bộ cài Windows báo lỗi | Bấm **Sao chép lỗi** để lấy tên bước bị dừng. |
| Mở được trên PC nhưng điện thoại báo lỗi 1033 | Kiểm tra Tunnel có **Healthy**, máy chạy backend đang bật và token thuộc đúng Tunnel. |
| Tunnel Healthy nhưng web báo 502 | Kiểm tra route dùng **HTTP** và **127.0.0.1:8788**. Thử mở dashboard ngay trên PC chạy backend. Với VPS, chạy `curl -fsS http://127.0.0.1:8788/health/ready` trong Console. |
| Mở HTTPS thấy dashboard cũ hoặc bộ cài báo kết nối sai bản | Đối chiếu hostname và đích DNS ở bước 4. Kiểm tra danh sách connector của Tunnel để bảo đảm nó đang nối đến đúng máy. Sau khi sửa, bấm **Kết nối lại** trên Windows hoặc **Kiểm tra lại** trên trình cài VPS. |
