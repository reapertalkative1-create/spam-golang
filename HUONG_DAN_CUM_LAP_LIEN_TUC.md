# Cụm chuyển tiếp trong DEVYN GO

Chọn **Tạo cụm làm việc** để lưu cấu hình. Ở thẻ cụm, **Chuẩn bị lượt** mở bản xem lại. **Lưu bản nháp** tạo một phân công để kiểm tra danh sách đã duyệt. Việc tạo cụm, chuẩn bị lượt và mở lịch sử đều không gửi tin.

**Xem nguyên nhân cả lượt** tổng hợp lỗi theo mã. Lỗi khi khởi động tuyến được đếm riêng với lỗi giao tin. Với `delivery_uncertain`, tin có thể đã tới nhóm. Kiểm tra lịch sử nhóm trước khi quyết định xử lý trong Hàng đợi tác vụ.

Sau khi cập nhật cả Go và Python, tiến trình nền dừng các vòng chuyển tiếp của bản cũ và hủy việc đang chờ. Tin đang gửi có thể hoàn tất. Nút **Dừng** trên thẻ vẫn dùng được khi cụm còn chạy.
