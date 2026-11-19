"""Generate KPI tables and figures for a separately authored report."""
from __future__ import annotations

import argparse
from pathlib import Path

from src import kpi, viz
from src.config import load_config
from src.paths import PATHS


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', default='configs/rome.yaml')
    parser.add_argument('--allow-missing-llm', action='store_true', help='Preview when predictions do not exist')
    parser.add_argument('--allow-partial-llm', action='store_true', help='Explicitly permit incomplete real predictions')
    args = parser.parse_args()
    config_file = Path(args.config)
    if not config_file.is_absolute():
        config_file = PATHS.root / config_file
    config = load_config(config_file)
    kpi.run(config, PATHS, allow_missing_llm=args.allow_missing_llm,
            allow_partial_llm=args.allow_partial_llm)
    viz.run(config, PATHS)
    print(f'KPI tables: {PATHS.processed_dir}; figures: {PATHS.figures_dir}')


if __name__ == '__main__':
    main()
