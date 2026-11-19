
from __future__ import annotations
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import pandas as pd
from src import qa
from src.paths import ProjectPaths
SNAPSHOTS = ["2030-01-02", "2030-04-05"]
CONFIG = {"snapshots": SNAPSHOTS, "qa": {"minimum_nights_max": 365}}
def _listings(snapshot, room_type_b=" Private room "):
    return pd.DataFrame({
        "snapshot": snapshot,
        "listing_id": ["9007199254740993", "2", "3", "4", "4"],
        "last_scraped": [snapshot, snapshot, "2030-13-45", "2031-01-01", snapshot],
        "host_name": ["An", "Binh", "Chi", "Dung", "Dung"],
        "neighbourhood_cleansed": ["I Centro", "II  Parioli ", "I Centro", "I Centro ", "I Centro"],
        "room_type": ["Entire home/apt", room_type_b, "Boat", "Entire home/apt", "Entire home/apt"],
        "price": ["$1,200.00", "$80.00", "", "$0.00", "$6,000.00"],
        "minimum_nights": ["2", "400", "abc", "1", "1"],
        "maximum_nights": ["30", "60", "90", "120", "120"],
        "number_of_reviews": ["0", "5", "7", "9", "9"],
        "analysis_area": ["A01", "A02", "A01", "A03", "A03"],
    })
def _calendar(snapshot):
    return pd.DataFrame({
        "snapshot": snapshot,
        "listing_id": ["9007199254740993", "9007199254740993", "9007199254740993", "2"],
        "date": ["2030-01-03", "2030-01-03", "03/01/2030", "2031-06-01"],
        "available": ["t", "f", "x", "T"],
        "minimum_nights": ["1", "1", "500", "2"],
        "maximum_nights": ["30", "30", "30", "30"],
    })


def _reviews(snapshot, comment_b="Bella casa\r\n  molto pulita"):
    return pd.DataFrame({
        "snapshot": snapshot,
        "review_id": ["10000000000000001", "10000000000000002", "10000000000000003"],
        "listing_id": ["9007199254740993", "2", "99"],
        "date": ["2029-12-01", "2029-12-02", "bad"],
        "reviewer_id": ["1", "2", "3"],
        "reviewer_name": ["Ann", "Bob", "Cat"],
        "comments": ["Great!<br/>Very clean 😍 &amp; quiet.  ", comment_b, "   "],
        "Mẫu LLM": ["x", "", ""],
        "Nhãn tay": ["x", "", ""],
    })


class QaTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.paths = ProjectPaths(Path(directory.name))
        self.paths.subset_dir.mkdir(parents=True)

        for index, snapshot in enumerate(SNAPSHOTS):
            listings = _listings(snapshot, room_type_b=" Private room " if index == 0 else "Entire home/apt")
            reviews = _reviews(snapshot, "Bella casa\r\n  molto pulita" if index == 0 else "Cambiato")
            listings.to_csv(self.paths.subset_listings_file(snapshot), index=False, compression="gzip")
            _calendar(snapshot).to_csv(self.paths.subset_calendar_file(snapshot), index=False, compression="gzip")
            reviews.to_csv(self.paths.subset_reviews_file(snapshot), index=False, compression="gzip")

        qa.run(CONFIG, self.paths)
        self.listings = {
            snapshot: pd.read_csv(
                self.paths.processed_listings_file(snapshot), dtype=str, keep_default_na=False,
            )
            for snapshot in SNAPSHOTS
        }
        self.calendar = pd.read_csv(
            self.paths.processed_calendar_file(SNAPSHOTS[0]), dtype=str, keep_default_na=False,
        )
        self.reviews = {
            snapshot: pd.read_csv(
                self.paths.processed_reviews_file(snapshot), dtype=str, keep_default_na=False,
            )
            for snapshot in SNAPSHOTS
        }
        self.report = pd.read_csv(self.paths.qa_report_file)
        self.changes = self.read_changes()

    def read_changes(self):
        return pd.read_csv(
            self.paths.reports_dir / qa.CHANGES_FILENAME, dtype=str, keep_default_na=False,
        )

    def rule(self, name, snapshot=SNAPSHOTS[0], table="listings"):
        rows = self.report[
            (self.report["rule_name"] == name)
            & (self.report["snapshot"] == snapshot)
            & (self.report["table"] == table)
        ]
        self.assertEqual(len(rows), 1, f"{table} {name} {snapshot}")
        return rows.iloc[0]

    def test_no_row_is_removed_and_ids_stay_text(self) -> None:
        self.assertEqual(len(self.listings[SNAPSHOTS[0]]), 5)
        self.assertEqual(len(self.calendar), 4)
        self.assertEqual(len(self.reviews[SNAPSHOTS[0]]), 3)
        self.assertEqual(self.listings[SNAPSHOTS[0]]["listing_id"][0], "9007199254740993")
        self.assertEqual(self.reviews[SNAPSHOTS[0]]["review_id"][0], "10000000000000001")

    def test_price_keeps_raw_and_flags_missing_and_outliers(self) -> None:
        frame = self.listings[SNAPSHOTS[0]]
        self.assertEqual(frame["price_raw"].tolist(), ["$1,200.00", "$80.00", "", "$0.00", "$6,000.00"])
        self.assertEqual(frame["price"].tolist(), ["1200.0", "80.0", "", "0.0", "6000.0"])
        self.assertEqual(frame["flag_missing_price"].tolist(), ["False", "False", "True", "False", "False"])
        self.assertEqual(frame["flag_price_outlier"].tolist(), ["False", "False", "False", "True", "True"])
        self.assertEqual(self.rule("missing_price")["affected_rows"], 1)
        self.assertEqual(self.rule("price_outlier")["affected_rows"], 2)
        self.assertEqual(self.rule("price_format")["affected_rows"], 4)

    def test_numbers_dates_and_categories(self) -> None:
        frame = self.listings[SNAPSHOTS[0]]
        self.assertEqual(frame["flag_bad_number"].tolist(), ["False", "False", "True", "False", "False"])
        self.assertEqual(frame["flag_minnights_outlier"].tolist(), ["False", "True", "False", "False", "False"])
        self.assertEqual(frame["flag_bad_date"].tolist(), ["False", "False", "True", "False", "False"])
        self.assertEqual(frame["last_scraped"][2], "2030-13-45")
        self.assertEqual(frame["flag_last_scraped_offset"][3], "True")
        self.assertEqual(frame["room_type"][1], "Private room")
        self.assertEqual(frame["neighbourhood_cleansed"][1], "II Parioli")
        self.assertEqual(frame["flag_room_type_unknown"].tolist(), ["False", "False", "True", "False", "False"])

    def test_duplicate_keeps_the_first_row_unflagged(self) -> None:
        frame = self.listings[SNAPSHOTS[0]]
        self.assertEqual(frame["flag_duplicate"].tolist(), ["False", "False", "False", "False", "True"])
        self.assertEqual(self.rule("duplicate_key")["affected_rows"], 1)
        self.assertEqual(self.rule("duplicate_key", table="calendar")["affected_rows"], 1)
        self.assertEqual(self.rule("duplicate_key", table="reviews")["affected_rows"], 0)

    def test_personal_columns_are_dropped_and_reported(self) -> None:
        self.assertNotIn("host_name", self.listings[SNAPSHOTS[0]].columns)
        self.assertNotIn("reviewer_name", self.reviews[SNAPSHOTS[0]].columns)
        listings = self.rule("drop_columns")
        self.assertEqual(listings["column"], "host_name")
        self.assertEqual(listings["affected_rows"], 5)
        self.assertEqual(self.rule("drop_columns", table="reviews")["column"], "reviewer_name")

    def changed_cells(self, rule_name, column, snapshot=SNAPSHOTS[0]):
        rows = self.changes[
            (self.changes["rule_name"] == rule_name)
            & (self.changes["column"] == column)
            & (self.changes["snapshot"] == snapshot)
        ]
        return rows.set_index("key")[["old_value", "new_value"]].to_dict("index")

    def test_changed_values_are_logged_with_old_and_new_value(self) -> None:
        self.assertEqual(list(self.changes.columns), qa.CHANGE_COLUMNS)
        self.assertEqual(
            self.changed_cells("number_parse", "minimum_nights"),
            {"3": {"old_value": "abc", "new_value": ""}},
        )
        self.assertEqual(
            self.changed_cells("category_whitespace", "room_type"),
            {"2": {"old_value": " Private room ", "new_value": "Private room"}},
        )
        self.assertEqual(
            self.changed_cells("available_value", "available"),
            {"9007199254740993|03/01/2030": {"old_value": "x", "new_value": ""}},
        )

    def test_changes_sample_is_limited_but_report_keeps_full_count(self) -> None:
        self.assertEqual(self.rule("category_whitespace")["affected_rows"], 2)
        self.assertEqual(len(self.changed_cells("category_whitespace", "neighbourhood_cleansed")), 2)
        with patch.object(qa, "CHANGES_LIMIT", 1):
            qa.run(CONFIG, self.paths)
        self.changes = self.read_changes()
        self.assertEqual(len(self.changed_cells("category_whitespace", "neighbourhood_cleansed")), 1)
        report = pd.read_csv(self.paths.qa_report_file)
        rows = report[(report["rule_name"] == "category_whitespace") & (report["snapshot"] == SNAPSHOTS[0])]
        self.assertEqual(rows.iloc[0]["affected_rows"], 2)

    def test_category_change_between_snapshots(self) -> None:
        self.assertEqual(set(self.listings[SNAPSHOTS[0]]["flag_category_changed"]), {"False"})
        self.assertEqual(self.listings[SNAPSHOTS[1]]["flag_category_changed"][1], "True")
        self.assertEqual(self.rule("category_changed", SNAPSHOTS[1])["affected_rows"], 1)
        self.assertEqual(self.rule("listing_not_in_all_snapshots", "all")["affected_rows"], 0)

    def test_calendar_types_and_flags(self) -> None:
        self.assertEqual(self.calendar["available"].tolist(), ["True", "False", "", "True"])
        self.assertEqual(self.calendar["flag_bad_available"].tolist(), ["False", "False", "True", "False"])
        self.assertEqual(self.calendar["flag_bad_date"].tolist(), ["False", "False", "True", "False"])
        self.assertEqual(self.calendar["date"][2], "03/01/2030")
        self.assertEqual(self.calendar["flag_minnights_outlier"].tolist(), ["False", "False", "True", "False"])
        self.assertEqual(self.calendar["flag_duplicate"].tolist(), ["False", "True", "False", "False"])
        self.assertEqual(self.calendar["flag_date_outside_window"].tolist(), ["False", "False", "False", "True"])

    def test_reviews_keep_raw_and_clean_comment(self) -> None:
        frame = self.reviews[SNAPSHOTS[0]]
        self.assertEqual(frame["comments_raw"][0], "Great!<br/>Very clean 😍 &amp; quiet.  ")
        self.assertEqual(frame["comments_clean"][0], "Great! Very clean 😍 & quiet.")
        self.assertEqual(frame["comments_clean"][1], "Bella casa molto pulita")
        self.assertEqual(frame["flag_empty_comment"].tolist(), ["False", "False", "True"])
        self.assertEqual(frame["Mẫu LLM"].tolist(), ["x", "", ""])
        self.assertEqual(frame["Nhãn tay"].tolist(), ["x", "", ""])
        self.assertEqual(frame["flag_bad_date"].tolist(), ["False", "False", "True"])
        self.assertEqual(frame["flag_orphan_listing"].tolist(), ["False", "False", "True"])

    def test_reviews_across_snapshots(self) -> None:
        first, second = (self.reviews[snapshot] for snapshot in SNAPSHOTS)
        self.assertEqual(set(first["flag_repeated_in_other_snapshot"]), {"True"})
        self.assertEqual(first["flag_comment_changed"].tolist(), ["False", "True", "False"])
        self.assertEqual(second["flag_comment_changed"].tolist(), ["False", "True", "False"])

    def test_report_follows_the_agreed_schema(self) -> None:
        self.assertEqual(list(self.report.columns), qa.REPORT_COLUMNS)
        self.assertEqual(
            qa.REPORT_COLUMNS[:8],
            ["rule_name", "table", "column", "condition", "action",
             "affected_rows", "metric_before", "metric_after"],
        )
        self.assertFalse(self.report[["rule_name", "condition", "action", "reason"]].isna().any().any())
        price = self.rule("missing_price")
        self.assertEqual((price["metric_before"], price["metric_after"]), (5, 4))

    def test_data_dictionary_is_generated(self) -> None:
        text = self.paths.data_dictionary_file.read_text(encoding="utf-8")
        for expected in ["listings_<snapshot>.csv.gz", "comments_clean", "flag_missing_price", "Cột đã bỏ"]:
            self.assertIn(expected, text)

    def test_clean_comment_keeps_language_case_and_emoji(self) -> None:
        self.assertEqual(qa.clean_comment("Ottima posizione, così comoda!<br/>"), "Ottima posizione, così comoda!")
        self.assertEqual(qa.clean_comment("TOP 👍\xa0\xa0ok"), "TOP 👍 ok")
        self.assertEqual(qa.clean_comment("I <3 Rome"), "I <3 Rome")
        self.assertEqual(qa.clean_comment(""), "")
class QaEdgeCaseTests(unittest.TestCase):
    """Cases found in review: missing price column, negative price, text like "<3", dictionary."""

    def test_calendar_boundary_matches_kpi_half_open_window(self):
        from src.kpi import calendar_metrics
        snapshot = SNAPSHOTS[0]
        start = pd.Timestamp(snapshot)
        frame = _calendar(snapshot)
        frame['date'] = [(start + pd.Timedelta(days=day)).strftime('%Y-%m-%d') for day in [-1, 0, 364, 365]]
        frame['available'] = ['t', 'f', 't', 'f']
        frame['minimum_nights'] = '1'
        report = []
        processed = qa._qa_calendar(frame, snapshot, CONFIG, report, [])
        self.assertEqual(processed.flag_date_outside_window.tolist(), [True, False, False, True])
        measured, _ = calendar_metrics(processed.astype(str), snapshot)
        self.assertEqual(measured['calendar_valid_days'], 2)
        self.assertEqual(measured['calendar_excluded_days'], 2)
        self.assertEqual(measured['unavailable_pct'], 50)
        rule = next(r for r in report if r['rule_name'] == 'date_outside_window')
        self.assertEqual((rule['metric_before'], rule['metric_after']), (4, 2))

    def test_calendar_outlier_impact_is_explicitly_hypothetical(self):
        from src.kpi import calendar_metrics
        snapshot = SNAPSHOTS[0]
        frame = _calendar(snapshot)
        frame['date'] = pd.date_range(snapshot, periods=4).strftime('%Y-%m-%d')
        frame['available'] = ['t', 'f', 't', 'f']
        frame['minimum_nights'] = ['1', '1', '400', '1']
        report = []
        processed = qa._qa_calendar(frame, snapshot, CONFIG, report, [])
        rule = next(r for r in report if r['rule_name'] == 'minnights_outlier')
        self.assertIn('mô phỏng', rule['metric'])
        self.assertIn('không phải chính sách lọc K07', rule['action'])
        self.assertEqual(rule['metric_before'], .5)
        self.assertAlmostEqual(rule['metric_after'], 1/3)
        measured, _ = calendar_metrics(processed.astype(str), snapshot)
        self.assertEqual(measured['calendar_valid_days'], 4)
        self.assertEqual(measured['unavailable_pct'], 50)

    def run_qa(self, listings_by_snapshot):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        paths = ProjectPaths(Path(directory.name))
        paths.subset_dir.mkdir(parents=True)
        for snapshot, listings in zip(SNAPSHOTS, listings_by_snapshot):
            listings.to_csv(paths.subset_listings_file(snapshot), index=False, compression="gzip")
            _calendar(snapshot).to_csv(paths.subset_calendar_file(snapshot), index=False, compression="gzip")
            _reviews(snapshot).to_csv(paths.subset_reviews_file(snapshot), index=False, compression="gzip")
        qa.run(CONFIG, paths)
        return paths

    def read_listings(self, paths, snapshot):
        return pd.read_csv(paths.processed_listings_file(snapshot), dtype=str, keep_default_na=False)

    def test_old_snapshot_without_price_column_is_still_processed(self) -> None:
        old = _listings(SNAPSHOTS[0]).drop(columns="price")
        paths = self.run_qa([old, _listings(SNAPSHOTS[1])])
        first = self.read_listings(paths, SNAPSHOTS[0])
        self.assertEqual(len(first), 5)
        self.assertEqual(set(first["price_raw"]), {""})
        self.assertEqual(set(first["flag_missing_price"]), {"True"})
        last = self.read_listings(paths, SNAPSHOTS[1])
        self.assertEqual(last["price"].tolist(), ["1200.0", "80.0", "", "0.0", "6000.0"])
        report = pd.read_csv(paths.qa_report_file)
        absent = report[(report["rule_name"] == "price_column_absent") & (report["snapshot"] == SNAPSHOTS[0])]
        self.assertEqual(absent.iloc[0]["affected_rows"], 5)

    def test_last_snapshot_without_price_column_stops(self) -> None:
        last = _listings(SNAPSHOTS[1]).drop(columns="price")
        with self.assertRaisesRegex(ValueError, "price"):
            self.run_qa([_listings(SNAPSHOTS[0]), last])

    def test_negative_price_keeps_its_sign_and_is_flagged(self) -> None:
        listings = _listings(SNAPSHOTS[0])
        listings.loc[1, "price"] = "-$100.00"
        frame = self.read_listings(self.run_qa([listings, _listings(SNAPSHOTS[1])]), SNAPSHOTS[0])
        self.assertEqual(frame["price_raw"][1], "-$100.00")
        self.assertEqual(frame["price"][1], "-100.0")
        self.assertEqual(frame["flag_price_outlier"][1], "True")
        self.assertEqual(frame["flag_missing_price"][1], "False")

    def test_clean_comment_only_removes_real_html_tags(self) -> None:
        self.assertEqual(qa.clean_comment("I <3 Rome > Paris"), "I <3 Rome > Paris")
        self.assertEqual(qa.clean_comment("Great!<br/>Very clean"), "Great! Very clean")
        self.assertEqual(qa.clean_comment("Nice <b>view</b><br />"), "Nice view")
        self.assertEqual(qa.clean_comment('See <a href="https://x.it">here</a>'), "See here")
        self.assertEqual(qa.clean_comment("price < 100 and > 50"), "price < 100 and > 50")

    def test_blank_numbers_and_dates_are_not_flagged(self) -> None:
        listings = _listings(SNAPSHOTS[0])
        listings.loc[0, ["minimum_nights", "last_scraped"]] = ["", ""]
        frame = self.read_listings(self.run_qa([listings, _listings(SNAPSHOTS[1])]), SNAPSHOTS[0])
        self.assertEqual(frame["minimum_nights"][0], "")
        self.assertEqual(frame["last_scraped"][0], "")
        self.assertEqual(frame["flag_bad_number"][0], "False")
        self.assertEqual(frame["flag_bad_date"][0], "False")
    def test_dictionary_matches_columns_per_snapshot_and_blank_policy(self) -> None:
        newer = _listings(SNAPSHOTS[1]).assign(new_column="x")
        paths = self.run_qa([_listings(SNAPSHOTS[0]), newer])
        counts = [len(self.read_listings(paths, snapshot).columns) for snapshot in SNAPSHOTS]
        self.assertEqual(counts[1], counts[0] + 1)
        text = paths.data_dictionary_file.read_text(encoding="utf-8")
        self.assertIn(f"{SNAPSHOTS[0]}: {counts[0]}, {SNAPSHOTS[1]}: {counts[1]}", text)
        self.assertIn(f"`new_column` chỉ có ở: {SNAPSHOTS[1]}", text)
        self.assertIn("ô rỗng: NaN, không gắn cờ", text)
        self.assertIn("ô rỗng: giữ rỗng, không gắn cờ", text)
if __name__ == "__main__":
    unittest.main()
