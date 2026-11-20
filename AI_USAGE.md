# Sử dụng AI trong dự án

## N1 — Khung dự án, cấu hình, tải dữ liệu và hoàn thiện báo cáo

- **Công cụ:** ChatGPT/Codex.
- **AI hỗ trợ việc gì:** Hỗ trợ xây dựng và chỉnh sửa cấu hình, đường dẫn, script tải dữ liệu và điều phối pipeline; rà soát giao diện giữa các module; bổ sung code tính số liệu và biểu đồ phục vụ câu chuyện; hỗ trợ viết README, dàn trang Word và hoàn thiện bộ khung báo cáo kỹ thuật.
- **Prompt then chốt:** “chỉ dùng ID giảng viên cấp, không lấy mẫu lại”; “viết run_pipeline.py tương thích với các module”; “kiểm chứng A03 với Centro Storico và các vùng ngoài trung tâm”.
- **AI sai ở đâu (nếu có):** Có lúc khẳng định đã kiểm tra file khi chưa có bằng chứng kiểm tra đầy đủ; đề xuất công việc chưa sát trạng thái repo; ban đầu tạo cơ chế sinh PDF dù nhóm chọn biên soạn báo cáo riêng. Nhóm yêu cầu kiểm tra lại, bỏ phần sinh PDF. Hash provenance bị lệch sau khi README sửa trên GitHub, sau đó đã tính lại và kiểm tra.
- **Kiểm chứng:** Đối chiếu cấu hình với bốn snapshot và danh sách ID được cấp; chạy pipeline từ raw, kiểm tra QA, KPI, kết quả LLM và hình. Kiểm tra bản clone sạch bằng Python 3.13.7 và môi trường mới: tải đủ 16 file raw, 120/120 test đạt; 21 bảng CSV, nội dung 24 file gzip và 13 biểu đồ khớp bản đã commit; provenance không lệch hash. Lần kiểm chứng sử dụng cache LLM, không xác nhận gọi API thật. Báo cáo Word được dựng bản xem trước và kiểm tra bố cục từng trang.
- **Phần AI không làm:** Không quyết định thay nhóm về bên đặt hàng, đề tài và khuyến nghị cuối; không thu thập dữ liệu thực địa, xác nhận quan hệ nhân quả hoặc tự tạo lại mẫu ID. Trong phần hỗ trợ N1, AI không tự gán mới 100 nhãn tay hay tạo dự đoán LLM thay cho kết quả đã lưu. Nhóm chịu trách nhiệm đọc lại, phân tích và hoàn thiện báo cáo.
- **Người chịu trách nhiệm hiểu và giải thích:** Mộc Anh (N1).

## N2 — Kiểm tra dữ liệu thô, lọc mẫu

- **Công cụ:** Claude Code.
- **AI hỗ trợ việc gì:** đọc config, pipeline và khung dự án, giải thích N2 cần làm gì và đầu vào/đầu ra của từng bước; đọc thông tin bổ sung giảng viên gửi trong quá trình làm, đánh giá ảnh hưởng tới phần đang làm và tiến độ; gợi ý hướng viết `src/validate_raw.py` (manifest, cột bắt buộc, số cột, ID, GeoJSON, cột price ở mốc cuối) và `src/subset.py` (lọc đúng ID được cấp, giữ ID dạng chuỗi, đọc file lớn theo chunk, không trộn review giữa các mốc); gợi ý test cho các trường hợp ID thiếu, thừa, trùng, sai listing; gỡ những đoạn bị kẹt và giải thích lỗi khi test hoặc lệnh chạy thất bại; về sau tách nhỏ các hàm dài, đổi một số tên hàm nội bộ sang tiếng Việt và thêm docstring tiếng Việt cho test.
- **Prompt then chốt:** “đọc config, pipeline và khung dự án, giải thích N2 cần làm những gì”; “thông tin giảng viên vừa gửi có ảnh hưởng gì tới phần N2 và tiến độ hiện tại không”; “chỉ lọc theo ID được cấp, giữ ID dạng chuỗi, không trộn review giữa các mốc”; “hàm này dài, khó đọc, tách nhỏ và đặt tên dễ hiểu nhưng không đổi kết quả”.
- **AI sai ở đâu (nếu có):** code AI đề xuất ban đầu đúng nhưng dồn nhiều việc vào một hàm, lồng nhiều tầng nên khó đọc; phải yêu cầu viết gọn và tách hàm.
- **Kiểm chứng:** chạy test N2 (`test_raw_schema`, `test_subset`, `test_expected_counts`) và toàn bộ test sau mỗi lần sửa. Khi tách hàm và đổi tên, chạy lại validate và subset trên dữ liệu raw thật, đối chiếu số dòng và nội dung 12 file subset với bản trước khi sửa: giống hệt.
- **Phần AI không làm:** không tự viết toàn bộ thay; N2 viết và quyết định, AI chỉ hướng dẫn và sửa theo yêu cầu. Không chọn hay lấy mẫu lại ID; danh sách ID và số lượng kỳ vọng lấy từ file giảng viên cấp.
- **Người chịu trách nhiệm hiểu và giải thích:** Bắc (N2).


## N3 — QA, làm sạch và gắn cờ

- **Công cụ:** Claude (Claude Sonnet 5.5)
- **Phần AI hỗ trợ:** giải thích yêu cầu đề bài, hợp đồng tệp và các khái niệm QA (làm sạch, gắn cờ, missing, ngoại lai); đọc output subset của N2; liệt kê và hướng dẫn các mục cần viết `src/qa.py` (ép kiểu, gắn cờ `flag_*`, giữ `price_raw` / `comments_raw`, tạo `comments_clean`, bỏ cột thông tin cá nhân, thống kê lại và tổng hợp`reports/qa_report.csv`, `reports/qa_changes.csv`, `reports/data_dictionary.md`) và `tests/test_qa.py`; sửa `src/qa.py` theo góp ý review (cột `price` chỉ bắt buộc ở snapshot cuối, giữ dấu âm của giá, chỉ bỏ thẻ HTML thật trong review, dictionary ghi số cột theo từng snapshot và đúng chính sách ô rỗng)
- **Phần AI không làm:** không tự quyết các lựa chọn của nhóm (ngưỡng giá ngoại lai 5000 EUR, danh sách cột bị bỏ,) — các mục này nêu trong PR để nhóm chốt; không tự gộp PR; các lỗi cần sửa do người review của nhóm phát hiện, AI chỉ phát hiện và hướng dẫn sửa.AI không tự viết toàn bộ các hàm trong qa.py.
- **Kiểm chứng:** chạy `python -m unittest tests.test_qa -v` (20 test) và toàn bộ test của repo; chạy `python -m src.qa` trên dữ liệu Rome thật và đối chiếu với subset: số dòng và `review_id` / `listing_id` không đổi ở cả 4 snapshot, mỗi snapshot vẫn đủ 1.000 review `Mẫu LLM` và 100 review `Nhãn tay`, snapshot cuối có 20 dòng thiếu giá; xác nhận các test mới báo lỗi trên bản `qa.py` cũ trước khi sửa; tự mở `qa_report.csv` và `data_dictionary.md` để đọc lại.
- **Thành viên chịu trách nhiệm hiểu và giải thích:** Nguyên (N3).


## N4 — Nhãn tay, baseline, LLM và evaluate

- **Công cụ:** Claude Code (Claude Opus 5.5), ngày 25/10/2026.
- **AI hỗ trợ việc gì:** đọc hệ thống hiện có và file phân công; viết nháp `src/utils/text.py`, `src/baseline.py`, `src/llm.py`, `src/evaluate.py`, `prompts/review_extraction_v1.md`, `reports/labeling_guideline.md`, `src/manual_labels.py`, các file test N4 và khung `manual_labels.csv` / `manual_labels_overlap.csv` / `manual_labeling_sheet.xlsx`.
- **Prompt then chốt:** Đọc codebase hiện có và file phân công công việc của nhóm N4; từ đó triển khai bộ khung xử lý text (src/utils/text.py), mô hình baseline (baseline.py), pipeline gọi LLM (llm.py), script đánh giá (evaluate.py) kèm prompt trích xuất review, guideline gán nhãn tay, template file CSV/XLSX và unit test tương ứng.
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
- **Người chịu trách nhiệm hiểu và giải thích:** Long (N5).