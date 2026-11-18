"""Select only instructor-assigned listings and reviews from Rome raw data."""

import gzip
import logging

import pandas as pd


LOGGER = logging.getLogger(__name__)
CHUNK_SIZE = 100_000
CALENDAR_COLUMNS = {
    "listing_id", "date", "available",
    "minimum_nights", "maximum_nights",
}


def _read_assignments(config, paths):
    """Read the fixed ID files as text and verify their assigned sizes."""
    listings = pd.read_csv(
        paths.root / config["sampling"]["listing_ids_file"],
        usecols=["listing_id", "analysis_area"],
        dtype=str,
        keep_default_na=False,
    )
    reviews = pd.read_csv(
        paths.root / config["sampling"]["review_ids_file"],
        usecols=["review_id", "listing_id", "Mẫu LLM", "Nhãn tay"],
        dtype=str,
        keep_default_na=False,
    )

    expected_listings = config["sampling"]["listings_per_snapshot"]
    expected_reviews = config["sampling"]["reviews_max_per_snapshot"]
    if len(listings) != expected_listings or listings["listing_id"].duplicated().any():
        raise ValueError("listing_ids.csv: sai số lượng hoặc trùng listing_id")
    if len(reviews) != expected_reviews or reviews["review_id"].duplicated().any():
        raise ValueError("review_ids.csv: sai số lượng hoặc trùng review_id")
    if not listings["listing_id"].str.fullmatch(r"[0-9]+").all():
        raise ValueError("listing_ids.csv: listing_id không hợp lệ")
    if not reviews["review_id"].str.fullmatch(r"[0-9]+").all():
        raise ValueError("review_ids.csv: review_id không hợp lệ")
    if not reviews["listing_id"].isin(listings["listing_id"]).all():
        raise ValueError("review_ids.csv: có listing_id ngoài danh sách được cấp")
    if listings["analysis_area"].eq("").any():
        raise ValueError("listing_ids.csv: thiếu analysis_area")

    for column, expected in [
        ("Mẫu LLM", config["sampling"]["llm_sample_size"]),
        ("Nhãn tay", config["sampling"]["manual_label_size"]),
    ]:
        flags = reviews[column].str.strip().str.lower()
        if not flags.isin(["", "x"]).all() or flags.eq("x").sum() != expected:
            raise ValueError(f"review_ids.csv: cờ {column} không đúng {expected} dòng")

    return listings, reviews


def _write_csv(frame, output_path):
    """Write a gzip CSV completely before replacing its final path."""
    temporary_path = output_path.with_name(output_path.name + ".part")
    try:
        frame.to_csv(temporary_path, index=False, compression="gzip")
        temporary_path.replace(output_path)
    except Exception:
        temporary_path.unlink(missing_ok=True)
        raise


def _check_selected_ids(frame, column, allowed_ids, label):
    """Check the full ID set and duplicates, not just the number of rows."""
    actual_ids = set(frame[column])
    missing = sorted(allowed_ids - actual_ids)
    outside = sorted(actual_ids - allowed_ids)
    duplicates = sorted(set(frame.loc[frame[column].duplicated(keep=False), column]))
    if missing or outside or duplicates:
        raise ValueError(
            f"{label}: thiếu {len(missing)} ID {missing[:5]}; "
            f"ID ngoài danh sách {len(outside)} {outside[:5]}; "
            f"ID trùng {len(duplicates)} {duplicates[:5]}"
        )


def _subset_listings(snapshot, paths, assigned):
    allowed_ids = set(assigned["listing_id"])
    pieces = []
    for chunk in pd.read_csv(
        paths.raw_listings_file(snapshot),
        dtype=str,
        keep_default_na=False,
        chunksize=CHUNK_SIZE,
    ):
        selected = chunk[chunk["id"].isin(allowed_ids)]
        if not selected.empty:
            pieces.append(selected.copy())

    result = pd.concat(pieces, ignore_index=True) if pieces else pd.DataFrame(columns=["id"])
    _check_selected_ids(result, "id", allowed_ids, f"{snapshot} listings")

    result = result.rename(columns={"id": "listing_id"})
    area_by_id = assigned.set_index("listing_id")["analysis_area"]
    result["analysis_area"] = result["listing_id"].map(area_by_id)
    result.insert(0, "snapshot", snapshot)
    _write_csv(result, paths.subset_listings_file(snapshot))
    LOGGER.info("[SUBSET] %s | listings: %s dòng", snapshot, f"{len(result):,}")


def _subset_calendar(snapshot, paths, assigned, expected_rows):
    """Filter the large calendar while keeping only one chunk in memory."""
    allowed_ids = set(assigned["listing_id"])
    output_path = paths.subset_calendar_file(snapshot)
    temporary_path = output_path.with_name(output_path.name + ".part")
    row_count = 0
    wrote_header = False

    try:
        with gzip.open(temporary_path, "wt", encoding="utf-8", newline="") as output:
            for chunk in pd.read_csv(
                paths.raw_calendar_file(snapshot),
                usecols=lambda column: column in CALENDAR_COLUMNS,
                dtype=str,
                keep_default_na=False,
                chunksize=CHUNK_SIZE,
            ):
                selected = chunk[chunk["listing_id"].isin(allowed_ids)].copy()
                if selected.empty:
                    continue
                selected.insert(0, "snapshot", snapshot)
                selected.to_csv(output, index=False, header=not wrote_header)
                wrote_header = True
                row_count += len(selected)

        if row_count != expected_rows:
            raise ValueError(
                f"{snapshot}: calendar có {row_count} dòng; cần {expected_rows}"
            )
        temporary_path.replace(output_path)
    except Exception:
        temporary_path.unlink(missing_ok=True)
        raise

    LOGGER.info("[SUBSET] %s | calendar: %s dòng", snapshot, f"{row_count:,}")


def _subset_reviews(snapshot, paths, assigned):
    """Filter one snapshot by review ID; never merge across snapshots."""
    allowed_ids = set(assigned["review_id"])
    pieces = []
    for chunk in pd.read_csv(
        paths.raw_reviews_file(snapshot),
        dtype=str,
        keep_default_na=False,
        chunksize=CHUNK_SIZE,
    ):
        selected = chunk[chunk["id"].isin(allowed_ids)]
        if not selected.empty:
            pieces.append(selected.copy())

    result = pd.concat(pieces, ignore_index=True) if pieces else pd.DataFrame(columns=["id"])
    _check_selected_ids(result, "id", allowed_ids, f"{snapshot} reviews")

    by_id = assigned.set_index("review_id")
    expected_listing = result["id"].map(by_id["listing_id"])
    wrong_listing = result["listing_id"] != expected_listing
    if wrong_listing.any():
        examples = result.loc[wrong_listing, "id"].tolist()[:5]
        raise ValueError(f"{snapshot}: review {examples}: listing_id không khớp file được cấp")

    result = result.rename(columns={"id": "review_id"})
    result.insert(0, "snapshot", snapshot)
    for column in ["Mẫu LLM", "Nhãn tay"]:
        result[column] = result["review_id"].map(by_id[column])
    front = ["snapshot", "review_id", "listing_id"]
    result = result[front + [column for column in result if column not in front]]
    _write_csv(result, paths.subset_reviews_file(snapshot))
    LOGGER.info("[SUBSET] %s | reviews: %s dòng, %s ID",
                snapshot, f"{len(result):,}", f"{len(allowed_ids):,}")


def run(config, paths):
    """Create listings, calendar and reviews separately for each configured snapshot."""
    listings, reviews = _read_assignments(config, paths)
    paths.ensure_output_directories()

    for snapshot in config["snapshots"]:
        _subset_listings(snapshot, paths, listings)
        _subset_calendar(
            snapshot,
            paths,
            listings,
            config["sampling"]["calendar_rows_per_snapshot"],
        )

        _subset_reviews(snapshot, paths, reviews)


def main():
    """Run the raw validation and subset stages from the terminal using the Rome config."""
    from src.config import load_config
    from src.paths import PATHS
    from src.validate_raw import run as validate_raw

    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(message)s", datefmt="%H:%M:%S")
    config = load_config(PATHS.rome_config)
    LOGGER.info("[1/2] Kiểm tra toàn bộ RAW; các số dòng sau đây là dữ liệu nguồn.")
    validate_raw(config, PATHS)
    LOGGER.info("[2/2] Lọc ID được cấp và tạo các file SUBSET.")
    run(config, PATHS)
    LOGGER.info("Hoàn tất: %s file trong %s.",
                3 * len(config["snapshots"]), PATHS.relative_to_root(PATHS.subset_dir))


if __name__ == "__main__":
    main()
