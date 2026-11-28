# Kiến trúc DEVYN GO trên nhánh phát triển

```mermaid
flowchart LR
  B[Trình duyệt PC hoặc điện thoại] --> P[Cloudflare Pages]
  P --> T[Cloudflare Tunnel]
  T --> G[Go HTTP trên loopback]
  G --> DB[(PostgreSQL)]
  G --> C[FastAPI tương thích trên loopback]
  C --> DB
  W[Worker thử nghiệm] --> G
```

Go dùng một HTTP mux và một pool pgx, tối đa bốn kết nối. `cmd/server` quản lý listener, tín hiệu, service Windows, thời hạn shutdown và profile. `internal/control` giữ handler và SQL tham số hóa. Các phần này có chung vòng đời nên có thể chạy trong một binary. Backend thử nghiệm cần Python cho các nghiệp vụ còn ghi “Python” trong [bảng API](migration/ownership.tsv). PostgreSQL giữ hàng đợi, lease và receipt.

Go trực tiếp xác thực cookie do v5 ký phát, kiểm tra SHA-256 của token, trạng thái tài khoản, hạn tuyệt đối và thời gian không hoạt động. Khi thay đổi dữ liệu qua dashboard, API so sánh mã CSRF. Go đăng nhập bằng Argon2id, giới hạn hai lượt tính hash đồng thời. WebSocket kiểm tra Origin, đọc lại quyền theo phiên và dùng cursor để nối lại. Socket Go chỉ lắng nghe trên loopback. Pages chuyển tiếp cookie cùng origin và kiểm tra đích chuyển hướng. Pprof chỉ xuất file cục bộ khi bật cờ.

`DEVYN_LEGACY_ORIGIN` trỏ tới FastAPI dựng bởi `prepare_compat.py`. Khi chuyển tiếp yêu cầu ghi, Go hỏi phiên bản giao thức xác nhận nhóm của FastAPI và đối chiếu ID cài đặt trong DB. Hai bản sao cùng xuất phát từ một dump có thể cùng ID. Cấu hình DSN chính xác vẫn cần được kiểm tra khi triển khai. Readiness khi bật companion kiểm tra cả hai ứng dụng.

Danh sách nhận bài thuộc về quản trị viên của cụm. Bảng bổ sung lưu người xác nhận, thời điểm, phiên bản và toàn bộ danh sách đã hiển thị. Việc xác nhận, thu hồi và ghi audit cùng một transaction. Sửa cụm làm phiên bản cũ mất hiệu lực. API tương thích kiểm tra lúc tạo lượt, lấy việc và bắt đầu việc. Lệnh gửi tin kiểm tra đích thực trong payload khi giao. Công việc đã giao cho Telegram có thể hoàn tất sau khi bấm dừng hoặc thu hồi. Worker staging chỉ chuyển tiếp/gửi nội dung tới nhóm đã tham gia. Cần xác minh danh tính nhóm khi một username công khai được chuyển chủ trước khi cho phép dùng ở production.

Giữ Alembic 0022 và khóa mã hóa v5. Migration Go bổ sung bảng và view trên bản sao staging. Chi phí của chế độ chạy đồng thời gồm cả hai API, worker, PostgreSQL và Tunnel. Benchmark của riêng Go chưa đại diện cho tổng chi phí này.

Go quản lý tạo, sửa, đổi khóa và thu hồi worker. API đọc và kiểm tra quyền trước khi giữ kết nối DB, rồi cập nhật worker và nhật ký trong cùng giao dịch. Đổi và thu hồi dùng khóa dòng PostgreSQL để tuần tự hóa hai thao tác đồng thời trên cùng worker. Worker tiếp tục dùng định dạng khóa v5. PostgreSQL chỉ lưu SHA-256 và hạn dùng của khóa trước.
