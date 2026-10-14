"""Centralized path definitions for the Inside Airbnb pipeline."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]

SNAPSHOT_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
KPI_NAME_PATTERN = re.compile(r"^[a-z0-9_]+$")

RAW_FILENAMES = {
    "listings": "listings.csv.gz",
    "calendar": "calendar.csv.gz",
    "reviews": "reviews.csv.gz",
    "neighbourhoods": "neighbourhoods.geojson",
}


@dataclass(frozen=True)
class ProjectPaths:
    """Construct and expose paths used by all pipeline stages.

    This class only constructs paths. It does not read, download,
    delete, or modify any data.
    """

    root: Path = PROJECT_ROOT

    def __post_init__(self) -> None:
        object.__setattr__(self, "root", self.root.resolve())

    # ------------------------------------------------------------------
    # Top-level directories
    # ------------------------------------------------------------------

    @property
    def configs_dir(self) -> Path:
        return self.root / "configs"

    @property
    def data_dir(self) -> Path:
        return self.root / "data"

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"

    @property
    def raw_snapshots_dir(self) -> Path:
        return self.raw_dir / "snapshots"

    @property
    def samples_dir(self) -> Path:
        return self.data_dir / "samples"

    @property
    def processed_dir(self) -> Path:
        return self.data_dir / "processed"

    @property
    def subset_dir(self) -> Path:
        return self.processed_dir / "subset"

    @property
    def figures_dir(self) -> Path:
        return self.root / "figures"

    @property
    def spatial_figures_dir(self) -> Path:
        return self.figures_dir / "spatial"

    @property
    def temporal_figures_dir(self) -> Path:
        return self.figures_dir / "temporal"

    @property
    def llm_figures_dir(self) -> Path:
        return self.figures_dir / "llm"

    @property
    def reports_dir(self) -> Path:
        return self.root / "reports"

    @property
    def prompts_dir(self) -> Path:
        return self.root / "prompts"

    @property
    def notebooks_dir(self) -> Path:
        return self.root / "notebooks"

    @property
    def tests_dir(self) -> Path:
        return self.root / "tests"

    # ------------------------------------------------------------------
    # Configuration files
    # ------------------------------------------------------------------

    @property
    def rome_config(self) -> Path:
        return self.configs_dir / "rome.yaml"

    # ------------------------------------------------------------------
    # Instructor assignment files
    # ------------------------------------------------------------------

    @property
    def assignment_listing_file(self) -> Path:
        return self.raw_dir / "assignment_listing.csv"

    @property
    def assignment_reviews_file(self) -> Path:
        return self.raw_dir / "assignment_reviews.csv"

    @property
    def assignment_areas_file(self) -> Path:
        return self.raw_dir / "assignment_areas.csv"

    # ------------------------------------------------------------------
    # Fixed sample files assigned to the group
    # ------------------------------------------------------------------

    @property
    def listing_ids_file(self) -> Path:
        return self.samples_dir / "listing_ids.csv"

    @property
    def review_ids_file(self) -> Path:
        return self.samples_dir / "review_ids.csv"

    @property
    def analysis_areas_file(self) -> Path:
        return self.samples_dir / "analysis_areas.csv"

    @property
    def manual_labels_file(self) -> Path:
        return self.samples_dir / "manual_labels.csv"

    # ------------------------------------------------------------------
    # Raw snapshot files
    # ------------------------------------------------------------------

    @staticmethod
    def validate_snapshot(snapshot: str) -> str:
        """Validate and return a snapshot in YYYY-MM-DD format."""

        snapshot = str(snapshot)

        if not SNAPSHOT_PATTERN.fullmatch(snapshot):
            raise ValueError(
                "Snapshot phải có định dạng YYYY-MM-DD, "
                f"nhận được: {snapshot!r}"
            )

        return snapshot

    def raw_snapshot_dir(self, snapshot: str) -> Path:
        """Return the raw directory for one snapshot."""

        snapshot = self.validate_snapshot(snapshot)
        return self.raw_snapshots_dir / snapshot

    def raw_snapshot_file(
        self,
        snapshot: str,
        resource: str,
    ) -> Path:
        """Return one raw Inside Airbnb file.

        Valid resources:
        - listings
        - calendar
        - reviews
        - neighbourhoods
        """

        if resource not in RAW_FILENAMES:
            raise ValueError(
                f"Resource không hợp lệ: {resource!r}. "
                f"Giá trị hợp lệ: {sorted(RAW_FILENAMES)}"
            )

        return (
            self.raw_snapshot_dir(snapshot)
            / RAW_FILENAMES[resource]
        )

    def raw_listings_file(self, snapshot: str) -> Path:
        return self.raw_snapshot_file(snapshot, "listings")

    def raw_calendar_file(self, snapshot: str) -> Path:
        return self.raw_snapshot_file(snapshot, "calendar")

    def raw_reviews_file(self, snapshot: str) -> Path:
        return self.raw_snapshot_file(snapshot, "reviews")

    def raw_neighbourhoods_file(self, snapshot: str) -> Path:
        return self.raw_snapshot_file(
            snapshot,
            "neighbourhoods",
        )

    @property
    def download_manifest_file(self) -> Path:
        return self.raw_snapshots_dir / "download_manifest.json"

    # ------------------------------------------------------------------
    # Processed files
    # ------------------------------------------------------------------

    def subset_listings_file(self, snapshot: str) -> Path:
        snapshot = self.validate_snapshot(snapshot)
        return self.subset_dir / f"listings_{snapshot}.csv.gz"

    def subset_calendar_file(self, snapshot: str) -> Path:
        snapshot = self.validate_snapshot(snapshot)
        return self.subset_dir / f"calendar_{snapshot}.csv.gz"

    def subset_reviews_file(self, snapshot: str) -> Path:
        snapshot = self.validate_snapshot(snapshot)
        return self.subset_dir / f"reviews_{snapshot}.csv.gz"

    def processed_listings_file(self, snapshot: str) -> Path:
        snapshot = self.validate_snapshot(snapshot)
        return self.processed_dir / f"listings_{snapshot}.csv.gz"

    def processed_calendar_file(self, snapshot: str) -> Path:
        snapshot = self.validate_snapshot(snapshot)
        return self.processed_dir / f"calendar_{snapshot}.csv.gz"

    def processed_reviews_file(self, snapshot: str) -> Path:
        snapshot = self.validate_snapshot(snapshot)
        return self.processed_dir / f"reviews_{snapshot}.csv.gz"

    @property
    def baseline_predictions_file(self) -> Path:
        return self.processed_dir / "baseline_predictions.csv"

    @property
    def llm_predictions_file(self) -> Path:
        return self.processed_dir / "llm_predictions.csv"

    @property
    def llm_cache_file(self) -> Path:
        return self.processed_dir / "llm_cache.jsonl"

    @property
    def evaluation_metrics_file(self) -> Path:
        return self.processed_dir / "evaluation_metrics.csv"

    def kpi_file(self, name: str) -> Path:
        """Return a KPI output path using kpi_<name>.csv."""

        if not KPI_NAME_PATTERN.fullmatch(name):
            raise ValueError(
                "Tên KPI chỉ được chứa chữ thường, số và dấu gạch dưới: "
                f"{name!r}"
            )

        return self.processed_dir / f"kpi_{name}.csv"

    # ------------------------------------------------------------------
    # Reports
    # ------------------------------------------------------------------

    @property
    def qa_report_file(self) -> Path:
        return self.reports_dir / "qa_report.csv"

    @property
    def data_manifest_file(self) -> Path:
        return self.reports_dir / "data_manifest.csv"

    @property
    def data_dictionary_file(self) -> Path:
        return self.reports_dir / "data_dictionary.md"

    @property
    def llm_error_analysis_file(self) -> Path:
        return self.reports_dir / "llm_error_analysis.csv"

    @property
    def final_report_file(self) -> Path:
        return self.reports_dir / "report.pdf"

    # ------------------------------------------------------------------
    # Directory creation
    # ------------------------------------------------------------------

    def ensure_output_directories(self) -> None:
        """Create directories that may contain generated outputs."""

        directories = (
            self.raw_snapshots_dir,
            self.processed_dir,
            self.subset_dir,
            self.spatial_figures_dir,
            self.temporal_figures_dir,
            self.llm_figures_dir,
            self.reports_dir,
        )

        for directory in directories:
            directory.mkdir(parents=True, exist_ok=True)

    def relative_to_root(self, path: Path) -> Path:
        """Return a repository-relative path."""

        try:
            return path.resolve().relative_to(self.root)
        except ValueError as error:
            raise ValueError(
                f"Đường dẫn nằm ngoài repository: {path}"
            ) from error


PATHS = ProjectPaths()
