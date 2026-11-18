"""Shared review-text helpers and the label vocabulary used by review modules."""

import html
import re


SENTIMENTS = ("positive", "mixed", "negative")

# Fixed aspect list shared by manual labels, baseline and LLM.
ASPECTS = (
    "location",
    "cleanliness",
    "host",
    "check_in",
    "comfort",
    "amenities",
    "noise",
    "value",
    "space",
)

# Same column order for baseline_predictions.csv and llm_predictions.csv.
PREDICTION_COLUMNS = [
    "review_id",
    "sentiment",
    "language",
    "positive_aspects",
    "negative_aspects",
    "method",
]

ASPECT_SEPARATOR = "|"
UNKNOWN_LANGUAGE = "und"

_TAG = re.compile(r"<[^>]+>")
_SPACES = re.compile(r"\s+")
_LANGUAGE = re.compile(r"^(?:[a-z]{2}|und)$")


def clean_review_text(text):
    """Return review text without HTML line breaks, entities or extra spaces."""
    if text is None:
        return ""
    text = html.unescape(str(text))
    text = _TAG.sub(" ", text)
    return _SPACES.sub(" ", text).strip()


def normalize_sentiment(value):
    """Lower-case a sentiment label and reject anything outside SENTIMENTS."""
    label = str(value).strip().lower()
    if label not in SENTIMENTS:
        raise ValueError(f"sentiment không hợp lệ: {value!r}; chỉ nhận {SENTIMENTS}")
    return label


def normalize_language(value):
    """Return an ISO 639-1 code in lower case, or 'und' when unknown."""
    code = str(value or "").strip().lower()
    if not code:
        return UNKNOWN_LANGUAGE
    if not _LANGUAGE.fullmatch(code):
        raise ValueError(f"language phải là mã ISO 639-1 hoặc 'und': {value!r}")
    return code


def parse_aspects(value):
    """Parse 'a|b' or a list into a sorted, de-duplicated list of known aspects."""
    if value is None:
        return []
    if isinstance(value, str):
        items = value.split(ASPECT_SEPARATOR)
    else:
        items = list(value)
    aspects = {str(item).strip().lower() for item in items if str(item).strip()}
    unknown = sorted(aspects - set(ASPECTS))
    if unknown:
        raise ValueError(f"aspect không có trong danh sách chốt: {unknown}")
    return sorted(aspects)


def format_aspects(value):
    """Serialize aspects for CSV as a sorted 'a|b' string ('' when empty)."""
    return ASPECT_SEPARATOR.join(parse_aspects(value))
