"""Load and validate the Inside Airbnb project configuration."""

from __future__ import annotations

import argparse
import copy
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import yaml

from src.paths import PROJECT_ROOT


SNAPSHOT_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
CURRENCY_PATTERN = re.compile(r"^[A-Z]{3}$")


class ConfigError(ValueError):
    """Raised when the project configuration is invalid."""


def _require_mapping(
    mapping: dict[str, Any],
    key: str,
) -> dict[str, Any]:
    """Return a required nested mapping."""

    value = mapping.get(key)

    if not isinstance(value, dict):
        raise ConfigError(
            f"Trường {key!r} phải là một YAML mapping."
        )

    return value


def _require_string(
    mapping: dict[str, Any],
    key: str,
) -> str:
    """Return a required non-empty string."""

    value = mapping.get(key)

    if not isinstance(value, str) or not value.strip():
        raise ConfigError(
            f"Trường {key!r} phải là chuỗi không rỗng."
        )

    return value.strip()


def _require_integer(
    mapping: dict[str, Any],
    key: str,
    *,
    minimum: int = 0,
) -> int:
    """Return a required integer greater than or equal to minimum."""

    value = mapping.get(key)

    if isinstance(value, bool) or not isinstance(value, int):
        raise ConfigError(
            f"Trường {key!r} phải là số nguyên."
        )

    if value < minimum:
        raise ConfigError(
            f"Trường {key!r} phải >= {minimum}, nhận được {value}."
        )

    return value


def _validate_repo_relative_file(
    value: str,
    *,
    field_name: str,
    project_root: Path,
    must_exist: bool = True,
) -> str:
    """Validate that a configured file remains inside the repository."""

    relative_path = Path(value)

    if relative_path.is_absolute():
        raise ConfigError(
            f"{field_name} phải là đường dẫn tương đối: {value!r}"
        )

    resolved_path = (project_root / relative_path).resolve()

    try:
        resolved_path.relative_to(project_root)
    except ValueError as error:
        raise ConfigError(
            f"{field_name} nằm ngoài repository: {value!r}"
        ) from error

    if must_exist and not resolved_path.is_file():
        raise ConfigError(
            f"Không tìm thấy file được cấu hình tại "
            f"{field_name}: {resolved_path}"
        )

    return relative_path.as_posix()


def _validate_project_information(
    config: dict[str, Any],
) -> None:
    """Validate city, country, currency, URL, and data root."""

    city = _require_string(config, "city")
    country = _require_string(config, "country")
    currency = _require_string(config, "currency")
    data_root = _require_string(config, "data_root")
    base_url = _require_string(config, "base_url")

    if city != city.lower():
        raise ConfigError("city nên được viết chữ thường.")

    if country != country.lower():
        raise ConfigError("country nên được viết chữ thường.")

    if not CURRENCY_PATTERN.fullmatch(currency):
        raise ConfigError(
            "currency phải là mã tiền tệ gồm 3 chữ cái viết hoa, "
            f"nhận được: {currency!r}"
        )

    data_root_parts = data_root.split("/")

    if (
        len(data_root_parts) < 3
        or any(not part for part in data_root_parts)
    ):
        raise ConfigError(
            "data_root phải có dạng country/region/city."
        )

    parsed_url = urlparse(base_url)

    if parsed_url.scheme != "https":
        raise ConfigError("base_url phải sử dụng HTTPS.")

    if parsed_url.netloc != "data.insideairbnb.com":
        raise ConfigError(
            "base_url phải sử dụng domain data.insideairbnb.com."
        )

    url_path = parsed_url.path.strip("/")

    if url_path != data_root:
        raise ConfigError(
            "Đường dẫn trong base_url không khớp data_root: "
            f"{url_path!r} != {data_root!r}"
        )

    if data_root_parts[-1] != city:
        raise ConfigError(
            "Phần cuối của data_root phải khớp với city."
        )

    if data_root_parts[0] != country:
        raise ConfigError(
            "Phần đầu của data_root phải khớp với country."
        )

    config["base_url"] = base_url.rstrip("/")


def _validate_snapshots(
    config: dict[str, Any],
) -> tuple[str, ...]:
    """Validate and normalize the configured snapshots."""

    raw_snapshots = config.get("snapshots")

    if not isinstance(raw_snapshots, list) or not raw_snapshots:
        raise ConfigError(
            "snapshots phải là một danh sách không rỗng."
        )

    snapshots = tuple(str(value) for value in raw_snapshots)

    for snapshot in snapshots:
        if not SNAPSHOT_PATTERN.fullmatch(snapshot):
            raise ConfigError(
                "Snapshot phải có định dạng YYYY-MM-DD, "
                f"nhận được: {snapshot!r}"
            )

    if len(set(snapshots)) != len(snapshots):
        raise ConfigError("Danh sách snapshots chứa giá trị trùng.")

    config["snapshots"] = list(snapshots)

    return snapshots


def _validate_sampling(
    config: dict[str, Any],
    *,
    project_root: Path,
) -> dict[str, Any]:
    """Validate instructor-provided sample paths and expected sizes."""

    sampling = _require_mapping(config, "sampling")

    file_fields = (
        "listing_ids_file",
        "review_ids_file",
        "analysis_areas_file",
    )

    for field_name in file_fields:
        value = _require_string(sampling, field_name)
        sampling[field_name] = _validate_repo_relative_file(
            value,
            field_name=f"sampling.{field_name}",
            project_root=project_root,
        )

    listings_per_snapshot = _require_integer(
        sampling,
        "listings_per_snapshot",
        minimum=1,
    )
    _require_integer(
        sampling,
        "calendar_rows_per_snapshot",
        minimum=1,
    )
    reviews_max = _require_integer(
        sampling,
        "reviews_max_per_snapshot",
        minimum=1,
    )
    llm_sample_size = _require_integer(
        sampling,
        "llm_sample_size",
        minimum=1,
    )
    manual_label_size = _require_integer(
        sampling,
        "manual_label_size",
        minimum=1,
    )

    if llm_sample_size > reviews_max:
        raise ConfigError(
            "llm_sample_size không được lớn hơn "
            "reviews_max_per_snapshot."
        )

    if manual_label_size > llm_sample_size:
        raise ConfigError(
            "manual_label_size không được lớn hơn "
            "llm_sample_size."
        )

    if listings_per_snapshot != 1000:
        raise ConfigError(
            "Bài tập yêu cầu đúng 1.000 listing được cấp."
        )

    return sampling


def _validate_expected_checks(
    config: dict[str, Any],
    *,
    snapshots: tuple[str, ...],
    listings_per_snapshot: int,
) -> None:
    """Validate assignment-specific expected checks."""

    checks = _require_mapping(config, "expected_checks")
    room_type_counts = _require_mapping(
        checks,
        "room_type_counts",
    )

    if not room_type_counts:
        raise ConfigError(
            "expected_checks.room_type_counts không được rỗng."
        )

    room_type_total = 0

    for room_type, count in room_type_counts.items():
        if not isinstance(room_type, str) or not room_type:
            raise ConfigError(
                "Tên room_type phải là chuỗi không rỗng."
            )

        if (
            isinstance(count, bool)
            or not isinstance(count, int)
            or count < 0
        ):
            raise ConfigError(
                f"Số lượng room_type {room_type!r} không hợp lệ."
            )

        room_type_total += count

    if room_type_total != listings_per_snapshot:
        raise ConfigError(
            "Tổng room_type_counts phải bằng "
            f"{listings_per_snapshot}, nhận được {room_type_total}."
        )

    zero_review_counts = _require_mapping(
        checks,
        "zero_review_listings_by_snapshot",
    )

    if set(zero_review_counts) != set(snapshots):
        raise ConfigError(
            "zero_review_listings_by_snapshot phải có đúng "
            "các snapshot trong config."
        )

    for snapshot, count in zero_review_counts.items():
        if (
            isinstance(count, bool)
            or not isinstance(count, int)
            or count < 0
        ):
            raise ConfigError(
                f"Số zero-review của {snapshot} không hợp lệ."
            )

    _require_integer(
        checks,
        "missing_price_last_snapshot",
        minimum=0,
    )

    area_count = _require_integer(
        checks,
        "analysis_area_count",
        minimum=1,
    )
    area_min = _require_integer(
        checks,
        "listings_per_area_min",
        minimum=1,
    )
    area_max = _require_integer(
        checks,
        "listings_per_area_max",
        minimum=1,
    )

    if area_min > area_max:
        raise ConfigError(
            "listings_per_area_min không được lớn hơn "
            "listings_per_area_max."
        )

    if not (
        area_count * area_min
        <= listings_per_snapshot
        <= area_count * area_max
    ):
        raise ConfigError(
            "Khoảng listings_per_area không thể chứa tổng "
            f"{listings_per_snapshot} listing."
        )


def _validate_qa(config: dict[str, Any]) -> None:
    """Validate QA configuration."""

    qa = _require_mapping(config, "qa")

    _require_integer(
        qa,
        "minimum_nights_max",
        minimum=1,
    )


def _validate_kpi(config: dict[str, Any]) -> None:
    """Validate KPI configuration."""

    kpi = _require_mapping(config, "kpi")
    _require_string(kpi, "area_column")


def _validate_llm(
    config: dict[str, Any],
    *,
    sampling: dict[str, Any],
    project_root: Path,
) -> None:
    """Validate LLM configuration without reading the API key."""

    llm = _require_mapping(config, "llm")

    provider = _require_string(llm, "provider")

    if provider != "gemini":
        raise ConfigError(
            "Cấu hình hiện tại chỉ hỗ trợ provider='gemini'."
        )

    api_key_env = _require_string(llm, "api_key_env")

    if api_key_env != "GEMINI_API_KEY":
        raise ConfigError(
            "api_key_env phải là GEMINI_API_KEY."
        )

    sample_size = _require_integer(
        llm,
        "sample_size",
        minimum=1,
    )

    if sample_size != sampling["llm_sample_size"]:
        raise ConfigError(
            "llm.sample_size phải bằng "
            "sampling.llm_sample_size."
        )

    cache_file = _require_string(llm, "cache_file")
    llm["cache_file"] = _validate_repo_relative_file(
        cache_file,
        field_name="llm.cache_file",
        project_root=project_root,
        must_exist=False,
    )


def validate_config(
    config: dict[str, Any],
    *,
    project_root: Path = PROJECT_ROOT,
) -> dict[str, Any]:
    """Validate and normalize a configuration dictionary."""

    if not isinstance(config, dict):
        raise ConfigError(
            "Nội dung config phải là một YAML mapping."
        )

    project_root = project_root.resolve()
    normalized = copy.deepcopy(config)

    _validate_project_information(normalized)
    snapshots = _validate_snapshots(normalized)

    sampling = _validate_sampling(
        normalized,
        project_root=project_root,
    )

    _validate_expected_checks(
        normalized,
        snapshots=snapshots,
        listings_per_snapshot=sampling[
            "listings_per_snapshot"
        ],
    )
    _validate_qa(normalized)
    _validate_kpi(normalized)
    _validate_llm(
        normalized,
        sampling=sampling,
        project_root=project_root,
    )

    seed = normalized.get("seed")

    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ConfigError("seed phải là số nguyên.")

    return normalized


def load_config(
    config_path: str | Path,
    *,
    project_root: Path = PROJECT_ROOT,
) -> dict[str, Any]:
    """Load, validate, and return a YAML configuration."""

    project_root = project_root.resolve()
    path = Path(config_path)

    if not path.is_absolute():
        path = project_root / path

    path = path.resolve()

    try:
        path.relative_to(project_root)
    except ValueError as error:
        raise ConfigError(
            f"Config nằm ngoài repository: {path}"
        ) from error

    if not path.is_file():
        raise FileNotFoundError(
            f"Không tìm thấy config: {path}"
        )

    try:
        with path.open("r", encoding="utf-8") as stream:
            raw_config = yaml.safe_load(stream)
    except yaml.YAMLError as error:
        raise ConfigError(
            f"YAML không hợp lệ trong {path}: {error}"
        ) from error

    return validate_config(
        raw_config,
        project_root=project_root,
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Validate an Inside Airbnb YAML config."
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("configs/rome.yaml"),
        help="Đường dẫn tới YAML config.",
    )

    return parser.parse_args()


def main() -> None:
    args = parse_args()
    config = load_config(args.config)

    print("Config hợp lệ.")
    print(f"City: {config['city']}")
    print(f"Data root: {config['data_root']}")
    print(f"Currency: {config['currency']}")
    print(f"Snapshots: {', '.join(config['snapshots'])}")


if __name__ == "__main__":
    main()