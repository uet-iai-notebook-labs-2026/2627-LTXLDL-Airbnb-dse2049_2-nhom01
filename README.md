# Inside Airbnb Rome — Pipeline phân tích dữ liệu lưu trú ngắn hạn

Bài tập lớn cuối kỳ môn **Lập trình xử lý dữ liệu (UET.DSE2049)**, học kỳ 1, năm học 2026–2027.
Đề bài: [Bài tập lớn Inside Airbnb](https://courses.iaidev.com/programming-for-data-processing/2627-1/projects/project_airbnb.html).

## Tổng quan

Dự án phân tích dữ liệu [Inside Airbnb](https://insideairbnb.com/) của **Rome (Ý)** tại 4 mốc thời gian. Toàn bộ quá trình được tổ chức thành một **pipeline** (chuỗi các bước xử lý chạy nối tiếp, tự động) và chạy bằng **một lệnh duy nhất**:

1. **Thu thập và kiểm tra dữ liệu thô:** tải dữ liệu từ Inside Airbnb, kiểm tra cấu trúc và tính toàn vẹn của file.
2. **Lọc mẫu:** giữ đúng 1.000 listing và 5.000 review được giảng viên giao.
3. **Kiểm soát chất lượng (QA):** chuẩn hóa kiểu dữ liệu, gắn cờ giá trị thiếu, lỗi, trùng lặp; ghi lại mọi thay đổi.
4. **Phân tích review:** dùng **LLM** (mô hình ngôn ngữ lớn, cụ thể là Google Gemini) xác định cảm xúc và khía cạnh được khen/chê. Kết quả được đánh giá với một **baseline** dựa trên từ khóa và với 100 nhãn do nhóm gán tay.
5. **Báo cáo:** tính 8 **KPI** (chỉ số đo lường chính), vẽ 9 biểu đồ và xuất báo cáo PDF.

**Câu hỏi phân tích:** trong mẫu được giao, các khu vực khác nhau thế nào về giá, mức độ khả dụng (còn phòng trống) và trải nghiệm khách, và đâu là điểm cần ưu tiên cải thiện?

## Bắt đầu nhanh

```powershell
git clone https://github.com/uet-iai-notebook-labs-2026/2627-LTXLDL-Airbnb-dse2049_2-nhom01.git
cd 2627-LTXLDL-Airbnb-dse2049_2-nhom01
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python run_pipeline.py --skip-llm
```

Lệnh cuối chạy toàn bộ pipeline **không cần API key**, vì kết quả LLM đã được lưu sẵn trong repo. Báo cáo cuối: [reports/report.pdf](reports/report.pdf).

---

## Mục lục

1. [Thông tin nhóm](#1-thông-tin-nhóm)
2. [Thuật ngữ riêng của dự án](#2-thuật-ngữ-riêng-của-dự-án)
3. [Dữ liệu](#3-dữ-liệu)
4. [Cài đặt](#4-cài-đặt)
5. [Cách chạy](#5-cách-chạy)
6. [Kiến trúc pipeline](#6-kiến-trúc-pipeline)
7. [Cấu hình](#7-cấu-hình)
8. [KPI và kết quả chính](#8-kpi-và-kết-quả-chính)
9. [Phân tích review bằng LLM](#9-phân-tích-review-bằng-llm)
10. [Chính sách kiểm soát chất lượng dữ liệu](#10-chính-sách-kiểm-soát-chất-lượng-dữ-liệu)
11. [Danh sách đầu ra](#11-danh-sách-đầu-ra)
12. [Kiểm thử](#12-kiểm-thử)
13. [Cấu trúc thư mục](#13-cấu-trúc-thư-mục)
14. [Xử lý sự cố](#14-xử-lý-sự-cố)
15. [Sử dụng AI, nguồn dữ liệu và nộp bài](#15-sử-dụng-ai-nguồn-dữ-liệu-và-nộp-bài)

---

## 1. Thông tin nhóm

| | |
|---|---|
| **Lớp** | UET.DSE2049 2 |
| **Nhóm** | Nhóm 1 |
| **Mã dữ liệu** | `DSE2049-C02-G01-rome` |
| **Thành phố** | Rome, vùng Lazio, Ý (tiền tệ EUR) |
| **Bốn mốc dữ liệu** | 2025-09-14 · 2025-12-16 · 2026-03-24 · 2026-06-20 |
| **Stakeholder (đề xuất)** | Đơn vị vận hành lưu trú ngắn hạn tại Rome — xem [reports/KPI_SPEC.md](reports/KPI_SPEC.md) |

| Họ tên | MSSV | GitHub | Vai trò | Phụ trách |
|---|---|---|---|---|
| Vũ Mộc Anh | 25024075 | [mocanh1107](https://github.com/mocanh1107) | Trưởng nhóm (N1) | Khung dự án, cấu hình, tải dữ liệu, điểm chạy chính (`config.py`, `paths.py`, `download.py`, `run_pipeline.py`) |
| Phạm Xuân Bắc | 25024081 | [phamxuanbac0910](https://github.com/phamxuanbac0910) | N2 | Kiểm tra dữ liệu thô, lọc mẫu theo ID (`validate_raw.py`, `subset.py`) |
| Nguyễn Trung Nguyên | 25022966 | [nnzz12099](https://github.com/nnzz12099) | N3 | QA, báo cáo chất lượng, từ điển dữ liệu (`qa.py`) |
| Nguyễn Ngọc Phúc | 25022983 | [nguyenngocphuc23062007](https://github.com/nguyenngocphuc23062007) | N4 | Nhãn tay, baseline, LLM, đánh giá (`baseline.py`, `llm.py`, `evaluate.py`) |
| Trần Thành Long | 25022921 | [25022921Long](https://github.com/25022921Long) | N5 | KPI, trực quan hóa, báo cáo PDF (`kpi.py`, `viz.py`) |

---

## 2. Thuật ngữ riêng của dự án

| Thuật ngữ | Nghĩa |
|---|---|
| **Listing** | Một chỗ ở đăng trên Airbnb (căn hộ, phòng riêng…), định danh bằng `listing_id` |
| **Snapshot (mốc)** | Một lần Inside Airbnb thu thập dữ liệu; dự án dùng 4 snapshot |
| **Calendar** | Lịch 365 ngày tới của mỗi listing, cho biết từng ngày còn đặt được (`available`) hay không |
| **Ô phân tích (A01–A08)** | 8 vùng hình chữ nhật trên bản đồ do giảng viên chia; **không phải** quận hành chính |
| **Cờ (`flag_*`)** | Cột kiểu đúng/sai đánh dấu dòng có vấn đề (ví dụ `flag_missing_price`); dòng được giữ lại chứ không bị xóa |
| **Nhãn tay** | Nhãn cảm xúc và khía cạnh do thành viên tự gán cho 100 review, dùng làm chuẩn (ground truth) để đánh giá LLM và baseline |

---

## 3. Dữ liệu

**Dữ liệu thô** từ Inside Airbnb gồm 4 file mỗi snapshot: `listings.csv.gz`, `calendar.csv.gz`, `reviews.csv.gz` và `neighbourhoods.geojson` (ranh giới khu vực hành chính), tổng khoảng **1,4 GB** cho 4 snapshot. Dữ liệu thô không được commit vào repo (thư mục `data/raw/` nằm trong `.gitignore`). Pipeline tự tải về ở lần chạy đầu.

**Dữ liệu giảng viên giao** (thư mục `data/samples/`):

| File | Nội dung |
|---|---|
| [listing_ids.csv](data/samples/listing_ids.csv) | 1.000 listing cần phân tích, mỗi listing gắn với một ô phân tích |
| [review_ids.csv](data/samples/review_ids.csv) | 5.000 review; cột `Mẫu LLM` đánh dấu 1.000 review cho LLM, cột `Nhãn tay` đánh dấu 100 review gán nhãn tay |
| [analysis_areas.csv](data/samples/analysis_areas.csv) | Tọa độ ranh giới (bounding box) của 8 ô phân tích |

Sau khi lọc, mỗi snapshot có đúng **1.000 listing**, **365.000 dòng calendar** (1.000 listing × 365 ngày) và **5.000 review**.

> Kết quả chỉ mô tả **mẫu được giao**, không suy rộng cho toàn bộ thị trường Airbnb tại Rome.

---

## 4. Cài đặt

**Yêu cầu:** Python **3.13.7** (ghi trong [.python-version](.python-version)), khoảng 2 GB dung lượng trống, kết nối Internet cho lần chạy đầu.

```powershell
git clone https://github.com/uet-iai-notebook-labs-2026/2627-LTXLDL-Airbnb-dse2049_2-nhom01.git
cd 2627-LTXLDL-Airbnb-dse2049_2-nhom01

python -m venv .venv
.venv\Scripts\activate             # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
```

Mọi thư viện được ghim phiên bản trong [requirements.txt](requirements.txt) để kết quả tái lập được trên máy khác. Thư viện chính: `pandas`, `numpy`, `matplotlib`, `reportlab` (tạo PDF), `PyYAML`, `requests`, `python-dotenv`.

> **Linux/macOS:** xóa dòng `pywinpty` trong `requirements.txt` trước khi cài. Đây là gói chỉ dành cho Windows (phụ thuộc của Jupyter); pipeline không sử dụng.

### API key của Gemini

Bước LLM là một phần bắt buộc của dự án. Nhóm đã gọi Gemini cho đủ 1.000 review và lưu kết quả trong cache (`data/processed/llm_cache.jsonl`). Vì vậy **chạy lại pipeline không cần API key** (dùng `--skip-llm`). Chỉ cần API key khi muốn gọi lại **Google Gemini API** bằng khóa riêng. Sao chép `.env.example` thành `.env` và điền khóa:

```dotenv
GEMINI_API_KEY=your-api-key
```

Mã nguồn chỉ đọc khóa từ biến môi trường `GEMINI_API_KEY` (hoặc file `.env`), không ghi khóa vào code hay log. File `.env` đã nằm trong `.gitignore`.

---

## 5. Cách chạy

### Chạy toàn bộ pipeline

```powershell
python run_pipeline.py              # gồm cả bước gọi LLM, cần GEMINI_API_KEY
python run_pipeline.py --skip-llm   # không gọi API, dùng kết quả LLM đã lưu
```

| Tùy chọn | Ý nghĩa |
|---|---|
| `--skip-llm` | Bước LLM chỉ đọc **cache** (file lưu sẵn kết quả LLM đã trả về), không gọi API, không cần API key, không phát sinh chi phí. Khuyến nghị dùng khi chấm bài hoặc kiểm tra tái lập. |
| `--config PATH` | Chỉ định file cấu hình khác (mặc định `configs/rome.yaml`). |

Khi chạy không có `--skip-llm`, pipeline chỉ gọi API cho các review **chưa có trong cache**. Cache hiện đã đủ 1.000/1.000 review nên lệnh này không phát sinh request mới. Cache tự hết hiệu lực khi đổi model, prompt hoặc nội dung review.

**Gọi lại Gemini cho toàn bộ 1.000 review** (cần API key, mất khoảng 5–10 phút do giới hạn 10 request/phút, chi phí ước tính 0,25 USD):

```powershell
Rename-Item data\processed\llm_cache.jsonl llm_cache.backup.jsonl   # Linux/macOS: mv data/processed/llm_cache.jsonl data/processed/llm_cache.backup.jsonl
python run_pipeline.py
```

Do LLM có thể trả lời khác nhau giữa các lần gọi, kết quả mới có thể lệch nhẹ so với bản đã commit. Khôi phục kết quả gốc bằng `git checkout -- data/processed reports figures`.

**Thời gian chạy:** khoảng **4,5 phút** (Windows 11, dữ liệu thô đã có sẵn), chủ yếu ở bước kiểm tra dữ liệu thô (~2 phút) và lọc mẫu (~2 phút). Lần chạy đầu cộng thêm thời gian tải khoảng 1,4 GB.

Mỗi bước in `[RUNNING]` khi bắt đầu và `[OK]` khi xong. Pipeline dừng ngay ở bước lỗi đầu tiên và trả mã thoát khác 0. Chạy thành công kết thúc bằng:

```text
Pipeline hoàn tất thành công.
```

### Chỉ tạo lại KPI, biểu đồ và báo cáo

Dùng khi dữ liệu QA và kết quả LLM đã có, không cần dữ liệu thô:

```powershell
python run_reporting.py
```

Thêm `--allow-missing-llm` để xem trước báo cáo khi chưa có kết quả LLM (KPI K08 sẽ để trống).

### Chạy riêng từng bước

| Lệnh | Chức năng |
|---|---|
| `python -m src.config` | Kiểm tra file cấu hình hợp lệ |
| `python -m src.download --config configs/rome.yaml` | Tải dữ liệu thô (`--snapshot` để tải một mốc, `--force` để tải lại) |
| `python -m src.subset` | Kiểm tra dữ liệu thô, sau đó lọc mẫu theo ID |
| `python -m src.qa` | QA, sinh báo cáo chất lượng và từ điển dữ liệu |
| `python -m src.baseline` | Chạy baseline trên 1.000 review |
| `python -m src.llm --cache-only` | Chạy bước LLM chỉ từ cache (bỏ `--cache-only` để gọi API; `--limit N` để thử với N review) |
| `python -m src.evaluate` | Đánh giá baseline và LLM với nhãn tay |
| `python -m src.kpi` | Tính KPI |
| `python -m src.viz` | Vẽ biểu đồ và tạo báo cáo PDF |
| `python -m src.manual_labels <file.csv>` | Chuyển file nhãn tay xuất từ Google Sheets sang định dạng của dự án |

---

## 6. Kiến trúc pipeline

| # | Bước | Module | Chức năng |
|---|---|---|---|
| 0 | Preflight | `run_pipeline.py` | Kiểm tra điều kiện **trước khi** xử lý dữ liệu: các module đã sẵn sàng, đã có API key hoặc cache |
| 1 | Download | `src/download.py` | Tải 16 file (4 snapshot × 4 file); bỏ qua file đã có; tự thử lại khi lỗi mạng; ghi `download_manifest.json` kèm mã SHA-256 của từng file |
| 2 | Validate raw | `src/validate_raw.py` | Kiểm tra file đủ cột bắt buộc, mỗi dòng đúng số cột, ID là số nguyên, GeoJSON hợp lệ |
| 3 | Subset | `src/subset.py` | Lọc đúng các ID được giao (không lấy mẫu ngẫu nhiên); đọc file lớn theo từng khối 100.000 dòng để tiết kiệm bộ nhớ |
| 4 | QA | `src/qa.py` | Chuẩn hóa kiểu dữ liệu, gắn cờ, sinh `qa_report.csv`, `qa_changes.csv`, `data_dictionary.md` |
| 5 | Baseline | `src/baseline.py` | Dự đoán cảm xúc và khía cạnh bằng bộ từ khóa (`lexicon_v1`), không dùng LLM |
| 6 | LLM | `src/llm.py` | Gửi review cho Gemini theo lô 20 review/request; lưu kết quả vào cache |
| 7 | Evaluate | `src/evaluate.py` | So baseline và LLM với 100 nhãn tay; liệt kê các trường hợp sai |
| 8 | KPI | `src/kpi.py` | Tính K01–K08 theo snapshot, ô phân tích, khu vực hành chính và tháng |
| 9 | Visualization | `src/viz.py` | Vẽ 9 biểu đồ, tạo `reports/report.pdf` (8 trang, tiếng Việt) |

**Cơ chế đảm bảo an toàn và nhất quán:**
- **Ghi file nguyên tử:** mỗi file đầu ra được ghi ra file tạm (`.part`), ghi xong mới đổi tên thành file chính. Nếu pipeline bị dừng giữa chừng sẽ không để lại file dở dang.
- **Truy vết nguồn gốc (provenance):** bước KPI ghi mã hash SHA-256 (dấu vân tay duy nhất của nội dung file) của mọi đầu vào và đầu ra vào `reports/reporting_provenance.json`. Bước Visualization kiểm tra lại các mã này và từ chối chạy nếu dữ liệu đã thay đổi sau khi tính KPI, để biểu đồ luôn khớp với số liệu.

---

## 7. Cấu hình

Mọi tham số nằm trong [configs/rome.yaml](configs/rome.yaml). Thay đổi mốc dữ liệu hoặc cỡ mẫu chỉ cần sửa file này, không cần sửa code. `src/config.py` kiểm tra tính hợp lệ khi nạp: định dạng ngày, URL dùng HTTPS, đường dẫn nằm trong repo, các con số khớp nhau.

| Khóa | Giá trị | Ý nghĩa |
|---|---|---|
| `city`, `country`, `currency` | `rome`, `italy`, `EUR` | Thành phố và tiền tệ |
| `base_url` | `https://data.insideairbnb.com/italy/lazio/rome` | Nguồn tải dữ liệu |
| `snapshots` | 4 ngày | Bốn snapshot; snapshot mới nhất dùng để phân tích giá |
| `sampling.listings_per_snapshot` | 1000 | Số listing mỗi snapshot |
| `sampling.calendar_rows_per_snapshot` | 365000 | Số dòng calendar kỳ vọng mỗi snapshot |
| `sampling.reviews_max_per_snapshot` | 5000 | Số review được giao |
| `sampling.llm_sample_size` | 1000 | Số review gửi cho LLM |
| `sampling.manual_label_size` | 100 | Số review gán nhãn tay |
| `expected_checks` | | Số liệu giảng viên công bố để đối chiếu: 875 Entire home/apt và 125 Private room; số listing chưa có review theo snapshot; 20 listing thiếu giá ở snapshot cuối; 8 ô, mỗi ô 120–130 listing |
| `qa.minimum_nights_max` | 365 | Ngưỡng ngoại lai (outlier) của `minimum_nights` |
| `llm.provider`, `llm.api_key_env` | `gemini`, `GEMINI_API_KEY` | Nhà cung cấp LLM và tên biến môi trường chứa khóa |
| `llm.cache_file` | `data/processed/llm_cache.jsonl` | File cache kết quả LLM |
| `seed` | 42 | Seed cho bộ sinh số ngẫu nhiên, đảm bảo tái lập |

Tham số LLM có giá trị mặc định trong [src/llm.py](src/llm.py) và có thể ghi đè bằng khóa cùng tên trong mục `llm:` của YAML: model `gemini-3.8-flash`, `temperature = 0` (giảm tính ngẫu nhiên để kết quả ổn định), `batch_size = 20`, `requests_per_minute = 10`, `max_retries = 3`.

---

## 8. KPI và kết quả chính

Đặc tả đầy đủ của từng KPI (công thức, đơn vị, mức tổng hợp, cách xử lý giá trị thiếu và ngoại lai) nằm trong [reports/KPI_SPEC.md](reports/KPI_SPEC.md). Phân tích chi tiết có trong [reports/report.pdf](reports/report.pdf).

### KPI tại snapshot mới nhất (2026-06-20)

| Mã | KPI | Công thức | Giá trị | Mẫu số |
|---|---|---|---|---|
| K01 | Số listing | Số `listing_id` duy nhất | **1.000** | 1.000 |
| K02 | Tỷ lệ thuê nguyên căn | 100 × số `Entire home/apt` / số listing | **87,5%** | 1.000 |
| K03 | Giá trung vị | Trung vị (median) của giá hợp lệ | **173 EUR/đêm** | 979 |
| K04 | Tỷ lệ thiếu giá | 100 × số listing không có giá / số listing | **2,0%** | 1.000 |
| K05 | Tỷ lệ chưa có review | 100 × số listing có `number_of_reviews = 0` / số listing có dữ liệu review | **2,5%** | 1.000 |
| K06 | Số đêm tối thiểu trung vị | Trung vị của `minimum_nights` trong khoảng 1–365 | **2 đêm** | 1.000 |
| K07 | Tỷ lệ ngày không khả dụng | 100 × số ngày `available = false` / số ngày hợp lệ trong 365 ngày kể từ snapshot | **39,5%** | 362.708 |
| K08 | Tỷ lệ review tiêu cực | 100 × số review LLM gán `negative` / số dự đoán thành công | **1,0%** | 1.000 |

*Mẫu số* là số quan sát hợp lệ được dùng để tính, ví dụ K03 chỉ tính trên 979 listing có giá hợp lệ (đã loại 20 giá thiếu và 1 giá ngoại lai).

### Kết quả nổi bật

- **Theo ô phân tích:** ô **A07** có giá trung vị cao nhất (**249 EUR**), ô **A03** thấp nhất (**134 EUR**); ô A08 có tỷ lệ ngày không khả dụng cao nhất (42,9%). Theo khu vực hành chính, `I Centro Storico` (trung tâm lịch sử) chiếm 517/1.000 listing.
- **Theo thời gian:** số listing chưa có review giảm qua 4 snapshot: 50 → 30 → 25 → 25 (5,0% → 2,5%). Tỷ lệ ngày không khả dụng lần lượt là 36,1% · 31,1% · 38,9% · 39,5%.
- **Theo review:** trong 1.000 review, 84,0% `positive`, 15,0% `mixed`, 1,0% `negative`. Khía cạnh bị chê nhiều nhất: tiện nghi (`amenities`, 5,2%), độ thoải mái (`comfort`, 5,0%) và tiếng ồn (`noise`, 4,3%).

> **Lưu ý diễn giải:** K07 đo tỷ lệ ngày *không khả dụng*, không đồng nghĩa với tỷ lệ lấp đầy (occupancy), vì chủ nhà có thể tự khóa lịch. Giá chỉ được phân tích ở snapshot cuối. Các so sánh mang tính mô tả, chưa kiểm soát các yếu tố như loại phòng, sức chứa hay vị trí.

---

## 9. Phân tích review bằng LLM

### Bài toán

Với mỗi review, mô hình trả về:
- `sentiment`: `positive` (khen), `mixed` (vừa khen vừa chê) hoặc `negative` (chê).
- `language`: mã ngôn ngữ theo chuẩn ISO 639-1 (ví dụ `en`, `it`).
- `positive_aspects` / `negative_aspects`: các khía cạnh được khen / bị chê, chọn từ 9 khía cạnh cố định: `location` (vị trí), `cleanliness` (sạch sẽ), `host` (chủ nhà), `check_in` (nhận phòng), `comfort` (độ thoải mái), `amenities` (tiện nghi), `noise` (tiếng ồn), `value` (đáng tiền), `space` (không gian).

### Phương pháp

- **LLM:** Gemini `gemini-3.8-flash`, `temperature = 0`. **Prompt** (câu lệnh hướng dẫn gửi cho mô hình) được quản lý theo phiên bản tại [prompts/review_extraction_v1.md](prompts/review_extraction_v1.md). Đầu ra bị ràng buộc theo **JSON schema**: mô hình chỉ được chọn trong các giá trị cho phép, nên kết quả luôn đúng định dạng.
- **Cache:** mỗi kết quả được lưu kèm khóa băm (hash) tạo từ nội dung review, model và phiên bản prompt. Chạy lại sẽ dùng kết quả cũ thay vì gọi API.
- **Xử lý lỗi:** review lỗi được ghi `status = error`, không bị bỏ qua âm thầm và không ảnh hưởng các review khác. Khi gặp lỗi tạm thời (HTTP 429 hết hạn mức, 5xx máy chủ quá tải), chương trình tự thử lại với thời gian chờ tăng dần. Nếu dừng giữa chừng, kết quả đã có vẫn được giữ và lần chạy sau tiếp tục từ chỗ dừng.
- **Chi phí thực tế:** 50 request, khoảng 215.000 token, ước tính **0,25 USD** cho 1.000 review — xem [reports/llm_cost_estimate.csv](reports/llm_cost_estimate.csv).
- **Baseline:** bộ từ khóa `lexicon_v1`, cùng định dạng đầu ra với LLM để so sánh trực tiếp.

### Đánh giá

100 review được 5 thành viên gán nhãn tay theo [hướng dẫn gán nhãn](reports/labeling_guideline.md), mỗi người 20 review. Ngoài ra, 15 review được một người thứ hai gán độc lập để đo **mức đồng thuận giữa người gán nhãn** (inter-annotator agreement).

Các chỉ số:
- **Accuracy:** tỷ lệ review được dự đoán đúng cảm xúc.
- **Macro F1:** trung bình F1 của từng lớp cảm xúc, mỗi lớp có trọng số như nhau. F1 cân bằng giữa dự đoán đúng (precision) và không bỏ sót (recall), giá trị từ 0 đến 1.
- **Cohen's kappa:** mức đồng thuận giữa hai người gán sau khi loại trừ phần trùng khớp do ngẫu nhiên.

| Phương pháp | Accuracy | Macro F1 | F1 khía cạnh được khen | F1 khía cạnh bị chê |
|---|---|---|---|---|
| Baseline (`lexicon_v1`) | 0,910 | 0,552 | 0,748 | 0,375 |
| LLM (`gemini-3.8-flash`) | **0,990** | **0,652** | **0,870** | **0,765** |

| Đồng thuận giữa người gán nhãn | Giá trị |
|---|---|
| Số review gán chồng | 15 |
| Tỷ lệ trùng khớp | 93,3% (14/15) |
| Cohen's kappa | 0,000 |

**Kết luận:** LLM vượt baseline ở mọi chỉ số, rõ nhất ở khả năng nhận diện khía cạnh bị chê (F1 0,765 so với 0,375).

> **Giới hạn của đánh giá:**
> - Bộ nhãn tay gồm 86 `positive` và 14 `mixed`, **không có review `negative`**. Vì vậy chưa thể đánh giá khả năng nhận diện review tiêu cực, và F1 của lớp `negative` bằng 0 kéo Macro F1 xuống.
> - Kappa bằng 0 dù tỷ lệ trùng khớp đạt 93,3%. Nguyên nhân là gần như toàn bộ 15 review cùng thuộc một lớp, nên kappa coi phần lớn sự trùng khớp là do ngẫu nhiên. Đây là hạn chế đã biết của kappa khi phân bố lớp mất cân bằng.
> - 53 review có khác biệt giữa LLM và nhãn tay (chủ yếu ở cấp khía cạnh) được liệt kê kèm phân loại lỗi trong [reports/llm_error_analysis.csv](reports/llm_error_analysis.csv).

---

## 10. Chính sách kiểm soát chất lượng dữ liệu

Danh sách đầy đủ các quy tắc và số dòng bị ảnh hưởng ở từng snapshot: [reports/qa_report.csv](reports/qa_report.csv). Ý nghĩa, kiểu dữ liệu và cách xử lý giá trị thiếu của từng cột: [reports/data_dictionary.md](reports/data_dictionary.md).

- **Không xóa dòng.** Dòng có vấn đề được gắn cờ, ví dụ `flag_missing_price` (thiếu giá), `flag_price_outlier` (giá ngoại lai), `flag_duplicate` (trùng khóa), `flag_bad_date` (sai định dạng ngày). Bước KPI lọc theo cờ khi tính.
- **Không điền giá trị thiếu (imputation).** Giá thiếu giữ nguyên là NaN; snapshot cuối giữ đúng 20 listing thiếu giá như số liệu giảng viên công bố.
- **Giữ giá trị gốc** bên cạnh giá trị đã chuẩn hóa (`price_raw` cạnh `price`, `comments_raw` cạnh `comments_clean`). Mẫu các ô bị thay đổi được ghi trong [reports/qa_changes.csv](reports/qa_changes.csv).
- **ID luôn đọc dạng chuỗi** (`dtype=str`), tránh bị chuyển sang số thực làm sai lệch giá trị.
- **Giá:** chuyển chuỗi như `$1,200.00` thành số. Giá ≤ 0 hoặc lớn hơn 5.000 EUR bị gắn cờ ngoại lai và loại khỏi K03.
- **Calendar:** chỉ tính các ngày trong cửa sổ 365 ngày kể từ snapshot, với ngày và trạng thái hợp lệ.
- **Review:** loại bỏ thẻ HTML (ví dụ `<br/>`) nhưng giữ biểu tượng như `<3`, emoji và ngôn ngữ gốc.
- **Bảo vệ dữ liệu cá nhân:** loại bỏ tên, mô tả, ảnh và URL trang cá nhân của chủ nhà, cùng tên người viết review.
- **Đối chiếu giữa các snapshot:** phát hiện listing không xuất hiện ở đủ 4 snapshot, danh mục thay đổi, review bị lặp hoặc bị sửa nội dung.

---

## 11. Danh sách đầu ra

Tất cả đầu ra **đã được commit** để đối chiếu; chạy lại pipeline sinh lại đúng các file này.

| Nhóm | File |
|---|---|
| Báo cáo | [reports/report.pdf](reports/report.pdf) |
| Biểu đồ | `figures/spatial/` (4 hình theo không gian), `figures/temporal/` (3 hình theo thời gian), `figures/llm/` (2 hình về review) |
| KPI | `data/processed/kpi_summary.csv`, `kpi_by_snapshot.csv`, `kpi_by_area.csv`, `kpi_by_neighbourhood.csv`, `kpi_calendar_month.csv`, `kpi_llm_sentiment.csv`, `kpi_llm_aspects.csv` |
| Dữ liệu sau lọc mẫu | `data/processed/subset/{listings,calendar,reviews}_<snapshot>.csv.gz` |
| Dữ liệu sau QA | `data/processed/{listings,calendar,reviews}_<snapshot>.csv.gz` |
| Báo cáo chất lượng | `reports/qa_report.csv`, `reports/qa_changes.csv`, `reports/data_dictionary.md` |
| Dự đoán | `data/processed/baseline_predictions.csv`, `data/processed/llm_predictions.csv`, `data/processed/llm_cache.jsonl`, `reports/llm_cost_estimate.csv` |
| Nhãn tay | `data/samples/manual_labels.csv` (100 review), `data/samples/manual_labels_overlap.csv` (15 review gán chồng) |
| Đánh giá | `data/processed/evaluation_metrics.csv`, `reports/llm_error_analysis.csv` |
| Tài liệu | `reports/KPI_SPEC.md`, `reports/labeling_guideline.md`, `reports/reporting_provenance.json` |

---

## 12. Kiểm thử

```powershell
python -m unittest discover -s tests
```

Dự án có **113 unit test và integration test** (`unittest`). Các test không cần mạng, không cần API key; bước LLM được kiểm thử bằng client giả lập (mock).

| File | Phạm vi kiểm thử |
|---|---|
| `test_raw_schema.py` | Phát hiện dữ liệu thô thiếu cột, sai ID, manifest hoặc GeoJSON không hợp lệ |
| `test_subset.py` | Lọc đúng ID; báo lỗi khi ID thiếu, thừa hoặc trùng |
| `test_expected_counts.py` | Dữ liệu sau lọc khớp số liệu giảng viên công bố |
| `test_qa.py` | Từng quy tắc QA và từ điển dữ liệu |
| `test_baseline.py` | Baseline và định dạng đầu ra chung |
| `test_llm_schema.py` | Kiểm tra schema, cache, cơ chế thử lại và cô lập lỗi của bước LLM |
| `test_evaluate.py` | Accuracy, Macro F1, Cohen's kappa so với kết quả tính tay |
| `test_manual_labels.py` | Chuyển đổi nhãn tay từ Google Sheets |
| `test_kpi.py` | Công thức, mẫu số, xử lý giá trị thiếu và ngoại lai, cửa sổ calendar |
| `test_pipeline_outputs.py` | Tính đầy đủ và nhất quán của đầu ra cuối, kiểm tra hash provenance |

**Kiểm chứng tái lập (18/11/2026):** clone repo sang thư mục mới, cài môi trường mới từ `requirements.txt` và chạy `python run_pipeline.py --skip-llm`. Tất cả các bước chạy thành công. KPI, biểu đồ, dự đoán, kết quả đánh giá và báo cáo sinh ra **trùng khớp** với bản đã commit (các file `.csv.gz` khác nhau ở mức byte chỉ do header gzip lưu thời điểm ghi; nội dung sau giải nén giống hệt). Sau khi chạy, 113/113 test đạt.

---

## 13. Cấu trúc thư mục

```text
.
├── run_pipeline.py            # Điểm chạy chính: toàn bộ pipeline
├── run_reporting.py           # Chỉ chạy KPI, biểu đồ và PDF
├── configs/rome.yaml          # Cấu hình: thành phố, snapshot, cỡ mẫu, LLM
├── src/
│   ├── config.py              # Nạp và kiểm tra cấu hình
│   ├── paths.py               # Khai báo tập trung mọi đường dẫn
│   ├── download.py            # Tải dữ liệu thô, ghi manifest
│   ├── validate_raw.py        # Kiểm tra dữ liệu thô
│   ├── subset.py              # Lọc mẫu theo ID
│   ├── qa.py                  # Kiểm soát chất lượng, từ điển dữ liệu
│   ├── baseline.py            # Baseline từ khóa
│   ├── llm.py                 # Gọi Gemini API, cache, ước tính chi phí
│   ├── evaluate.py            # Đánh giá với nhãn tay, phân tích lỗi
│   ├── manual_labels.py       # Chuyển đổi nhãn tay từ Google Sheets
│   ├── kpi.py                 # Tính KPI, ghi provenance
│   ├── viz.py                 # Biểu đồ và báo cáo PDF
│   └── utils/text.py          # Danh sách cảm xúc, khía cạnh dùng chung
├── prompts/                   # Prompt LLM theo phiên bản
├── tests/                     # 113 test
├── data/
│   ├── raw/                   # Dữ liệu thô (không commit)
│   ├── samples/               # ID được giao, ô phân tích, nhãn tay
│   └── processed/             # Dữ liệu sau lọc, sau QA, dự đoán, KPI
├── figures/                   # spatial/, temporal/, llm/
├── reports/                   # Báo cáo PDF và tài liệu kèm theo
├── assets/fonts/              # Font DejaVu hiển thị tiếng Việt trong PDF
├── AI_USAGE.md                # Khai báo sử dụng AI
├── requirements.txt
├── .python-version
└── .env.example
```

---

## 14. Xử lý sự cố

| Lỗi | Nguyên nhân và cách xử lý |
|---|---|
| `chưa có biến môi trường GEMINI_API_KEY` | Chưa cấu hình API key. Chạy với `--skip-llm` hoặc điền khóa vào `.env`. |
| `--skip-llm yêu cầu file cache không rỗng` | Thiếu file cache. Khôi phục bằng `git checkout -- data/processed/llm_cache.jsonl`. |
| `HTTP 429` hoặc `Gemini quá tải` | Hết hạn mức gọi API hoặc máy chủ quá tải. Kết quả đã có được giữ trong cache; chạy lại sau vài phút để tiếp tục. |
| `Input changed after KPI generation` | Dữ liệu đầu vào thay đổi sau khi tính KPI. Chạy `python run_reporting.py` để tính lại KPI trước khi vẽ. |
| `test_pipeline_outputs` báo lệch hash ngay sau khi clone | Hash phụ thuộc ký tự xuống dòng (LF trên Linux, CRLF trên Windows); không ảnh hưởng kết quả. Chạy `python run_pipeline.py --skip-llm` hoặc `python run_reporting.py` một lần để ghi lại provenance, sau đó test đạt. |
| `ModuleNotFoundError` (ví dụ `matplotlib`) | Chưa kích hoạt môi trường ảo hoặc thiếu thư viện. Kích hoạt `.venv` và chạy lại `pip install -r requirements.txt`. |
| Lỗi cài `pywinpty` trên Linux/macOS | Xóa dòng `pywinpty` trong `requirements.txt`. |
| Tiếng Việt hiển thị lỗi trong terminal Windows | Chạy `chcp 65001` để chuyển terminal sang UTF-8. |

---

## 15. Sử dụng AI, nguồn dữ liệu và nộp bài

- **Sử dụng AI:** công cụ, phạm vi hỗ trợ, cách kiểm chứng và giới hạn được khai báo trong [AI_USAGE.md](AI_USAGE.md). 100 nhãn tay do thành viên tự gán; riêng nhãn chính của review `157453309` được nhóm sửa lại theo đề xuất của ChatGPT/Codex sau khi xem xét các trường hợp bất đồng (chi tiết trong `AI_USAGE.md`).
- **Nguồn dữ liệu:** [Inside Airbnb](https://insideairbnb.com/get-the-data/), giấy phép [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- **Font:** DejaVu Sans, giấy phép tại [assets/fonts/LICENSE.txt](assets/fonts/LICENSE.txt).
- Dự án phục vụ mục đích học tập trong môn UET.DSE2049.

**Nộp bài:** sau khi đẩy commit cuối, tạo tag theo đề bài và ghi commit SHA vào báo cáo:

```bash
git tag final
git push origin final
```
