
import html
import logging
import re
import pandas as pd
LOGGER = logging.getLogger(__name__)
REPORT_COLUMNS = [
    "rule_name", "table", "column", "condition", "action",
    "affected_rows", "metric_before", "metric_after",
    "reason", "snapshot", "metric",
]
CHANGE_COLUMNS = ["snapshot", "table", "key", "rule_name", "column", "old_value", "new_value"]
CHANGES_FILENAME = "qa_changes.csv"
CHANGES_LIMIT = 200
PRICE_MAX_EUR = 5000
LAST_SCRAPED_MAX_DAYS = 7
CALENDAR_WINDOW_DAYS = 365
ROOM_TYPES = {"Entire home/apt", "Private room", "Shared room", "Hotel room"}
CATEGORY_COLUMNS = ["room_type", "neighbourhood_cleansed", "analysis_area"]
NUMBER_COLUMNS = ["minimum_nights", "maximum_nights", "number_of_reviews"]
DROP_LISTING_COLUMNS = [
    "host_name", "host_about", "host_url", "host_profile_url",
    "host_thumbnail_url", "host_picture_url", "picture_url",
]
DROP_REVIEW_COLUMNS = ["reviewer_name"]
HTML_TAG = re.compile(
    r"</?[A-Za-z][A-Za-z0-9]*"
    r"(?:\s+[A-Za-z_:-]+=(?:\"[^\"]*\"|'[^']*'|[^\s\"'<>]+))*\s*/?>"
)
WHITESPACE = re.compile(r"\s+")
PRICE_FORMAT = r"-?[0-9]+(\.[0-9]+)?"
BLANK_NUMBER = "ô rỗng: NaN, không gắn cờ; ô có giá trị không đọc được: NaN, gắn cờ flag_bad_number"
BLANK_DATE = "ô rỗng: giữ rỗng, không gắn cờ; ô sai định dạng ISO: giữ nguyên, gắn cờ flag_bad_date"
COLUMN_NOTES = {
    "listings": {
        "snapshot": ("Ngày chụp dữ liệu (ISO)", "không thiếu"),
        "listing_id": ("Mã chỗ ở", "không thiếu"),
        "analysis_area": ("Vùng A01-A08 do giảng viên cấp", "không thiếu"),
        "neighbourhood_cleansed": ("Khu vực của chỗ ở, đã bỏ khoảng trắng thừa", "giữ nguyên"),
        "room_type": ("Loại phòng, đã bỏ khoảng trắng thừa", "giữ nguyên"),
        "price_raw": ("Giá gốc từ nguồn (có ký hiệu tiền tệ)",
                      "giữ nguyên; rỗng nếu nguồn rỗng hoặc snapshot không có cột price"),
        "price": ("Giá mỗi đêm sau khi ép kiểu, đơn vị EUR; giữ dấu âm nếu nguồn có",
                  "ô rỗng hoặc không đọc được: NaN, gắn cờ flag_missing_price"),
        "minimum_nights": ("Số đêm tối thiểu", BLANK_NUMBER),
        "maximum_nights": ("Số đêm tối đa", BLANK_NUMBER),
        "number_of_reviews": ("Tổng số đánh giá", BLANK_NUMBER),
        "last_scraped": ("Ngày cào listing (ISO)", BLANK_DATE),
        "flag_missing_price": ("True nếu thiếu cột price, ô rỗng hoặc không đọc được giá", "không thiếu"),
        "flag_price_outlier": ("True nếu giá <= 0 (kể cả giá âm) hoặc vượt ngưỡng price_max_eur", "không thiếu"),
        "flag_minnights_outlier": ("True nếu minimum_nights vượt qa.minimum_nights_max", "không thiếu"),
        "flag_bad_number": ("True nếu một ô số có giá trị nhưng không đọc được (ô rỗng không tính)", "không thiếu"),
        "flag_bad_date": ("True nếu last_scraped có giá trị nhưng không đúng ISO (ô rỗng không tính)", "không thiếu"),
        "flag_last_scraped_offset": ("True nếu last_scraped lệch ngày chụp quá 7 ngày", "không thiếu"),
        "flag_room_type_unknown": ("True nếu room_type ngoài danh sách đã biết", "không thiếu"),
        "flag_duplicate": ("True nếu trùng (snapshot, listing_id) với dòng trước", "không thiếu"),
        "flag_category_changed": ("True nếu danh mục đổi so với snapshot trước", "không thiếu"),
    },
    "calendar": {
        "snapshot": ("Ngày chụp dữ liệu (ISO)", "không thiếu"),
        "listing_id": ("Mã chỗ ở", "không thiếu"),
        "date": ("Ngày trong lịch (ISO)", BLANK_DATE),
        "available": ("True nếu ngày còn trống", "ô rỗng hoặc khác t/f: NaN, gắn cờ flag_bad_available"),
        "minimum_nights": ("Số đêm tối thiểu của ngày đó", BLANK_NUMBER),
        "maximum_nights": ("Số đêm tối đa của ngày đó", BLANK_NUMBER),
        "flag_bad_date": ("True nếu date có giá trị nhưng không đúng ISO (ô rỗng không tính)", "không thiếu"),
        "flag_date_outside_window": ("True nếu date < snapshot hoặc date >= snapshot + 365 ngày; cửa sổ [snapshot, snapshot+365)", "không thiếu"),
        "flag_bad_available": ("True nếu available không phải t hoặc f (kể cả ô rỗng)", "không thiếu"),
        "flag_bad_number": ("True nếu một ô số có giá trị nhưng không đọc được (ô rỗng không tính)", "không thiếu"),
        "flag_minnights_outlier": ("True nếu minimum_nights vượt qa.minimum_nights_max", "không thiếu"),
        "flag_duplicate": ("True nếu trùng (snapshot, listing_id, date) với dòng trước", "không thiếu"),
    },
    "reviews": {
        "snapshot": ("Ngày chụp dữ liệu (ISO)", "không thiếu"),
        "review_id": ("Mã đánh giá", "không thiếu"),
        "listing_id": ("Mã chỗ ở được đánh giá", "không thiếu"),
        "date": ("Ngày đánh giá (ISO)", BLANK_DATE),
        "reviewer_id": ("Mã người đánh giá", "giữ nguyên"),
        "comments_raw": ("Nội dung gốc từ nguồn", "giữ nguyên"),
        "comments_clean": ("Nội dung đã bỏ thẻ HTML và khoảng trắng thừa; giữ ngôn ngữ, emoji, dấu câu", "rỗng nếu nội dung gốc rỗng"),
        "Mẫu LLM": ("x nếu thuộc 1.000 review chạy LLM (do giảng viên cấp)", "rỗng nếu không thuộc mẫu"),
        "Nhãn tay": ("x nếu thuộc 100 review gán nhãn tay (do giảng viên cấp)", "rỗng nếu không thuộc mẫu"),
        "flag_empty_comment": ("True nếu comments_clean rỗng", "không thiếu"),
        "flag_bad_date": ("True nếu date có giá trị nhưng không đúng ISO (ô rỗng không tính)", "không thiếu"),
        "flag_duplicate": ("True nếu trùng review_id với dòng trước trong cùng snapshot", "không thiếu"),
        "flag_orphan_listing": ("True nếu listing_id không có trong listings cùng snapshot", "không thiếu"),
        "flag_repeated_in_other_snapshot": ("True nếu review_id cũng xuất hiện ở snapshot khác", "không thiếu"),
        "flag_comment_changed": ("True nếu nội dung gốc khác nhau giữa các snapshot", "không thiếu"),
    },
}
TABLE_NOTES = {
    "listings": (
        "listings_<snapshot>.csv.gz",
        "Một chỗ ở trong một snapshot",
        "(snapshot, listing_id)",
    ),
    "calendar": (
        "calendar_<snapshot>.csv.gz",
        "Một chỗ ở trong một ngày của lịch",
        "(snapshot, listing_id, date)",
    ),
    "reviews": (
        "reviews_<snapshot>.csv.gz",
        "Một đánh giá trong một snapshot (cùng review_id có thể lặp ở nhiều snapshot)",
        "(snapshot, review_id)",
    ),
}
def clean_comment(text):
    """Remove real HTML tags and extra whitespace; keep text such as "<3", language, case and emoji."""
    text = HTML_TAG.sub(" ", text)
    text = html.unescape(text)
    return WHITESPACE.sub(" ", text).strip()
def _read_subset(path):
    """Read a subset file as text so IDs never become floats."""
    return pd.read_csv(path, dtype=str, keep_default_na=False)
def _write_csv(frame, output_path):
    """Write a CSV completely before replacing its final path."""
    temporary_path = output_path.with_name(output_path.name + ".part")
    compression = "gzip" if output_path.suffix == ".gz" else None
    try:
        frame.to_csv(temporary_path, index=False, compression=compression)
        temporary_path.replace(output_path)
    except Exception:
        temporary_path.unlink(missing_ok=True)
        raise
def _add_rule(report, snapshot, table, rule_name, column, condition, action, reason,
              affected, metric=None, before=None, after=None):
    """Append the result of one QA rule to the report."""
    report.append({
        "rule_name": rule_name,
        "table": table,
        "column": column,
        "condition": condition,
        "action": action,
        "affected_rows": int(affected),
        "metric_before": before,
        "metric_after": after,
        "reason": reason,
        "snapshot": snapshot,
        "metric": metric,
    })
def _record_changes(changes, snapshot, table, rule_name, column, keys, old, new, mask):
    """Keep a sample of the cells a rule changed; the full count is in the report."""
    selected = mask[mask].index[:CHANGES_LIMIT]
    if len(selected) == 0:
        return
    changes.append(pd.DataFrame({
        "snapshot": snapshot,
        "table": table,
        "key": keys.loc[selected].to_numpy(),
        "rule_name": rule_name,
        "column": column,
        "old_value": old.loc[selected].to_numpy(),
        "new_value": new.astype("string").loc[selected].to_numpy(),
    }))
def _to_number(series):
    """Convert text to numbers; empty text is missing and unreadable text is marked bad."""
    blank = series.str.strip().eq("")
    number = pd.to_numeric(series.where(~blank, pd.NA), errors="coerce")
    bad = number.isna() & ~blank
    if (number.dropna() % 1 == 0).all():
        number = number.astype("Int64")
    return number, bad
def _to_date(series):
    """Parse ISO dates; unreadable text is marked bad and stays unchanged in the output."""
    date = pd.to_datetime(series, format="%Y-%m-%d", errors="coerce")
    bad = date.isna() & series.str.strip().ne("")
    return date, bad
def _qa_listings(frame, snapshot, config, report, changes, require_price=True):
    """Fix types and categories of one listings snapshot, then add the flag columns."""
    if "price" not in frame.columns:
        if require_price:
            raise ValueError(f"Snapshot {snapshot}: listings thiếu cột price, không tính được KPI giá.")
        LOGGER.warning("[QA] %s | listings không có cột price; coi mọi dòng là thiếu giá.", snapshot)
        frame = frame.assign(price="")
        _add_rule(report, snapshot, "listings", "price_column_absent", "price",
                  "snapshot không có cột price",
                  "tạo price_raw rỗng và price NaN, gắn cờ flag_missing_price cho mọi dòng",
                  "Snapshot cũ được phép thiếu cột giá; vẫn QA các cột khác", len(frame))
    dropped = [c for c in DROP_LISTING_COLUMNS if c in frame.columns]
    _add_rule(report, snapshot, "listings", "drop_columns", ",".join(dropped),
              "cột chứa thông tin cá nhân của chủ nhà hoặc đường dẫn ảnh",
              "bỏ khỏi dữ liệu processed; dữ liệu gốc vẫn còn trong subset và raw",
              "Không dùng trong phân tích và là thông tin cá nhân", len(frame))
    frame = frame.drop(columns=dropped).reset_index(drop=True)
    total = len(frame)
    keys = frame["listing_id"]
    price_max = config["qa"].get("price_max_eur", PRICE_MAX_EUR)
    nights_max = config["qa"]["minimum_nights_max"]
    raw_price = frame["price"]
    digits = raw_price.str.replace(r"[^0-9.\-]", "", regex=True)
    price = pd.to_numeric(digits.replace("", pd.NA), errors="coerce")
    frame.insert(frame.columns.get_loc("price"), "price_raw", raw_price)
    frame["price"] = price
    with_symbol = raw_price.ne("") & ~raw_price.str.fullmatch(PRICE_FORMAT)
    _add_rule(report, snapshot, "listings", "price_format", "price",
              "price_raw có ký hiệu tiền tệ hoặc dấu phân cách nghìn",
              "chuyển thành số vào price (giữ dấu âm), giữ price_raw",
              "Giá nguồn là chuỗi như $1,200.00 nên không tính được",
              with_symbol.sum())
    missing_price = price.isna()
    frame["flag_missing_price"] = missing_price
    _add_rule(report, snapshot, "listings", "missing_price", "price",
              "price_raw rỗng hoặc không đọc được thành số",
              "gắn cờ flag_missing_price, không điền giá trị",
              "Không có giá thì không đưa vào KPI giá; điền giá sẽ làm sai KPI",
              missing_price.sum(), "số dòng có giá", total, total - missing_price.sum())
    outlier = ((price <= 0) | (price > price_max)).fillna(False)
    frame["flag_price_outlier"] = outlier
    _add_rule(report, snapshot, "listings", "price_outlier", "price",
              f"price <= 0 hoặc price > {price_max}",
              "gắn cờ flag_price_outlier, không xóa",
              "Giá không dương là lỗi; giá rất cao có thể là nhập sai hoặc giá chặn đặt phòng",
              outlier.sum(), "trung vị price (EUR)",
              price.median() if price.notna().any() else float('nan'),
              price[~outlier].median() if price[~outlier].notna().any() else float('nan'))
    bad_number = pd.Series(False, index=frame.index)
    for column in NUMBER_COLUMNS:
        old = frame[column]
        number, bad = _to_number(old)
        frame[column] = number
        bad_number |= bad
        _record_changes(changes, snapshot, "listings", "number_parse", column, keys, old, number, bad)
        _add_rule(report, snapshot, "listings", "number_parse", column,
                  f"{column} không đọc được thành số",
                  "ép kiểu số; giá trị lỗi đặt NaN, gắn cờ flag_bad_number, ghi giá trị cũ vào qa_changes.csv",
                  "Cột số phải đúng kiểu để tính KPI", bad.sum())
    frame["flag_bad_number"] = bad_number
    nights_outlier = (frame["minimum_nights"] > nights_max).fillna(False).astype(bool)
    frame["flag_minnights_outlier"] = nights_outlier
    _add_rule(report, snapshot, "listings", "minnights_outlier", "minimum_nights",
              f"minimum_nights > {nights_max}",
              "gắn cờ flag_minnights_outlier, không xóa",
              "Hơn một năm tối thiểu thì gần như không thể đặt phòng",
              nights_outlier.sum())
    scraped, bad_date = _to_date(frame["last_scraped"])
    frame["last_scraped"] = scraped.dt.strftime("%Y-%m-%d").where(~bad_date, frame["last_scraped"])
    frame["flag_bad_date"] = bad_date
    _add_rule(report, snapshot, "listings", "date_format", "last_scraped",
              "last_scraped không đúng YYYY-MM-DD",
              "gắn cờ flag_bad_date, giữ nguyên giá trị",
              "Ngày phải đúng ISO để so sánh giữa các snapshot", bad_date.sum())
    offset = ((scraped - pd.Timestamp(snapshot)).abs()
              > pd.Timedelta(days=LAST_SCRAPED_MAX_DAYS)).fillna(False)
    frame["flag_last_scraped_offset"] = offset
    _add_rule(report, snapshot, "listings", "last_scraped_offset", "last_scraped",
              f"last_scraped lệch ngày chụp quá {LAST_SCRAPED_MAX_DAYS} ngày",
              "gắn cờ flag_last_scraped_offset, không xóa",
              "Một số listing được cào muộn hơn ngày chụp của snapshot",
              offset.sum())
    changed = pd.Series(False, index=frame.index)
    for column in CATEGORY_COLUMNS:
        old = frame[column]
        cleaned = old.str.replace(WHITESPACE, " ", regex=True).str.strip()
        mask = cleaned.ne(old)
        changed |= mask
        frame[column] = cleaned
        _record_changes(changes, snapshot, "listings", "category_whitespace", column,
                        keys, old, cleaned, mask)
    _add_rule(report, snapshot, "listings", "category_whitespace", ",".join(CATEGORY_COLUMNS),
              "giá trị có khoảng trắng thừa ở đầu, cuối hoặc giữa",
              "chuẩn hóa khoảng trắng, ghi giá trị cũ vào qa_changes.csv",
              "Giá trị viết khác nhau sẽ bị đếm thành nhiều nhóm", changed.sum())
    unknown_room = ~frame["room_type"].isin(ROOM_TYPES)
    frame["flag_room_type_unknown"] = unknown_room
    _add_rule(report, snapshot, "listings", "room_type_unknown", "room_type",
              "room_type ngoài danh sách đã biết",
              "gắn cờ flag_room_type_unknown, không đổi giá trị",
              "Danh mục lạ có thể là lỗi nhập hoặc loại phòng mới", unknown_room.sum())
    duplicate = frame.duplicated(["snapshot", "listing_id"], keep="first")
    frame["flag_duplicate"] = duplicate
    _add_rule(report, snapshot, "listings", "duplicate_key", "snapshot,listing_id",
              "trùng (snapshot, listing_id) với dòng đứng trước",
              "gắn cờ flag_duplicate, giữ dòng đầu tiên không cờ",
              "Mỗi chỗ ở chỉ được xuất hiện một lần trong một snapshot", duplicate.sum())
    return frame
def _cross_check_listings(frames, snapshots, report):
    """Compare listings between snapshots: presence and category changes."""
    ids = [set(frames[snapshot]["listing_id"]) for snapshot in snapshots]
    partial = set.union(*ids) - set.intersection(*ids)
    _add_rule(report, "all", "listings", "listing_not_in_all_snapshots", "listing_id",
              "listing_id không xuất hiện ở đủ mọi snapshot",
              "chỉ báo cáo, không gắn cờ",
              "Cùng một chỗ ở lặp lại giữa các snapshot là bình thường; "
              "chỗ ở biến mất hoặc mới xuất hiện thì cần biết",
              len(partial))
    original = [
        {c for c in frames[snapshot].columns if not c.startswith("flag_") and c != "price_raw"}
        for snapshot in snapshots
    ]
    drifting = set.union(*original) - set.intersection(*original)
    _add_rule(report, "all", "listings", "columns_differ_between_snapshots", "(tất cả cột)",
              "cột chỉ có ở một số snapshot",
              "chỉ báo cáo, không thêm hoặc bỏ cột",
              "Inside Airbnb thêm cột mới ở các snapshot sau; "
              "KPI so sánh giữa snapshot chỉ nên dùng cột có ở mọi snapshot",
              len(drifting))
    previous = None
    for snapshot in snapshots:
        frame = frames[snapshot]
        changed = pd.Series(False, index=frame.index)
        if previous is not None:
            before = previous.loc[~previous["flag_duplicate"]].set_index("listing_id")
            for column in CATEGORY_COLUMNS:
                old = frame["listing_id"].map(before[column])
                changed |= old.notna() & old.ne(frame[column])
        frame["flag_category_changed"] = changed
        _add_rule(report, snapshot, "listings", "category_changed", ",".join(CATEGORY_COLUMNS),
                  "danh mục khác với snapshot liền trước",
                  "gắn cờ flag_category_changed, không đổi giá trị",
                  "Khu vực hoặc loại phòng đổi giữa các snapshot làm KPI theo vùng khó so sánh",
                  changed.sum())
        previous = frame
def _qa_calendar(frame, snapshot, config, report, changes):
    """Fix types of one calendar snapshot, then add the flag columns."""
    frame = frame.reset_index(drop=True)
    keys = frame["listing_id"] + "|" + frame["date"]
    nights_max = config["qa"]["minimum_nights_max"]
    date, bad_date = _to_date(frame["date"])
    frame["date"] = date.dt.strftime("%Y-%m-%d").where(~bad_date, frame["date"])
    frame["flag_bad_date"] = bad_date
    _add_rule(report, snapshot, "calendar", "date_format", "date",
              "date không đúng YYYY-MM-DD",
              "gắn cờ flag_bad_date, giữ nguyên giá trị",
              "Ngày phải đúng ISO để nhóm theo thời gian", bad_date.sum())
    start = pd.Timestamp(snapshot)
    outside = ((date < start) | (date >= start + pd.Timedelta(days=CALENDAR_WINDOW_DAYS))).fillna(False)
    frame["flag_date_outside_window"] = outside
    _add_rule(report, snapshot, "calendar", "date_outside_window", "date",
              f"date < snapshot hoặc date >= snapshot + {CALENDAR_WINDOW_DAYS} ngày",
              "gắn cờ flag_date_outside_window, không xóa",
              "Lịch bắt đầu từ ngày cào (last_scraped) chứ không phải ngày chụp, "
              "nên có ngày nằm ngoài cửa sổ 365 ngày của snapshot",
              outside.sum(), "số ngày có date hợp lệ trong cửa sổ [snapshot, snapshot+365)",
              int(date.notna().sum()), int((date.notna() & ~outside).sum()))
    old = frame["available"]
    available = old.str.strip().str.lower().map({"t": True, "f": False})
    bad_available = available.isna()
    frame["available"] = available.astype("boolean")
    frame["flag_bad_available"] = bad_available
    _record_changes(changes, snapshot, "calendar", "available_value", "available",
                    keys, old, available, bad_available)
    _add_rule(report, snapshot, "calendar", "available_value", "available",
              "available không phải t hoặc f",
              "đổi t/f thành True/False; giá trị khác đặt NaN, gắn cờ flag_bad_available, "
              "ghi giá trị cũ vào qa_changes.csv",
              "Cột này phải là đúng/sai để tính tỷ lệ ngày còn trống; không phải occupancy", bad_available.sum())
    bad_number = pd.Series(False, index=frame.index)
    for column in ["minimum_nights", "maximum_nights"]:
        old = frame[column]
        number, bad = _to_number(old)
        frame[column] = number
        bad_number |= bad
        _record_changes(changes, snapshot, "calendar", "number_parse", column, keys, old, number, bad)
        _add_rule(report, snapshot, "calendar", "number_parse", column,
                  f"{column} không đọc được thành số",
                  "ép kiểu số; giá trị lỗi đặt NaN, gắn cờ flag_bad_number, ghi giá trị cũ vào qa_changes.csv",
                  "Cột số phải đúng kiểu để tính KPI", bad.sum())
    frame["flag_bad_number"] = bad_number
    nights_outlier = (frame["minimum_nights"] > nights_max).fillna(False).astype(bool)
    frame["flag_minnights_outlier"] = nights_outlier
    eligible = date.notna() & ~outside & available.notna()
    _add_rule(report, snapshot, "calendar", "minnights_outlier", "minimum_nights",
              f"minimum_nights > {nights_max}",
              "gắn cờ flag_minnights_outlier, không xóa; metric_after chỉ mô phỏng loại cờ này, không phải chính sách lọc K07",
              "Hơn một năm tối thiểu thì ngày đó gần như không thể đặt",
              nights_outlier.sum(), "tỷ lệ ngày còn trống (0-1; mô phỏng loại ngoại lai minimum_nights)",
              available[eligible].astype("float").mean(),
              available[eligible & ~nights_outlier].astype("float").mean())

    duplicate = frame.duplicated(["snapshot", "listing_id", "date"], keep="first")
    frame["flag_duplicate"] = duplicate
    _add_rule(report, snapshot, "calendar", "duplicate_key", "snapshot,listing_id,date",
              "trùng (snapshot, listing_id, date) với dòng đứng trước",
              "gắn cờ flag_duplicate, giữ dòng đầu tiên không cờ",
              "Mỗi chỗ ở chỉ có một dòng cho mỗi ngày", duplicate.sum())
    return frame
def _qa_reviews(frame, snapshot, listing_ids, report):
    """Clean the comments of one reviews snapshot, then add the flag columns."""
    dropped = [c for c in DROP_REVIEW_COLUMNS if c in frame.columns]
    _add_rule(report, snapshot, "reviews", "drop_columns", ",".join(dropped),
              "cột chứa tên người đánh giá",
              "bỏ khỏi dữ liệu processed; dữ liệu gốc vẫn còn trong subset và raw",
              "Không dùng trong phân tích và là thông tin cá nhân", len(frame))
    frame = frame.drop(columns=dropped)
    frame = frame.rename(columns={"comments": "comments_raw"}).reset_index(drop=True)
    clean = frame["comments_raw"].map(clean_comment)
    frame.insert(frame.columns.get_loc("comments_raw") + 1, "comments_clean", clean)
    changed = clean.ne(frame["comments_raw"])
    _add_rule(report, snapshot, "reviews", "clean_comment", "comments_clean",
              "comments_raw có thẻ HTML hoặc khoảng trắng và xuống dòng thừa",
              "tạo comments_clean, giữ comments_raw; không dịch, không đổi chữ hoa thường, giữ emoji",
              "Mô hình đọc văn bản sạch hơn nhưng vẫn giữ tín hiệu cảm xúc và ngôn ngữ",
              changed.sum(), "độ dài trung bình comment (ký tự)",
              frame["comments_raw"].str.len().mean(), clean.str.len().mean())
    empty = clean.eq("")
    frame["flag_empty_comment"] = empty
    _add_rule(report, snapshot, "reviews", "empty_comment", "comments_clean",
              "comments_clean rỗng",
              "gắn cờ flag_empty_comment, không xóa",
              "Review không có nội dung thì không chạy được LLM", empty.sum())
    date, bad_date = _to_date(frame["date"])
    frame["date"] = date.dt.strftime("%Y-%m-%d").where(~bad_date, frame["date"])
    frame["flag_bad_date"] = bad_date
    _add_rule(report, snapshot, "reviews", "date_format", "date",
              "date không đúng YYYY-MM-DD",
              "gắn cờ flag_bad_date, giữ nguyên giá trị",
              "Ngày phải đúng ISO để nhóm theo thời gian", bad_date.sum())
    duplicate = frame.duplicated("review_id", keep="first")
    frame["flag_duplicate"] = duplicate
    _add_rule(report, snapshot, "reviews", "duplicate_key", "review_id",
              "trùng review_id với dòng đứng trước trong cùng snapshot",
              "gắn cờ flag_duplicate, giữ dòng đầu tiên không cờ",
              "Mỗi đánh giá chỉ được xuất hiện một lần trong một snapshot", duplicate.sum())
    orphan = ~frame["listing_id"].isin(listing_ids)
    frame["flag_orphan_listing"] = orphan
    _add_rule(report, snapshot, "reviews", "orphan_listing", "listing_id",
              "listing_id không có trong listings cùng snapshot",
              "gắn cờ flag_orphan_listing, không xóa",
              "Review phải gắn được với một chỗ ở để tính KPI theo vùng", orphan.sum())
    return frame
def _cross_check_reviews(frames, snapshots, report):
    """Compare reviews between snapshots: repeated IDs and changed comments."""
    appearances = pd.concat(
        [frames[snapshot]["review_id"].drop_duplicates() for snapshot in snapshots]
    ).value_counts()
    versions = pd.concat(
        [frames[snapshot][["review_id", "comments_raw"]] for snapshot in snapshots]
    ).drop_duplicates().groupby("review_id").size()

    for snapshot in snapshots:
        frame = frames[snapshot]
        repeated = frame["review_id"].map(appearances) > 1
        changed = frame["review_id"].map(versions) > 1
        frame["flag_repeated_in_other_snapshot"] = repeated
        frame["flag_comment_changed"] = changed
        _add_rule(report, snapshot, "reviews", "repeated_in_other_snapshot", "review_id",
                  "review_id cũng xuất hiện ở snapshot khác",
                  "gắn cờ flag_repeated_in_other_snapshot, giữ cả hai dòng",
                  "Cùng một đánh giá lặp lại giữa các snapshot; khi chạy LLM chỉ nên dùng một bản",
                  repeated.sum())
        _add_rule(report, snapshot, "reviews", "comment_changed", "comments_raw",
                  "cùng review_id nhưng nội dung gốc khác giữa các snapshot",
                  "gắn cờ flag_comment_changed, giữ nguyên",
                  "Nội dung đổi giữa các snapshot là bất thường và cần kiểm tra",
                  changed.sum())

def _describe_dtype(dtype):
    """Return the short type name used in the data dictionary."""
    name = str(dtype)
    if name in ("bool", "boolean"):
        return "bool"
    if name.startswith(("Int", "int")):
        return "int64"
    if name.startswith("float"):
        return "float64"
    return "string"
def _describe_column_counts(columns, snapshots):
    """Describe how many columns a table has in each snapshot and which ones are not shared."""
    counts = {snapshot: len(columns[snapshot]) for snapshot in snapshots}
    if len(set(counts.values())) == 1:
        return [f"- Số cột: {counts[snapshots[-1]]} (giống nhau ở mọi snapshot)"]
    lines = [
        "- Số cột theo snapshot: "
        + ", ".join(f"{snapshot}: {count}" for snapshot, count in counts.items()),
        f"- Bảng cột bên dưới theo snapshot mới nhất ({snapshots[-1]}).",
    ]
    shared = set.intersection(*(set(columns[snapshot]) for snapshot in snapshots))
    seen = []
    for snapshot in snapshots:
        seen += [column for column in columns[snapshot] if column not in shared and column not in seen]
    for column in seen:
        present = [snapshot for snapshot in snapshots if column in columns[snapshot]]
        lines.append(f"  - `{column}` chỉ có ở: {', '.join(present)}")
    return lines
def _write_data_dictionary(output_path, schemas, snapshots, columns):
    """Generate reports/data_dictionary.md from the real processed tables."""
    lines = [
        "# Từ điển dữ liệu — Inside Airbnb Rome (tiền tệ: EUR)",
        "",
        "Tệp này do `src/qa.py` sinh tự động từ dữ liệu processed; không sửa tay.",
        f"Snapshot: {', '.join(snapshots)}.",
        "",
        "Quy ước chung:",
        "",
        "- Không xóa dòng: lỗi được gắn cờ `flag_*` (True là có vấn đề); "
        "tác động ghi trong `reports/qa_report.csv`.",
        "- ID là chuỗi chữ số; đọc bằng `dtype=str`, không dùng float.",
        "- Ngày theo ISO 8601 (YYYY-MM-DD).",
        "- Ô rỗng ở cột số được đọc thành NaN, ô rỗng ở cột ngày giữ rỗng; cả hai không bị gắn cờ lỗi. "
        "`flag_bad_number` và `flag_bad_date` chỉ bật khi ô có giá trị nhưng không đọc được.",
        "- Cột gốc được giữ nguyên bên cạnh cột đã làm sạch (`price_raw`, `comments_raw`).",
        f"- Giá trị bị QA đổi hoặc đặt NaN được ghi lại trong `reports/{CHANGES_FILENAME}` "
        f"(tối đa {CHANGES_LIMIT} dòng mẫu cho mỗi quy tắc, cột và snapshot; "
        "số lượng đầy đủ nằm trong `reports/qa_report.csv`).",
        "",
    ]
    for number, table in enumerate(["listings", "calendar", "reviews"], start=1):
        filename, grain, key = TABLE_NOTES[table]
        dtypes = schemas[table]
        notes = COLUMN_NOTES[table]
        lines += [
            f"## {number}. {filename}",
            "",
            f"- Grain: {grain}",
            f"- Khóa chính: {key}",
        ]
        lines += _describe_column_counts(columns[table], snapshots)
        lines += [
            "",
            "| Cột | Kiểu | Ý nghĩa | Missing |",
            "|---|---|---|---|",
        ]
        for column, dtype in dtypes.items():
            if column in notes:
                meaning, missing = notes[column]
                lines.append(f"| {column} | {_describe_dtype(dtype)} | {meaning} | {missing} |")
        others = [column for column in dtypes.index if column not in notes]
        if others:
            lines += [
                "",
                f"Các cột còn lại ({len(others)} cột) giữ nguyên giá trị từ Inside Airbnb, "
                "QA không chỉnh sửa: " + ", ".join(f"`{column}`" for column in others) + ".",
            ]
        lines.append("")
    lines += [
        "## Cột đã bỏ khỏi dữ liệu processed",
        "",
        "- listings: " + ", ".join(f"`{column}`" for column in DROP_LISTING_COLUMNS)
        + " (thông tin cá nhân của chủ nhà hoặc đường dẫn ảnh, không dùng trong phân tích).",
        "- reviews: " + ", ".join(f"`{column}`" for column in DROP_REVIEW_COLUMNS)
        + " (tên người đánh giá, không dùng trong phân tích).",
        "- Dữ liệu gốc vẫn còn trong `data/raw/` và `data/processed/subset/`.",
        "",
    ]
    output_path.write_text("\n".join(lines), encoding="utf-8")
def run(config, paths):
    """Create the official processed tables, qa_report.csv and data_dictionary.md."""
    snapshots = config["snapshots"]
    paths.ensure_output_directories()
    report = []
    changes = []
    listings = {}
    for snapshot in snapshots:
        frame = _read_subset(paths.subset_listings_file(snapshot))
        listings[snapshot] = _qa_listings(frame, snapshot, config, report, changes,
                                          require_price=snapshot == snapshots[-1])
    _cross_check_listings(listings, snapshots, report)
    for snapshot in snapshots:
        _write_csv(listings[snapshot], paths.processed_listings_file(snapshot))
        LOGGER.info("[QA] %s | listings: %s dòng", snapshot, f"{len(listings[snapshot]):,}")
    calendar_dtypes = None
    calendar_columns = {}
    for snapshot in snapshots:
        frame = _read_subset(paths.subset_calendar_file(snapshot))
        calendar = _qa_calendar(frame, snapshot, config, report, changes)
        _write_csv(calendar, paths.processed_calendar_file(snapshot))
        calendar_dtypes = calendar.dtypes
        calendar_columns[snapshot] = list(calendar.columns)
        LOGGER.info("[QA] %s | calendar: %s dòng", snapshot, f"{len(calendar):,}")
    reviews = {}
    for snapshot in snapshots:
        frame = _read_subset(paths.subset_reviews_file(snapshot))
        reviews[snapshot] = _qa_reviews(
            frame, snapshot, set(listings[snapshot]["listing_id"]), report,
        )
    _cross_check_reviews(reviews, snapshots, report)
    for snapshot in snapshots:
        _write_csv(reviews[snapshot], paths.processed_reviews_file(snapshot))
        LOGGER.info("[QA] %s | reviews: %s dòng", snapshot, f"{len(reviews[snapshot]):,}")
    _write_csv(pd.DataFrame(report, columns=REPORT_COLUMNS), paths.qa_report_file)
    LOGGER.info("[QA] Báo cáo: %s dòng trong %s", len(report),
                paths.relative_to_root(paths.qa_report_file))
    changes_file = paths.reports_dir / CHANGES_FILENAME
    changes_frame = pd.concat(changes, ignore_index=True) if changes else pd.DataFrame(columns=CHANGE_COLUMNS)
    _write_csv(changes_frame, changes_file)
    LOGGER.info("[QA] Giá trị đã đổi: %s dòng mẫu trong %s", f"{len(changes_frame):,}",
                paths.relative_to_root(changes_file))
    schemas = {
        "listings": listings[snapshots[-1]].dtypes,
        "calendar": calendar_dtypes,
        "reviews": reviews[snapshots[-1]].dtypes,
    }
    columns = {
        "listings": {snapshot: list(listings[snapshot].columns) for snapshot in snapshots},
        "calendar": calendar_columns,
        "reviews": {snapshot: list(reviews[snapshot].columns) for snapshot in snapshots},
    }
    _write_data_dictionary(paths.data_dictionary_file, schemas, snapshots, columns)
    LOGGER.info("[QA] Từ điển dữ liệu: %s", paths.relative_to_root(paths.data_dictionary_file))
def main():
    """Run the QA stage from the terminal using the Rome config."""
    from src.config import load_config
    from src.paths import PATHS

    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(message)s", datefmt="%H:%M:%S")
    config = load_config(PATHS.rome_config)
    LOGGER.info("[1/1] QA: làm sạch SUBSET, gắn cờ và tạo dữ liệu PROCESSED.")
    run(config, PATHS)
    LOGGER.info("Hoàn tất: %s file trong %s.",
                3 * len(config["snapshots"]), PATHS.relative_to_root(PATHS.processed_dir))
if __name__ == "__main__":
    main()
