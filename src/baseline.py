"""Rule-based sentiment/aspect baseline that never calls an LLM.

It predicts the same schema as ``src.llm`` so ``src.evaluate`` can compare both
methods on the 100 manually labelled reviews.
"""

import logging
import re

import pandas as pd

from src.utils.text import (
    ASPECTS,
    PREDICTION_COLUMNS,
    UNKNOWN_LANGUAGE,
    clean_review_text,
)


LOGGER = logging.getLogger(__name__)

METHOD = "baseline"
MODEL = "lexicon_v1"
OUTPUT_COLUMNS = PREDICTION_COLUMNS + ["listing_id", "model", "prompt_version", "status", "error"]
FLAG_COLUMNS = {"llm": "Mẫu LLM", "manual": "Nhãn tay"}

# Word weights: 1.0 for clear opinions, 0.5 for mild ones.
POSITIVE_WORDS = {
    **dict.fromkeys(
        "great good nice excellent perfect lovely wonderful amazing beautiful clean "
        "comfortable comfy cozy cosy spacious helpful friendly recommend recommended "
        "fantastic awesome superb charming quiet convenient easy responsive welcoming "
        "best enjoyed enjoy love loved delightful pleasant stunning kind warm gorgeous "
        "brilliant ideal spotless thank thanks happy fabulous outstanding exceptional "
        "impeccable incredible peaceful attentive accommodating gracious generous "
        "bello bellissimo ottimo ottima perfetto perfetta consigliato pulito pulita "
        "parfait parfaite propre génial genial perfecto limpio recomendable toll "
        "sauber empfehlenswert".split(),
        1.0,
    ),
    **dict.fromkeys("fine ok okay decent well safe central close".split(), 0.5),
}
NEGATIVE_WORDS = {
    **dict.fromkeys(
        "dirty noisy loud broken problem problems issue issues unfortunately "
        "disappointing disappointed disappointment bad terrible awful horrible smell "
        "smelly uncomfortable cramped bugs cockroach cockroaches mold mould rude "
        "unresponsive worst poor leak leaking stained filthy dusty moldy mouldy "
        "complaint complain downside drawback lacking missing cancelled canceled "
        "unsafe sporco rumoroso sale bruyant sucio ruidoso schmutzig laut".split(),
        1.0,
    ),
    **dict.fromkeys(
        "small tiny far old steep stairs hard difficult expensive noise dark worn "
        "basic tricky confusing".split(),
        0.5,
    ),
}
NEGATORS = {"not", "no", "never", "nothing", "without", "hardly", "non", "pas", "nicht", "isn't",
            "wasn't", "weren't", "aren't", "don't", "didn't", "doesn't", "couldn't", "won't"}
NEGATION_WINDOW = 3

# A clause containing these phrases reports a drawback even if no negative word is present.
DRAWBACK_CUES = re.compile(
    r"\b(?:only (?:problem|issue|downside|negative|con|thing|complaint|drawback)|"
    r"would have been nice|could be improved|could use|a bit|a little|"
    r"be aware|be warned|beware|heads up)\b"
)
CLAUSE_SPLIT = re.compile(r"[.!?;,\n]+|\b(?:but|however|although|though|except|yet)\b")
TOKEN = re.compile(r"[a-zà-ÿ']+")

ASPECT_KEYWORDS = {
    "location": r"location|located|neighbou?rhood|area|central|centre|center|walking distance|"
                r"close to|near|metro|subway|bus|tram|train|station|transport|vatican|"
                r"colosseum|coliseum|trastevere|pantheon|attractions|sights",
    "cleanliness": r"clean|cleaned|cleanliness|dirty|spotless|tidy|dust|dusty|smell|smelly|"
                   r"stain|stained|hygien\w*|mou?ld|filthy|immaculate",
    "host": r"host|hosts|hostess|communication|communicative|responsive|unresponsive|"
            r"welcom\w*|tips|recommendations|respond\w*|replied|staff|owner|helpful",
    "check_in": r"check[- ]?in|check[- ]?out|keys?|arrival|arrived|lockbox|key ?box|"
                r"self[- ]check|instructions|late arrival|early arrival",
    "comfort": r"comfortable|uncomfortable|comfy|beds?|mattress\w*|pillows?|sleep\w*|cozy|"
               r"cosy|showers?|air[- ]?condition\w*|a/?c|heating|hot water|warm",
    "amenities": r"kitchen|wi-?fi|internet|washing machine|washer|amenities|equipped|towels?|"
                 r"coffee|tv|terrace|balcony|elevator|lift|appliances|hair ?dryer|dishwasher",
    "noise": r"noise|noisy|quiet|loud|peaceful|silent|soundproof",
    "value": r"price|priced|value|money|worth|affordable|cheap|expensive|budget|overpriced",
    "space": r"spacious|space|size|small|tiny|cramped|large|big|roomy",
}
ASPECT_PATTERNS = {aspect: re.compile(rf"\b(?:{pattern})\b") for aspect, pattern in ASPECT_KEYWORDS.items()}
assert set(ASPECT_PATTERNS) == set(ASPECTS)

STOPWORDS = {
    "en": "the and was very we is it to of in with for this".split(),
    "it": "il la di che è molto e per con una casa siamo".split(),
    "fr": "le la les et est très nous pour avec une un appartement".split(),
    "es": "el la los y muy es para con una un piso estuvo".split(),
    "de": "der die das und ist sehr wir mit eine ein für wohnung".split(),
    "pt": "o a os e muito é para com uma um apartamento".split(),
}


def _clause_score(clause):
    """Return (positive weight, negative weight) of one clause with negation flips."""
    tokens = TOKEN.findall(clause)
    positive = negative = 0.0
    for index, token in enumerate(tokens):
        window = tokens[max(0, index - NEGATION_WINDOW):index]
        negated = any(word in NEGATORS or word.endswith("n't") for word in window)
        if token in POSITIVE_WORDS:
            weight = POSITIVE_WORDS[token]
            if negated:
                negative += weight
            else:
                positive += weight
        elif token in NEGATIVE_WORDS:
            weight = NEGATIVE_WORDS[token]
            if negated:
                positive += weight / 2
            else:
                negative += weight
    # A cue such as "a bit" or "only problem" marks the clause as a drawback; it must not
    # add to a complaint word in the same clause ("a bit noisy" is one mild complaint).
    if DRAWBACK_CUES.search(clause):
        negative = max(negative, 1.0)
    return positive, negative


def detect_language(text):
    """Guess the review language from common stop words; 'und' if no evidence."""
    tokens = TOKEN.findall(text.lower())
    counts = {language: sum(token in words for token in tokens) for language, words in STOPWORDS.items()}
    language, hits = max(counts.items(), key=lambda item: item[1])
    return language if hits >= 2 else UNKNOWN_LANGUAGE


def predict_review(text):
    """Predict sentiment, language and aspects for one review text."""
    text = clean_review_text(text)
    lowered = text.lower()
    positive_total = negative_total = 0.0
    positive_aspects, negative_aspects = set(), set()

    for clause in CLAUSE_SPLIT.split(lowered):
        if not clause.strip():
            continue
        positive, negative = _clause_score(clause)
        positive_total += positive
        negative_total += negative
        mentioned = {aspect for aspect, pattern in ASPECT_PATTERNS.items() if pattern.search(clause)}
        if negative > positive:
            negative_aspects |= mentioned
        elif positive > 0:
            positive_aspects |= mentioned

    # Labelling guideline: any concrete drawback next to praise is "mixed";
    # "negative" only when complaints dominate. No signal falls back to the
    # majority class of Airbnb reviews.
    if negative_total >= 1 and (positive_total == 0 or negative_total >= 2 * positive_total):
        sentiment = "negative"
    elif negative_total >= 1 and positive_total > 0:
        sentiment = "mixed"
    else:
        sentiment = "positive"

    return {
        "sentiment": sentiment,
        "language": detect_language(text),
        "positive_aspects": "|".join(sorted(positive_aspects - negative_aspects)),
        "negative_aspects": "|".join(sorted(negative_aspects)),
    }


def load_assigned_reviews(config, paths, flag, *, allow_subset=False):
    """Return review_id, listing_id and text for reviews flagged 'x' in review_ids.csv.

    Reviews are identical across snapshots, so one record per review is read from
    the latest snapshot. QA output from N3 is preferred; the raw subset is only
    used when ``allow_subset`` is set explicitly (development before QA exists).
    """
    if flag not in FLAG_COLUMNS:
        raise ValueError(f"flag phải là một trong {sorted(FLAG_COLUMNS)}")
    flag_column = FLAG_COLUMNS[flag]
    expected = config["sampling"]["llm_sample_size" if flag == "llm" else "manual_label_size"]

    assigned = pd.read_csv(
        paths.root / config["sampling"]["review_ids_file"],
        usecols=["review_id", flag_column],
        dtype=str,
        keep_default_na=False,
    )
    selected_ids = assigned.loc[assigned[flag_column].str.strip().str.lower().eq("x"), "review_id"]
    if len(selected_ids) != expected or selected_ids.duplicated().any():
        raise ValueError(f"review_ids.csv: cờ {flag_column} có {len(selected_ids)} dòng; cần {expected}")

    snapshot = config["snapshots"][-1]
    source = paths.processed_reviews_file(snapshot)
    if not source.is_file():
        if not allow_subset:
            raise FileNotFoundError(f"Chưa có reviews sau QA: {paths.relative_to_root(source)}; chạy src.qa trước")
        source = paths.subset_reviews_file(snapshot)
        LOGGER.warning("[N4] Chưa có reviews sau QA, tạm dùng subset: %s", paths.relative_to_root(source))

    reviews = pd.read_csv(source, dtype=str, keep_default_na=False)
    text_column = next(
        (column for column in ("comments_clean", "comments_raw", "comments") if column in reviews),
        None,
    )
    if text_column is None:
        raise ValueError(f"{source.name}: không có cột comments_clean/comments_raw/comments")

    reviews = reviews[reviews["review_id"].isin(set(selected_ids))]
    if reviews["review_id"].duplicated().any() or len(reviews) != expected:
        raise ValueError(f"{source.name}: tìm thấy {len(reviews)} review cờ {flag_column}; cần đúng {expected}")

    result = pd.DataFrame({
        "review_id": reviews["review_id"],
        "listing_id": reviews["listing_id"],
        "text": reviews[text_column].map(clean_review_text),
    })
    return result.sort_values("review_id", key=lambda ids: ids.astype("int64")).reset_index(drop=True)


def write_csv(frame, output_path):
    """Write a CSV completely before replacing its final path."""
    temporary_path = output_path.with_name(output_path.name + ".part")
    try:
        frame.to_csv(temporary_path, index=False, encoding="utf-8")
        temporary_path.replace(output_path)
    except Exception:
        temporary_path.unlink(missing_ok=True)
        raise


def predict_frame(reviews):
    """Apply the baseline to a frame with review_id, listing_id and text."""
    predictions = pd.DataFrame([predict_review(text) for text in reviews["text"]])
    predictions.insert(0, "review_id", reviews["review_id"].to_numpy())
    predictions["method"] = METHOD
    predictions["listing_id"] = reviews["listing_id"].to_numpy()
    predictions["model"] = MODEL
    predictions["prompt_version"] = ""
    predictions["status"] = "ok"
    predictions["error"] = ""
    return predictions[OUTPUT_COLUMNS]


def run(config, paths, *, allow_subset=False):
    """Predict the 1.000 reviews flagged 'Mẫu LLM' and write baseline_predictions.csv."""
    reviews = load_assigned_reviews(config, paths, "llm", allow_subset=allow_subset)
    predictions = predict_frame(reviews)
    paths.ensure_output_directories()
    write_csv(predictions, paths.baseline_predictions_file)
    counts = predictions["sentiment"].value_counts().to_dict()
    LOGGER.info("[BASELINE] %s review -> %s | %s", len(predictions),
                paths.relative_to_root(paths.baseline_predictions_file), counts)


def main():
    import argparse

    from src.config import load_config
    from src.paths import PATHS

    parser = argparse.ArgumentParser(description="Chạy baseline không dùng LLM.")
    parser.add_argument("--from-subset", action="store_true",
                        help="Dùng subset của N2 khi chưa có reviews sau QA (chỉ để phát triển).")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(message)s", datefmt="%H:%M:%S")
    run(load_config(PATHS.rome_config), PATHS, allow_subset=args.from_subset)


if __name__ == "__main__":
    main()
