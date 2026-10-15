# Bàn giao N2 → N3

## N2 đã làm

- `validate_raw.py`: kiểm tra file raw, nguồn tải trong manifest, cột bắt buộc, ID và cấu trúc GeoJSON để phát hiện lỗi trước khi lọc.
- `subset.py`: lọc listings theo `id`, calendar theo `listing_id`, reviews theo `id` của review; giữ đúng danh sách giảng viên cấp.
- Đọc ID dạng chuỗi, gắn `analysis_area` và cờ mẫu từ danh sách cấp; calendar dùng `chunksize` và `usecols` để giảm RAM.
- Reviews xuất riêng từng snapshot; kiểm tra toàn bộ tập ID, báo lỗi nếu thiếu, thừa hoặc trùng trong cùng mốc. Cùng review ID ở các mốc khác nhau vẫn được giữ.

Luồng chạy: `validate_raw.run(config, paths)` → `subset.run(config, paths)` → bàn giao cho N3. Danh sách snapshot lấy từ `configs/rome.yaml`.

## File bàn giao

Trong `data/processed/subset/`, mỗi snapshot có:

- `listings_<snapshot>.csv.gz`: 1.000 listing ID duy nhất.
- `calendar_<snapshot>.csv.gz`: 365.000 dòng, chỉ thuộc các listing được cấp.
- `reviews_<snapshot>.csv.gz`: 5.000 review ID duy nhất, có cột `snapshot`, đúng 1.000 cờ LLM và 100 cờ nhãn tay.

Tổng cộng 12 file cho 4 snapshot hiện tại, là dữ liệu trung gian chưa qua QA. Dùng các hàm đường dẫn theo snapshot trong `paths.py`; không dùng file subset review chung cũ.

## Lệnh tạo 12 file subset

Chạy tại thư mục gốc repo, đảm bảo đủ module trong `.venv` và có đủ raw 4 snapshot do phần N1 tải vào `data/raw/snapshots/`:

```powershell
.\.venv\Scripts\python.exe -m src.subset
```

Lệnh kiểm tra toàn bộ raw rồi tạo 12 file subset. Log `[RAW]` ghi số dòng nguồn; log `[SUBSET]` ghi số dòng đã lọc. Bước đọc raw lớn có thể mất vài phút. `paths.py` chỉ cung cấp đường dẫn, `subset.py` ghi file.

## Kết quả và lưu ý

- Lần kiểm tra ngày 15/10/2026: **26 test đạt**, gồm kiểm tra lệnh chạy ngắn và đối chiếu subset thật. Các kiểm tra tập ID, mã vùng, room type 875/125, zero-review 50/30/25/25 và 8 vùng đều đạt.
- Chỉ dùng giá mốc cuối `2026-06-20` cho phân tích; mốc này có 20 listing thiếu giá. Giá thiếu ở mốc trước và calendar thiếu giá được giữ nguyên.
- Chạy test từ thư mục gốc:
.\.venv\Scripts\python.exe -m unittest discover -s tests -p 'test_*.py' -v
(cần tạo subset trước).