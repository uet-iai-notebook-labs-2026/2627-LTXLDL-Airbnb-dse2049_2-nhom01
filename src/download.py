"""Download Inside Airbnb snapshots configured in a YAML file."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from src.config import load_config
from src.paths import PATHS

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


LOGGER = logging.getLogger(__name__)

REPO_ROOT = PATHS.root
DEFAULT_RAW_ROOT = PATHS.raw_snapshots_dir

FILES = {
    "listings.csv.gz": "data/listings.csv.gz",
    "calendar.csv.gz": "data/calendar.csv.gz",
    "reviews.csv.gz": "data/reviews.csv.gz",
    "neighbourhoods.geojson": "visualisations/neighbourhoods.geojson",
}

def create_session() -> requests.Session:
    """Create an HTTP session with retry support."""

    retry = Retry(
        total=4,
        connect=4,
        read=4,
        backoff_factor=1,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset({"GET"}),
    )

    adapter = HTTPAdapter(max_retries=retry)

    session = requests.Session()
    session.mount("https://", adapter)
    session.headers["User-Agent"] = (
        "DSE2049-C02-G01-Inside-Airbnb-Project/1.0"
    )

    return session


def sha256_file(path: Path) -> str:
    """Calculate a file's SHA-256 checksum."""

    digest = hashlib.sha256()

    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)

    return digest.hexdigest()


def validate_downloaded_file(path: Path) -> None:
    """Perform basic integrity checks on a downloaded file."""

    if not path.is_file():
        raise FileNotFoundError(f"File không tồn tại: {path}")

    if path.stat().st_size == 0:
        raise ValueError(f"File rỗng: {path}")

    if path.name.endswith(".csv.gz"):
        try:
            with gzip.open(path, "rt", encoding="utf-8-sig") as stream:
                header = stream.readline().strip()
        except (gzip.BadGzipFile, EOFError, UnicodeDecodeError) as error:
            raise ValueError(f"File gzip không hợp lệ: {path}") from error

        if not header:
            raise ValueError(f"CSV không có header: {path}")

    elif path.suffix == ".geojson":
        try:
            with path.open("r", encoding="utf-8") as stream:
                document = json.load(stream)
        except (json.JSONDecodeError, UnicodeDecodeError) as error:
            raise ValueError(f"GeoJSON không hợp lệ: {path}") from error

        if not isinstance(document, dict):
            raise ValueError(f"GeoJSON không phải JSON object: {path}")


def download_file(
    session: requests.Session,
    url: str,
    destination: Path,
    *,
    force: bool = False,
) -> dict[str, Any]:
    """Download one file atomically and return its manifest record."""

    destination.parent.mkdir(parents=True, exist_ok=True)

    if destination.exists() and not force:
        validate_downloaded_file(destination)
        LOGGER.info("Đã tồn tại, bỏ qua: %s", destination)

        return {
            "url": url,
            "path": str(destination.relative_to(REPO_ROOT)),
            "status": "skipped",
            "size_bytes": destination.stat().st_size,
            "sha256": sha256_file(destination),
        }

    temporary_path = destination.with_name(destination.name + ".part")
    digest = hashlib.sha256()
    size_bytes = 0

    try:
        LOGGER.info("Đang tải: %s", url)

        with session.get(
            url,
            stream=True,
            timeout=(15, 180),
        ) as response:
            response.raise_for_status()

            expected_size = response.headers.get("Content-Length")

            with temporary_path.open("wb") as stream:
                for chunk in response.iter_content(
                    chunk_size=1024 * 1024
                ):
                    if not chunk:
                        continue

                    stream.write(chunk)
                    digest.update(chunk)
                    size_bytes += len(chunk)

        if expected_size is not None:
            expected_size_int = int(expected_size)

            if size_bytes != expected_size_int:
                raise IOError(
                    f"Kích thước tải về không khớp cho {url}: "
                    f"expected={expected_size_int}, actual={size_bytes}"
                )

        temporary_path.replace(destination)
        validate_downloaded_file(destination)

    except Exception:
        temporary_path.unlink(missing_ok=True)
        raise

    LOGGER.info(
        "Đã tải %s (%s bytes)",
        destination,
        size_bytes,
    )

    return {
        "url": url,
        "path": str(destination.relative_to(REPO_ROOT)),
        "status": "downloaded",
        "size_bytes": size_bytes,
        "sha256": digest.hexdigest(),
    }


def download_snapshots(
    config_path: Path,
    *,
    raw_root: Path = DEFAULT_RAW_ROOT,
    selected_snapshot: str | None = None,
    force: bool = False,
) -> list[dict[str, Any]]:
    """Download all configured files for one or all snapshots."""

    config = load_config(config_path)
    snapshots = config["snapshots"]

    if selected_snapshot is not None:
        if selected_snapshot not in snapshots:
            raise ValueError(
                f"Snapshot {selected_snapshot} không có trong config."
            )

        snapshots = [selected_snapshot]

    session = create_session()
    records: list[dict[str, Any]] = []

    try:
        for snapshot in snapshots:
            LOGGER.info("Xử lý snapshot %s", snapshot)

            snapshot_directory = raw_root / snapshot

            for filename, relative_url in FILES.items():
                url = (
                    f"{config['base_url']}/"
                    f"{snapshot}/{relative_url}"
                )
                destination = snapshot_directory / filename

                record = download_file(
                    session,
                    url,
                    destination,
                    force=force,
                )
                record["snapshot"] = snapshot
                record["filename"] = filename
                records.append(record)

    finally:
        session.close()

    manifest = {
        "city": config.get("city"),
        "data_root": config.get("data_root"),
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "files": records,
    }

    raw_root.mkdir(parents=True, exist_ok=True)
    manifest_path = raw_root / "download_manifest.json"

    with manifest_path.open("w", encoding="utf-8") as stream:
        json.dump(manifest, stream, ensure_ascii=False, indent=2)

    LOGGER.info("Đã ghi manifest: %s", manifest_path)

    return records


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Download Inside Airbnb snapshots."
    )
    parser.add_argument(
        "--config",
        type=Path,
        required=True,
        help="Đường dẫn tới YAML config.",
    )
    parser.add_argument(
        "--snapshot",
        help="Chỉ tải một snapshot, ví dụ 2025-09-14.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Tải lại và ghi đè file đã tồn tại.",
    )

    return parser.parse_args()


def main() -> None:
    args = parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
    )

    download_snapshots(
        config_path=args.config.resolve(),
        selected_snapshot=args.snapshot,
        force=args.force,
    )


if __name__ == "__main__":
    main()