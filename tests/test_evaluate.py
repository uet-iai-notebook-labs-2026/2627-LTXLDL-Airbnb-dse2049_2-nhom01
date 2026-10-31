"""Evaluation metrics against hand-computed values and the manual-label contract."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import pandas as pd

from src import evaluate
from tests.test_baseline import make_project


class MetricTests(unittest.TestCase):
    def test_classification_metrics_match_hand_computation(self) -> None:
        y_true = ["positive", "positive", "mixed", "negative"]
        y_pred = ["positive", "mixed", "mixed", "positive"]
        scores = evaluate.classification_metrics(y_true, y_pred)

        self.assertAlmostEqual(scores["accuracy"], 0.5)
        # positive: P=1/2 R=1/2 F1=0.5; mixed: P=1/2 R=1 F1=2/3; negative: F1=0
        self.assertAlmostEqual(scores["per_class"]["positive"]["f1"], 0.5)
        self.assertAlmostEqual(scores["per_class"]["mixed"]["f1"], 2 / 3)
        self.assertAlmostEqual(scores["per_class"]["negative"]["f1"], 0.0)
        self.assertAlmostEqual(scores["macro_f1"], (0.5 + 2 / 3 + 0) / 3)
        self.assertEqual(scores["confusion"][("negative", "positive")], 1)
        self.assertEqual(sum(scores["confusion"].values()), 4)

    def test_failed_predictions_count_as_wrong(self) -> None:
        scores = evaluate.classification_metrics(["positive", "mixed"], ["positive", evaluate.FAILED])
        self.assertAlmostEqual(scores["accuracy"], 0.5)
        self.assertEqual(scores["confusion"][("mixed", evaluate.FAILED)], 1)

    def test_cohen_kappa(self) -> None:
        observed, kappa = evaluate.cohen_kappa(["positive", "positive", "mixed", "mixed"],
                                               ["positive", "mixed", "mixed", "mixed"])
        self.assertAlmostEqual(observed, 0.75)
        self.assertAlmostEqual(kappa, 0.5)  # pe = 0.5*0.25 + 0.5*0.75 = 0.5

    def test_aspect_metrics(self) -> None:
        scores = evaluate.aspect_metrics([{"host", "noise"}, set()], [{"host"}, {"value"}])
        self.assertAlmostEqual(scores["precision"], 0.5)
        self.assertAlmostEqual(scores["recall"], 0.5)


class RunTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        texts = {"1": "Great host.", "2": "Nice but noisy.", "3": "Dirty.", "4": "Not labelled."}
        self.paths, self.config = make_project(Path(directory.name), texts, set(texts), {"1", "2", "3"})
        self.paths.processed_dir.mkdir(parents=True, exist_ok=True)

        self.labels = pd.DataFrame({
            "review_id": ["1", "2", "3"],
            "sentiment": ["positive", "mixed", "negative"],
            "language": ["en", "en", "en"],
            "positive_aspects": ["host", "", ""],
            "negative_aspects": ["", "noise", "cleanliness"],
            "annotator": ["N1", "N2", "N3"],
            "reviewer": ["N2", "N3", "N4"],
            "notes": "",
        })
        self.labels.to_csv(self.paths.manual_labels_file, index=False)

        def predictions(method, sentiments, status=("ok",) * 4):
            frame = pd.DataFrame({
                "review_id": ["1", "2", "3", "4"], "sentiment": sentiments, "language": "en",
                "positive_aspects": ["host", "", "", ""], "negative_aspects": ["", "noise", "", ""],
                "method": method, "status": list(status), "error": "",
            })
            return frame

        predictions("baseline", ["positive", "positive", "negative", "positive"]).to_csv(
            self.paths.baseline_predictions_file, index=False)
        predictions("llm", ["positive", "mixed", "", "positive"], ("ok", "ok", "error", "ok")).to_csv(
            self.paths.llm_predictions_file, index=False)

    def metric(self, frame, method, metric, label=""):
        row = frame[(frame["method"] == method) & (frame["metric"] == metric) & (frame["label"] == label)]
        return float(row["value"].iloc[0])

    def test_run_writes_metrics_and_error_analysis(self) -> None:
        evaluate.run(self.config, self.paths)
        metrics = pd.read_csv(self.paths.evaluation_metrics_file, dtype={"label": str}, keep_default_na=False)

        self.assertAlmostEqual(self.metric(metrics, "baseline", "accuracy"), 2 / 3)
        self.assertAlmostEqual(self.metric(metrics, "llm", "accuracy"), 2 / 3)
        self.assertAlmostEqual(self.metric(metrics, "llm", "coverage"), 2 / 3)
        self.assertAlmostEqual(self.metric(metrics, "llm", "n_labels"), 3)

        analysis = pd.read_csv(self.paths.llm_error_analysis_file, dtype=str, keep_default_na=False)
        self.assertEqual(analysis["review_id"].tolist(), ["3"])
        self.assertEqual(analysis.loc[0, "error_category"], "llm_failed")
        self.assertEqual(analysis.loc[0, "text"], "Dirty.")

    def test_unfinished_labels_stop_the_stage(self) -> None:
        self.labels.loc[1, "sentiment"] = ""
        self.labels.to_csv(self.paths.manual_labels_file, index=False)
        with self.assertRaisesRegex(ValueError, "chưa gán sentiment"):
            evaluate.run(self.config, self.paths)

    def test_labels_outside_assigned_reviews_are_rejected(self) -> None:
        self.labels.loc[2, "review_id"] = "4"
        self.labels.to_csv(self.paths.manual_labels_file, index=False)
        with self.assertRaises(ValueError):
            evaluate.run(self.config, self.paths)

    def test_overlap_file_adds_agreement(self) -> None:
        overlap = self.labels.iloc[:2].copy()
        overlap["sentiment"] = ["positive", "positive"]
        overlap.to_csv(evaluate.overlap_labels_file(self.paths), index=False)
        evaluate.run(self.config, self.paths)
        metrics = pd.read_csv(self.paths.evaluation_metrics_file, dtype={"label": str}, keep_default_na=False)
        self.assertAlmostEqual(self.metric(metrics, "annotator_agreement", "observed_agreement"), 0.5)


if __name__ == "__main__":
    unittest.main()
