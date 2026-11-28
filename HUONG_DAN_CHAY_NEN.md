# DEVYN Windows — đóng CMD vẫn chạy backend

Bản **2026.11.24-background4** chạy API, worker, Tunnel và PostgreSQL riêng ở chế độ nền. Đóng bảng điều khiển hoặc trình duyệt không dừng backend.

Bản mới **v5** sửa Dừng → Chạy lại. Nếu đã chạy nền v4, xem [hướng dẫn cập nhật](HUONG_DAN_CAP_NHAT_V5.md); bộ cập nhật tự dừng/khởi động lại backend.

## Đã cài bản v3 và đang thấy cửa sổ CMD

1. Trong dashboard, bấm **Dừng** các cụm đang chạy trước khi cập nhật.
2. Ở cửa sổ CMD đang chạy DEVYN, nhấn **Ctrl+C** một lần. Chờ đến khi hiện **Đã dừng / Da dung** và cửa sổ kết thúc. Không bấm dấu X để dừng đột ngột.
3. [Tải gói cập nhật chạy nền](https://github.com/reapertalkative1-create/assssss/releases/download/oneclick-v5/DEVYN_CAP_NHAT_WINDOWS.zip), giải nén toàn bộ.
4. Bấm đúp **CAP_NHAT_WINDOWS.cmd**, bằng đúng Windows user đã cài DEVYN. Không cần Run as administrator.
5. Chờ bảng điều khiển DEVYN mở. Khi hiện **Đang chạy nền — API sẵn sàng**, mở dashboard và kiểm tra worker Online rồi chạy lại cụm cần dùng.
6. Bạn có thể đóng cả cửa sổ cập nhật và bảng điều khiển. Backend vẫn hoạt động.

Gói cập nhật không cài lại Python/PostgreSQL, không đổi database, admin, session, khóa mã hóa hoặc Tunnel token. Không cần nhập lại Cloudflare. Nếu báo bản CMD cũ vẫn đang chạy, chờ Ctrl+C dừng xong rồi mở lại file cập nhật. Không xóa thư mục dữ liệu để sửa lỗi.

## Sử dụng hằng ngày

- **DEVYN** trên Desktop: mở bảng điều khiển, xem trạng thái, **Chạy nền**, **Dừng backend**, **Mở dashboard**, **Mở logs**.
- **Dung DEVYN** trên Desktop: mở bảng điều khiển và gửi lệnh dừng backend.
- Dấu **X** của bảng điều khiển chỉ đóng bảng, không dừng backend.
- **Dừng backend** lần lượt dừng worker, Tunnel, API và PostgreSQL riêng. Chờ báo đã dừng trước khi sao lưu thư mục database.
- **Tự chạy khi đăng nhập Windows** được bật khi cài/cập nhật. Có thể bỏ chọn trong bảng điều khiển. Nếu đã bấm Dừng backend, lần đăng nhập Windows sau nó sẽ chạy lại khi tùy chọn này còn bật.
- Nếu API hoặc Tunnel bị thoát, tiến trình giám sát chờ rồi khởi động lại; xem logs nếu kết nối Cloudflare hoặc cấu hình có lỗi.

**Windows vẫn phải bật, có Internet và không Sleep.** Khóa màn hình vẫn chạy; tắt máy, đăng xuất hoặc Sleep sẽ gián đoạn backend. Đây là chế độ chạy nền của Windows user hiện tại, tự chạy sau khi người đó đăng nhập, không phải dịch vụ chạy trước màn hình đăng nhập. VPS Ubuntu vẫn dùng systemd để chạy 24/7.

## Cài mới

[Tải bản Windows đầy đủ v5](https://github.com/reapertalkative1-create/assssss/releases/download/oneclick-v5/DEVYN_1CLICK_WINDOWS.zip), giải nén rồi mở **CAI_WINDOWS.cmd**. Làm theo [hướng dẫn cài đặt và Cloudflare](HUONG_DAN_1_CLICK.md). Cài xong, backend chạy nền tự động.

## Trạng thái và dữ liệu

Dữ liệu vẫn nằm tại **%LOCALAPPDATA%\DEVYN-Full**. Nút **Mở logs** dẫn tới thư mục log; background.log ghi quá trình khởi động/khởi động lại, api.log, worker.log và tunnel.log ghi từng thành phần. Trạng thái API sẵn sàng không thay thế việc kiểm tra worker Online và Telegram session trên dashboard.

Không xóa api.json, worker.json, tunnel.token, postgres-admin.json hoặc pgdata. Muốn sao lưu PostgreSQL riêng: bấm Dừng backend, chờ dừng hoàn toàn, rồi sao chép toàn bộ thư mục DEVYN-Full tới nơi riêng.
