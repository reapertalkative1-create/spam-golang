# Kiểm kê và dọn mã nguồn

Điểm so sánh là commit `a670a65`. Trước đó repository đã có commit dọn 47 tệp. ZIP nền còn 137 mục, không chứa ZIP lồng. Đã kiểm SHA-256 và CRC rồi dựng cây hiệu lực từ ZIP và hai overlay. Cả hai script đóng gói vẫn gọi đường dẫn ZIP này.

| Mục | Thay đổi và bằng chứng |
|---|---|
| `SHA256SUMS`, `SHA256SUMS.txt` ở gốc | Xóa hai danh mục lịch sử. Cả 39 và 4 đường dẫn tương ứng đều vắng mặt ở HEAD. Không thấy tham chiếu trong script, tài liệu hoặc workflow. Checksum nằm cạnh ZIP nền được giữ. |
| Thẻ cụm chuyển tiếp | Hai nút gọi cùng callback mở lịch sử. Gộp thành “Lịch sử”. Hộp thoại tạo batch vẫn có nút theo dõi batch đang mở. |
| Module dashboard | App tải lười các trang quản trị, tài khoản, cụm và hàng đợi. Vite vẫn theo dõi dynamic import khi build. |
| Trạng thái worker | Dashboard và danh sách worker dùng chung quy tắc tính offline theo heartbeat. |
| Dữ liệu cục bộ | Mở rộng gitignore cho database, journal, session, dump, key, credential và profile. Kiểm tra lại đường dẫn trước khi xuất artifact. |
| `native-full/package.py` và `oneclick/package.py` | Cả hai đang phục vụ bản đã cài. Giữ đến khi đã thử nâng cấp và rollback trên hai hệ điều hành. |
| Python worker và API | Còn tham chiếu runtime. Phần Python có thay đổi vì xác nhận nhóm được dựng trong `build/go-compat/app` bằng patch riêng có kiểm tra context. |

Backend Python hiệu lực ban đầu có 76 tệp, 8.310 dòng trong package API và 18 tệp, 2.524 dòng trong package worker. Số dòng tính cả comment và dòng trống. Python tiếp tục hoạt động trong giai đoạn chuyển đổi nên tổng mã phải bảo trì hiện tăng. Thư viện frontend nâng cấp có kết quả audit và kích thước thực tế trong [benchmark](GO_BENCHMARK.md).

Kiểm tra giới hạn trên các Git ref có trong checkout đã đọc 523 blob và 11.597 thành viên ZIP thời điểm quét. Kiểm tra tên file session/certificate cùng một số mẫu private key, GitHub token và AWS key ID không phát hiện đối tượng khớp. Kết quả này không xác nhận mọi chuỗi Fernet, token Telegram, secret tùy biến hay GitHub Release đều đã được kiểm tra. Báo cáo không chứa giá trị bí mật.

Để xem danh sách file đầy đủ theo commit của bản tải, chạy `git diff --name-status a670a65 HEAD` và `git diff --numstat a670a65 HEAD`. Các file OpenAPI, TSV và báo cáo là dữ liệu tạo tự động hoặc tài liệu; tách chúng khỏi số dòng mã ứng dụng.

Ở mốc d6db983, backend Go có 17 file .go, 1.813 dòng kể cả test. Có 6 Go module trực tiếp và 4 gián tiếp ngoài standard library. Frontend nhánh phát triển có 86 file TypeScript/TSX, 5.982 dòng kể cả test. Gói AMD64 dựng cục bộ ở mốc này có binary Linux 18.148.227 byte và Windows 18.543.104 byte. Kích thước giữa các commit có thể khác.

Sau khi chuyển quản trị worker, backend có 21 tệp Go với 2.743 dòng kể cả test. Dashboard có 87 tệp TypeScript/TSX và 6.052 dòng trong dashboard/src. Dependency Go vẫn là 6 trực tiếp và 4 gián tiếp. Binary AMD64 dựng bằng go build -trimpath ở máy kiểm thử có 18.444.404 byte trên Linux và 18.862.080 byte trên Windows.
