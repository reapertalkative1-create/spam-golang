# Cài DEVYN GO bằng giao diện

Tải **Cai-DEVYN-GO.exe** và mở tệp trên PC Windows 10 hoặc 11 bản 64-bit. Hai lựa chọn đều cài bản thử nghiệm với dữ liệu riêng.

## Chạy trên PC của bạn

1. Chọn **Cài trên máy Windows này**. Lần đầu bộ cài tải các thành phần cần thiết. Nếu Windows hiện hộp thoại Microsoft Visual C++ Runtime, kiểm tra nhà phát hành Microsoft rồi xác nhận.
2. Đặt mật khẩu dashboard ít nhất 12 ký tự, nhập lại và bấm **Cài đặt**. Có thể để trống phần Cloudflare khi chỉ dùng trên máy này.
3. Dashboard tự mở. Đăng nhập bằng **admin** và mật khẩu vừa đặt. Lần sau mở biểu tượng **DEVYN GO** trên Desktop. Đóng cửa sổ điều khiển thì backend vẫn chạy. Máy cần bật và tránh Sleep. Sau khi khởi động lại máy, đăng nhập Windows để chương trình chạy nền trở lại.

**Nếu lần trước dừng ở bước “cài thư viện API và worker”**, đóng cửa sổ cài cũ rồi mở file EXE mới bằng cùng tài khoản Windows. Bộ cài mới đã chứa các thư viện này và giải nén vào thư mục riêng. Giữ mật khẩu dashboard đã nhập lần đầu. Bạn có thể bỏ chọn **Dùng cả trên điện thoại qua Cloudflare** để thử mở dashboard trên PC trước. Nếu vẫn gặp lỗi, bấm **Sao chép lỗi** để lấy tên bước bị dừng.

## Chạy trên VPS

1. Dùng cùng tệp EXE trên PC, chọn **Cài lên VPS Ubuntu**. Cần Ubuntu Server 24.04 x64 và tài khoản SSH đăng nhập bằng mật khẩu, có quyền sudo hoặc root.
2. Nhập địa chỉ và thông tin đăng nhập VPS, đặt mật khẩu dashboard. Dùng tên miền HTTPS và mã kết nối của một Cloudflare Tunnel dành cho bản thử. Ở Cloudflare, dịch vụ của tên miền này phải trỏ tới **HTTP → 127.0.0.1:8788**. Dashboard có thể mở trực tiếp tại tên miền Tunnel. Nếu đã dùng Cloudflare Pages, có thể nhập URL dashboard Pages đang trỏ tới đúng backend thử nghiệm.
3. Bấm **Cài đặt**. Lần đầu, đối chiếu mã nhận dạng SSH với nhà cung cấp VPS rồi xác nhận. Khi xong, dashboard mở trong trình duyệt. API, PostgreSQL và worker chạy nền trên VPS sau khi tắt PC.

## Lấy địa chỉ HTTPS cho điện thoại

1. Mở **Networking → Tunnels**, chọn Tunnel của bạn và mở tab **Routes**. Ở giao diện Cloudflare One cũ, mục tương ứng là **Networks → Connectors → Cloudflare Tunnels**, sau đó chọn **Published application routes** hoặc **Public Hostnames**. [Mở danh sách Tunnel trong Cloudflare](https://dash.cloudflare.com/?to=/:account/tunnels)
2. Nếu đã có một dòng dành cho DEVYN, dùng tên miền hiển thị trên dòng đó. Nếu cần thêm dòng và bạn quản lý tên miền trong Cloudflare, chọn **Add route → Published application**. Chọn tên miền trong ô **Domain**. Để trống **Subdomain** khi dùng chính tên miền đó. Chỉ thêm tiền tố khi bạn muốn dành một địa chỉ riêng cho DEVYN. Nếu tên miền đã phục vụ trang khác, hãy chọn địa chỉ riêng để giữ trang đó hoạt động.
3. Chọn **Service Type** là **HTTP**, nhập **127.0.0.1:8788** vào **URL** rồi lưu. Trong bộ cài, nhập tên miền ở bước 2 với **https://** ở đầu. Nhập riêng mã kết nối Tunnel vào ô kế bên. Sau khi kết nối, mở địa chỉ HTTPS trên điện thoại và giữ máy chạy backend bật.

Trên Windows, bạn có thể bỏ chọn **Dùng cả trên điện thoại qua Cloudflare** để cài và dùng ngay tại **http://localhost:8788**. Khi đã có tên miền và Tunnel, mở lại tệp EXE này, chọn **Cài trên máy Windows này**, điền hai ô Cloudflare và bấm **Kết nối**. Bật truy cập từ xa lần đầu hoặc đổi địa chỉ trên bản đã cài sẽ khởi động lại dịch vụ trong giây lát. Tài khoản, database và worker vẫn dùng cấu hình đã lưu.

Phiên bản này tự cài cả thành phần Python cần cho worker. Dữ liệu Windows nằm trong hồ sơ **DEVYN-GO-ThuNghiem**. VPS dùng các dịch vụ tên **devyn-go-preview-…**. Đây là cài mới, với tài khoản admin, worker và database riêng. Trên dashboard, xác nhận lại danh sách nhóm được phép nhận bài trước lần chạy đầu.

Nếu bước cài Windows báo lỗi, bấm **Sao chép lỗi** để lấy tên bước và mã lỗi nếu có. Khi thử lại, dùng cùng mật khẩu admin của lần cài đầu. Nếu đã cài trên PC nhưng HTTPS chưa hoạt động, bấm **Mở trên máy này** để dùng dashboard. Sửa tên miền hoặc mã Tunnel rồi bấm **Kết nối lại**. Trên VPS, sửa đích Tunnel hoặc cấu hình Pages rồi bấm **Kiểm tra lại**.
