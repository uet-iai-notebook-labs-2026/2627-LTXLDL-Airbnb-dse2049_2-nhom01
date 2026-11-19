"""Tests for the raw-data validation stage."""

from __future__ import annotations

import csv
import gzip
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from src.paths import ProjectPaths
from src.validate_raw import RawValidationError, run


SNAPSHOT = "2025-09-14"
BASE_URL = "https://data.insideairbnb.com/italy/lazio/rome"


class RawSchemaTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.paths = ProjectPaths(Path(self.temporary_directory.name))
        self.config = {
            "city": "rome",
            "data_root": "italy/lazio/rome",
            "base_url": BASE_URL,
            "snapshots": [SNAPSHOT],
        }
        self.paths.raw_snapshot_dir(SNAPSHOT).mkdir(parents=True)
        self._write_csv(
            self.paths.raw_listings_file(SNAPSHOT),
            ["id", "room_type", "price", "number_of_reviews", "latitude", "longitude"],
            [["123", "Private room", "$50.00", "1", "41.89", "12.49"]],
        )
        self._write_csv(
            self.paths.raw_calendar_file(SNAPSHOT),
            ["listing_id", "date", "available", "price", "minimum_nights", "maximum_nights"],
            [["123", "2025-09-15", "t", "$50.00", "1", "365"]],
        )
        self._write_csv(
            self.paths.raw_reviews_file(SNAPSHOT),
            ["id", "listing_id", "date", "comments"],
            [["456", "123", "2025-09-16", "Great stay"]],
        )
        self.paths.raw_neighbourhoods_file(SNAPSHOT).write_text(
            json.dumps({
                "type": "FeatureCollection",
                "features": [{
                    "type": "Feature",
                    "geometry": {"type": "Polygon", "coordinates": []},
                    "properties": {},
                }],
            }),
            encoding="utf-8",
        )
        self._write_manifest()

    @staticmethod
    def _write_csv(path: Path, fieldnames: list[str], rows: list[list[str]]) -> None:
        with gzip.open(path, "wt", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(fieldnames)
            writer.writerows(rows)

    def _write_manifest(self, *, city: str = "rome") -> None:
        files = []
        for snapshot in self.config["snapshots"]:
            for resource, filename, url_path in (
                ("listings", "listings.csv.gz", "data/listings.csv.gz"),
                ("calendar", "calendar.csv.gz", "data/calendar.csv.gz"),
                ("reviews", "reviews.csv.gz", "data/reviews.csv.gz"),
                ("neighbourhoods", "neighbourhoods.geojson", "visualisations/neighbourhoods.geojson"),
            ):
                path = self.paths.raw_snapshot_file(snapshot, resource)
                files.append({
                    "snapshot": snapshot,
                    "filename": filename,
                    "url": f"{BASE_URL}/{snapshot}/{url_path}",
                    "path": str(path.relative_to(self.paths.root)),
                })
        self.paths.download_manifest_file.write_text(
            json.dumps({
                "city": city,
                "data_root": "italy/lazio/rome",
                "files": files,
            }),
            encoding="utf-8",
        )

    def test_valid_raw_files_return_row_counts(self) -> None:
        """Dữ liệu raw hợp lệ: trả về đúng số dòng của từng file."""
        counts = run(self.config, self.paths)
        self.assertEqual(counts[SNAPSHOT]["listings"], 1)
        self.assertEqual(counts[SNAPSHOT]["calendar"], 1)
        self.assertEqual(counts[SNAPSHOT]["reviews"], 1)
        self.assertEqual(counts[SNAPSHOT]["neighbourhoods"], 1)

    def test_earlier_listing_snapshot_can_omit_price_column(self) -> None:
        """Mốc cũ được thiếu cột price; mốc cuối xác định theo ngày, không theo thứ tự config."""
        latest = "2026-06-20"
        self.paths.raw_snapshot_dir(latest).mkdir()
        for resource in ("listings", "calendar", "reviews", "neighbourhoods"):
            shutil.copyfile(self.paths.raw_snapshot_file(SNAPSHOT, resource),
                            self.paths.raw_snapshot_file(latest, resource))
        # Latest is chronological, even when config order is reversed.
        self.config["snapshots"] = [latest, SNAPSHOT]
        self._write_manifest()
        self._write_csv(self.paths.raw_listings_file(SNAPSHOT),
                        ["id", "room_type", "number_of_reviews", "latitude", "longitude"],
                        [["123", "Private room", "1", "41.89", "12.49"]])
        counts = run(self.config, self.paths)
        self.assertEqual(counts[SNAPSHOT]["listings"], 1)
        self.assertEqual(counts[latest]["listings"], 1)

    def test_latest_listing_snapshot_must_have_price_column(self) -> None:
        """Mốc cuối thiếu cột price trong listings thì phải báo lỗi."""
        self._write_csv(self.paths.raw_listings_file(SNAPSHOT),
                        ["id", "room_type", "number_of_reviews", "latitude", "longitude"],
                        [["123", "Private room", "1", "41.89", "12.49"]])
        with self.assertRaisesRegex(RawValidationError, "listings.*price"):
            run(self.config, self.paths)

    def test_raw_log_identifies_source_counts_without_dumping_a_dictionary(self) -> None:
        """Log có nhãn [RAW] và tên file, không in nguyên cả dict ra màn hình."""
        with self.assertLogs("src.validate_raw", level="INFO") as messages:
            run(self.config, self.paths)
        output = "\n".join(messages.output)
        self.assertIn("[RAW]", output)
        self.assertIn("listings", output)
        self.assertNotIn("{", output)

    def test_short_and_long_csv_rows_are_rejected(self) -> None:
        """Dòng thiếu cột hoặc thừa cột so với header đều bị từ chối."""
        for row in (["456", "123", "2025-09-16"],
                    ["456", "123", "2025-09-16", "Great", "extra"]):
            with self.subTest(row=row):
                self._write_csv(self.paths.raw_reviews_file(SNAPSHOT),
                                ["id", "listing_id", "date", "comments"], [row])
                with self.assertRaisesRegex(RawValidationError, "reviews.*1"):
                    run(self.config, self.paths)

    def test_blank_lines_and_quoted_multiline_comments_are_read_correctly(self) -> None:
        """Bỏ qua dòng trống; comment nhiều dòng trong ngoặc kép vẫn tính là 1 dòng."""
        path = self.paths.raw_reviews_file(SNAPSHOT)
        self._write_csv(path, ["id", "listing_id", "date", "comments"],
                        [["456", "123", "2025-09-16", 'Good, "quiet"\nGreat stay']])
        with gzip.open(path, "at", encoding="utf-8", newline="") as stream:
            stream.write("\n\n")
        self.assertEqual(run(self.config, self.paths)[SNAPSHOT]["reviews"], 1)

    def test_empty_and_non_ascii_identifiers_are_rejected(self) -> None:
        """ID rỗng hoặc là chữ số không phải ASCII (vd số Ả Rập) đều bị từ chối."""
        for review_id in ("", "\u0661\u0662\u0663"):
            with self.subTest(review_id=review_id):
                self._write_csv(self.paths.raw_reviews_file(SNAPSHOT),
                                ["id", "listing_id", "date", "comments"],
                                [[review_id, "123", "2025-09-16", "Great"]])
                with self.assertRaisesRegex(RawValidationError, "reviews.*ID"):
                    run(self.config, self.paths)

    def test_missing_file_names_snapshot_and_resource(self) -> None:
        """Thiếu file thì message lỗi phải nêu rõ mốc và loại file."""
        self.paths.raw_calendar_file(SNAPSHOT).unlink()
        with self.assertRaisesRegex(RawValidationError, "2025-09-14.*calendar"):
            run(self.config, self.paths)

    def test_missing_required_column_is_rejected(self) -> None:
        """Thiếu cột bắt buộc (ở đây là comments) thì báo lỗi."""
        self._write_csv(
            self.paths.raw_reviews_file(SNAPSHOT),
            ["id", "listing_id", "date"],
            [["456", "123", "2025-09-16"]],
        )
        with self.assertRaisesRegex(RawValidationError, "reviews.*comments"):
            run(self.config, self.paths)

    def test_calendar_without_price_is_valid_but_reported(self) -> None:
        """Calendar thiếu cột price vẫn hợp lệ, chỉ ghi log INFO chứ không cảnh báo."""
        self._write_csv(
            self.paths.raw_calendar_file(SNAPSHOT),
            ["listing_id", "date", "available", "minimum_nights", "maximum_nights"],
            [["123", "2025-09-15", "t", "1", "365"]],
        )
        with self.assertLogs("src.validate_raw", level="INFO") as messages:
            counts = run(self.config, self.paths)
        self.assertEqual(counts[SNAPSHOT]["calendar"], 1)
        self.assertIn("calendar.price", " ".join(messages.output))
        self.assertFalse(any("WARNING" in message for message in messages.output))

    def test_blank_listing_price_is_preserved_and_does_not_reject_raw(self) -> None:
        """Ô price để trống là missing hợp lệ, không làm validate thất bại."""
        self._write_csv(
            self.paths.raw_listings_file(SNAPSHOT),
            ["id", "room_type", "price", "number_of_reviews", "latitude", "longitude"],
            [["123", "Private room", "", "1", "41.89", "12.49"]],
        )
        self.assertEqual(run(self.config, self.paths)[SNAPSHOT]["listings"], 1)

    def test_float_form_identifier_is_rejected(self) -> None:
        """ID dạng số thực như 123.0 bị từ chối (dấu hiệu ID đã bị ép kiểu float)."""
        self._write_csv(
            self.paths.raw_listings_file(SNAPSHOT),
            ["id", "room_type", "price", "number_of_reviews", "latitude", "longitude"],
            [["123.0", "Private room", "$50.00", "1", "41.89", "12.49"]],
        )
        with self.assertRaisesRegex(RawValidationError, "listings.*123\\.0"):
            run(self.config, self.paths)

    def test_corrupt_gzip_is_rejected(self) -> None:
        """File gzip hỏng được chuyển thành RawValidationError có tên file."""
        self.paths.raw_reviews_file(SNAPSHOT).write_bytes(b"not a gzip file")
        with self.assertRaisesRegex(RawValidationError, "reviews"):
            run(self.config, self.paths)

    def test_manifest_with_wrong_city_is_rejected(self) -> None:
        """Manifest ghi sai thành phố so với config thì báo lỗi."""
        self._write_manifest(city="florence")
        with self.assertRaisesRegex(RawValidationError, "manifest.*city"):
            run(self.config, self.paths)


if __name__ == "__main__":
    unittest.main()
