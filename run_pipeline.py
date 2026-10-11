"""Run the complete Inside Airbnb Rome pipeline.

This file is the single command-line entry point documented in ``README.md``.
Pipeline stages under ``src`` must expose this interface::

    run(config: dict, paths: ProjectPaths) -> None

The LLM stage additionally receives ``cache_only`` as a keyword argument::

    run(config: dict, paths: ProjectPaths, *, cache_only: bool = False) -> None

The preflight check validates those interfaces without importing unfinished
modules.  This is important because a partially implemented stage must never be
reported as a successful pipeline run.
"""

from __future__ import annotations

import argparse
import ast
import importlib
import logging
import os
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter
from typing import Any

from dotenv import load_dotenv

from src.config import load_config
from src.download import download_snapshots
from src.paths import PATHS, ProjectPaths


LOGGER = logging.getLogger("inside_airbnb.pipeline")


class PipelineError(RuntimeError):
    """Base class for user-facing pipeline failures."""


class PipelineNotReadyError(PipelineError):
    """Raised when one or more pipeline stages are not ready to run."""


class StageExecutionError(PipelineError):
    """Raised when a pipeline stage fails while running."""


@dataclass(frozen=True)
class StageSpec:
    """Describe one downstream module participating in the pipeline."""

    name: str
    module_name: str


DOWNSTREAM_STAGES: tuple[StageSpec, ...] = (
    StageSpec("validate_raw", "src.validate_raw"),
    StageSpec("subset", "src.subset"),
    StageSpec("qa", "src.qa"),
    StageSpec("baseline", "src.baseline"),
    StageSpec("llm", "src.llm"),
    StageSpec("evaluate", "src.evaluate"),
    StageSpec("kpi", "src.kpi"),
    StageSpec("visualization", "src.viz"),
)


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse the stable command-line interface required by the project."""

    parser = argparse.ArgumentParser(
        description="Run the Inside Airbnb Rome pipeline.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("configs/rome.yaml"),
        help="Đường dẫn tới file cấu hình YAML của dự án.",
    )
    parser.add_argument(
        "--skip-llm",
        action="store_true",
        help=(
            "Không gọi Gemini API; chạy bước LLM ở chế độ chỉ đọc cache. "
            "Pipeline sẽ dừng nếu cache chưa tồn tại hoặc đang rỗng."
        ),
    )

    return parser.parse_args(argv)


def configure_logging() -> None:
    """Configure concise stage-oriented console logging."""

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
        datefmt="%H:%M:%S",
    )


def configure_console_encoding() -> None:
    """Use UTF-8 for Vietnamese messages on Windows terminals."""

    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)

        if callable(reconfigure):
            reconfigure(encoding="utf-8", errors="replace")


def run_stage(
    name: str,
    function: Callable[..., Any],
    *args: Any,
    **kwargs: Any,
) -> Any:
    """Run one stage, report its status, and stop on the first failure."""

    LOGGER.info("[RUNNING] %s", name)
    started_at = perf_counter()

    try:
        result = function(*args, **kwargs)
    except PipelineError:
        LOGGER.error("[FAILED] %s", name)
        raise
    except Exception as error:
        LOGGER.error("[FAILED] %s: %s", name, error)
        raise StageExecutionError(
            f"Stage {name!r} thất bại: {error}"
        ) from error

    elapsed = perf_counter() - started_at
    LOGGER.info("[OK] %s (%.2fs)", name, elapsed)
    return result


def _module_source_path(
    module_name: str,
    *,
    paths: ProjectPaths = PATHS,
) -> Path:
    """Return the source path for a repository-local module."""

    return paths.root.joinpath(*module_name.split(".")).with_suffix(".py")


def _has_top_level_run(source_path: Path) -> tuple[bool, str | None]:
    """Inspect a module safely without importing or executing it."""

    if not source_path.is_file():
        return False, "không tìm thấy file"

    if source_path.stat().st_size == 0:
        return False, "file đang rỗng"

    try:
        source = source_path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(source_path))
    except (OSError, UnicodeError, SyntaxError) as error:
        return False, f"không đọc/parse được: {error}"

    has_run = any(
        isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == "run"
        for node in tree.body
    )

    if not has_run:
        return False, "thiếu hàm run(config, paths)"

    return True, None


def _resolve_cache_path(config: dict[str, Any]) -> Path:
    """Resolve the validated repository-relative LLM cache path."""

    cache_path = (PATHS.root / config["llm"]["cache_file"]).resolve()

    try:
        cache_path.relative_to(PATHS.root)
    except ValueError as error:
        raise PipelineNotReadyError(
            f"LLM cache nằm ngoài repository: {cache_path}"
        ) from error

    return cache_path


def preflight(config: dict[str, Any], *, skip_llm: bool) -> None:
    """Check stage interfaces and LLM prerequisites before any data work."""

    issues: list[str] = []

    for stage in DOWNSTREAM_STAGES:
        source_path = _module_source_path(stage.module_name)
        ready, reason = _has_top_level_run(source_path)

        if not ready:
            relative_path = PATHS.relative_to_root(source_path)
            issues.append(
                f"{stage.name}: {relative_path.as_posix()} {reason}"
            )

    if skip_llm:
        cache_path = _resolve_cache_path(config)

        if not cache_path.is_file() or cache_path.stat().st_size == 0:
            relative_cache = PATHS.relative_to_root(cache_path)
            issues.append(
                "llm cache: --skip-llm yêu cầu file cache không rỗng tại "
                f"{relative_cache.as_posix()}"
            )
    else:
        load_dotenv(PATHS.root / ".env", override=False)
        api_key_env = config["llm"]["api_key_env"]

        if not os.getenv(api_key_env, "").strip():
            issues.append(
                f"llm: chưa có biến môi trường {api_key_env}; "
                "đặt key trong môi trường/.env hoặc dùng --skip-llm khi đã có cache"
            )

    if issues:
        details = "\n".join(f"  - {issue}" for issue in issues)
        raise PipelineNotReadyError(
            "Pipeline chưa sẵn sàng:\n"
            f"{details}\n"
            "Mỗi module downstream phải triển khai run(config, paths); "
            "riêng src.llm.run nhận thêm cache_only."
        )


def _load_runner(stage: StageSpec) -> Callable[..., Any]:
    """Import and return a stage's preflight-validated ``run`` function."""

    module = importlib.import_module(stage.module_name)
    runner = getattr(module, "run", None)

    if not callable(runner):
        raise PipelineNotReadyError(
            f"Stage {stage.name!r} không cung cấp callable run()."
        )

    return runner


def execute_pipeline(args: argparse.Namespace) -> None:
    """Execute all stages in dependency order."""

    config = run_stage("config", load_config, args.config)
    run_stage("preflight", preflight, config, skip_llm=args.skip_llm)

    PATHS.ensure_output_directories()

    run_stage(
        "download",
        download_snapshots,
        args.config,
        raw_root=PATHS.raw_snapshots_dir,
    )

    for stage in DOWNSTREAM_STAGES:
        runner = _load_runner(stage)

        if stage.name == "llm":
            run_stage(
                stage.name,
                runner,
                config,
                PATHS,
                cache_only=args.skip_llm,
            )
        else:
            run_stage(stage.name, runner, config, PATHS)

    LOGGER.info("Pipeline hoàn tất thành công.")


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point returning a conventional process exit code."""

    configure_console_encoding()
    args = parse_args(argv)
    configure_logging()

    try:
        execute_pipeline(args)
    except KeyboardInterrupt:
        LOGGER.error("Pipeline bị người dùng dừng.")
        return 130
    except PipelineError as error:
        LOGGER.error("Pipeline đã dừng: %s", error)
        return 1
    except Exception:
        LOGGER.exception("Pipeline dừng do lỗi ngoài dự kiến.")
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
