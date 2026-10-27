# Bàn giao N4 → N5 (và cả nhóm)

## N4 đã làm

- `src/utils/text.py`: làm sạch text review (bỏ `<br/>`, HTML entity, khoảng trắng thừa); danh sách nhãn chốt chung `SENTIMENTS`, `ASPECTS` và schema dự đoán `PREDICTION_COLUMNS`.
- `src/baseline.py`: baseline theo từ điển (khen/chê có trọng số, xử lý phủ định, câu báo nhược điểm như “only problem”, “a bit”), gán aspect theo mệnh đề, đoán ngôn ngữ bằng stop word. Không gọi LLM.
- `src/llm.py`: gọi Gemini REST bằng `requests` (không thêm thư viện), JSON schema bắt buộc, temperature 0, batch 10 review/request, rate limit theo RPM, retry có backoff (tôn trọng `Retry-After`), cache JSONL theo khóa `sha256(review_id, text, model, prompt_version, prompt_hash)`, ghi model version thật từ API. Review lỗi được thử lại riêng; vẫn lỗi thì ghi `status=error`, không làm hỏng batch. Sai key (HTTP 401/403) thì dừng ngay.
- `src/evaluate.py`: Accuracy, Macro F1, precision/recall/F1 từng lớp, confusion matrix, F1 aspect, độ phủ, độ chính xác ngôn ngữ, Cohen's kappa trên review gán chồng; phân tích lỗi LLM. Dự đoán lỗi tính là sai, không bị bỏ qua.
- `prompts/review_extraction_v1.md`, `reports/labeling_guideline.md`.
- Khung nhãn tay trong `data/samples/` (xem mục **Việc cả nhóm cần làm**).

## Input

- Review sau QA của N3: `PATHS.processed_reviews_file(<snapshot cuối>)`. Review giống hệt nhau ở 4 snapshot (đã kiểm tra: 0 khác biệt), nên chỉ đọc snapshot cuối, mỗi review một dòng.
- Cột text ưu tiên: `comments_clean` → `comments_raw` → `comments`. Cần có `review_id`, `listing_id`.
- Cờ `Mẫu LLM` / `Nhãn tay` luôn lấy từ `data/samples/review_ids.csv`, không phụ thuộc N3 có giữ cột cờ hay không.
- Khi N3 chưa xong, mọi lệnh N4 có `--from-subset` để tạm đọc subset của N2 (có log cảnh báo). `run_pipeline.py` không dùng chế độ này.

## Output

| File | Grain / khóa | Ghi chú |
|---|---|---|
| `data/processed/baseline_predictions.csv` | 1 dòng / review, `review_id` | 1.000 review `Mẫu LLM` |
| `data/processed/llm_predictions.csv` | 1 dòng / review, `review_id` | 1.000 review, có `status`, `error`, `model`, `prompt_version` |
| `data/processed/llm_cache.jsonl` | 1 dòng / câu trả lời thành công | Sẽ commit **sau khi nhóm gán xong nhãn tay** (cache chứa dự đoán LLM cho cả 100 review nhãn tay) để `--skip-llm` chạy lại được |
| `data/processed/evaluation_metrics.csv` | `method, metric, label, predicted_label, value` | method: `baseline`, `llm`, `annotator_agreement` |
| `reports/llm_error_analysis.csv` | 1 dòng / review lệch nhãn tay | `error_category`: `missed_complaint`, `over_flagged_complaint`, `severity_confusion`, `aspect_only`, `llm_failed` |
| `reports/llm_cost_estimate.csv` | 1 dòng | token thật từ `usageMetadata`, chi phí ước tính và dự phóng cho 5.000 review |

Schema dự đoán chung (baseline và LLM giống nhau):
`review_id, sentiment, language, positive_aspects, negative_aspects, method, listing_id, model, prompt_version, status, error`

- `sentiment` ∈ `positive | mixed | negative` (rỗng khi `status=error`).
- Aspect ngăn cách bằng `|`, sắp xếp; danh sách: `location, cleanliness, host, check_in, comfort, amenities, noise, value, space`.
- **N5 (KPI dùng LLM):** chỉ lấy dòng `status == "ok"`; nối vùng qua `listing_id` → `analysis_area`.

## Lệnh chạy (tại gốc repo)

```powershell
# Baseline
.\.venv\Scripts\python.exe -m src.baseline
# LLM: thử 20 review trước để kiểm tra key/chi phí, sau đó chạy đủ (đã có cache thì không gọi lại)
.\.venv\Scripts\python.exe -m src.llm --limit 20
.\.venv\Scripts\python.exe -m src.llm
.\.venv\Scripts\python.exe -m src.llm --cache-only
# Evaluate (chỉ chạy được khi đủ 100 nhãn tay)
.\.venv\Scripts\python.exe -m src.evaluate
# Test
.\.venv\Scripts\python.exe -m unittest discover -s tests -p 'test_*.py' -v
```

Thêm `--from-subset` vào các lệnh trên khi chưa có output QA của N3.
API key: đặt `GEMINI_API_KEY` trong biến môi trường hoặc file `.env` (đã nằm trong `.gitignore`). Key chỉ gửi qua header `x-goog-api-key`, không xuất hiện trong URL, cache hay output.

Tham số LLM có giá trị mặc định trong `DEFAULT_SETTINGS` của `src/llm.py` (model `gemini-3.8-flash` — `gemini-2.5-flash` đã trả 404 cho tài khoản mới; `thinkingLevel=low`; batch 20, 10 request/phút, retry 3 lần, giá token để ước tính chi phí — cần cập nhật theo bảng giá của model). Có thể đổi tạm qua dòng lệnh: `--batch-size 50`, `--model <tên>`. Muốn đổi thì thêm khóa tương ứng vào mục `llm:` của `configs/rome.yaml` (`model`, `batch_size`, `requests_per_minute`, …) sau khi báo N1; `config.py` hiện cho phép khóa thêm.

## Kết quả kiểm tra (25/10/2026)

- Test của N4 dùng session Gemini giả, không gọi mạng: hết quota (429) và Gemini quá tải (503/timeout) đều dừng gọn, giữ kết quả đã có và báo lỗi để chạy tiếp.
- Baseline trên 1.000 review thật (đọc từ subset): 839 positive, 151 mixed, 10 negative; 998 `en` (sau khi sửa lỗi cụm “a bit”/“only problem” bị cộng hai lần với từ chê, 4 review từ negative về mixed).
- Gemini thật (`gemini-3.8-flash`): đã có 653/1.000 review trong cache trên máy N4, 0 review lỗi định dạng; phần còn lại chạy tiếp khi server Google hết quá tải.
- Đã đối chiếu với `reviews_<snapshot>.csv.gz` trên nhánh `n3-qa`: `comments_clean` của N3 cho text giống hệt bản subset (0/5.000 khác), nên cache dùng lại được sau khi merge QA.
- `src.evaluate` hiện dừng có chủ đích với lỗi “100 chưa gán sentiment” cho đến khi nhóm gán xong nhãn tay.

## Việc cả nhóm cần làm — gán nhãn tay

1. Đọc `reports/labeling_guideline.md` và chốt guideline (đặc biệt ranh giới positive/mixed).
2. N4 tải `data/samples/manual_labeling_sheet.xlsx` lên Google Drive (mở bằng Google Sheets) và chia sẻ quyền chỉnh sửa. Mỗi người lọc cột `annotator` theo mã của mình (N1–N5): 20 review chính + 3 review gán chồng (dòng tím), chỉ điền ô nền vàng. **Không xem dự đoán baseline/LLM trước khi gán xong.**
3. Gán xong: tải tab "Gán nhãn" về dạng CSV rồi chạy `python -m src.manual_labels <file.csv>` để tạo `manual_labels.csv` và `manual_labels_overlap.csv`.
4. Người duyệt rà lại; N4 phân xử bất đồng.

## Đề nghị gửi owner khác (N4 không tự sửa)

- **N1:** `requirements.txt` đang mã hóa UTF-16 (pip trên một số máy đọc lỗi) và chứa cả môi trường Jupyter; N4 chỉ cần `pandas`, `numpy`, `requests`, `python-dotenv`, `PyYAML` (đều đã có). Có thể thêm vào `paths.py`: `llm_cost_estimate_file`, `manual_labels_overlap_file`, `labeling_guideline_file` — hiện N4 tự ghép từ `reports_dir` / `samples_dir`.
- **N3:** giữ `review_id`, `listing_id` dạng chuỗi và tạo `comments_clean` trong `reviews_<snapshot>.csv.gz`; nếu đổi tên cột text, báo N4.
- **N5:** xem schema ở mục **Output**; thứ tự trong pipeline là baseline → llm → evaluate → kpi.
