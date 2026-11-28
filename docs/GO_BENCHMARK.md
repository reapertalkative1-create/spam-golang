# Benchmark DEVYN GO

Máy thử Linux AMD EPYC 9V74, cgroup 2 vCPU và 8 GiB, PostgreSQL 16.2 cục bộ. Hai tiến trình API chạy lần lượt trên cùng máy, cổng và database, cùng mã đo, không có tài khoản Telegram thật. Python chạy Uvicorn một tiến trình, tắt access log và tác vụ quét định kỳ. Go dùng API độc lập cho các endpoint đã port. PostgreSQL, CPU của máy khách tạo tải, worker, Tunnel và tiến trình Python bổ sung trong chế độ tương thích nằm ngoài RSS/CPU của API. Chưa đo trên i5-3210M và chưa kiểm thử với máy vật lý 4/16 GB.

## Dashboard sau đăng nhập

Dataset gồm 1.000 tài khoản giả, 20 worker, 1.000 sự kiện và một cookie thử nghiệm. Mỗi API nhận tối đa 20 request/giây trong 60 giây qua một kết nối HTTP. Lần lượt đọc dashboard, worker, queue metrics, events và jobs. RSS/CPU lấy mẫu mỗi 250 ms; 100% CPU tương ứng một core. Kết quả gồm cả thời gian chờ của HTTP client. Lượt Python chạy trước, nên page cache có thể ảnh hưởng lượt kế tiếp. Cùng thời điểm có phép đo readiness riêng chạy trong nền. [JSON gốc](migration/dashboard-read.json)

| Chỉ số | Python | Go |
|---|---:|---:|
| Request hoàn thành | 1.173 | 1.197 |
| RSS khi sẵn sàng / idle (MiB) | 85,15 / 85,15 | 11,93 / 11,93 |
| RSS trung bình / đỉnh lấy mẫu (MiB) | 95,53 / 95,56 | 16,54 / 17,45 |
| Thay đổi RSS giữa mẫu đầu và cuối (MiB) | +1,26 | +4,95 |
| CPU trung bình / đỉnh lấy mẫu (%) | 20,22 / 67,8 | 1,44 / 8,0 |
| Latency p50 / p95 / p99 (ms) | 6,801 / 29,726 / 97,438 | 1,899 / 3,899 / 15,448 |
| Từ tạo tiến trình đến readiness (ms) | 1.066,25 | 9,33 |
| Dừng có kiểm soát (ms) | 163,88 | 3,19 |
| Kết nối DB cuối lượt | 1 | 1 |
| Goroutine khi lấy mẫu | không áp dụng | 6–7 |
| Tiến trình API được đo | 1 | 1 |

Khởi động trên Windows, tải file, giải mã session, gửi dữ liệu qua Telegram và chi phí tổng thể khi các worker hoạt động cần phép đo riêng. Một phút tải dashboard chưa đủ để kết luận về memory leak.

## Readiness, SQL và frontend

Readiness trong 20 giây đạt 972 request ở Python và 994 ở Go. CPU trung bình tương ứng 11,63% và 2,21%; RSS idle 86,58 và 12,02 MiB. Lượt Go 180 giây hoàn thành 8.947 request, p95 0,917 ms. [Python](migration/python-ready.json) · [Go](migration/go-ready.json) · [Go 180 giây](migration/go-3min.json)

Riêng bộ đếm tài khoản, median trên 10.000 dòng giảm từ 195,239 xuống 2,313 ms. [Truy vấn và kế hoạch thực thi](PERFORMANCE_OPTIMIZATION.md)

| Frontend, đo trên file dist với cùng thuật toán | v5 | Nhánh Go |
|---|---:|---:|
| JS tải ban đầu, byte | 423.740 | 223.084 |
| JS tải ban đầu, gzip mức 6, byte | 126.276 | 73.831 |
| Toàn bộ JS, byte | 423.740 | 441.353 |
| File JS | 1 | 13 |
| CSS, byte | 54.549 | 54.462 |
| Mục package trong npm lock (không tính gốc) | 237 | 239 |

Lazy loading giảm JS khi vào web. Khi mở hết các trang, tổng JavaScript tăng. Backend v5 khai báo 11 dependency trực tiếp cho API và 6 cho worker. Xem `backend-go/go.mod` để đối chiếu dependency Go trực tiếp/gián tiếp. Hai binary thuộc artifact AMD64 của CI. Source Python không có binary độc lập để so byte trực tiếp. [Số dòng mã theo phạm vi](CODE_CLEANUP_REPORT.md)

## Chạy lại

Trong môi trường thử riêng, đặt `TFCC_TEST_DATABASE_URL` tới một PostgreSQL mà tài khoản thử có quyền CREATE DATABASE. Script dashboard tạo một DB tên ngẫu nhiên cho cả hai phép đo và dọn DB đó khi xong.

```sh
python tools/migration/prepare_compat.py
python -m pip install './build/go-compat/app/apps/api[dev]' psutil websockets
(cd backend-go && go build -trimpath -o ../build/go/DEVYN-GO-LINUX-amd64 ./cmd/server)
python tools/migration/dashboard_bench.py build/go/DEVYN-GO-LINUX-amd64 --seconds 60
```

Dùng `tools/migration/bench.py --port PORT --seconds 3600 --resource-log FILE -- BINARY -listen 127.0.0.1:PORT -sample-interval 10s` cho soak readiness. Đặt `TFCC_DATABASE_URL` cho tiến trình đích. Đường dẫn log phải mới. Dùng workload dashboard ở trên với `--seconds 3600` nếu muốn đo các truy vấn được bảo vệ bằng cookie. Với máy mục tiêu cần ghi lại RAM, CPU, phiên bản PostgreSQL, tập dữ liệu và cấu hình worker thực tế. Soak readiness không đại diện cho tải Telegram 24/7.

Lượt một giờ trên GitHub Actions đã hoàn tất ở commit `31313cd`. API Go phục vụ 179.098 request readiness. CPU trung bình 1,19%, đỉnh lấy mẫu 10%. RSS trung bình 19,16 MiB, đỉnh lấy mẫu 20,04 MiB và tăng 5,70 MiB từ đầu tới cuối. Latency p50/p95/p99 lần lượt là 0,542/0,862/1,070 ms. Trong 360 mẫu tài nguyên, tiến trình có 6–7 goroutine và pool có một kết nối PostgreSQL. Lượt này chỉ đo API Go và PostgreSQL dùng để kiểm tra readiness. Lượt workspace khác dừng ở phút 46 và được lưu riêng. [Kết quả một giờ](migration/go-ready-1h.json) · [GitHub Actions](https://github.com/reapertalkative1-create/assssss/actions/runs/45810821441) · [Lượt bị ngắt](migration/readiness-interrupted.json)
