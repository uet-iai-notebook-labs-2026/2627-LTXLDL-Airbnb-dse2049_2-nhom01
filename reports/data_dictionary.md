# Từ điển dữ liệu — Inside Airbnb Rome (tiền tệ: EUR)

Tệp này do `src/qa.py` sinh tự động từ dữ liệu processed; không sửa tay.
Snapshot: 2025-09-14, 2025-12-16, 2026-03-24, 2026-06-20.

Quy ước chung:

- Không xóa dòng: lỗi được gắn cờ `flag_*` (True là có vấn đề); tác động ghi trong `reports/qa_report.csv`.
- ID là chuỗi chữ số; đọc bằng `dtype=str`, không dùng float.
- Ngày theo ISO 8601 (YYYY-MM-DD).
- Ô rỗng ở cột số được đọc thành NaN, ô rỗng ở cột ngày giữ rỗng; cả hai không bị gắn cờ lỗi. `flag_bad_number` và `flag_bad_date` chỉ bật khi ô có giá trị nhưng không đọc được.
- Cột gốc được giữ nguyên bên cạnh cột đã làm sạch (`price_raw`, `comments_raw`).
- Giá trị bị QA đổi hoặc đặt NaN được ghi lại trong `reports/qa_changes.csv` (tối đa 200 dòng mẫu cho mỗi quy tắc, cột và snapshot; số lượng đầy đủ nằm trong `reports/qa_report.csv`).

## 1. listings_<snapshot>.csv.gz

- Grain: Một chỗ ở trong một snapshot
- Khóa chính: (snapshot, listing_id)
- Số cột theo snapshot: 2025-09-14: 85, 2025-12-16: 90, 2026-03-24: 95, 2026-06-20: 95
- Bảng cột bên dưới theo snapshot mới nhất (2026-06-20).
  - `host_profile_id` chỉ có ở: 2025-12-16, 2026-03-24, 2026-06-20
  - `hosts_time_as_user_years` chỉ có ở: 2025-12-16, 2026-03-24, 2026-06-20
  - `hosts_time_as_user_months` chỉ có ở: 2025-12-16, 2026-03-24, 2026-06-20
  - `hosts_time_as_host_years` chỉ có ở: 2025-12-16, 2026-03-24, 2026-06-20
  - `hosts_time_as_host_months` chỉ có ở: 2025-12-16, 2026-03-24, 2026-06-20
  - `price_quote_checkin_date` chỉ có ở: 2026-03-24, 2026-06-20
  - `price_quote_checkout_date` chỉ có ở: 2026-03-24, 2026-06-20
  - `price_quote_total_price` chỉ có ở: 2026-03-24, 2026-06-20
  - `price_quote_price_per_night` chỉ có ở: 2026-03-24, 2026-06-20
  - `price_quote_raw` chỉ có ở: 2026-03-24, 2026-06-20

| Cột | Kiểu | Ý nghĩa | Missing |
|---|---|---|---|
| snapshot | string | Ngày chụp dữ liệu (ISO) | không thiếu |
| listing_id | string | Mã chỗ ở | không thiếu |
| last_scraped | string | Ngày cào listing (ISO) | ô rỗng: giữ rỗng, không gắn cờ; ô sai định dạng ISO: giữ nguyên, gắn cờ flag_bad_date |
| neighbourhood_cleansed | string | Khu vực của chỗ ở, đã bỏ khoảng trắng thừa | giữ nguyên |
| room_type | string | Loại phòng, đã bỏ khoảng trắng thừa | giữ nguyên |
| price_raw | string | Giá gốc từ nguồn (có ký hiệu tiền tệ) | giữ nguyên; rỗng nếu nguồn rỗng hoặc snapshot không có cột price |
| price | float64 | Giá mỗi đêm sau khi ép kiểu, đơn vị EUR; giữ dấu âm nếu nguồn có | ô rỗng hoặc không đọc được: NaN, gắn cờ flag_missing_price |
| minimum_nights | int64 | Số đêm tối thiểu | ô rỗng: NaN, không gắn cờ; ô có giá trị không đọc được: NaN, gắn cờ flag_bad_number |
| maximum_nights | int64 | Số đêm tối đa | ô rỗng: NaN, không gắn cờ; ô có giá trị không đọc được: NaN, gắn cờ flag_bad_number |
| number_of_reviews | int64 | Tổng số đánh giá | ô rỗng: NaN, không gắn cờ; ô có giá trị không đọc được: NaN, gắn cờ flag_bad_number |
| analysis_area | string | Vùng A01-A08 do giảng viên cấp | không thiếu |
| flag_missing_price | bool | True nếu thiếu cột price, ô rỗng hoặc không đọc được giá | không thiếu |
| flag_price_outlier | bool | True nếu giá <= 0 (kể cả giá âm) hoặc vượt ngưỡng price_max_eur | không thiếu |
| flag_bad_number | bool | True nếu một ô số có giá trị nhưng không đọc được (ô rỗng không tính) | không thiếu |
| flag_minnights_outlier | bool | True nếu minimum_nights vượt qa.minimum_nights_max | không thiếu |
| flag_bad_date | bool | True nếu last_scraped có giá trị nhưng không đúng ISO (ô rỗng không tính) | không thiếu |
| flag_last_scraped_offset | bool | True nếu last_scraped lệch ngày chụp quá 7 ngày | không thiếu |
| flag_room_type_unknown | bool | True nếu room_type ngoài danh sách đã biết | không thiếu |
| flag_duplicate | bool | True nếu trùng (snapshot, listing_id) với dòng trước | không thiếu |
| flag_category_changed | bool | True nếu danh mục đổi so với snapshot trước | không thiếu |

Các cột còn lại (75 cột) giữ nguyên giá trị từ Inside Airbnb, QA không chỉnh sửa: `listing_url`, `scrape_id`, `source`, `name`, `description`, `neighborhood_overview`, `host_id`, `host_profile_id`, `host_since`, `hosts_time_as_user_years`, `hosts_time_as_user_months`, `hosts_time_as_host_years`, `hosts_time_as_host_months`, `host_location`, `host_response_time`, `host_response_rate`, `host_acceptance_rate`, `host_is_superhost`, `host_neighbourhood`, `host_listings_count`, `host_total_listings_count`, `host_verifications`, `host_has_profile_pic`, `host_identity_verified`, `neighbourhood`, `neighbourhood_group_cleansed`, `latitude`, `longitude`, `property_type`, `accommodates`, `bathrooms`, `bathrooms_text`, `bedrooms`, `beds`, `amenities`, `price_quote_checkin_date`, `price_quote_checkout_date`, `price_quote_total_price`, `price_quote_price_per_night`, `price_quote_raw`, `minimum_minimum_nights`, `maximum_minimum_nights`, `minimum_maximum_nights`, `maximum_maximum_nights`, `minimum_nights_avg_ntm`, `maximum_nights_avg_ntm`, `calendar_updated`, `has_availability`, `availability_30`, `availability_60`, `availability_90`, `availability_365`, `calendar_last_scraped`, `number_of_reviews_ltm`, `number_of_reviews_l30d`, `availability_eoy`, `number_of_reviews_ly`, `estimated_occupancy_l365d`, `estimated_revenue_l365d`, `first_review`, `last_review`, `review_scores_rating`, `review_scores_accuracy`, `review_scores_cleanliness`, `review_scores_checkin`, `review_scores_communication`, `review_scores_location`, `review_scores_value`, `license`, `instant_bookable`, `calculated_host_listings_count`, `calculated_host_listings_count_entire_homes`, `calculated_host_listings_count_private_rooms`, `calculated_host_listings_count_shared_rooms`, `reviews_per_month`.

## 2. calendar_<snapshot>.csv.gz

- Grain: Một chỗ ở trong một ngày của lịch
- Khóa chính: (snapshot, listing_id, date)
- Số cột: 12 (giống nhau ở mọi snapshot)

| Cột | Kiểu | Ý nghĩa | Missing |
|---|---|---|---|
| snapshot | string | Ngày chụp dữ liệu (ISO) | không thiếu |
| listing_id | string | Mã chỗ ở | không thiếu |
| date | string | Ngày trong lịch (ISO) | ô rỗng: giữ rỗng, không gắn cờ; ô sai định dạng ISO: giữ nguyên, gắn cờ flag_bad_date |
| available | bool | True nếu ngày còn trống | ô rỗng hoặc khác t/f: NaN, gắn cờ flag_bad_available |
| minimum_nights | int64 | Số đêm tối thiểu của ngày đó | ô rỗng: NaN, không gắn cờ; ô có giá trị không đọc được: NaN, gắn cờ flag_bad_number |
| maximum_nights | int64 | Số đêm tối đa của ngày đó | ô rỗng: NaN, không gắn cờ; ô có giá trị không đọc được: NaN, gắn cờ flag_bad_number |
| flag_bad_date | bool | True nếu date có giá trị nhưng không đúng ISO (ô rỗng không tính) | không thiếu |
| flag_date_outside_window | bool | True nếu date < snapshot hoặc date >= snapshot + 365 ngày; cửa sổ [snapshot, snapshot+365) | không thiếu |
| flag_bad_available | bool | True nếu available không phải t hoặc f (kể cả ô rỗng) | không thiếu |
| flag_bad_number | bool | True nếu một ô số có giá trị nhưng không đọc được (ô rỗng không tính) | không thiếu |
| flag_minnights_outlier | bool | True nếu minimum_nights vượt qa.minimum_nights_max | không thiếu |
| flag_duplicate | bool | True nếu trùng (snapshot, listing_id, date) với dòng trước | không thiếu |

## 3. reviews_<snapshot>.csv.gz

- Grain: Một đánh giá trong một snapshot (cùng review_id có thể lặp ở nhiều snapshot)
- Khóa chính: (snapshot, review_id)
- Số cột: 15 (giống nhau ở mọi snapshot)

| Cột | Kiểu | Ý nghĩa | Missing |
|---|---|---|---|
| snapshot | string | Ngày chụp dữ liệu (ISO) | không thiếu |
| review_id | string | Mã đánh giá | không thiếu |
| listing_id | string | Mã chỗ ở được đánh giá | không thiếu |
| date | string | Ngày đánh giá (ISO) | ô rỗng: giữ rỗng, không gắn cờ; ô sai định dạng ISO: giữ nguyên, gắn cờ flag_bad_date |
| reviewer_id | string | Mã người đánh giá | giữ nguyên |
| comments_raw | string | Nội dung gốc từ nguồn | giữ nguyên |
| comments_clean | string | Nội dung đã bỏ thẻ HTML và khoảng trắng thừa; giữ ngôn ngữ, emoji, dấu câu | rỗng nếu nội dung gốc rỗng |
| Mẫu LLM | string | x nếu thuộc 1.000 review chạy LLM (do giảng viên cấp) | rỗng nếu không thuộc mẫu |
| Nhãn tay | string | x nếu thuộc 100 review gán nhãn tay (do giảng viên cấp) | rỗng nếu không thuộc mẫu |
| flag_empty_comment | bool | True nếu comments_clean rỗng | không thiếu |
| flag_bad_date | bool | True nếu date có giá trị nhưng không đúng ISO (ô rỗng không tính) | không thiếu |
| flag_duplicate | bool | True nếu trùng review_id với dòng trước trong cùng snapshot | không thiếu |
| flag_orphan_listing | bool | True nếu listing_id không có trong listings cùng snapshot | không thiếu |
| flag_repeated_in_other_snapshot | bool | True nếu review_id cũng xuất hiện ở snapshot khác | không thiếu |
| flag_comment_changed | bool | True nếu nội dung gốc khác nhau giữa các snapshot | không thiếu |

## Cột đã bỏ khỏi dữ liệu processed

- listings: `host_name`, `host_about`, `host_url`, `host_profile_url`, `host_thumbnail_url`, `host_picture_url`, `picture_url` (thông tin cá nhân của chủ nhà hoặc đường dẫn ảnh, không dùng trong phân tích).
- reviews: `reviewer_name` (tên người đánh giá, không dùng trong phân tích).
- Dữ liệu gốc vẫn còn trong `data/raw/` và `data/processed/subset/`.
