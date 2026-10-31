"""Compare baseline and LLM predictions with the 100 manual labels.

Outputs:
- ``data/processed/evaluation_metrics.csv``: long table (method, metric, label,
  predicted_label, value) with Accuracy, Macro F1, per-class precision/recall/F1,
  confusion matrix, aspect F1, coverage and annotator agreement.
- ``reports/llm_error_analysis.csv``: every manual review where the LLM sentiment or
  aspects disagree with the manual label, with an error category.

A failed prediction (``status=error``) counts as wrong, never silently dropped.
"""

import logging

import pandas as pd

from src.baseline import load_assigned_reviews, write_csv
from src.utils.text import SENTIMENTS, normalize_language, normalize_sentiment, parse_aspects


LOGGER = logging.getLogger(__name__)

MANUAL_COLUMNS = [
    "review_id", "sentiment", "language", "positive_aspects",
    "negative_aspects", "annotator", "reviewer", "notes",
]
METRIC_COLUMNS = ["method", "metric", "label", "predicted_label", "value"]
FAILED = "error"


def overlap_labels_file(paths):
    """Independent second labels for 10–20 reviews, used for inter-annotator agreement."""
    return paths.samples_dir / "manual_labels_overlap.csv"


def classification_metrics(y_true, y_pred, labels=SENTIMENTS):
    """Return accuracy, macro F1, per-class precision/recall/F1/support and confusion counts."""
    y_true, y_pred = list(y_true), list(y_pred)
    if len(y_true) != len(y_pred) or not y_true:
        raise ValueError("y_true và y_pred phải cùng độ dài và không rỗng")

    result = {"accuracy": sum(t == p for t, p in zip(y_true, y_pred)) / len(y_true), "per_class": {}}
    for label in labels:
        true_positive = sum(t == label and p == label for t, p in zip(y_true, y_pred))
        predicted = sum(p == label for p in y_pred)
        support = sum(t == label for t in y_true)
        precision = true_positive / predicted if predicted else 0.0
        recall = true_positive / support if support else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        result["per_class"][label] = {"precision": precision, "recall": recall, "f1": f1, "support": support}
    result["macro_f1"] = sum(item["f1"] for item in result["per_class"].values()) / len(labels)

    predicted_labels = list(labels) + sorted(set(y_pred) - set(labels))
    result["confusion"] = {
        (true_label, predicted_label): sum(t == true_label and p == predicted_label for t, p in zip(y_true, y_pred))
        for true_label in labels for predicted_label in predicted_labels
    }
    return result


def aspect_metrics(true_sets, predicted_sets):
    """Micro precision/recall/F1 over (review, aspect) pairs."""
    true_positive = sum(len(t & p) for t, p in zip(true_sets, predicted_sets))
    predicted = sum(len(p) for p in predicted_sets)
    actual = sum(len(t) for t in true_sets)
    precision = true_positive / predicted if predicted else 0.0
    recall = true_positive / actual if actual else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"precision": precision, "recall": recall, "f1": f1}


def cohen_kappa(labels_a, labels_b, labels=SENTIMENTS):
    """Return (observed agreement, Cohen's kappa) for two annotators."""
    labels_a, labels_b = list(labels_a), list(labels_b)
    if len(labels_a) != len(labels_b) or not labels_a:
        raise ValueError("Hai bộ nhãn phải cùng độ dài và không rỗng")
    total = len(labels_a)
    observed = sum(a == b for a, b in zip(labels_a, labels_b)) / total
    expected = sum((labels_a.count(label) / total) * (labels_b.count(label) / total) for label in labels)
    kappa = 1.0 if expected == 1 else (observed - expected) / (1 - expected)
    return observed, kappa


def read_manual_labels(path, expected_ids):
    """Read and validate manual labels; every assigned review must have a sentiment."""
    if not path.is_file() or path.stat().st_size == 0:
        raise FileNotFoundError(f"Chưa có nhãn tay: {path}")
    labels = pd.read_csv(path, dtype=str, keep_default_na=False)
    missing_columns = [column for column in MANUAL_COLUMNS if column not in labels]
    if missing_columns:
        raise ValueError(f"{path.name}: thiếu cột {missing_columns}")

    labels = labels[MANUAL_COLUMNS].apply(lambda column: column.str.strip())
    ids = set(labels["review_id"])
    outside = sorted(ids - set(expected_ids))
    missing = sorted(set(expected_ids) - ids)
    duplicated = sorted(set(labels.loc[labels["review_id"].duplicated(), "review_id"]))
    unlabeled = labels.loc[labels["sentiment"].eq(""), "review_id"].tolist()
    if outside or missing or duplicated or unlabeled:
        raise ValueError(
            f"{path.name}: {len(missing)} review thiếu, {len(outside)} ngoài danh sách, "
            f"{len(duplicated)} trùng, {len(unlabeled)} chưa gán sentiment "
            f"(ví dụ {(missing + outside + duplicated + unlabeled)[:5]})"
        )
    labels["sentiment"] = labels["sentiment"].map(normalize_sentiment)
    labels["language"] = labels["language"].map(normalize_language)
    for column in ("positive_aspects", "negative_aspects"):
        labels[column] = labels[column].map(parse_aspects)
    return labels.set_index("review_id")


def read_predictions(path, expected_ids):
    """Read one prediction file restricted to the manual review IDs."""
    if not path.is_file():
        raise FileNotFoundError(f"Chưa có file dự đoán: {path}")
    predictions = pd.read_csv(path, dtype=str, keep_default_na=False)
    predictions = predictions[predictions["review_id"].isin(set(expected_ids))]
    if predictions["review_id"].duplicated().any():
        raise ValueError(f"{path.name}: review_id bị trùng")
    missing = sorted(set(expected_ids) - set(predictions["review_id"]))
    if missing:
        raise ValueError(f"{path.name}: thiếu dự đoán cho {len(missing)} review nhãn tay, ví dụ {missing[:5]}")
    if "status" not in predictions:
        predictions["status"] = "ok"
    failed = predictions["status"].ne("ok")
    predictions.loc[failed, "sentiment"] = FAILED
    predictions.loc[~failed, "sentiment"] = predictions.loc[~failed, "sentiment"].map(normalize_sentiment)
    for column in ("positive_aspects", "negative_aspects"):
        predictions[column] = [
            [] if is_failed else parse_aspects(value)
            for value, is_failed in zip(predictions[column], failed)
        ]
    return predictions.set_index("review_id")


def method_metric_rows(method, manual, predictions):
    """Rows for evaluation_metrics.csv describing one prediction method."""
    order = manual.index
    y_true = manual["sentiment"].tolist()
    y_pred = predictions.loc[order, "sentiment"].tolist()
    scores = classification_metrics(y_true, y_pred)

    rows = [
        (method, "n_labels", "", "", len(order)),
        (method, "coverage", "", "", sum(p != FAILED for p in y_pred) / len(y_pred)),
        (method, "accuracy", "", "", scores["accuracy"]),
        (method, "macro_f1", "", "", scores["macro_f1"]),
    ]
    for label, values in scores["per_class"].items():
        rows += [(method, name, label, "", values[name]) for name in ("precision", "recall", "f1", "support")]
    rows += [(method, "confusion", true, predicted, count) for (true, predicted), count in scores["confusion"].items()]

    ok = predictions.loc[order, "sentiment"].ne(FAILED)
    language_true = manual.loc[ok[ok].index, "language"]
    language_pred = predictions.loc[ok[ok].index, "language"].str.lower()
    known = language_true.ne("und")
    if known.any():
        rows.append((method, "language_accuracy", "", "", float((language_true[known] == language_pred[known]).mean())))
    for column in ("positive_aspects", "negative_aspects"):
        aspect_scores = aspect_metrics(
            [set(value) for value in manual[column]],
            [set(value) for value in predictions.loc[order, column]],
        )
        rows += [(method, f"{column}_{name}", "", "", value) for name, value in aspect_scores.items()]
    return rows


def agreement_rows(manual, overlap_path):
    """Inter-annotator agreement rows if the overlap file has been filled in."""
    if not overlap_path.is_file() or overlap_path.stat().st_size == 0:
        LOGGER.warning("[EVALUATE] Chưa có %s; bỏ qua đo đồng thuận", overlap_path.name)
        return []
    overlap = pd.read_csv(overlap_path, dtype=str, keep_default_na=False)
    overlap = overlap[overlap["sentiment"].str.strip().ne("")]
    if overlap.empty:
        LOGGER.warning("[EVALUATE] %s chưa có nhãn; bỏ qua đo đồng thuận", overlap_path.name)
        return []
    outside = sorted(set(overlap["review_id"]) - set(manual.index))
    if outside or overlap["review_id"].duplicated().any():
        raise ValueError(f"{overlap_path.name}: review_id trùng hoặc ngoài 100 nhãn tay {outside[:5]}")

    first = manual.loc[overlap["review_id"], "sentiment"].tolist()
    second = overlap["sentiment"].map(normalize_sentiment).tolist()
    observed, kappa = cohen_kappa(first, second)
    return [
        ("annotator_agreement", "n_overlap", "", "", len(second)),
        ("annotator_agreement", "observed_agreement", "", "", observed),
        ("annotator_agreement", "cohen_kappa", "", "", kappa),
    ]


def error_category(true, predicted):
    if predicted == FAILED:
        return "llm_failed"
    if true == predicted:
        return "aspect_only"
    if true in ("mixed", "negative") and predicted == "positive":
        return "missed_complaint"
    if true == "positive":
        return "over_flagged_complaint"
    return "severity_confusion"


def error_analysis(manual, llm, baseline, texts):
    """Reviews where the LLM sentiment or aspect sets differ from the manual label."""
    rows = []
    for review_id, label in manual.iterrows():
        prediction = llm.loc[review_id]
        same_sentiment = prediction["sentiment"] == label["sentiment"]
        same_aspects = (set(prediction["positive_aspects"]) == set(label["positive_aspects"])
                        and set(prediction["negative_aspects"]) == set(label["negative_aspects"]))
        if same_sentiment and same_aspects:
            continue
        rows.append({
            "review_id": review_id,
            "error_category": error_category(label["sentiment"], prediction["sentiment"]),
            "manual_sentiment": label["sentiment"],
            "llm_sentiment": prediction["sentiment"],
            "baseline_sentiment": baseline.loc[review_id, "sentiment"],
            "manual_positive_aspects": "|".join(label["positive_aspects"]),
            "llm_positive_aspects": "|".join(prediction["positive_aspects"]),
            "manual_negative_aspects": "|".join(label["negative_aspects"]),
            "llm_negative_aspects": "|".join(prediction["negative_aspects"]),
            "llm_error": prediction.get("error", ""),
            "annotator_notes": label["notes"],
            "text": texts.get(review_id, ""),
        })
    columns = ["review_id", "error_category", "manual_sentiment", "llm_sentiment", "baseline_sentiment",
               "manual_positive_aspects", "llm_positive_aspects", "manual_negative_aspects",
               "llm_negative_aspects", "llm_error", "annotator_notes", "text"]
    return pd.DataFrame(rows, columns=columns)


def run(config, paths, *, allow_subset=False):
    """Evaluate baseline and LLM on the 100 manually labelled reviews."""
    reviews = load_assigned_reviews(config, paths, "manual", allow_subset=allow_subset)
    expected_ids = reviews["review_id"].tolist()
    manual = read_manual_labels(paths.manual_labels_file, expected_ids).loc[expected_ids]
    baseline = read_predictions(paths.baseline_predictions_file, expected_ids)
    llm = read_predictions(paths.llm_predictions_file, expected_ids)

    rows = method_metric_rows("baseline", manual, baseline) + method_metric_rows("llm", manual, llm)
    rows += agreement_rows(manual, overlap_labels_file(paths))
    metrics = pd.DataFrame(rows, columns=METRIC_COLUMNS)

    analysis = error_analysis(manual, llm, baseline, dict(zip(reviews["review_id"], reviews["text"])))
    paths.ensure_output_directories()
    write_csv(metrics, paths.evaluation_metrics_file)
    write_csv(analysis, paths.llm_error_analysis_file)

    summary = metrics[metrics["metric"].isin(["accuracy", "macro_f1"])]
    for row in summary.itertuples():
        LOGGER.info("[EVALUATE] %-8s %-8s %.3f", row.method, row.metric, row.value)
    LOGGER.info("[EVALUATE] %s review LLM lệch nhãn tay -> %s", len(analysis),
                paths.relative_to_root(paths.llm_error_analysis_file))


def main():
    import argparse

    from src.config import load_config
    from src.paths import PATHS

    parser = argparse.ArgumentParser(description="Đánh giá baseline và LLM trên 100 nhãn tay.")
    parser.add_argument("--from-subset", action="store_true",
                        help="Dùng subset của N2 khi chưa có reviews sau QA (chỉ để phát triển).")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(message)s", datefmt="%H:%M:%S")
    run(load_config(PATHS.rome_config), PATHS, allow_subset=args.from_subset)


if __name__ == "__main__":
    main()
