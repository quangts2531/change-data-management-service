# Kết quả bản thực hành CDMS

**P00–P14 hoàn thành 88/100 ô.** 12 ô còn mở gồm 9 đầu việc và 3 tiêu chí nghiệm thu. P15 dành cho người học. Phiên bản mã đã chạy từ checkout sạch là `eb36ee3`. Nhật ký theo từng mã nằm trong [progress.md](progress.md).

| AC | Kết quả và bằng chứng |
|---|---|
| AC01 | Chờ schema thật của Vietful. Kho giả lập đã chạy với Faker và hợp đồng có ghi giả định trong [products.md](../docs/products.md) |
| AC02 | Python và PostgreSQL hoạt động. Cấu hình Compose hợp lệ, quyền Docker còn thiếu. Xem [compose.md](compose.md) |
| AC03 | Đạt trong lab. Worker chạy chu kỳ, đọc đủ trang, thử lại, bắt kịp khi nguồn trở lại. Xem [poll.md](poll.md) |
| AC04 | Đạt trong lab. Callback client gửi và gửi lại đúng đầu vào khi mất phản hồi sau commit. Xem [webhook.md](webhook.md) |
| AC05 | Đạt trong lab. Excel thật qua multipart, có định danh dòng lỗi và phục hồi sau commit một phần. Xem [excel.md](excel.md) |
| AC06 | T1–T9, rollback và mất phản hồi đã đạt. Còn ca 20 kết nối PostgreSQL độc lập tranh cùng khóa. Xem [changes.md](changes.md) |
| AC07 | Đã thử sự cố CDMS, nguồn, DB và mô phỏng mất máy ở mức dừng tiến trình rồi mở lại dữ liệu. Xem [failures.md](failures.md) |
| AC08 | Đạt ở tầng ứng dụng. Hai lần chạy đủ tải có cả ba kênh chồng thời gian, 2.100/2.100 khóa mỗi lần, không có sai lệch đối soát. Xem [load.md](load.md) |
| AC09 | Có Git cục bộ, Markdown, checkout sạch, hai DB mới, venv mới và demo chạy lại thành công. Xem [clean.txt](clean.txt) |
| AC10 | Có kịch bản demo đã tập, bài học, bảng tính năng và thư viện. Xem [rehearsal.md](rehearsal.md) và [hướng dẫn học](../docs/hoc-lai.md) |

## Chạy lại

Từ thư mục lab, dùng hai lệnh đã kiểm tra trong cả workspace và checkout sạch.

```sh
.venv/bin/python -m scripts.demo --offline
.venv/bin/python -m pytest -q -rs
```

24 test đạt, 1 test nhiều kết nối được bỏ qua vì PostgreSQL trong sandbox chỉ chạy ở chế độ một phiên. Demo dùng ASGI trong tiến trình và hai PostgreSQL thật. Hướng dẫn chạy dịch vụ thường trực trên máy hỗ trợ socket và Docker nằm trong [README](../README.md).

## Việc cần môi trường khác

* P01.2, P01.3 và AC01 cần một bản OpenAPI đọc được để xác minh tên trường, khóa, phân trang và khả năng xác định thứ tự sửa.
* P03.5, P04.2, P06.6 và AC06 cần mở socket cục bộ để thử server HTTP, xác thực kết nối DB và kiểm tra tranh chấp trên nhiều phiên.
* P10.3, P10.4, P10.6, P13.1 và AC02 cần Docker Engine, quyền truy cập daemon và khả năng lấy image/gói hoặc cache tương ứng. Lệnh `.venv/bin/python -m scripts.verify_compose` tự dựng một project riêng để thử stack, sự cố, volume và nhiều kết nối. Khi có tài liệu nguồn và quyền môi trường phù hợp, đối chiếu bằng chứng mới rồi mới tích những ô tương ứng.

## Thứ tự đọc và tự làm

1. [Hướng dẫn tiếng Việt](../docs/hoc-lai.md) và [sơ đồ thiết kế](../docs/design.md).
2. [Quyết định ghi thay đổi](../docs/decisions.md) và [hợp đồng các đầu vào](../docs/contracts.md).
3. [Kiểm thử](../docs/testing.md), [sự cố](failures.md), [tải](load.md) và [bài học](../docs/lessons.md).
4. Làm P15 ở thư mục trống. Bắt đầu bằng việc dự đoán v1 A → v2 B → v4 B → v3 C → v5 A, sau đó tự lập schema và kiểm chứng lịch sử bằng truy vấn.
