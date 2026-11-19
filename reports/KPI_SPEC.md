# Đặc tả KPI

Stakeholder giả định: Cơ quan quản lý và xúc tiến du lịch Rome. Mục tiêu: sàng lọc địa bàn lưu trú ngoài Centro Storico để ưu tiên khảo sát, dựa trên giá, sức hút ước tính và trải nghiệm trong tập ID được cấp. Không suy rộng toàn Rome.

Câu hỏi trung tâm: Vùng ngoài Centro Storico nào là ứng viên đáng ưu tiên khảo sát cho chương trình thí điểm lưu trú bổ trợ? A03 là kết quả lựa chọn khám phá, không phải yêu cầu có sẵn từ bên đặt hàng.

| Mã | Tên, công thức | Người dùng / mục tiêu | Nguồn | Grain / đơn vị | Missing và outlier |
|---|---|---|---|---|---|
| K01 | Số listing duy nhất | Vận hành / quy mô mẫu | listings QA | snapshot và vùng / listing | Khóa thiếu/trùng hoặc lệch ID: dừng |
| K02 | 100 × số Entire home/apt / số listing | Vận hành / cơ cấu loại phòng | listings QA | snapshot và vùng / % | Theo danh mục QA; không đổi nhãn |
| K03 | Median(price hợp lệ) | Định giá / so sánh mức giá | listings QA mốc cuối | vùng và toàn mẫu / EUR/đêm | Bỏ NaN, price≤0 và flag_price_outlier; không điền thiếu; lưu n, Q1, Q3 và median gồm giá dương bị flag để kiểm tra độ nhạy |
| K04 | 100 × số giá NaN / số listing | QA / mức thiếu dữ liệu | listings QA mốc cuối | vùng và toàn mẫu / % | Không coi giá ngoại lai là missing; giữ đúng 20 thiếu |
| K05 | 100 × số number_of_reviews=0 / số có number_of_reviews | Vận hành / độ phủ review | listings QA | snapshot và vùng / % | NaN loại mẫu số; không thay bằng 0 |
| K06 | Median(minimum_nights hợp lệ) | Vận hành / chính sách đêm tối thiểu | listings QA | snapshot và vùng / đêm | Bỏ NaN, ≤0 hoặc >qa.minimum_nights_max |
| K07 | 100 × số available=False / số ngày hợp lệ | Vận hành / khả dụng lịch | calendar QA | snapshot, vùng; tháng chỉ mốc cuối / % | Chỉ [snapshot,snapshot+365 ngày); bỏ trạng thái/ngày lỗi; ghi n và số dòng bị loại |
| K08 | 100 × số negative / số LLM status=ok | Chăm sóc khách / theo dõi review tiêu cực | llm_predictions + mapping ID | review và vùng / % | Đúng 1.000 cờ LLM; báo coverage; thiếu không điền 0; mặc định đòi đủ kết quả |

K07 là tỷ lệ **không còn trống**: không đồng nghĩa công suất đặt phòng. Bốn cửa sổ ở bốn snapshot hướng đến các khoảng ngày tương lai khác nhau. Các tháng biên không nhất thiết đủ tháng. Không cộng các lịch trùng ngày giữa snapshot làm tổng booking.

QA và KPI đều sử dụng cửa sổ nửa mở `[snapshot, snapshot + 365 ngày)`: ngày biên trên bị loại. `date_outside_window` ghi số dòng ngoài cửa sổ và số ngày có date hợp lệ trước/sau. K07 còn yêu cầu available hợp lệ. Cờ minimum_nights không bị loại khỏi K07. `metric_before/metric_after` của calendar `minnights_outlier` chỉ mô phỏng tỷ lệ còn trống (0-1) nếu bỏ cờ, không phải kết quả lọc thực tế của pipeline; tên metric và action ghi rõ sự khác biệt này.

Giá chỉ phân tích ngày 2026-06-20; `kpi_by_snapshot.csv` không chứa cột giá. `price_quote_*` và estimated_revenue không dùng thay price. Các giá trị QA được giữ trong bảng nguồn; bước KPI chỉ lọc khi tính toán, không sửa dữ liệu sau QA.

`kpi_by_neighbourhood.csv` bổ sung K01-K06 theo **neighbourhood_cleansed** ở mốc cuối; đây là phân nhóm hành chính khác với ô analysis_area do giảng viên cấp. Không gọi A01-A08 là quận. Số listing là số trong mẫu được giao; không suy ra thị phần hoặc tổng nguồn cung thành phố. Chọn mốc cuối bằng max(config.snapshots), không ghi cứng ngày trong code.

K08 nối vùng bằng listing_id dạng chuỗi và đối chiếu mapping review_id-listing_id từ giảng viên. Chỉ nhận method=llm; từ chối baseline, ID ngoài mẫu, trùng review và nhãn/aspect sai. Kết quả một phần chỉ chạy khi có cờ --allow-partial-llm, ghi partial/coverage và mẫu số. Tổng tỷ lệ negative aspects có thể >100% vì một review nhắc nhiều khía cạnh.

| Hình | Nguồn duy nhất cho số liệu | KPI |
|---|---|---|
| spatial/area_grid.png | analysis_areas.csv | Phạm vi K01 |
| spatial/price_by_area.png | kpi_by_area.csv | K03 |
| spatial/missing_price_by_area.png | kpi_by_area.csv | K04 |
| spatial/neighbourhood_supply.png | kpi_by_neighbourhood.csv | K01 |
| temporal/zero_reviews.png | kpi_by_snapshot.csv | K05 |
| temporal/unavailable.png | kpi_by_snapshot.csv | K07 |
| temporal/calendar_month.png | kpi_calendar_month.csv | K07 |
| llm/sentiment.png | kpi_llm_sentiment.csv | K08 và phân phối sentiment |
| llm/negative_aspects.png | kpi_llm_aspects.csv | Bổ sung K08 |

`src.viz` không tự tính lại KPI từ listing/calendar. Sơ đồ ô lấy trực tiếp ranh giới giảng viên cấp; không tự gán lại vùng bằng tọa độ.

## Câu chuyện lưu trú ngoài Centro Storico

Bên đặt hàng giả định của báo cáo hiện tại: Cơ quan quản lý và xúc tiến du lịch Rome.
Bộ K01-K08 được giữ làm kiểm tra nền. Bảy chỉ số S01-S07 dùng cho quyết định sàng lọc:

- S01: median price sau khi loại missing, nonpositive và flag_price_outlier; EUR/đêm, chỉ snapshot cuối.
- S02: median của price/accommodates hợp lệ; EUR/chỗ tối đa, không phải giá thực trả mỗi khách.
- S03: 100 × mean(estimated_occupancy_l365d)/365; đơn vị %, mẫu số là listing có số đêm hợp lệ trong [0,365]. Đây là số liệu mô hình hóa, không phải booking quan sát.
- S04: median review_scores_value; thang 5; loại missing và công bố n, Q1, Q3.
- S05: 100 × listing có host_is_superhost=t / listing có trạng thái t/f. Không phải tỷ lệ chủ nhà duy nhất.
- S06/S07: 100 × review có location trong positive/negative_aspects / review LLM status=ok của nhóm. Một review có thể chứa nhiều aspect; không dùng baseline thay LLM.

Centro Storico: neighbourhood_cleansed đúng bằng cấu hình story.central_neighbourhood.
Ứng viên outer: analysis_area đúng bằng story.candidate_area, loại Centro.
Other_outer: toàn bộ phần ngoài Centro còn lại. Ba nhóm là phân hoạch, không chồng lấn.
Các phép so sánh giá sử dụng cùng quy tắc ngoại lai K03; các tỷ lệ tính riêng từng mẫu số.
Sàng lọc là khám phá trên cùng mẫu, chưa phải kiểm định độc lập; số listing không là năng lực nguồn cung toàn địa bàn.

Các đầu ra tự sinh từ src/story.py thông qua src/kpi.py:

- kpi_story_candidates.csv: sàng lọc đầy đủ tám phần outer, giá chỉ snapshot cuối.
- kpi_story_groups.csv: nhóm đối chứng, n hợp lệ, giá, occupancy, value/IQR, cleanliness, Superhost.
- kpi_story_locations.csv: listing_id, tọa độ và nhóm để vẽ bản đồ; giữ phân vùng giảng viên cấp.
- kpi_story_occupancy.csv: bốn snapshot × ba nhóm, không có chuỗi thời gian giá.
- kpi_story_llm_aspects.csv và kpi_story_llm_coverage.csv: tử số/mẫu số, sentiment và độ phủ listing.
- kpi_story_city_cost.csv: số review toàn nguồn mốc cuối, SHA-256 file gzip, đơn giá ghi nhận và chi phí ngoại suy tuyến tính. Không cộng bốn snapshot vì reviews lặp lại; không phải hóa đơn thực tế.

Bốn hình mới trong figures/: spatial/story_groups_map.png, spatial/story_price_occupancy.png,
temporal/story_occupancy.png, llm/story_aspects.png. src/story_viz.py đọc các CSV để sinh hình. Báo cáo được soạn riêng bằng LaTeX/Overleaf và xuất thủ công vào reports/report.pdf; pipeline không tạo hay ghi đè PDF.
Các hình và bảng bắt buộc kiểm tra trong tests/test_story.py và tests/test_pipeline_outputs.py.
