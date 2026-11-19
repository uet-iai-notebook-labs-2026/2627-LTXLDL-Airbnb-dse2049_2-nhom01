"""Small end-to-end fixtures for the assigned-ID subset stage."""

from __future__ import annotations

import tempfile
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import yaml

from src import subset
from src.paths import ProjectPaths


SNAPSHOTS = ["2030-01-02", "2030-04-05"]
LISTING_IDS = ["9007199254740993", "0002"]
REVIEW_IDS = ["10000000000000001", "10000000000000003"]


class SubsetTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.paths = ProjectPaths(Path(directory.name))
        self.paths.samples_dir.mkdir(parents=True)
        self.paths.raw_snapshots_dir.mkdir(parents=True)
        self.config = {
            "snapshots": SNAPSHOTS,
            "sampling": {
                "listing_ids_file": "data/samples/listing_ids.csv",
                "review_ids_file": "data/samples/review_ids.csv",
                "listings_per_snapshot": 2,
                "calendar_rows_per_snapshot": 4,
                "reviews_max_per_snapshot": 2,
                "llm_sample_size": 1,
                "manual_label_size": 1,
            },
        }

        pd.DataFrame({
            "listing_id": LISTING_IDS,
            "analysis_area": ["A01", "A02"],
        }).to_csv(self.paths.listing_ids_file, index=False)
        pd.DataFrame({
            "review_id": REVIEW_IDS,
            "listing_id": [LISTING_IDS[0], LISTING_IDS[0]],
            "Mẫu LLM": ["x", ""],
            "Nhãn tay": ["x", ""],
        }).to_csv(self.paths.review_ids_file, index=False)

        for snapshot in SNAPSHOTS:
            self.paths.raw_snapshot_dir(snapshot).mkdir()
            pd.DataFrame({
                "id": LISTING_IDS + ["3"],
                "room_type": ["Entire home/apt", "Private room", "Private room"],
                "number_of_reviews": [0, 1, 0],
                "price": ["" if snapshot == SNAPSHOTS[0] else "$50.00", "$60.00", "$70.00"],
            }).to_csv(self.paths.raw_listings_file(snapshot), index=False, compression="gzip")

            calendar = pd.DataFrame({
                "listing_id": [LISTING_IDS[0], LISTING_IDS[0], LISTING_IDS[1], LISTING_IDS[1], "3"],
                "date": ["2025-09-15"] * 5,
                "available": ["t"] * 5,
                "minimum_nights": ["1"] * 5,
                "maximum_nights": ["365"] * 5,
                "unused_source_column": ["not needed"] * 5,
            })
            if snapshot == SNAPSHOTS[0]:
                calendar["price"] = "$50.00"
                calendar["adjusted_price"] = "$45.00"
            calendar.to_csv(
                self.paths.raw_calendar_file(snapshot), index=False, compression="gzip"
            )

            pd.DataFrame({
                "id": REVIEW_IDS + ["12"],
                "listing_id": [LISTING_IDS[0]] * 3,
                "date": ["2025-09-16"] * 3,
                "comments": ["new" if snapshot == SNAPSHOTS[1] else "old", "same", "outside"],
            }).to_csv(self.paths.raw_reviews_file(snapshot), index=False, compression="gzip")

    def test_run_preserves_each_snapshot_and_exact_string_ids(self) -> None:
        """Lọc đúng ID được cấp ở từng mốc, giữ ID dạng chuỗi (kể cả số rất lớn và số 0 ở đầu)."""
        with patch.object(subset, "CHUNK_SIZE", 2):
            subset.run(self.config, self.paths)

        for snapshot in SNAPSHOTS:
            listings = pd.read_csv(
                self.paths.subset_listings_file(snapshot), dtype=str, keep_default_na=False
            )
            self.assertEqual(set(listings["listing_id"]), set(LISTING_IDS))
            self.assertEqual(len(listings), 2)
            self.assertEqual(dict(zip(listings["listing_id"], listings["analysis_area"])),
                             {LISTING_IDS[0]: "A01", LISTING_IDS[1]: "A02"})
            self.assertEqual(set(listings["snapshot"]), {snapshot})

            calendar = pd.read_csv(
                self.paths.subset_calendar_file(snapshot), dtype=str, keep_default_na=False
            )
            self.assertEqual(len(calendar), 4)
            self.assertEqual(set(calendar["listing_id"]), set(LISTING_IDS))
            self.assertEqual(set(calendar["snapshot"]), {snapshot})
            self.assertNotIn("price", calendar)
            self.assertNotIn("adjusted_price", calendar)
            self.assertNotIn("unused_source_column", calendar)

            reviews = pd.read_csv(
                self.paths.subset_reviews_file(snapshot), dtype=str, keep_default_na=False
            )
            self.assertEqual(set(reviews["review_id"]), set(REVIEW_IDS))
            self.assertEqual(len(reviews), 2)
            self.assertEqual(reviews["review_id"].nunique(), 2)
            self.assertEqual(set(reviews["snapshot"]), {snapshot})
            self.assertEqual(set(reviews["listing_id"]), {LISTING_IDS[0]})
            chosen = reviews.set_index("review_id").loc[REVIEW_IDS[0]]
            self.assertEqual(chosen["comments"], "old" if snapshot == SNAPSHOTS[0] else "new")
            self.assertEqual(chosen["Mẫu LLM"], "x")
            self.assertEqual(chosen["Nhãn tay"], "x")

        self.assertEqual(len(list(self.paths.subset_dir.glob("*.csv.gz"))), 6)

    def test_id_file_paths_follow_config_instead_of_default_paths(self) -> None:
        """Đường dẫn file ID lấy theo config, không cố định trong code."""
        custom_dir = self.paths.root / "custom assignments"
        custom_dir.mkdir()
        self.paths.listing_ids_file.replace(custom_dir / "assigned_listings.csv")
        self.paths.review_ids_file.replace(custom_dir / "assigned_reviews.csv")
        self.config["sampling"]["listing_ids_file"] = "custom assignments/assigned_listings.csv"
        self.config["sampling"]["review_ids_file"] = "custom assignments/assigned_reviews.csv"

        subset.run(self.config, self.paths)
        for snapshot in SNAPSHOTS:
            listings = pd.read_csv(self.paths.subset_listings_file(snapshot), dtype=str)
            reviews = pd.read_csv(self.paths.subset_reviews_file(snapshot), dtype=str)
            self.assertEqual(set(listings["listing_id"]), set(LISTING_IDS))
            self.assertEqual(set(reviews["review_id"]), set(REVIEW_IDS))

    def test_module_command_validates_raw_and_creates_twelve_snapshot_files(self) -> None:
        """Lệnh `python -m src.subset` chạy validate rồi lọc, tạo đủ 12 file (4 mốc x 3 loại)."""
        project_root = Path(__file__).resolve().parents[1]
        shutil.copytree(project_root / "src", self.paths.root / "src",
                        ignore=shutil.ignore_patterns("__pycache__"))
        self.paths.configs_dir.mkdir()
        config = yaml.safe_load((project_root / "configs/rome.yaml").read_text(encoding="utf-8"))
        config["sampling"]["calendar_rows_per_snapshot"] = 1000
        self.paths.rome_config.write_text(yaml.safe_dump(config), encoding="utf-8")
        for filename in ("listing_ids.csv", "review_ids.csv", "analysis_areas.csv"):
            shutil.copyfile(project_root / "data/samples" / filename, self.paths.samples_dir / filename)
        listing_ids = pd.read_csv(self.paths.listing_ids_file, dtype=str)["listing_id"]
        reviews = pd.read_csv(self.paths.review_ids_file, dtype=str)
        manifest_records = []
        for snapshot in config["snapshots"]:
            self.paths.raw_snapshot_dir(snapshot).mkdir(exist_ok=True)
            listings = pd.DataFrame({
                "id": listing_ids, "room_type": "Private room", "price": "50.00",
                "number_of_reviews": "1", "latitude": "41.89", "longitude": "12.49",
            })
            if snapshot != max(config["snapshots"]):
                listings = listings.drop(columns="price")
            listings.to_csv(self.paths.raw_listings_file(snapshot), index=False, compression="gzip")
            pd.DataFrame({
                "listing_id": listing_ids, "date": snapshot, "available": "t",
                "minimum_nights": "1", "maximum_nights": "365",
            }).to_csv(self.paths.raw_calendar_file(snapshot), index=False, compression="gzip")
            pd.DataFrame({
                "id": reviews["review_id"], "listing_id": reviews["listing_id"],
                "date": snapshot, "comments": "Fixture review",
            }).to_csv(self.paths.raw_reviews_file(snapshot), index=False, compression="gzip")
            self.paths.raw_neighbourhoods_file(snapshot).write_text(json.dumps({
                "type": "FeatureCollection", "features": [{
                    "type": "Feature", "geometry": {"type": "Polygon", "coordinates": []},
                    "properties": {},
                }],
            }), encoding="utf-8")
            for resource in ("listings", "calendar", "reviews", "neighbourhoods"):
                path = self.paths.raw_snapshot_file(snapshot, resource)
                manifest_records.append({
                    "snapshot": snapshot, "filename": path.name,
                    "path": path.relative_to(self.paths.root).as_posix(),
                    "url": f"{config['base_url']}/{snapshot}/data/{path.name}",
                })
        self.paths.download_manifest_file.write_text(json.dumps({
            "city": "rome", "data_root": "italy/lazio/rome", "files": manifest_records,
        }), encoding="utf-8")

        result = subprocess.run(
            [sys.executable, "-X", "utf8", "-m", "src.subset"], cwd=self.paths.root,
            capture_output=True, text=True, encoding="utf-8", timeout=30,
        )
        self.assertEqual(
            result.returncode,
            0,
            (result.stdout or "") + (result.stderr or ""),
        )
        self.assertEqual(len(list(self.paths.subset_dir.glob("*.csv.gz"))), 12)
        for snapshot in config["snapshots"]:
            data = pd.read_csv(self.paths.subset_reviews_file(snapshot), dtype=str)
            self.assertEqual(set(data["review_id"]), set(reviews["review_id"]))
            self.assertEqual(set(data["snapshot"]), {snapshot})

    def test_calendar_reads_selected_columns_in_chunks(self) -> None:
        """Calendar được đọc theo chunk, chỉ lấy các cột cần và giữ kiểu chuỗi."""
        # Wrap the real reader: still read actual files and check actual output.
        real_read_csv = pd.read_csv
        with patch.object(subset.pd, "read_csv", wraps=real_read_csv) as reader:
            subset.run(self.config, self.paths)
        calendar_calls = [
            call for call in reader.call_args_list
            if call.args[0] in [self.paths.raw_calendar_file(s) for s in SNAPSHOTS]
        ]
        self.assertEqual(len(calendar_calls), 2)
        for call in calendar_calls:
            self.assertGreater(call.kwargs["chunksize"], 0)
            self.assertIsNotNone(call.kwargs.get("usecols"))
            self.assertIs(call.kwargs["dtype"], str)

    def test_missing_review_in_one_snapshot_is_not_filled_from_another(self) -> None:
        """Review thiếu ở một mốc thì báo lỗi, không lấy bù từ mốc khác."""
        path = self.paths.raw_reviews_file(SNAPSHOTS[0])
        data = pd.read_csv(path, dtype=str, keep_default_na=False)
        data[data["id"] != REVIEW_IDS[1]].to_csv(path, index=False, compression="gzip")
        with self.assertRaises(ValueError) as error:
            subset.run(self.config, self.paths)
        self.assertIn(SNAPSHOTS[0], str(error.exception))
        self.assertIn(REVIEW_IDS[1], str(error.exception))
        self.assertFalse(self.paths.subset_reviews_file(SNAPSHOTS[0]).exists())

    def test_duplicate_review_in_one_snapshot_is_rejected_even_with_conflicting_text(self) -> None:
        """Review trùng ID trong cùng mốc bị từ chối, dù nội dung giống hay khác nhau."""
        path = self.paths.raw_reviews_file(SNAPSHOTS[0])
        original = pd.read_csv(path, dtype=str, keep_default_na=False)
        for comment in ("old", "conflicting"):
            with self.subTest(comment=comment):
                duplicate = original.iloc[[0]].copy()
                duplicate["comments"] = comment
                pd.concat([original, duplicate]).to_csv(path, index=False, compression="gzip")
                with patch.object(subset, "CHUNK_SIZE", 1), self.assertRaises(ValueError) as error:
                    subset.run(self.config, self.paths)
                self.assertIn(SNAPSHOTS[0], str(error.exception))
                self.assertIn(REVIEW_IDS[0], str(error.exception))
                self.assertFalse(self.paths.subset_reviews_file(SNAPSHOTS[0]).exists())

    def test_same_row_count_cannot_hide_a_missing_review(self) -> None:
        """Đủ số dòng nhưng có 1 review trùng thay cho 1 review thiếu thì vẫn bắt được."""
        path = self.paths.raw_reviews_file(SNAPSHOTS[0])
        original = pd.read_csv(path, dtype=str, keep_default_na=False)
        pd.concat([original.iloc[[0]], original.iloc[[0]]]).to_csv(
            path, index=False, compression="gzip"
        )
        with self.assertRaises(ValueError) as error:
            subset.run(self.config, self.paths)
        self.assertIn(REVIEW_IDS[0], str(error.exception))
        self.assertIn(REVIEW_IDS[1], str(error.exception))

    def test_legacy_common_review_file_is_not_read_or_overwritten(self) -> None:
        """File reviews.csv.gz gộp kiểu cũ không bị đọc hay ghi đè; review ghi riêng theo mốc."""
        self.paths.subset_dir.mkdir(parents=True)
        legacy = self.paths.subset_dir / "reviews.csv.gz"
        legacy.write_bytes(b"legacy artifact: do not read or overwrite")
        subset.run(self.config, self.paths)
        self.assertEqual(legacy.read_bytes(), b"legacy artifact: do not read or overwrite")
        for snapshot in SNAPSHOTS:
            self.assertTrue(self.paths.subset_reviews_file(snapshot).is_file())

    def test_selected_review_set_reports_outside_and_missing_ids_despite_equal_count(self) -> None:
        """_kiem_tra_bo_id nêu cả ID thiếu lẫn ID ngoài danh sách dù số lượng bằng nhau."""
        data = pd.DataFrame({"review_id": [REVIEW_IDS[0], "999"]})
        with self.assertRaises(ValueError) as error:
            subset._kiem_tra_bo_id(data, "review_id", set(REVIEW_IDS), f"{SNAPSHOTS[0]} reviews")
        self.assertIn(SNAPSHOTS[0], str(error.exception))
        self.assertIn(REVIEW_IDS[1], str(error.exception))
        self.assertIn("999", str(error.exception))

    def test_missing_assigned_listing_stops_subset(self) -> None:
        """Raw thiếu một listing được cấp thì dừng lọc và báo lỗi."""
        pd.DataFrame({"id": [LISTING_IDS[0], "3"]}).to_csv(
            self.paths.raw_listings_file(SNAPSHOTS[0]), index=False, compression="gzip"
        )
        with self.assertRaisesRegex(ValueError, "2030-01-02.*listing"):
            subset.run(self.config, self.paths)

    def test_review_linked_to_wrong_listing_is_rejected(self) -> None:
        """Review gắn với listing_id khác file được cấp thì báo lỗi."""
        pd.DataFrame({
            "id": REVIEW_IDS,
            "listing_id": [LISTING_IDS[1], LISTING_IDS[0]],
            "date": ["2025-09-16", "2025-09-16"],
            "comments": ["wrong", "same"],
        }).to_csv(self.paths.raw_reviews_file(SNAPSHOTS[0]), index=False, compression="gzip")
        with self.assertRaisesRegex(ValueError, "review.*10000000000000001.*listing"):
            subset.run(self.config, self.paths)


if __name__ == "__main__":
    unittest.main()
