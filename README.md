# DEVYN GO

DEVYN GO chạy API, PostgreSQL và worker trên Windows 10/11 64-bit hoặc VPS Ubuntu 24.04 x64. Bạn điều khiển bằng trình duyệt trên PC và điện thoại.

**[Tải bộ cài DEVYN GO có giao diện cho Windows](https://github.com/reapertalkative1-create/spam-golang/releases)**

**[Bắt đầu lại từ đầu — tắt bản cũ, cài mới và tạo lại Cloudflare Tunnel](gui-setup/README.md)**

## Cài đặt

1. Mở file EXE trên PC Windows. Chọn **Cài trên máy Windows này** để chạy trên PC hoặc **Cài lên VPS Ubuntu** để cài từ xa lên VPS.
2. Với Windows, đặt mật khẩu dashboard và bấm **Cài đặt**. Sau khi cài, mở `http://localhost:8788` và đăng nhập bằng **admin**. Bạn có thể mở lại bộ cài để kết nối điện thoại qua Cloudflare Tunnel.
3. Với VPS, nhập thông tin SSH và địa chỉ HTTPS của Tunnel. API, PostgreSQL và worker chạy trên VPS sau khi tắt PC.

Bản này dùng thư mục dữ liệu riêng. Các bản cài thủ công hoặc bản cũ có dữ liệu cần sao lưu trước khi chuyển. [Hướng dẫn cài đặt](gui-setup/README.md) · [Sao lưu và khôi phục](docs/GO_ROLLBACK.md)

## Mã nguồn

Backend Go nằm trong `backend-go/`, dashboard TypeScript/Vite nằm trong `dashboard/` và bộ cài nằm trong `gui-setup/`. Worker Telegram và các API đang chuyển đổi vẫn dùng Python. Bộ cài Windows đóng gói sẵn thư viện cho hai thành phần này. [Kiến trúc](docs/GO_ARCHITECTURE.md) · [Danh sách API](docs/migration/ownership.tsv) · [Kiểm thử bộ cài](https://github.com/reapertalkative1-create/spam-golang/actions/workflows/backend-go.yml)
