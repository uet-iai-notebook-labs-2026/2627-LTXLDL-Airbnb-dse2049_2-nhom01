# Bổ sung minh bạch AI cho phần N5

Tài liệu này để nhóm rà soát và ghép vào AI_USAGE.md chung, không thay thế khai báo của các thành viên khác.

## Công cụ và công việc

ChatGPT/Codex hỗ trợ viết src/kpi.py, src/viz.py, run_n5.py, test N5, đặc tả KPI, hướng dẫn và bản báo cáo N5 xem trước. Đọc GitHub qua kết nối được cấp quyền; chỉ dùng thao tác GET/read, không push/merge/comment.

## Yêu cầu then chốt của người dùng

- Làm lại N5 mới dựa trên repo nhóm vì bản bàn giao cũ bị mất/lỗi.
- Trong quá trình xem repo, chỉ kiểm tra, không sửa nội dung trên GitHub.
- Giá chỉ phân tích ở mốc cuối; ô trống là missing; giữ ID mẫu giảng viên cấp.

Đây là bản ghi hỗ trợ phần N5; nhóm cần bổ sung lịch sử prompt thực của các phần khác để hoàn thiện mẫu 5-10 prompt theo đề bài, không tự bịa thêm hội thoại.

## Điểm đã sửa từ bản trước

- Bản trước ghi 100 nhãn chưa gán theo CSV cũ; Excel người dùng gửi riêng đã điền đủ 100 nhãn chính và 15 lượt gán chồng. Bản mới phân biệt hai nguồn và ghi phần còn chờ duyệt.
- Bản mới thêm KPI theo neighbourhood_cleansed; giữ riêng các ô phân tích A01-A08.
- Tách gói chỉ chứa file N5 để tránh chép đè bản chụp N1-N4 khi upload.

## Kiểm chứng

- Đối chiếu 78 blob của bản sao nền với SHA trên GitHub.
- Kiểm thử độc lập mẫu số, missing/outlier, cửa sổ calendar, ID dạng chuỗi, coverage và hợp đồng LLM.
- Chạy N5 từ QA, kiểm tra bảng/hình/PDF, thử lại từ thư mục giải nén sạch và so hash đầu ra.
- Không tự tạo nhãn tay cuối cùng, dự đoán Gemini, cache hay Accuracy/F1. Không khẳng định đã kiểm thử trên Windows khi chưa có môi trường đó.

Nhóm cần đọc, chạy và giải thích được mọi đoạn mã/số liệu trước khi nộp và vấn đáp.
