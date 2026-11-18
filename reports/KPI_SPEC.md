# Đặc tả KPI

Stakeholder **đề xuất**, cần nhóm xác nhận: đơn vị vận hành lưu trú ngắn hạn tại Rome. Mục tiêu: mô tả nguồn cung trong tập ID được cấp, so sánh vùng, khả dụng và trải nghiệm khách. Không suy rộng toàn Rome.

Câu hỏi trung tâm đề xuất: Trong mẫu Rome được cấp, các vùng khác nhau thế nào về giá, khả năng cung ứng và trải nghiệm khách, và đâu là điểm cần ưu tiên cải thiện?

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

`src.viz` không tự tính lại KPI từ listing/calendar. Sơ đồ ô lấy trực tiếp ranh giới giảng viên cấp; không tự gán lại vùng bằng tọa độ. Báo cáo ghi Q1-Q5 là câu hỏi đề xuất, không giả định chúng đã được giảng viên/nhóm duyệt.
