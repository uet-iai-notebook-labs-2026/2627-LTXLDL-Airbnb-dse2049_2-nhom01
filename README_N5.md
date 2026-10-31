# N5 Rome - mã KPI, biểu đồ và báo cáo mới

Nền đã kiểm tra trực tiếp trên GitHub ngày 31/10/2026 (giờ Việt Nam): `main` tại `d3fdc688a80ab007fa1de17be3a34aef0775d04d`. Đã đối chiếu đủ 78 blob với bản sao dùng chạy N5. Hai PR revert #3 và #4 còn mở, chưa hoàn tác N3/N4. Thông tin này là ảnh chụp trạng thái lúc kiểm tra, không tự cập nhật theo GitHub.

**Có thể đưa phần N5 này lên nhánh riêng để review. Chưa phải bản nộp cuối toàn nhóm:** dự đoán LLM, cache và evaluation chưa có trên nền repo. K08 giữ trống; 2 hình LLM hiển thị trạng thái chờ, không giả kết quả.

## 1. Chọn đúng gói

- **N5_Rome_de_upload.zip:** chỉ chứa file N5, có sẵn 7 bảng KPI, 9 hình và PDF xem trước. Giải nén rồi chép các thư mục/file bên trong vào repo nhóm, giữ đúng đường dẫn. Chỉ các module N5 rỗng trên nền (`src/kpi.py`, `src/viz.py`) được thay thế; không kèm file N1-N4 để ghi đè nhầm.
- **N5_Rome_chay_thu.zip:** bản sao `main` đã đối chiếu, cộng phần N5; dùng chạy thử độc lập, không tải nguyên gói lên repo. Không có raw, `.env`, khóa API, cache hay dự đoán LLM.

Hai ZIP có file/thư mục của repo ngay ở tầng đầu; không có thư mục bao ngoài `N5_upload` cần bỏ đi. `src` chỉ chứa kpi.py và viz.py trong gói upload; gói upload cần repo nhóm làm nền để chạy.

## 2. Chạy trên Windows / PowerShell

Mở terminal ở thư mục có `run_n5.py`, `configs/` và `src/`. Với gói upload, trước hết chép nó vào bản repo đã có QA N3.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-n5.txt
.\.venv\Scripts\python.exe run_n5.py --allow-missing-llm
.\.venv\Scripts\python.exe -m unittest tests.test_kpi tests.test_pipeline_outputs -v
```

Không cần kích hoạt venv hoặc gọi Gemini khi chạy N5. Lệnh dùng đường dẫn đầy đủ đến Python để tránh lỗi execution policy của PowerShell.

Đã kiểm thử tại môi trường ghi trong `reports/n5_validation.json`; chưa kiểm thử trực tiếp trên Windows/Python 3.13.7 của Long. File `.python-version` và `requirements.txt` của N1 được giữ nguyên; dependency riêng N5 nằm trong `requirements-n5.txt`, nhóm trưởng cần tích hợp vào môi trường chung trước khi chốt nộp.

## 3. Đầu ra

| File | Nội dung |
|---|---|
| `data/processed/kpi_summary.csv` | 8 KPI; K08 trống khi chờ LLM |
| `data/processed/kpi_by_snapshot.csv` | Các mốc trong config, chỉ KPI không dùng giá |
| `data/processed/kpi_by_area.csv` | A01-A08, chỉ mốc cuối; giá, mẫu số, missing/outlier |
| `data/processed/kpi_by_neighbourhood.csv` | KPI theo `neighbourhood_cleansed`, chỉ mốc cuối |
| `data/processed/kpi_calendar_month.csv` | Calendar mốc cuối theo tháng, ghi mẫu số |
| `data/processed/kpi_llm_sentiment.csv` | Sentiment theo vùng và ALL; coverage rõ ràng |
| `data/processed/kpi_llm_aspects.csv` | Các khía cạnh bị chê, một review có thể nhắc nhiều khía cạnh |
| `figures/spatial/`, `temporal/`, `llm/` | 9 PNG, gồm 2 hình trạng thái khi vắng LLM |
| `reports/report.pdf` | Báo cáo N5 xem trước 8 trang, câu hỏi Q1-Q5 đề xuất |
| `reports/n5_provenance.json` | Hash đầu vào, bảng KPI, mã N5; config và phiên bản runtime |
| `reports/n5_handover.json` | SHA nền, trạng thái nhãn tay, phần còn chờ |
| `reports/n5_validation.json` | Kết quả chạy kiểm tra và tái lập của gói này |

Kết quả đối chiếu mốc cuối: 1.000 listing, 875 nguyên căn; 20 giá thiếu, 1 giá gắn cờ ngoại lai; trung vị 173 EUR/đêm trên 979 giá hợp lệ. Đây là mẫu giảng viên cấp, không đại diện toàn thành phố. Quy tắc cụ thể ở `reports/KPI_SPEC.md`.

## 4. Phần nhãn tay và N4

Excel nhóm gửi riêng đã điền **100 nhãn chính + 15 lượt gán chồng**, đúng bộ ID được cấp. Có 2 bất đồng sentiment cần duyệt: `14392036` và `157453309`; khía cạnh cũng cần rà soát. File CSV trên nền repo vẫn là bản chưa điền. Gói này không tự thay nhãn chính thức của N4 hoặc tự phân xử bất đồng.

Các file N4 cần bàn giao vào đúng đường dẫn đã quy định trong `src.paths`: `data/processed/llm_predictions.csv`, `llm_cache.jsonl`, `evaluation_metrics.csv`, CSV nhãn đã duyệt và báo cáo lỗi/chi phí. N5 đọc dự đoán/evaluation có sẵn, không tự gọi API hay chạy evaluate thay N4.

Sau khi N4 bàn giao:

```powershell
.\.venv\Scripts\python.exe run_n5.py
.\.venv\Scripts\python.exe -m unittest tests.test_kpi tests.test_pipeline_outputs -v
```

Mặc định dừng nếu thiếu file LLM, ID sai, trùng ID, nhãn/aspect sai hoặc chưa đủ dự đoán thành công. Muốn xem thử **dữ liệu LLM thật một phần**, chạy `run_n5.py --allow-partial-llm`; kết quả ghi `partial` và coverage. `--allow-missing-llm` chỉ cho vắng file, không bỏ qua một file có sẵn nhưng lỗi/chưa đủ. Không dùng baseline thay LLM.

K08 đủ dự đoán không đồng nghĩa báo cáo toàn nhóm đã hoàn tất: vẫn phải có đánh giá mô hình, phân tích lỗi, chi phí, QA và kiểm thử toàn pipeline.

## 5. Đưa lên nhánh riêng

1. Cập nhật repo sau khi kiểm tra không có thay đổi cục bộ chưa lưu: `git switch main`, rồi `git pull --ff-only origin main`.
2. Tạo nhánh mới: `git switch -c n5-kpi-viz`. Nếu nhánh đã tồn tại, chuyển sang nhánh đó và kiểm tra nền; không tạo lại hoặc ghi đè nhánh.
3. Giải nén **gói upload**, chép toàn bộ nội dung tầng đầu vào thư mục repo, cho phép ghép thư mục `src`, `tests`, `assets`, `reports`, `figures`, `data`.
4. Xem `git status` và `git diff --stat`. Danh sách dự kiến ở `reports/N5_FILES.txt`. Nếu xuất hiện thay đổi file N1-N4 ngoài `src/kpi.py`/`src/viz.py`, dừng để kiểm tra cách chép.
5. Chạy N5 và test theo mục 2; mở `reports/report.pdf` kiểm tra.
6. Chỉ add đúng các file trong danh sách N5; commit và push nhánh. Tạo Draft PR `n5-kpi-viz` → `main`, ghi rõ phần LLM đang chờ đầu ra N4, để người được phân công review.

Nếu dùng giao diện web: chọn đúng nhánh N5, vào Upload files tại thư mục gốc repo; kéo các thư mục/file **bên trong** thư mục đã giải nén vào trang upload. Không tải chính file ZIP lên thay mã nguồn. Sau upload, xác nhận `src/kpi.py` nằm đúng đường dẫn này, không thành `N5_upload/src/kpi.py`.

Gói này chưa tạo nhánh, commit, PR hoặc thay đổi GitHub. Mã N5 có `run(config, paths)` để N1 gọi từ pipeline chung; `run_n5.py` chỉ chạy phần N5 từ dữ liệu QA có sẵn, không thay `run_pipeline.py`.

## 6. Trước khi nộp cuối

- N4 duyệt nhãn và bàn giao đủ LLM/evaluation; chạy lại N5 không dùng cờ xem trước.
- Nhóm thống nhất bên đặt hàng, câu hỏi trung tâm và Q1-Q5; các nội dung này hiện là đề xuất biên tập.
- Ghép nội dung `reports/AI_USAGE_N5.md` vào `AI_USAGE.md` chung; cập nhật README/môi trường theo phần N1 phụ trách.
- Chạy pipeline từ clone sạch và raw/cache thật; kiểm thử hiện tại chỉ xác nhận phần N5 chạy từ QA đã commit.
- Báo cáo toàn nhóm tối đa 10 trang theo đề bài; PDF trong gói là báo cáo phần N5 để review, không khẳng định thay thế báo cáo toàn nhóm.

Nguồn dữ liệu: Inside Airbnb, CC BY 4.0; thành phố và bốn ngày trong config. Yêu cầu môn học: https://courses.iaidev.com/programming-for-data-processing/2627-1/projects/project_airbnb.html.
