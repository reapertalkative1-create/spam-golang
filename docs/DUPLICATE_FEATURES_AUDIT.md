# Đối chiếu nghiệp vụ

| Trước | Phân loại | Đích và bằng chứng |
|---|---|---|
| /routes và /work-clusters trên web | KEEP | App.tsx đã chuyển URL cũ sang trang cụm. Người dùng chỉ thấy một trang. |
| Cụm chuyển tiếp và cụm gửi nội dung | KEEP | Công việc chuyển tiếp có receipt/lease. Tin đã soạn có lịch, media và lệnh worker. Hai nghiệp vụ khác nhau. |
| Kiểm tra proxy danh sách và proxy của tài khoản | KEEP | Bảng dữ liệu, khóa và đối tượng kiểm tra khác nhau. |
| Luồng start/stop của route và cluster | REFACTOR | Cluster khóa cả lượt, route chỉ điều khiển một tuyến. Dùng chung chuyển trạng thái ở services/jobs, giữ hai contract. |
| GET /api/events/recent, WebSocket và dashboard | KEEP | Đã dùng chung services/events. WS còn xác thực lại phiên mỗi 30 giây. |
| health của API và heartbeat worker | KEEP | Một cái kiểm tra API/database, cái kia kiểm tra worker. |
| Hai tầng installer native/oneclick | REVIEW | Cùng copy launcher nhưng còn được hai workflow build và update riêng. |
| Nút bấm cũ và mới cho cập nhật Windows | MERGE | Hai CMD hiện đã gọi cùng một bootstrap. Giữ alias cho người đang dùng v4. |
| Import toàn bộ trang trong App.tsx | REFACTOR | Tải module màn hình theo route, đo entry JS sau build. |
| Log, database, profile, binary cục bộ | REMOVE khỏi Git | Bỏ qua bằng gitignore. Không xóa dữ liệu vận hành. |
| “Lịch sử” và “Kiểm tra tình trạng” trên thẻ cụm chuyển tiếp | MERGE | Hai nút cùng mở ClusterHistory với cùng tham số. Giữ “Lịch sử”. Nút kiểm tra tiến độ trong hộp thoại chạy vẫn mở batch riêng. |
| Trạng thái online trên dashboard và danh sách worker | MERGE | Cùng biểu thức SQL workerStatus theo revoke, heartbeat và health. |
| Cấu hình nhóm nhận và xác nhận quyền gửi | KEEP | Cấu hình chọn đích. Bản ghi xác nhận thể hiện quyết định của admin cho một phiên bản cụ thể. |
