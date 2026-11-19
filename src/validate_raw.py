"""Kiểm tra dữ liệu raw trước khi lọc theo ID được cấp."""

import csv
import gzip
import json
import logging


LOGGER = logging.getLogger(__name__)

# Các cột bắt buộc ở mọi mốc; listings.price chỉ bắt buộc ở mốc cuối.
REQUIRED_COLUMNS = {
    "listings": [
        "id", "room_type", "number_of_reviews", "latitude", "longitude"
    ],
    "calendar": [
        "listing_id", "date", "available", "minimum_nights", "maximum_nights"
    ],
    "reviews": ["id", "listing_id", "date", "comments"],
}

ID_COLUMNS = {
    "listings": ["id"],
    "calendar": ["listing_id"],
    "reviews": ["id", "listing_id"],
}


class RawValidationError(ValueError):
    """Lỗi dữ liệu đầu vào của bước validate_raw."""


def _check_file(path, label):
    """File phải tồn tại và có dữ liệu."""
    if not path.is_file():
        raise RawValidationError(f"{label}: không tìm thấy file {path}")
    if path.stat().st_size == 0:
        raise RawValidationError(f"{label}: file rỗng {path}")


def _load_manifest(path):
    """Đọc manifest và trả về danh sách bản ghi file."""
    _check_file(path, "manifest")

    try:
        with path.open("r", encoding="utf-8") as file:
            manifest = json.load(file)
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise RawValidationError(f"manifest: không đọc được {path}: {error}") from error

    if not isinstance(manifest, dict):
        raise RawValidationError("manifest: nội dung phải là JSON object")
    return manifest


def _tim_ban_ghi(records, snapshot, resource, filename):
    """Tìm đúng một bản ghi của snapshot/resource trong manifest."""
    matching_record = None
    for record in records:
        if not isinstance(record, dict):
            raise RawValidationError("manifest: bản ghi file không hợp lệ")
        if record.get("snapshot") == snapshot and record.get("filename") == filename:
            if matching_record is not None:
                raise RawValidationError(f"manifest: bản ghi trùng {snapshot} {resource}")
            matching_record = record

    if matching_record is None:
        raise RawValidationError(f"manifest: thiếu {snapshot} {resource}")
    return matching_record


def _kiem_tra_duong_dan_va_url(record, config, paths, snapshot, resource, raw_path):
    """Đường dẫn lưu và URL tải trong bản ghi phải khớp config."""
    # Manifest do Windows tạo có thể dùng dấu \ trong đường dẫn.
    recorded_path = str(record.get("path", "")).replace("\\", "/")
    expected_path = paths.relative_to_root(raw_path).as_posix()
    expected_url_start = config["base_url"].rstrip("/") + "/" + snapshot + "/"
    recorded_url = str(record.get("url", ""))

    if recorded_path != expected_path or not recorded_url.startswith(expected_url_start):
        raise RawValidationError(
            f"manifest: đường dẫn hoặc URL sai cho {snapshot} {resource}"
        )


def _kiem_tra_manifest(config, paths):
    """Đối chiếu nguồn tải trong manifest với config Rome."""
    manifest = _load_manifest(paths.download_manifest_file)

    for field in ["city", "data_root"]:
        if manifest.get(field) != config[field]:
            raise RawValidationError(f"manifest: {field} không khớp config")

    records = manifest.get("files")
    if not isinstance(records, list):
        raise RawValidationError("manifest: files phải là danh sách")

    for snapshot in config["snapshots"]:
        for resource in ["listings", "calendar", "reviews", "neighbourhoods"]:
            raw_path = paths.raw_snapshot_file(snapshot, resource)
            record = _tim_ban_ghi(records, snapshot, resource, raw_path.name)
            _kiem_tra_duong_dan_va_url(record, config, paths, snapshot, resource, raw_path)


def _check_header(header, label, snapshot, resource, require_price):
    """Header phải có, không trùng tên cột và đủ cột bắt buộc."""
    if not header:
        raise RawValidationError(f"{label}: thiếu CSV header")
    if len(header) != len(set(header)):
        raise RawValidationError(f"{label}: tên cột bị trùng")

    required_columns = list(REQUIRED_COLUMNS[resource])
    if resource == "listings" and require_price:
        required_columns.append("price")
    for column in required_columns:
        if column not in header:
            raise RawValidationError(f"{label}: thiếu cột {column}")

    # calendar.price là cột tùy chọn; thiếu cột này không loại dữ liệu.
    if resource == "calendar" and "price" not in header:
        LOGGER.info("[RAW] %s | calendar.price không có trong nguồn; hợp lệ", snapshot)


def _kiem_tra_tung_dong(reader, header, label, resource):
    """Mỗi dòng phải đủ số cột và ID là số nguyên; trả về số dòng dữ liệu."""
    column_count = len(header)
    id_positions = [(column, header.index(column)) for column in ID_COLUMNS[resource]]
    row_count = 0

    for row in reader:
        if not row:
            continue
        row_count += 1
        if len(row) != column_count:
            raise RawValidationError(f"{label}: số cột sai ở dòng dữ liệu {row_count}")

        for column, position in id_positions:
            value = row[position]
            if not value or not value.isascii() or not value.isdecimal():
                raise RawValidationError(
                    f"{label}: ID không phải số nguyên ở dòng {row_count}, "
                    f"cột {column}: {value!r}"
                )

    if row_count == 0:
        raise RawValidationError(f"{label}: CSV không có dòng dữ liệu")
    return row_count


def _check_csv(path, snapshot, resource, *, require_price=False):
    """Đọc từng dòng CSV gzip, kiểm tra cột và ID; trả về số dòng."""
    label = f"{snapshot} {resource}"
    _check_file(path, label)
    csv.field_size_limit(10_000_000)

    try:
        with gzip.open(path, "rt", encoding="utf-8-sig", newline="") as file:
            reader = csv.reader(file, strict=True)
            header = next(reader, None)
            _check_header(header, label, snapshot, resource, require_price)
            return _kiem_tra_tung_dong(reader, header, label, resource)

    except RawValidationError:
        raise
    except (OSError, UnicodeError, EOFError, csv.Error) as error:
        raise RawValidationError(
            f"{label}: không đọc được CSV gzip {path}: {error}"
        ) from error


def _check_geojson(path, snapshot):
    """Kiểm tra file ranh giới và trả về số vùng trong file."""
    label = f"{snapshot} neighbourhoods"
    _check_file(path, label)

    try:
        with path.open("r", encoding="utf-8") as file:
            data = json.load(file)
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise RawValidationError(f"{label}: không đọc được GeoJSON: {error}") from error

    if not isinstance(data, dict) or data.get("type") != "FeatureCollection":
        raise RawValidationError(f"{label}: cần GeoJSON FeatureCollection")

    features = data.get("features")
    if not isinstance(features, list) or not features:
        raise RawValidationError(f"{label}: features phải là danh sách không rỗng")

    for number, feature in enumerate(features, start=1):
        if not isinstance(feature, dict) or feature.get("type") != "Feature":
            raise RawValidationError(f"{label}: feature {number} không hợp lệ")
        geometry = feature.get("geometry")
        if not isinstance(geometry, dict) or geometry.get("type") not in [
            "Polygon", "MultiPolygon"
        ]:
            raise RawValidationError(f"{label}: geometry của feature {number} không hợp lệ")

    return len(features)


def run(config, paths):
    """Kiểm tra từng snapshot raw và trả về số dòng của mỗi file."""
    _kiem_tra_manifest(config, paths)
    summary = {}
    last_snapshot = max(config["snapshots"])

    for snapshot in config["snapshots"]:
        counts = {}
        for resource in ["listings", "calendar", "reviews"]:
            path = paths.raw_snapshot_file(snapshot, resource)
            LOGGER.info("[RAW] %s | %s: đang kiểm tra...", snapshot, resource)
            counts[resource] = _check_csv(
                path, snapshot, resource,
                require_price=(resource == "listings" and snapshot == last_snapshot),
            )
            LOGGER.info("[RAW] %s | %s: %s dòng, hợp lệ",
                        snapshot, resource, f"{counts[resource]:,}")

        geojson_path = paths.raw_neighbourhoods_file(snapshot)
        counts["neighbourhoods"] = _check_geojson(geojson_path, snapshot)
        summary[snapshot] = counts
        LOGGER.info("[RAW] %s | neighbourhoods: %s vùng, hợp lệ",
                    snapshot, counts["neighbourhoods"])

    return summary
