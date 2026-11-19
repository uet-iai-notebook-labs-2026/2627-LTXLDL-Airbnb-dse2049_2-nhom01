"""Persist the evidence for the Rome accommodation story; no resampling or API."""
from __future__ import annotations

import hashlib
import numpy as np
import pandas as pd
from src.utils.text import ASPECTS, parse_aspects


def groups(frame, settings):
    central = frame.neighbourhood_cleansed.eq(settings['central_neighbourhood'])
    return pd.Series(np.where(central, 'Centro Storico',
                     np.where(frame.analysis_area.eq(settings['candidate_area']),
                              settings['candidate_area'] + '_outer', 'Other_outer')), index=frame.index)


def numeric(frame, column):
    return pd.to_numeric(frame[column].replace('', np.nan), errors='raise')


def metrics(frame, include_price):
    occupancy = numeric(frame, 'estimated_occupancy_l365d')
    if not occupancy.dropna().between(0, 365).all():
        raise ValueError('Estimated occupancy must be nights in [0,365]')
    value = numeric(frame, 'review_scores_value')
    clean = numeric(frame, 'review_scores_cleanliness')
    host = frame.host_is_superhost.str.lower().map({'t': True, 'f': False, 'true': True, 'false': False})
    result = dict(listing_count=len(frame), occupancy_valid_count=int(occupancy.notna().sum()),
                  estimated_occupancy_pct=occupancy.mean() / 365 * 100,
                  value_valid_count=int(value.notna().sum()), value_median=value.median(),
                  value_q1=value.quantile(.25), value_q3=value.quantile(.75),
                  cleanliness_median=clean.median(), superhost_known_count=int(host.notna().sum()),
                  superhost_pct=100 * host.dropna().astype(float).mean())
    if include_price:
        price = numeric(frame, 'price')
        bad = frame.flag_price_outlier.str.lower().isin(['true', 't', '1'])
        price = price.where(price.gt(0) & ~bad)
        accommodates = numeric(frame, 'accommodates')
        entire = price.where(frame.room_type.eq('Entire home/apt'))
        result.update(price_valid_count=int(price.notna().sum()), price_median_eur=price.median(),
                      entire_home_price_valid_count=int(entire.notna().sum()),
                      entire_home_price_median_eur=entire.median(),
                      price_per_accommodate_median_eur=(price / accommodates.where(accommodates.gt(0))).median())
    return result


def build(config, paths):
    settings = config['story']
    latest = sorted(config['snapshots'])[-1]
    timelines, all_frames = [], {}
    for snapshot in sorted(config['snapshots']):
        d = pd.read_csv(paths.processed_listings_file(snapshot), dtype=str, keep_default_na=False)
        d['story_group'] = groups(d, settings)
        all_frames[snapshot] = d
        for name, part in d.groupby('story_group'):
            m = metrics(part, False)
            timelines.append(dict(snapshot=snapshot, story_group=name, **{
                k: m[k] for k in ['listing_count', 'occupancy_valid_count', 'estimated_occupancy_pct']}))
    d = all_frames[latest]
    location = d[['snapshot', 'listing_id', 'latitude', 'longitude', 'analysis_area',
                  'neighbourhood_cleansed', 'story_group']].copy()
    group_rows = [dict(snapshot=latest, story_group=name, **metrics(part, True))
                  for name, part in d.groupby('story_group')]
    # Validate assigned review set/mapping before aggregating (also checked by kpi.llm_metrics).
    assigned = pd.read_csv(paths.root / config['sampling']['review_ids_file'], dtype=str, keep_default_na=False)
    selected = assigned[assigned['Mẫu LLM'].str.strip().str.lower().eq('x')]
    pred = pd.read_csv(paths.llm_predictions_file, dtype=str, keep_default_na=False) if paths.llm_predictions_file.exists() else pd.DataFrame(columns=['review_id','listing_id','status','positive_aspects','negative_aspects','sentiment'])
    if pred.review_id.duplicated().any() or not set(pred.review_id).issubset(set(selected.review_id)):
        raise ValueError('Story LLM IDs outside assignment or duplicated')
    joined = pred.merge(d[['listing_id','story_group','analysis_area']], on='listing_id', how='left', validate='many_to_one')
    if joined.story_group.isna().any():
        raise ValueError('Story LLM review has no listing mapping')
    valid = joined[joined.status.eq('ok')]
    candidates = []
    outside = ~d.neighbourhood_cleansed.eq(settings['central_neighbourhood'])
    # Screen all eight areas before examining selected comparators.
    for area, full in d.groupby('analysis_area'):
        part = full[outside.loc[full.index]]
        if part.empty:
            continue
        review_part = valid[valid.listing_id.isin(part.listing_id)]
        candidates.append(dict(snapshot=latest, analysis_area=area, story_group=area+'_outer',
                               outside_share_pct=100*len(part)/len(full),
                               llm_review_count=len(review_part), llm_listing_count=review_part.listing_id.nunique(),
                               **metrics(part, True)))
    aspect_rows, cover = [], []
    for name, part in d.groupby('story_group'):
        r = valid[valid.story_group.eq(name)]
        n_expected = int(selected.listing_id.isin(part.listing_id).sum())
        cover.append(dict(story_group=name, expected_reviews=n_expected, review_count=len(r),
                          listing_count=r.listing_id.nunique(), total_listings=len(part),
                          listing_coverage_pct=100*r.listing_id.nunique()/len(part),
                          **{label+'_count':int(r.sentiment.eq(label).sum()) for label in ['positive','mixed','negative']}))
        for polarity in ['positive', 'negative']:
            parsed = r[polarity+'_aspects'].map(parse_aspects)
            for aspect in ASPECTS:
                count = sum(aspect in item for item in parsed)
                aspect_rows.append(dict(story_group=name, polarity=polarity, aspect=aspect,
                                        mention_count=count, review_count=len(r),
                                        mention_pct=100*count/len(r) if len(r) else np.nan))
    return dict(story_locations=location, story_groups=pd.DataFrame(group_rows),
                story_candidates=pd.DataFrame(candidates), story_occupancy=pd.DataFrame(timelines),
                story_llm_aspects=pd.DataFrame(aspect_rows), story_llm_coverage=pd.DataFrame(cover))


def city_cost(config, paths):
    """Count the latest raw review records in chunks, preserving a portable audit."""
    latest = sorted(config['snapshots'])[-1]
    raw = paths.raw_reviews_file(latest)
    target = paths.kpi_file('story_city_cost')
    cost = pd.read_csv(paths.reports_dir / 'llm_cost_estimate.csv').iloc[0]
    if raw.exists():
        digest = hashlib.sha256()
        with raw.open('rb') as stream:
            for block in iter(lambda: stream.read(1024*1024), b''):
                digest.update(block)
        sha = digest.hexdigest()
        old = pd.read_csv(target) if target.exists() else pd.DataFrame()
        if not old.empty and old.iloc[0].raw_sha256 == sha:
            n = int(old.iloc[0].city_review_count)
        else:
            n = sum(len(chunk) for chunk in pd.read_csv(raw, usecols=['id'], dtype=str, chunksize=200_000))
        row = dict(snapshot=latest, raw_path=raw.relative_to(paths.root).as_posix(), raw_sha256=sha,
                   raw_bytes=raw.stat().st_size, city_review_count=n)
    elif target.exists():
        row = pd.read_csv(target).iloc[0].to_dict()
        if row['snapshot'] != latest:
            raise ValueError('City review count does not match latest snapshot')
    else:
        return pd.DataFrame(columns=['snapshot','raw_path','raw_sha256','raw_bytes','city_review_count',
                                     'sample_review_count','sample_cost_usd','projected_city_cost_usd','basis'])
    row.update(sample_review_count=int(cost.reviews_ok), sample_cost_usd=cost.estimated_cost_usd,
               projected_city_cost_usd=float(cost.estimated_cost_usd)*row['city_review_count']/int(cost.reviews_ok),
               basis='Recorded token prices; linear per-review estimate, excludes retries and text-length shift')
    return pd.DataFrame([row])
