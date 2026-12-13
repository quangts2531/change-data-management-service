| Ca tuần tự trên cùng K | Quyết định | Tổng dòng thay đổi | Mốc cao nhất |
|---|---|---:|---:|
| T1 nhận v1 A lần đầu | Ghi mới | 1 | 1 |
| T2 nhận lại v1 A qua hai kênh khác | Trùng, không thêm | 1 | 1 |
| T3 nhận v2 B | Ghi thay đổi | 2 | 2 |
| T4 nhận lại v1 A | Cũ, bỏ qua | 2 | 2 |
| T5 nhận v4 B | Nội dung giữ nguyên, chỉ tăng mốc | 2 | 4 |
| T6 nhận v3 C | Cũ dù khác nội dung | 2 | 4 |
| T7 nhận v4 C | Xung đột cùng phiên bản, báo lỗi | 2 | 4 |
| T8 nhận v5 A | Trở về giá trị A vẫn là thay đổi mới | 3 | 5 |
| T9 thiếu khóa hoặc phiên bản | Từ chối, không thay đổi trạng thái | 3 | 5 |

AC01 contract/seed; AC02 Compose clean start; AC03 poll scans; AC04 callback replay; AC05 workbook replay; AC06 T1–T9 and concurrent writers; AC07 component outages; AC08 three-channel overlap and spike; AC09 Git and fresh checkout; AC10 demo, feature status, lessons and dependencies. Runtime evidence belongs in evidence/.
