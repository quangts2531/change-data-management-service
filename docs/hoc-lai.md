# Tự xây một dịch vụ ghi thay đổi sản phẩm

## Bắt đầu bằng một câu hỏi có thể kiểm chứng

Giả sử kho bán sách có mã `001`, tên Book, số lượng 3. Kho gửi cùng bản ghi qua webhook, file Excel và API đọc danh sách. Khi chạy lệnh sau từ thư mục lab, hãy dự đoán có mấy dòng trong lịch sử sau khi cả ba kênh hoàn tất.

```sh
.venv/bin/python -m scripts.demo --offline
```

Demo tạo khóa mới mỗi lần. Lượt đọc đầu lưu sản phẩm A ở phiên bản 1. Kho sửa số lượng thành 8 và cấp phiên bản 2. Callback ghi thay đổi này. Excel gửi lại bản vừa sửa cùng sản phẩm B. Kết quả cuối có ba dòng lịch sử trên hai mã. Tìm ba dòng trong trường `history`. Thử giải thích vì sao phản hồi `duplicate` của lần upload thứ hai là một kết quả thành công.

## Đọc hệ thống theo đường đi của một sản phẩm

| Điểm dừng | Tệp để mở | Điều cần quan sát |
|---|---|---|
| Tạo dữ liệu | cdms/manage.py | Seed điều khiển Faker. Gieo dữ liệu lần hai phải giữ phiên bản nguồn đã có |
| Sửa kho | cdms/api.py, hàm upsert trong cdms/store.py | Kho sở hữu thứ tự sửa của mỗi mã. Hai lần đọc cùng trả về một phiên bản |
| Polling | cdms/poll.py | Worker đọc đủ trang qua HTTP, xác minh thứ tự khóa, gửi từng dòng vào save |
| Webhook | clients/send.py, cdms/api.py | JSON nằm trên đĩa phía client. Lần retry dùng nguyên mã, phiên bản và nội dung |
| Excel | cdms/workbooks.py | Đọc đúng sheet và cột. Tách lỗi cấu trúc file khỏi lỗi từng dòng. Mã 001 là chuỗi |
| Quyết định | cdms/model.py | So phiên bản với watermark rồi so tên và số lượng |
| Ghi và quan sát | cdms/store.py, migrations/ | Giao dịch khóa một sản phẩm, lưu lịch sử và cập nhật con trỏ nội dung |
| Kiểm chứng | tests/, evidence/ | Ca thử mô tả trạng thái đầu, thao tác gây lỗi, truy vấn đối chiếu và kết quả |

Xem sơ đồ ngữ cảnh, ERD và ba sơ đồ tuần tự trong [tài liệu thiết kế](design.md). Lần theo cả chiều trả lời của một webhook. Nếu kết nối đứt ngay sau commit, DB đã ghi thành công, còn client có lý do để thử lại. Client đọc lại file JSON, gửi đúng phiên bản, CDMS trả duplicate.

## Tự vẽ hai bảng ở đích

Vẽ một dòng `heads` cho mã A. Cột watermark cho biết phiên bản cao nhất đã xét. Cột content_revision trỏ vào dòng `history` chứa nội dung hiện hành. Bên cạnh, vẽ các dòng lịch sử gồm mã, phiên bản, tên và số lượng.

1. Cho A lần lượt nhận v1 giá trị X và v2 giá trị Y. Thêm hai dòng lịch sử.
2. Nhận v4 vẫn mang Y. Đặt watermark thành 4, giữ con trỏ nội dung ở 2.
3. Nhận v3 giá trị Z. So với watermark 4 để xác định stale.
4. Nhận lại v4 với nội dung khác Y. Dự đoán HTTP 409 khi gửi bằng webhook.
5. Nhận v5 lại mang X. Đây là thay đổi từ Y về X. Lịch sử cuối có v1, v2 và v5.

Mở docs/test-matrix.md, tự điền lại hai cột cuối rồi chạy test_matrix_and_rollback. Hash toàn cục theo nội dung sẽ làm mất v5. Ràng buộc duy nhất theo (mã, phiên bản) chặn trùng khóa nhưng vẫn cho phép chèn v3 sau v4 nếu tầng ghi bỏ qua watermark.

## Lý do cần giao dịch và khóa

Hai request cùng xử lý mã mới. Nếu cả hai đều đọc trước rồi tự chèn lịch sử, chúng có thể cùng thấy trạng thái trống. Trong save, PostgreSQL tạo hàng head khi cần và dùng SELECT FOR UPDATE để xếp thứ tự xử lý trên cùng mã. Sau khi lấy khóa, hàm đọc nội dung bằng một câu SELECT khác. Với mức cô lập READ COMMITTED, câu đọc sau thấy giao dịch trước vừa hoàn tất. Việc thêm dòng lịch sử và cập nhật head cùng commit. Nếu tiến trình dừng ở giữa, cả hai thay đổi cùng bị hủy.

Chạy ca dưới đây. Writer con dừng ngay sau khi thêm lịch sử, trước khi cập nhật head. Test mở lại DB, kiểm tra cả hai bảng rồi gửi lại sự kiện.

```sh
.venv/bin/python -m pytest -q tests/test_recovery.py -k writer_process_exits
```

Chế độ PostgreSQL một phiên giúp kiểm tra commit, rollback và dữ liệu sau khi mở lại. Để quan sát hai kết nối thật tranh khóa, dùng riêng test_live_lock_race theo README. Hai phiên bản khác nhau đến ngược thứ tự có thể cho lịch sử khác nhau, nhưng watermark cuối luôn là phiên bản mới nhất đã nhận thành công.

## Chọn cách khôi phục theo kênh

| Sự cố | Ai còn dữ liệu để thử lại? | Vì sao phục hồi được? |
|---|---|---|
| Poll lỗi ở trang 2 | Kho còn snapshot | Lượt sau quét từ khóa đầu. Trang 1 lặp lại được xử lý bằng watermark |
| Callback mất phản hồi | Client còn file JSON | Gửi lại đúng phiên bản tạo tối đa một hiệu ứng ghi |
| Excel lỗi DB ở dòng 31 | Người gửi còn workbook | 30 dòng đã commit được phân loại lại, dòng chưa xử lý tiếp tục được nhập |
| Máy dừng sau commit | PostgreSQL giữ data directory | Khi mở lại, kiểm tra heads và history trước khi cho client replay |

Trong lab, checkpoint giữa các trang chỉ tồn tại trong một lượt quét. Trạng thái phục hồi bền vững là dữ liệu nguồn và mốc trong DB đích. Nếu hai lần sửa nguồn đều diễn ra giữa hai lần đọc, snapshot chỉ còn trạng thái sau cùng. Để thu đủ mọi lần sửa cần nguồn cung cấp nhật ký thay đổi hoặc sự kiện bền vững. Một hàng đợi có thể giúp khi lưu lượng rất cao, nhưng cần thêm cách xác nhận sự kiện và chống ghi trùng tại DB.

## Khởi động, đọc log và debug

Với Docker, Compose dựng hai PostgreSQL có volume riêng, chạy migration một lần, rồi khởi động inventory, CDMS và worker. Các dịch vụ gọi nhau bằng tên nội bộ. Client trên máy dùng cổng loopback. Hướng dẫn chạy nằm trong README. Để tìm nguyên nhân khi tưởng dữ liệu bị mất, dùng thứ tự sau.

1. Đọc `/health/live` rồi `/health/ready`. Liveness chỉ cho biết ứng dụng trả lời. Readiness truy vấn bảng thật.
2. Ghi lại product_id, revision, số dòng Excel hoặc X-Request-ID. Trong log của worker tìm `scan complete` và nhóm kết quả. Lỗi trang có traceback cùng nguyên nhân.
3. So dữ liệu từ nguồn với `heads` và `history` bằng SQL ở README. Nếu watermark lớn hơn revision đầu vào, một lần bỏ qua là kết quả đúng.
4. Sau 503, phục hồi DB, gửi lại cùng đầu vào, so số dòng trước/sau. Sau lỗi validation, kiểm tra kiểu cột và mã có số 0 đầu trước khi sửa dữ liệu.
5. Xem evidence/failures.md để phân biệt sự cố đã thử, phạm vi mô phỏng và điều kiện cần cho kiểm chứng trên máy khác.

## Đọc kết quả tải

Chạy spike nhỏ trước rồi đọc JSON trong evidence/. Chương trình phát sản phẩm lên kho, chuyển bản đã được nguồn xác nhận qua callback và Excel. Worker scan đồng thời. So target với source_accepted, rồi kiểm tra missing, extra, duplicate, wrong_payload và wrong_head. Biểu đồ có thể dựng từ các mẫu [giây, số khóa đã phát, số khóa đã thấy trong DB]. Hiệu hai mẫu liên tiếp chia cho thời gian giữa hai mẫu cho biết tốc độ thực.

p95 của Excel đo thời gian xử lý cả file. p95 của callback đo một request. observed_commit_upper_bound đo đến lần truy vấn đầu tiên nhìn thấy dữ liệu, có cả độ trễ lấy mẫu. Đọc chế độ chạy trước khi so sánh hai con số. Để ước lượng giới hạn triển khai, đo lại qua socket thật với CPU, RAM, số kết nối và dữ liệu đầu vào đã ghi rõ.

## Tự xây lại từ thư mục trống

1. Tự đặt bài toán bảng giá sách. Chọn khóa và ai cấp phiên bản. Dùng giấy dự đoán kết quả của 9 đầu vào.
2. Vẽ hai bảng và mũi tên khóa ngoại. Chạy DB riêng, tạo migration rồi thử chèn trùng.
3. Viết một hàm quyết định thuần túy. Viết tiếp giao dịch lưu một sản phẩm. Chứng minh gửi cùng giá ba lần chỉ tạo một thay đổi.
4. Xây đường polling một trang. Thêm trang kế, lỗi ở giữa và restart. Vẽ ra khác biệt giữa con trỏ đọc và mốc phiên bản.
5. Thêm webhook và Excel, giữ cùng quy tắc ghi. Dùng một workbook mà giữa chừng có dòng thiếu khóa.
6. Tự đóng gói, dựng một môi trường sạch, cố ý mất phản hồi và thử tải với danh sách kết quả độc lập. Ghi một dự đoán sai của mình và test giúp tìm ra nó.
7. Đóng tài liệu, vẽ lại hệ thống và giải thích một lần ghi từ nguồn tới DB. Dùng P15 trong checklist cá nhân để tự đánh giá.
