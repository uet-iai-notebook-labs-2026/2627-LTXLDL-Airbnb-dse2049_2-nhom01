# Sử dụng AI trong dự án

## N1 — Khung dự án, cấu hình, tải dữ liệu

- **Công cụ:**
- **AI hỗ trợ việc gì:**
- **Prompt then chốt:**
- **AI sai ở đâu (nếu có):**
- **Kiểm chứng:**
- **Phần AI không làm:**
- **Người chịu trách nhiệm hiểu và giải thích:** Mộc Anh (N1).

## N2 — Kiểm tra dữ liệu thô, lọc mẫu

- **Công cụ:**
- **AI hỗ trợ việc gì:**
- **Prompt then chốt:**
- **AI sai ở đâu (nếu có):**
- **Kiểm chứng:**
- **Phần AI không làm:**
- **Người chịu trách nhiệm hiểu và giải thích:** Bắc (N2).

## N3 — Kiểm soát chất lượng dữ liệu (QA)

- **Công cụ:**
- **AI hỗ trợ việc gì:**
- **Prompt then chốt:**
- **AI sai ở đâu (nếu có):**
- **Kiểm chứng:**
- **Phần AI không làm:**
- **Người chịu trách nhiệm hiểu và giải thích:** Nguyên (N3).

## N4 — Nhãn tay, baseline, LLM và evaluate

- **Công cụ:** Claude Code (Claude Opus 5.5), ngày 25/10/2026.
- **AI hỗ trợ việc gì:** đọc hệ thống hiện có và file phân công; viết nháp `src/utils/text.py`, `src/baseline.py`, `src/llm.py`, `src/evaluate.py`, `prompts/review_extraction_v1.md`, `reports/labeling_guideline.md`, `src/manual_labels.py`, các file test N4 và khung `manual_labels.csv` / `manual_labels_overlap.csv` / `manual_labeling_sheet.xlsx`.
- **Prompt then chốt:**
- **AI sai ở đâu (nếu có):**
- **Kiểm chứng:** chạy toàn bộ test (`unittest discover`), chạy baseline trên 1.000 review thật, đọc lại các dự đoán sai của baseline; tự kiểm tra công thức Accuracy / Macro F1 / Cohen's kappa bằng ví dụ tính tay trong `tests/test_evaluate.py`.
- **Phần AI không làm:** không gán nhãn tay; 100 nhãn trong `data/samples/manual_labels.csv` do các thành viên tự gán theo guideline.
- **Người chịu trách nhiệm hiểu và giải thích:** Phúc (N4).

## N5 — KPI, hình, báo cáo và rà soát

- **Công cụ:** ChatGPT/Codex, ngày 17/11/2026 và 18/11/2026.
- **AI hỗ trợ việc gì:** hỗ trợ viết và chỉnh `src/kpi.py`, `src/viz.py`, `run_reporting.py`, test N5, đặc tả KPI, hướng dẫn và PDF; kiểm tra repo qua GitHub và chuẩn bị commit trên nhánh riêng theo yêu cầu của Long. ChatGPT/Codex xuất bản Google Sheet nhóm đã sửa, chạy mã chuyển đổi nhãn sẵn có, tính lại đánh giá bằng dự đoán N4 và cập nhật phần trình bày kết quả trong PDF. ChatGPT/Codex đọc lại hai review có bất đồng và đề xuất giữ nhãn của `14392036`, sửa nhãn chính của `157453309` theo ngữ cảnh về thang máy. Long yêu cầu áp dụng đề xuất vào repo. Đã chạy lại đánh giá và báo cáo theo nhãn chính đã cập nhật.
- **Prompt then chốt:** hoàn thiện N5 từ repo nhóm; giá chỉ ở mốc cuối và ô trống là missing; giữ ID giảng viên cấp; chỉ commit file cần thiết và báo file thêm mới; gộp khai báo AI vào file chung, giảm log/bàn giao trùng lặp.
- **AI sai ở đâu (nếu có):** hướng dẫn và báo cáo cũ ghi chờ LLM trên main, trong khi nhánh N4 đã có đủ kết quả; thay bằng đầu ra thật đã lưu. Bỏ dẫn chiếu Excel riêng và các mốc bàn giao cũ; báo cáo đọc trạng thái nhãn tay từ CSV hiện có.
- **Kiểm chứng:** test công thức/mẫu số, ID dạng chuỗi, missing/outlier, cửa sổ calendar và coverage; đối chiếu 1.000 dự đoán với mapping và cache; sinh hình/PDF từ KPI đã lưu, kiểm tra nội dung và bố cục. K01-K07 lần này kế thừa bảng đã commit; chưa chạy lại gzip/raw hoặc toàn pipeline. Phạm vi và hash đầu vào/đầu ra được ghi trong `reports/reporting_provenance.json`. Kiểm chứng bằng bộ ID chính thức, đối chiếu hai CSV với bản trên nhánh N5, chạy lại KPI từ dữ liệu QA và kiểm tra Accuracy, Macro F1, đồng thuận, kết quả phân tích lỗi và bố cục PDF.
- **Phần AI không làm:** không tự tạo nhãn tay, dự đoán hoặc cache; bốn đầu ra N4 được lấy nguyên nội dung từ nhánh n4-llm-eval. Không bịa Accuracy/F1. Nhóm cần tự đọc, chạy lại và giải thích trước khi nộp. Nhãn chính và nhãn gán chồng do nhóm nhập vào Sheet.
- **Người chịu trách nhiệm hiểu và giải thích:**
