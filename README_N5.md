# N5: KPI, hình và báo cáo Rome

N5 dùng dữ liệu sau QA, bộ ID được cấp và kết quả LLM lưu sẵn. Đặc tả tám KPI ở `reports/KPI_SPEC.md`. Giá chỉ tính ở snapshot cuối, ô trống là NaN; không tạo chuỗi thời gian giá. Kết quả mô tả mẫu, không suy rộng toàn Rome.

## Chạy riêng N5

Tại gốc repo, dùng Python theo `.python-version`:

```powershell
python -m pip install -r requirements-n5.txt
python run_n5.py
python -m unittest tests.test_kpi tests.test_pipeline_outputs -v
```

Không gọi mạng hoặc Gemini. Đầu vào: listings/calendar sau QA của bốn mốc, mapping trong `data/samples/` và `data/processed/llm_predictions.csv`. Kết quả: bảy `kpi_*.csv`, chín hình trong `figures/`, `reports/report.pdf` (tám trang) và `reports/n5_provenance.json` chứa hash để kiểm tra đầu vào/đầu ra. Báo cáo N5 còn cần nhóm thống nhất bên đặt hàng, câu hỏi và ghép với nội dung chung.

Nếu chưa có dự đoán, dùng `--allow-missing-llm` để xem trước. Nếu có dự đoán thật chưa đủ, dùng `--allow-partial-llm`; bảng ghi coverage và partial. Mặc định yêu cầu đúng bộ ID và đủ kết quả hợp lệ, không dùng baseline thay LLM.

## Cập nhật ngày 17/11/2026

- Nền `main`: `20189415fb20f516711ad86068aae4d848f8485a`.
- Bổ sung đúng bốn đầu ra N4 đã có ở `n4-llm-eval` tại `901c0d578e8675fe3879f7617026a8e523e48e63`: `baseline_predictions.csv`, `llm_predictions.csv`, `llm_cache.jsonl` vào `data/processed/` và `reports/llm_cost_estimate.csv`. Nội dung giữ nguyên từ N4; không gọi lại mô hình.
- Đối chiếu 1.000 dự đoán thành công với đúng bộ review/listing ID và kết quả trong cache. Positive: 840, mixed: 150, negative: 10; coverage 100%; K08 = 1%. Khía cạnh bị chê nhiều nhất: amenities 5,2%, comfort 5%, noise 4,3% (mẫu số 1.000 review).
- Tính lại hai bảng KPI LLM, K08 và sinh lại hình/PDF. K01-K07 kế thừa bảng đã commit trên nền, không tính lại từ gzip trong lần kiểm tra này vì kết nối hiện tại chỉ đọc được tệp văn bản. Các hash QA được giữ để lần chạy N5 đầy đủ kiểm tra trên máy nhóm.
- `manual_labels.csv` trên repo có 100 dòng nhưng sentiment đều trống; chưa có `evaluation_metrics.csv` và phân tích lỗi. Vì vậy chưa có Accuracy/F1 để đánh giá độ tin cậy. Không tự gán nhãn hoặc dùng dự đoán làm nhãn tay.

Phạm vi kiểm tra lần này: 62 test đã chạy và đạt (KPI, N4 và các kiểm tra đầu ra đọc được); test KPI độc lập; đối chiếu bảng LLM, cache và ID thật; kiểm tra tổng mẫu, lịch theo tháng, neighbourhood; sinh và kiểm tra tám trang PDF. Chưa chạy lại toàn pipeline từ raw hoặc test cần đọc gzip. Cần chạy đầy đủ lệnh test phía trên sau khi checkout nhánh trên máy nhóm.

## File giữ và file bỏ

Giữ `KPI_SPEC.md` (công thức), `n5_provenance.json` (kiểm tra hash), bảng KPI, hình và PDF theo yêu cầu bàn giao. Giữ mã nguồn, test và dependency cần tái lập.

Bỏ các bản log/chụp trạng thái cũ: `n5_all_tests.txt`, `n5_reproduction_tests.txt`, `n5_strict_mode.txt`, `n5_validation.json`, `n5_handover.json`, `N5_FILES.txt`. Nội dung minh bạch AI của N5 được gộp vào `AI_USAGE.md`; bỏ `reports/AI_USAGE_N5.md`. Không commit log mới hoặc bản sao dữ liệu thô. Thay đổi được đưa lên nhánh riêng để nhóm review trước khi gộp vào main.

Trước nộp: N4 xuất nhãn đã duyệt, chạy baseline/LLM evaluation và phân tích lỗi; chạy lại `python run_n5.py`. N1 hoàn thiện README/môi trường chung và kiểm tra `python run_pipeline.py --config configs/rome.yaml --skip-llm` trên clone sạch. Các phần này chưa được coi là đã hoàn tất trong cập nhật N5.
