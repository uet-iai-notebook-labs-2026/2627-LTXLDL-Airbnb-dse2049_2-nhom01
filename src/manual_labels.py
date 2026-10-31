"""Convert the team's Google Sheet export into manual_labels.csv and manual_labels_overlap.csv.

The sheet (``data/samples/manual_labeling_sheet.xlsx`` uploaded to Google Drive) has one
row per (annotator, review) with one column per aspect holding ``khen``/``chê``.
Download its 'Gán nhãn' tab as CSV and run::

    python -m src.manual_labels <downloaded.csv>
"""

import logging
import sys

import pandas as pd

from src.baseline import write_csv
from src.evaluate import MANUAL_COLUMNS, overlap_labels_file
from src.utils.text import ASPECTS, normalize_language, normalize_sentiment


LOGGER = logging.getLogger(__name__)

TASKS = {"chính": "main", "gán chồng": "overlap"}
ASPECT_VALUES = {"khen": "positive", "chê": "negative", "": None}
SHEET_COLUMNS = ["annotator", "task", "review_id", "sentiment", "language", *ASPECTS, "notes"]


def sheet_to_labels(sheet):
    """Return (main labels, overlap labels) in the manual_labels.csv schema.

    Unlabelled rows are kept with an empty sentiment so the evaluate stage can name them.
    """
    missing = [column for column in SHEET_COLUMNS if column not in sheet]
    if missing:
        raise ValueError(f"File sheet thiếu cột {missing}; hãy tải đúng tab 'Gán nhãn'")
    sheet = sheet.apply(lambda column: column.astype(str).str.strip())
    unknown_tasks = sorted(set(sheet["task"]) - set(TASKS))
    if unknown_tasks:
        raise ValueError(f"Cột task có giá trị lạ: {unknown_tasks}")

    rows, problems = [], []
    for row in sheet.itertuples(index=False):
        record = row._asdict()
        location = f"review {record['review_id']} ({record['annotator']})"
        try:
            sentiment = normalize_sentiment(record["sentiment"]) if record["sentiment"] else ""
            language = normalize_language(record["language"])
        except ValueError as error:
            problems.append(f"{location}: {error}")
            continue
        positive, negative = [], []
        for aspect in ASPECTS:
            value = record[aspect].lower()
            if value not in ASPECT_VALUES:
                problems.append(f"{location}: cột {aspect} chỉ nhận 'khen' hoặc 'chê', gặp {record[aspect]!r}")
            elif ASPECT_VALUES[value] == "positive":
                positive.append(aspect)
            elif ASPECT_VALUES[value] == "negative":
                negative.append(aspect)
        rows.append({
            "task": TASKS[record["task"]],
            "review_id": record["review_id"],
            "sentiment": sentiment,
            "language": language,
            "positive_aspects": "|".join(positive),
            "negative_aspects": "|".join(negative),
            "annotator": record["annotator"],
            "notes": record["notes"],
        })
    if problems:
        raise ValueError("Sheet có ô sai định dạng:\n  " + "\n  ".join(problems[:20]))

    labels = pd.DataFrame(rows)
    main = labels[labels["task"] == "main"].copy()
    overlap = labels[labels["task"] == "overlap"].copy()
    first_annotator = main.set_index("review_id")["annotator"]
    reviewer = {"N1": "N2", "N2": "N3", "N3": "N4", "N4": "N5", "N5": "N1"}
    main["reviewer"] = main["annotator"].map(reviewer).fillna("")
    overlap["reviewer"] = overlap["review_id"].map(first_annotator).fillna("")
    return main[MANUAL_COLUMNS], overlap[MANUAL_COLUMNS]


def read_sheet(sheet_path):
    """Read the exported tab; the first row is a group banner, column names are on row 2."""
    sheet = pd.read_csv(sheet_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    if "annotator" not in sheet.columns:
        sheet = pd.read_csv(sheet_path, dtype=str, keep_default_na=False, encoding="utf-8-sig", skiprows=1)
    return sheet


def run(sheet_path, paths):
    sheet = read_sheet(sheet_path)
    main, overlap = sheet_to_labels(sheet)
    write_csv(main, paths.manual_labels_file)
    write_csv(overlap, overlap_labels_file(paths))
    for name, frame in (("manual_labels.csv", main), ("manual_labels_overlap.csv", overlap)):
        done = int(frame["sentiment"].ne("").sum())
        LOGGER.info("[LABELS] %s: %s/%s dòng đã gán sentiment", name, done, len(frame))


def main():
    from src.paths import PATHS

    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(message)s", datefmt="%H:%M:%S")
    if len(sys.argv) != 2:
        raise SystemExit("Cách dùng: python -m src.manual_labels <file CSV tải từ Google Sheets>")
    run(sys.argv[1], PATHS)


if __name__ == "__main__":
    main()
