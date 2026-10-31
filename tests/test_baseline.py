"""Baseline rules, shared schema and the assigned-review loader."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import pandas as pd

from src import baseline
from src.paths import ProjectPaths
from src.utils.text import ASPECTS, PREDICTION_COLUMNS, clean_review_text, format_aspects, parse_aspects


SNAPSHOTS = ["2030-01-02", "2030-04-05"]


def make_project(root: Path, texts: dict[str, str], llm_ids: set[str], manual_ids: set[str], *, qa=True):
    """Create review_ids.csv and the latest-snapshot reviews file in a temp repo."""
    paths = ProjectPaths(root)
    paths.samples_dir.mkdir(parents=True)
    paths.subset_dir.mkdir(parents=True)
    pd.DataFrame({
        "review_id": list(texts),
        "listing_id": ["7"] * len(texts),
        "Mẫu LLM": ["x" if review_id in llm_ids else "" for review_id in texts],
        "Nhãn tay": ["x" if review_id in manual_ids else "" for review_id in texts],
    }).to_csv(paths.review_ids_file, index=False)
    reviews = pd.DataFrame({
        "snapshot": SNAPSHOTS[-1],
        "review_id": list(texts),
        "listing_id": "7",
        "comments_raw": list(texts.values()),
        "comments_clean": [clean_review_text(text) for text in texts.values()],
    })
    target = paths.processed_reviews_file(SNAPSHOTS[-1]) if qa else paths.subset_reviews_file(SNAPSHOTS[-1])
    reviews.to_csv(target, index=False, compression="gzip")
    config = {
        "snapshots": SNAPSHOTS,
        "sampling": {
            "review_ids_file": "data/samples/review_ids.csv",
            "reviews_max_per_snapshot": len(texts),
            "llm_sample_size": len(llm_ids),
            "manual_label_size": len(manual_ids),
        },
        "llm": {"cache_file": "data/processed/llm_cache.jsonl", "api_key_env": "GEMINI_API_KEY"},
    }
    return paths, config


class TextHelperTests(unittest.TestCase):
    def test_clean_review_text_removes_html_and_spaces(self) -> None:
        self.assertEqual(clean_review_text("Nice<br/>flat &amp; host  \n"), "Nice flat & host")

    def test_aspects_are_sorted_and_validated(self) -> None:
        self.assertEqual(format_aspects(["noise", "host", "host"]), "host|noise")
        self.assertEqual(parse_aspects(""), [])
        with self.assertRaises(ValueError):
            parse_aspects("wifi")


class PredictReviewTests(unittest.TestCase):
    def test_clear_praise_is_positive(self) -> None:
        result = baseline.predict_review("Great location, very clean flat and a helpful host. Highly recommend!")
        self.assertEqual(result["sentiment"], "positive")
        self.assertEqual(result["language"], "en")
        self.assertIn("location", result["positive_aspects"].split("|"))

    def test_praise_with_drawback_is_mixed(self) -> None:
        result = baseline.predict_review("Lovely apartment and great host, but the street was noisy at night.")
        self.assertEqual(result["sentiment"], "mixed")
        self.assertIn("noise", result["negative_aspects"].split("|"))

    def test_mild_complaint_cue_is_not_counted_twice(self) -> None:
        for text in ("Great location but a bit noisy at night.",
                     "Had a fabulous stay, the only problem was the AC unit in the bedroom."):
            with self.subTest(text=text):
                self.assertEqual(baseline.predict_review(text)["sentiment"], "mixed")

    def test_dominant_complaints_are_negative(self) -> None:
        result = baseline.predict_review("Dirty bathroom, broken shower and a rude host. Terrible.")
        self.assertEqual(result["sentiment"], "negative")

    def test_negated_complaint_is_not_a_drawback(self) -> None:
        result = baseline.predict_review("No problems at all, the apartment was great.")
        self.assertEqual(result["sentiment"], "positive")

    def test_aspects_come_from_fixed_list(self) -> None:
        result = baseline.predict_review("Clean, quiet, cheap, spacious, wifi works, keys were easy, great bed.")
        for column in ("positive_aspects", "negative_aspects"):
            self.assertTrue(set(filter(None, result[column].split("|"))) <= set(ASPECTS))


class LoaderAndRunTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.texts = {"9007199254740993": "Great<br/>stay!", "2": "Dirty and noisy.", "3": "Ok."}

    def test_loader_keeps_string_ids_and_only_flagged_rows(self) -> None:
        paths, config = make_project(self.root, self.texts, {"9007199254740993", "2"}, {"2"})
        loaded = baseline.load_assigned_reviews(config, paths, "llm")
        self.assertEqual(loaded["review_id"].tolist(), ["2", "9007199254740993"])
        self.assertEqual(loaded.loc[1, "text"], "Great stay!")

    def test_loader_requires_qa_output_unless_subset_allowed(self) -> None:
        paths, config = make_project(self.root, self.texts, {"2"}, {"2"}, qa=False)
        with self.assertRaises(FileNotFoundError):
            baseline.load_assigned_reviews(config, paths, "manual")
        self.assertEqual(len(baseline.load_assigned_reviews(config, paths, "manual", allow_subset=True)), 1)

    def test_loader_rejects_wrong_flag_count(self) -> None:
        paths, config = make_project(self.root, self.texts, {"2"}, {"2"})
        config["sampling"]["llm_sample_size"] = 2
        with self.assertRaises(ValueError):
            baseline.load_assigned_reviews(config, paths, "llm")

    def test_run_writes_shared_schema_for_every_llm_review(self) -> None:
        paths, config = make_project(self.root, self.texts, set(self.texts), {"2"})
        baseline.run(config, paths)
        output = pd.read_csv(paths.baseline_predictions_file, dtype=str, keep_default_na=False)
        self.assertEqual(output.columns.tolist()[:len(PREDICTION_COLUMNS)], PREDICTION_COLUMNS)
        self.assertEqual(set(output["review_id"]), set(self.texts))
        self.assertTrue(output["method"].eq("baseline").all())
        self.assertTrue(output["sentiment"].isin(["positive", "mixed", "negative"]).all())


if __name__ == "__main__":
    unittest.main()
