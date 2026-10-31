"""Google Sheet export -> manual_labels.csv / manual_labels_overlap.csv."""

from __future__ import annotations

import unittest

import pandas as pd

from src.manual_labels import sheet_to_labels
from src.utils.text import ASPECTS


def sheet(rows):
    base = {"annotator": "", "task": "", "review_id": "", "text": "", "sentiment": "", "language": "en",
            **{aspect: "" for aspect in ASPECTS}, "notes": "", "reviewer": ""}
    return pd.DataFrame([{**base, **row} for row in rows])


class SheetToLabelsTests(unittest.TestCase):
    def test_aspect_columns_become_pipe_lists_and_tasks_split(self) -> None:
        main, overlap = sheet_to_labels(sheet([
            {"annotator": "N1", "task": "chính", "review_id": "1328910376186988891", "sentiment": "Mixed",
             "host": "khen", "noise": "chê", "location": "khen"},
            {"annotator": "N2", "task": "gán chồng", "review_id": "1328910376186988891", "sentiment": "positive"},
            {"annotator": "N2", "task": "chính", "review_id": "7"},
        ]))
        first = main.set_index("review_id").loc["1328910376186988891"]
        self.assertEqual(first["sentiment"], "mixed")
        self.assertEqual(first["positive_aspects"], "location|host")
        self.assertEqual(first["negative_aspects"], "noise")
        self.assertEqual(first["reviewer"], "N2")
        self.assertEqual(main.set_index("review_id").loc["7", "sentiment"], "")
        self.assertEqual(overlap.iloc[0]["annotator"], "N2")
        self.assertEqual(overlap.iloc[0]["reviewer"], "N1")

    def test_bad_cells_are_reported(self) -> None:
        with self.assertRaisesRegex(ValueError, "cleanliness"):
            sheet_to_labels(sheet([{"annotator": "N1", "task": "chính", "review_id": "1", "cleanliness": "ok"}]))
        with self.assertRaisesRegex(ValueError, "sentiment"):
            sheet_to_labels(sheet([{"annotator": "N1", "task": "chính", "review_id": "1", "sentiment": "neutral"}]))

    def test_missing_columns_are_reported(self) -> None:
        with self.assertRaisesRegex(ValueError, "thiếu cột"):
            sheet_to_labels(pd.DataFrame({"review_id": ["1"]}))


if __name__ == "__main__":
    unittest.main()
