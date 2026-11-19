"""Auditable KPIs from QA artifacts, with optional saved LLM predictions.

No raw/subset fallback, sampling, API call, price imputation or early price KPI.
"""
from __future__ import annotations

import argparse
import json
import importlib.metadata
import platform
from pathlib import Path

import numpy as np
import pandas as pd

from src.config import load_config
from src.paths import PATHS
from src.utils.hashing import portable_sha256
from src.utils.text import ASPECTS, SENTIMENTS, parse_aspects


def read_strings(path):
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def flag(frame, column):
    if column not in frame:
        return pd.Series(False, index=frame.index)
    return frame[column].str.strip().str.lower().isin(['true', 't', '1'])


def number(frame, column):
    # QA numeric columns only; blanks become NaN, malformed values stop KPI calculation.
    cleaned = frame[column].str.strip()
    values = pd.to_numeric(cleaned.mask(cleaned.eq(''), np.nan), errors='raise')
    if (values.notna() & ~np.isfinite(values)).any():
        raise ValueError(f'{column}: infinite numeric value')
    return values


def percent(numerator, denominator):
    return 100.0 * numerator / denominator if denominator else np.nan


def require_columns(frame, columns, source):
    missing = set(columns) - set(frame.columns)
    if missing:
        raise ValueError(f'{source}: missing columns {sorted(missing)}')


def validate_keys(frame, keys, source):
    require_columns(frame, keys, source)
    if frame[keys].isna().any().any() or any(frame[key].str.strip().eq('').any() for key in keys) or frame.duplicated(keys).any():
        raise ValueError(f'{source}: empty or duplicated key {keys}')


def listing_metrics(frame, *, include_price, minimum_nights_max):
    total = len(frame)
    reviews = number(frame, 'number_of_reviews')
    nights = number(frame, 'minimum_nights')
    valid_nights = nights.where(nights.between(1, minimum_nights_max))
    result = dict(
        listing_count=total,
        entire_home_count=int(frame.room_type.eq('Entire home/apt').sum()),
        entire_home_share_pct=percent(frame.room_type.eq('Entire home/apt').sum(), total),
        known_review_count=int(reviews.notna().sum()),
        zero_review_count=int(reviews.eq(0).sum()),
        zero_review_pct=percent(reviews.eq(0).sum(), reviews.notna().sum()),
        minimum_nights_valid_count=int(valid_nights.notna().sum()),
        minimum_nights_median=valid_nights.median() if valid_nights.notna().any() else np.nan,
    )
    if include_price:
        prices = number(frame, 'price')
        invalid = prices.notna() & (prices.le(0) | flag(frame, 'flag_price_outlier'))
        valid = prices.where(prices.gt(0) & ~flag(frame, 'flag_price_outlier'))
        result.update(
            missing_price_count=int(prices.isna().sum()),
            missing_price_pct=percent(prices.isna().sum(), total),
            price_excluded_outlier_count=int(invalid.sum()),
            price_valid_count=int(valid.notna().sum()),
            price_median_eur=valid.median() if valid.notna().any() else np.nan,
            price_q1_eur=valid.quantile(.25), price_q3_eur=valid.quantile(.75),
            price_median_including_flagged_eur=prices[prices.gt(0)].median() if prices.gt(0).any() else np.nan,
        )
    return result


def calendar_metrics(calendar, snapshot):
    """Use a common relative 365-day horizon; unavailable is NOT occupancy."""
    require_columns(calendar, ['listing_id', 'snapshot', 'date', 'available'], 'calendar')
    validate_keys(calendar, ['snapshot', 'listing_id', 'date'], 'calendar')
    dates = pd.to_datetime(calendar.date, format='%Y-%m-%d', errors='coerce')
    if (dates.isna() & ~flag(calendar, 'flag_bad_date')).any():
        raise ValueError('calendar: invalid date without QA flag_bad_date')
    start = pd.Timestamp(snapshot)
    window = dates.ge(start) & dates.lt(start + pd.Timedelta(days=365))
    states = calendar.available.str.strip().str.lower().map({'true': True, 'false': False, 't': True, 'f': False})
    eligible = window & states.notna() & ~flag(calendar, 'flag_bad_available') & ~flag(calendar, 'flag_bad_date')
    result = dict(calendar_rows=len(calendar), calendar_valid_days=int(eligible.sum()),
                  calendar_excluded_days=int((~eligible).sum()),
                  unavailable_days=int((states.eq(False) & eligible).sum()))
    result['unavailable_pct'] = percent(result['unavailable_days'], result['calendar_valid_days'])
    cleaned = calendar.loc[eligible, ['listing_id', 'date']].copy()
    cleaned['unavailable'] = states.loc[eligible].eq(False).astype(int)
    return result, cleaned


LLM_COLUMNS = ['analysis_area', 'sentiment', 'review_count', 'valid_predictions',
               'expected_reviews', 'coverage_pct', 'share_pct', 'status']
ASPECT_COLUMNS = ['analysis_area', 'aspect', 'negative_review_count',
                  'valid_predictions', 'negative_mention_pct', 'status']


def llm_metrics(predictions, assigned, mapping, *, allow_partial=False):
    """Validate IDs against instructor mapping; join via strings; never use baseline."""
    validate_keys(assigned, ['review_id'], 'review_ids')
    validate_keys(mapping, ['listing_id'], 'listing mapping')
    require_columns(mapping, ['analysis_area'], 'listing mapping')
    if mapping.analysis_area.isna().any() or mapping.analysis_area.str.strip().eq('').any():
        raise ValueError('Empty assigned analysis_area')
    selected = assigned.loc[assigned['Mẫu LLM'].str.strip().str.lower().eq('x'), ['review_id', 'listing_id']]
    expected_ids = set(selected.review_id)
    if not expected_ids:
        raise ValueError('No assigned LLM reviews')
    validate_keys(predictions, ['review_id'], 'llm_predictions')
    require_columns(predictions, ['listing_id', 'status', 'sentiment', 'method', 'negative_aspects'], 'LLM')
    if set(predictions.review_id) - expected_ids:
        raise ValueError('LLM contains review IDs outside the assigned 1000')
    if not predictions.method.eq('llm').all():
        raise ValueError('LLM KPI requires method=llm, cannot substitute baseline')
    if not predictions.status.isin(['ok', 'error']).all():
        raise ValueError('LLM status must be ok or error')
    joined = predictions.merge(selected, on='review_id', suffixes=('', '_assigned'), validate='one_to_one')
    if not joined.listing_id.eq(joined.listing_id_assigned).all():
        raise ValueError('LLM listing_id differs from instructor assignment')
    ok = joined.status.eq('ok')
    if not joined.loc[ok, 'sentiment'].isin(SENTIMENTS).all():
        raise ValueError('Unknown sentiment on a successful LLM prediction')
    for value in joined.loc[ok, 'negative_aspects']:
        parse_aspects(value)
    complete = set(predictions.review_id) == expected_ids and ok.all()
    if not complete and not allow_partial:
        raise ValueError('LLM incomplete: use --allow-partial-llm for a labelled preview')
    expected = selected.merge(mapping[['listing_id', 'analysis_area']], on='listing_id', how='left', validate='many_to_one')
    joined = joined.merge(mapping[['listing_id', 'analysis_area']], on='listing_id', how='left', validate='many_to_one')
    if expected.analysis_area.isna().any() or joined.analysis_area.isna().any():
        raise ValueError('LLM review has no assigned analysis_area')
    status = 'complete' if complete else 'partial'
    sentiment_rows, aspect_rows = [], []
    for area in ['ALL'] + sorted(mapping.analysis_area.unique().tolist()):
        group = joined if area == 'ALL' else joined[joined.analysis_area.eq(area)]
        valid = group[group.status.eq('ok')]
        n_expected = len(expected) if area == 'ALL' else int(expected.analysis_area.eq(area).sum())
        for sentiment in SENTIMENTS:
            count = int(valid.sentiment.eq(sentiment).sum())
            sentiment_rows.append([area, sentiment, count, len(valid), n_expected,
                                   percent(len(valid), n_expected), percent(count, len(valid)), status])
        for aspect in ASPECTS:
            count = sum(aspect in parse_aspects(value) for value in valid.negative_aspects)
            aspect_rows.append([area, aspect, count, len(valid), percent(count, len(valid)), status])
    return pd.DataFrame(sentiment_rows, columns=LLM_COLUMNS), pd.DataFrame(aspect_rows, columns=ASPECT_COLUMNS)


def run(config, paths, *, allow_missing_llm=False, allow_partial_llm=False):
    snapshots = sorted(config['snapshots'])
    latest = snapshots[-1]
    assigned_path = paths.root / config['sampling']['listing_ids_file']
    reviews_path = paths.root / config['sampling']['review_ids_file']
    areas_path = paths.root / config['sampling']['analysis_areas_file']
    assigned = read_strings(assigned_path)
    validate_keys(assigned, ['listing_id'], 'listing_ids')
    validate_keys(assigned, ['listing_id', 'analysis_area'], 'listing mapping')
    area_column = config['kpi']['area_column']
    if area_column != 'analysis_area':
        raise ValueError('KPI input requires analysis_area')
    n_expected = config['sampling']['listings_per_snapshot']
    if len(assigned) != n_expected:
        raise ValueError('Incorrect number of assigned listing IDs')
    inputs = [assigned_path, reviews_path, areas_path]
    for optional in [paths.evaluation_metrics_file, paths.manual_labels_file,
                     paths.samples_dir / 'manual_labels_overlap.csv']:
        if optional.exists():
            inputs.append(optional)
    by_snapshot, by_area, monthly = [], [], []
    latest_listings = None
    for snapshot in snapshots:
        lp, cp = paths.processed_listings_file(snapshot), paths.processed_calendar_file(snapshot)
        inputs.extend([lp, cp])
        listings, calendar = read_strings(lp), read_strings(cp)
        require_columns(listings, ['snapshot', 'room_type', 'number_of_reviews', 'minimum_nights', 'analysis_area'], lp)
        validate_keys(listings, ['snapshot', 'listing_id'], lp)
        if set(listings.listing_id) != set(assigned.listing_id) or len(listings) != n_expected:
            raise ValueError(f'{lp}: listing IDs differ from assigned IDs')
        if not listings.snapshot.eq(snapshot).all() or not calendar.snapshot.eq(snapshot).all():
            raise ValueError('Snapshot column does not match filename/config')
        check = listings.merge(assigned[['listing_id', 'analysis_area']], on='listing_id', suffixes=('', '_assigned'), validate='one_to_one')
        if not check.analysis_area.eq(check.analysis_area_assigned).all():
            raise ValueError('QA analysis_area differs from instructor mapping')
        if set(calendar.listing_id) != set(assigned.listing_id):
            raise ValueError('Calendar IDs differ from assigned listings')
        if len(calendar) != config['sampling']['calendar_rows_per_snapshot']:
            raise ValueError('Incorrect calendar row count')
        cm, valid_calendar = calendar_metrics(calendar, snapshot)
        metrics = listing_metrics(listings, include_price=False, minimum_nights_max=config['qa']['minimum_nights_max'])
        by_snapshot.append(dict(snapshot=snapshot, **metrics, **cm))
        if snapshot == latest:
            require_columns(listings, ['price', 'flag_price_outlier'], 'latest QA listings')
            latest_listings = listings
            calendar = calendar.merge(assigned[['listing_id', 'analysis_area']], on='listing_id', validate='many_to_one')
            for area, group in listings.groupby('analysis_area', sort=True):
                metrics = listing_metrics(group, include_price=True, minimum_nights_max=config['qa']['minimum_nights_max'])
                cm_area, _ = calendar_metrics(calendar[calendar.analysis_area.eq(area)], snapshot)
                by_area.append(dict(snapshot=snapshot, analysis_area=area, **metrics, **cm_area))
            valid_calendar['month'] = valid_calendar.date.str[:7]
            for month, group in valid_calendar.groupby('month', sort=True):
                monthly.append(dict(snapshot=snapshot, month=month, calendar_valid_days=len(group),
                                    unavailable_days=int(group.unavailable.sum()),
                                    unavailable_pct=percent(group.unavailable.sum(), len(group))))

    review_ids = read_strings(reviews_path)
    if int(review_ids['Mẫu LLM'].str.strip().str.lower().eq('x').sum()) != config['sampling']['llm_sample_size']:
        raise ValueError('Incorrect assigned LLM sample count')
    if paths.llm_predictions_file.exists():
        inputs.append(paths.llm_predictions_file)
        llm, aspects = llm_metrics(read_strings(paths.llm_predictions_file), review_ids, assigned,
                                  allow_partial=allow_partial_llm)
        llm_status = llm.status.iloc[0]
    elif allow_missing_llm:
        llm = pd.DataFrame(columns=LLM_COLUMNS)
        aspects = pd.DataFrame(columns=ASPECT_COLUMNS)
        llm_status = 'pending_llm'
    else:
        raise FileNotFoundError('Missing llm_predictions.csv; preview requires --allow-missing-llm')

    latest_metrics = listing_metrics(latest_listings, include_price=True, minimum_nights_max=config['qa']['minimum_nights_max'])
    last_calendar = by_snapshot[-1]
    negative = llm[(llm.analysis_area.eq('ALL')) & (llm.sentiment.eq('negative'))]
    llm_value = float(negative.share_pct.iloc[0]) if len(negative) else np.nan
    specs = [
        ('K01', 'listing_count', latest_metrics['listing_count'], 'listing', n_expected),
        ('K02', 'entire_home_share', latest_metrics['entire_home_share_pct'], '%', n_expected),
        ('K03', 'median_price', latest_metrics['price_median_eur'], 'EUR/night', latest_metrics['price_valid_count']),
        ('K04', 'missing_price', latest_metrics['missing_price_pct'], '%', n_expected),
        ('K05', 'zero_review', latest_metrics['zero_review_pct'], '%', latest_metrics['known_review_count']),
        ('K06', 'median_minimum_nights', latest_metrics['minimum_nights_median'], 'night', latest_metrics['minimum_nights_valid_count']),
        ('K07', 'unavailable_calendar', last_calendar['unavailable_pct'], '%', last_calendar['calendar_valid_days']),
        ('K08', 'llm_negative_share', llm_value, '%', int(negative.valid_predictions.iloc[0]) if len(negative) else 0),
    ]
    summary = pd.DataFrame([dict(kpi_id=key, name=name, snapshot=latest, value=value, unit=unit,
                                 denominator=den, status=llm_status if key == 'K08' else 'complete')
                            for key, name, value, unit, den in specs])
    require_columns(latest_listings, ['neighbourhood_cleansed'], 'latest listings')
    neighbourhoods = []
    for neighbourhood, group in latest_listings.groupby('neighbourhood_cleansed', sort=True, dropna=False):
        neighbourhoods.append(dict(snapshot=latest, neighbourhood_cleansed=neighbourhood or '(missing)',
            **listing_metrics(group, include_price=True, minimum_nights_max=config['qa']['minimum_nights_max'])))
    artifacts = dict(summary=summary, by_snapshot=pd.DataFrame(by_snapshot), by_area=pd.DataFrame(by_area),
                     by_neighbourhood=pd.DataFrame(neighbourhoods),
                     calendar_month=pd.DataFrame(monthly), llm_sentiment=llm, llm_aspects=aspects)
    if config.get('story'):
        from src.story import build, city_cost
        artifacts.update(build(config, paths))
        artifacts['story_city_cost'] = city_cost(config, paths)
        inputs.extend([paths.reports_dir / 'qa_report.csv', paths.reports_dir / 'llm_cost_estimate.csv',
                       paths.reports_dir / 'llm_error_analysis.csv', paths.root / 'README.md'])
    paths.ensure_output_directories()
    for name, frame in artifacts.items():
        target = paths.kpi_file(name)
        temp = target.with_suffix('.csv.part')
        frame.to_csv(temp, index=False, encoding='utf-8-sig')
        temp.replace(target)
    metadata = dict(status='complete' if llm_status == 'complete' else 'preview', llm_status=llm_status,
                    latest_snapshot=latest, snapshots=snapshots, currency=config['currency'],
                    stakeholder='Proposed: Rome tourism management and promotion authority',
                    price_policy='Latest snapshot only; exclude missing, nonpositive and QA-flagged outliers; no imputation',
                    calendar_policy='[snapshot, snapshot+365 days); valid dates/states only; unavailable is not occupied',
                    config=config,
                    python_version=platform.python_version(),
                    packages={name: importlib.metadata.version(name) for name in ['pandas','numpy','matplotlib','PyYAML']},
                    outputs=[dict(path=paths.kpi_file(name).relative_to(paths.root).as_posix(),
                                  sha256=portable_sha256(paths.kpi_file(name))) for name in artifacts],
                    inputs=[dict(path=p.relative_to(paths.root).as_posix(), sha256=portable_sha256(p)) for p in inputs],
                    sources=[dict(path=p.relative_to(paths.root).as_posix(), sha256=portable_sha256(p))
                             for p in [paths.root / 'src/kpi.py', paths.root / 'src/viz.py', paths.root / 'src/qa.py',
                                       paths.root / 'src/utils/hashing.py', paths.root / 'src/story.py',
                                       paths.root / 'src/story_viz.py', paths.root / 'run_reporting.py']
                             if p.exists()])
    (paths.reports_dir / 'reporting_provenance.json').write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2), encoding='utf-8'
    )
    print(f'[KPI] {metadata["status"]}; LLM={llm_status}')
    return artifacts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', default='configs/rome.yaml')
    parser.add_argument('--allow-missing-llm', action='store_true')
    parser.add_argument('--allow-partial-llm', action='store_true')
    args = parser.parse_args()
    run(load_config(args.config), PATHS, allow_missing_llm=args.allow_missing_llm,
        allow_partial_llm=args.allow_partial_llm)


if __name__ == '__main__':
    main()
