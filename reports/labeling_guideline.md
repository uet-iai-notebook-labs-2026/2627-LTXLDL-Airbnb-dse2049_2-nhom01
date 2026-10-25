# Hướng dẫn gán nhãn tay — 100 review (N4 soạn, cả nhóm duyệt)

## Phạm vi

- Chỉ gán đúng 100 review có `Nhãn tay = x` trong `data/samples/review_ids.csv`. Không chọn thêm, không đổi review.
- 100 review cũng nằm trong 1.000 review chạy LLM, vì vậy **không mở `baseline_predictions.csv`, `llm_predictions.csv` hay `llm_cache.jsonl` trước khi cả nhóm gán xong**.

## Chia việc

| Người | Review chính | Gán chồng (đo đồng thuận) | Người duyệt/phân xử |
|---|---|---|---|
| N1 | 20 | 3 review của N5 | N2 |
| N2 | 20 | 3 review của N1 | N3 |
| N3 | 20 | 3 review của N2 | N4 |
| N4 | 20 | 3 review của N3 | N5 |
| N5 | 20 | 3 review của N4 | N1 |

Tổng 23 review/người; 15 review được gán chồng. Phân công cụ thể nằm ở cột `annotator` của:

- `data/samples/manual_labeling_sheet.xlsx` — tải lên Google Drive và mở bằng Google Sheets; tab "Gán nhãn" có sẵn nội dung review, lọc cột `annotator` để thấy phần của mình. Aspect là 9 cột riêng, chọn `khen` / `chê` trong danh sách thả xuống; `src.manual_labels` sẽ chuyển sang định dạng `host|location`.
- `data/samples/manual_labels.csv` — file nhãn chính thức (100 dòng, một dòng/review).
- `data/samples/manual_labels_overlap.csv` — nhãn độc lập của người thứ hai cho 15 review gán chồng.

Gán chồng phải làm độc lập: không xem nhãn của người kia trước khi xong.

## Cột cần điền

| Cột | Giá trị |
|---|---|
| `sentiment` | `positive`, `mixed` hoặc `negative` (chữ thường, bắt buộc) |
| `language` | Mã ISO 639-1: `en`, `it`, `fr`, `de`, `es`…; `und` nếu không xác định |
| `positive_aspects` | Các aspect được khen, ngăn cách bằng `\|`, ví dụ `host\|location`; để trống nếu không có |
| `negative_aspects` | Các aspect bị chê, cùng định dạng |
| `notes` | Ghi chú khi phân vân (không bắt buộc) |

Không sửa `review_id`, `annotator`, `reviewer`.

## Định nghĩa sentiment

- **positive** — hài lòng, không nêu nhược điểm cụ thể nào. Review ngắn, trung tính như “ok”, “như mô tả” mà không chê gì → `positive`.
- **mixed** — nhìn chung hài lòng hoặc lưỡng lự **nhưng có ít nhất một ý chê cụ thể**, kể cả nhỏ (“căn hộ đẹp nhưng phố hơi ồn”).
  - Lời khuyên cảnh báo cho khách sau (“nên mang nút tai”, “cầu thang dốc, cẩn thận”) tính là ý chê.
  - Câu kết lịch sự (“cảm ơn!”, “sẽ quay lại”) không xoá ý chê đã nêu.
- **negative** — ý chê chiếm ưu thế, hoặc khách nói không giới thiệu / không quay lại.
- Câu phủ định ý chê (“không có vấn đề gì”, “not noisy at all”) là khen, không phải chê.
- Chỉ dựa vào những gì được viết; không suy đoán.

## Danh sách aspect (chốt chung với baseline và LLM)

| Aspect | Bao gồm |
|---|---|
| `location` | Khu phố, khoảng cách tới điểm tham quan, giao thông, an ninh khu vực |
| `cleanliness` | Sạch/bẩn, mùi, bụi, vệ sinh |
| `host` | Thái độ, liên lạc, phản hồi, gợi ý của chủ nhà |
| `check_in` | Nhận/trả phòng, chìa khoá, hướng dẫn đến nơi |
| `comfort` | Giường, giấc ngủ, nhiệt độ, điều hoà, sưởi, vòi sen, nước nóng |
| `amenities` | Bếp, Wi-Fi, thiết bị, khăn, ban công/sân thượng, thang máy, đồ dùng |
| `noise` | Yên tĩnh hay ồn ào |
| `value` | Giá cả, đáng tiền |
| `space` | Diện tích, bố cục căn hộ/phòng |

Một aspect vừa được khen vừa bị chê → chỉ ghi ở `negative_aspects`.

## Xử lý bất đồng

1. Sau khi xong, người duyệt (`reviewer`) đọc lại nhãn của người được giao; chỗ không đồng ý thì ghi vào `notes` và hai người thống nhất.
2. Nếu vẫn bất đồng, N4 phân xử theo hướng dẫn này và ghi lý do vào `notes`.
3. Với 15 review gán chồng: nhãn trong `manual_labels.csv` là nhãn cuối cùng sau thống nhất; `manual_labels_overlap.csv` giữ nguyên nhãn độc lập ban đầu của người thứ hai để `src.evaluate` tính Cohen's kappa. Không sửa file overlap sau khi đã so sánh.

## Ví dụ

| Review (rút gọn) | sentiment | positive_aspects | negative_aspects |
|---|---|---|---|
| “Great location, clean flat, Marco was very helpful.” | positive | cleanliness\|host\|location | |
| “Lovely apartment, but the street is noisy at night.” | mixed | | noise |
| “Good host. A little far from attractions but not bad if you bike.” | mixed | host | location |
| “Dirty bathroom, host never answered, would not stay again.” | negative | | cleanliness\|host |
