# Hiệu năng và vòng đời tài nguyên

Truy vấn tổng hợp tài khoản của v5 đọc cả hàng ORM, gồm cả chuỗi session mã hóa, chỉ để đếm. Trong cùng transaction chứa 10.000 tài khoản giả và mỗi tài khoản có một chuỗi 1 KiB, trung vị 195,239 ms cho cách đọc v5 và 2,313 ms cho truy vấn aggregate. Bộ nhớ Python theo tracemalloc trong phép so sánh riêng này lần lượt đạt đỉnh 49.924.289 và 273.905 byte. Cả hai trả cùng bộ đếm. EXPLAIN ANALYZE cho thấy PostgreSQL đọc 1.667 shared buffers và thực thi trong 2,662 ms. Quét tuần tự phù hợp vì truy vấn đếm cả bảng. [Dữ liệu gốc](migration/summary-cost.json)

Go dùng min 0/max 4 kết nối, đóng kết nối idle sau hai phút. Session chỉ ghi `last_seen_at` khi đã qua một phút. Một câu lệnh SQL trả page và count trên cùng snapshot, cursor WebSocket có cặp thời điểm/ID để xử lý nhiều job cùng timestamp. Kiểm tra lifecycle đóng API, tạo lại pool sau khi PostgreSQL trở lại và từ chối listener thứ hai trên cùng cổng. Polling sự kiện vẫn diễn ra theo số trình duyệt đang kết nối. Chưa có benchmark đủ để đưa thêm broker hoặc LISTEN/NOTIFY.

Trong lần chạy readiness 180 giây với pprof, CPU profile thu 2,43 giây samples. Syscall Linux chiếm 600 ms flat, futex 320 ms. Heap profile cuối tiến trình có khoảng 2.734 KiB in-use sampled, trong đó 1.184 KiB từ bộ thu CPU profile. Số này không đại diện cho toàn bộ RSS. Giữ mặc định GOGC/GOMEMLIMIT cho tới khi có dữ liệu áp lực bộ nhớ trên cả API, worker và PostgreSQL.

Có thể lặp lại bằng `-cpuprofile /đường/dẫn/mới.cpu.pprof -heapprofile /đường/dẫn/mới.heap.pprof`. Dừng có kiểm soát, sau đó dùng `go tool pprof -top FILE`. Bật `-sample-interval 10s` để ghi số goroutine, kết nối pgx tổng và đang sử dụng ra stderr. Profile phải ở thư mục riêng chỉ người vận hành đọc được. [Phương pháp đo và giới hạn](GO_BENCHMARK.md)

Một lỗi trong hook useQuery khiến trình duyệt hủy request trước khi kết thúc nếu API trả chậm hơn chu kỳ polling. Với request giả lập mất tám giây và chu kỳ năm giây, hai test hồi quy thất bại trên bản cũ. Bản mới hoàn thành request đầu, bắt đầu request thứ hai năm giây sau khi có kết quả, và bỏ kết quả cũ nếu người dùng đổi truy vấn. Cả hai test đã qua.
