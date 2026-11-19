"""Figures from persisted KPI artifacts; never create or overwrite report PDFs."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
import numpy as np
import pandas as pd

from src.config import load_config
from src.paths import PATHS
from src.utils.hashing import portable_sha256

BLUE, TEAL, ORANGE = '#234A74', '#168B86', '#D37F3F'


def save(fig, path):
    fig.savefig(path, dpi=180, bbox_inches='tight', facecolor='white')
    plt.close(fig)


def pending(path, title, message):
    fig, ax = plt.subplots(figsize=(9, 3))
    ax.axis('off')
    ax.text(.5, .66, title, ha='center', fontsize=17, color=BLUE, weight='bold')
    ax.text(.5, .36, message, ha='center', fontsize=11, linespacing=1.7)
    save(fig, path)


def make_plots(paths, provenance):
    area = pd.read_csv(paths.kpi_file('by_area'))
    neighbourhood = pd.read_csv(paths.kpi_file('by_neighbourhood'))
    temporal = pd.read_csv(paths.kpi_file('by_snapshot'))
    monthly = pd.read_csv(paths.kpi_file('calendar_month'))
    llm = pd.read_csv(paths.kpi_file('llm_sentiment'))
    aspects = pd.read_csv(paths.kpi_file('llm_aspects'))
    spatial, time, lm = paths.spatial_figures_dir, paths.temporal_figures_dir, paths.llm_figures_dir
    plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 10,
                         'axes.spines.top': False, 'axes.spines.right': False})
    # Assignment rectangles, not administrative districts; no geospatial API needed.
    areas_path = paths.root / provenance['config']['sampling']['analysis_areas_file']
    bounds = pd.read_csv(areas_path, dtype=str)
    fig, ax = plt.subplots(figsize=(9, 5))
    colors = plt.get_cmap('Set2')
    for i, row in bounds.iterrows():
        x0, y0, x1, y1 = [float(row[c].replace(',', '.')) for c in ['lon_min', 'lat_min', 'lon_max', 'lat_max']]
        ax.add_patch(Rectangle((x0, y0), x1-x0, y1-y0, facecolor=colors(i), alpha=.55, edgecolor='white'))
        ax.text((x0+x1)/2, (y0+y1)/2, row.analysis_area, ha='center', va='center', weight='bold')
    ax.set_xlim(min(float(v.replace(',', '.')) for v in bounds.lon_min), max(float(v.replace(',', '.')) for v in bounds.lon_max))
    ax.set_ylim(min(float(v.replace(',', '.')) for v in bounds.lat_min), max(float(v.replace(',', '.')) for v in bounds.lat_max))
    ax.set_aspect(1 / np.cos(np.deg2rad(41.9)))
    ax.set(xlabel='Kinh độ (°E)', ylabel='Vĩ độ (°N)', title='A01-A08: vùng chữ nhật do giảng viên cấp')
    save(fig, spatial / 'area_grid.png')
    fig, ax = plt.subplots(figsize=(9, 4))
    bars = ax.bar(area.analysis_area, area.price_median_eur, color=TEAL)
    ax.bar_label(bars, fmt='%.2f', padding=4)
    ax.set(ylabel='EUR/đêm', ylim=(0, area.price_median_eur.max()*1.2), title='K03 - Giá trung vị theo vùng, chỉ snapshot cuối')
    save(fig, spatial / 'price_by_area.png')
    fig, ax = plt.subplots(figsize=(9, 3.6))
    ax.bar(area.analysis_area, area.missing_price_pct, color=ORANGE)
    ax.set(ylabel='Tỷ lệ thiếu giá (%)', title='K04 - Chất lượng giá theo vùng, snapshot cuối')
    save(fig, spatial / 'missing_price_by_area.png')
    ordered = neighbourhood.sort_values('listing_count')
    fig, ax = plt.subplots(figsize=(10, 6))
    bars = ax.barh(ordered.neighbourhood_cleansed, ordered.listing_count, color=TEAL)
    ax.bar_label(bars, padding=4)
    ax.set(xlabel='Số listing trong mẫu', xlim=(0, ordered.listing_count.max()*1.13),
           title='K01 - Phân bố mẫu theo neighbourhood_cleansed, mốc cuối')
    save(fig, spatial / 'neighbourhood_supply.png')
    for col, name, title in [('zero_review_pct', 'zero_reviews', 'K05 - Listing chưa có review'),
                             ('unavailable_pct', 'unavailable', 'K07 - Ngày không còn trống trong lịch 365 ngày')]:
        fig, ax = plt.subplots(figsize=(9, 3.6))
        dates = pd.to_datetime(temporal.snapshot, format='%Y-%m-%d')
        ax.plot(dates, temporal[col], marker='o', color=BLUE, linewidth=2)
        ax.set_xticks(dates, temporal.snapshot.tolist())
        for date, value in zip(dates, temporal[col]):
            ax.annotate(f'{value:.2f}%', (date, value), xytext=(0, 9), textcoords='offset points', ha='center')
        ax.margins(y=.3)
        ax.set(ylabel='%', title=title, xlabel='Snapshot (bốn lần chụp; đường nối chỉ hỗ trợ đọc)')
        save(fig, time / f'{name}.png')
    fig, ax = plt.subplots(figsize=(9, 3.6))
    month_positions = np.arange(len(monthly))
    ax.bar(month_positions, monthly.unavailable_pct, color=TEAL)
    ax.set_xticks(month_positions, monthly.month.tolist())
    ax.tick_params(axis='x', rotation=45)
    ax.set(ylabel='Không còn trống (%)', title='K07 - Lịch tương lai nhìn từ snapshot cuối (tháng biên có thể thiếu ngày)')
    save(fig, time / 'calendar_month.png')
    if llm.empty:
        pending(lm / 'sentiment.png', 'K08 - Chưa có kết quả LLM', 'Chưa có llm_predictions.csv.\nKhông có tỷ lệ cảm xúc LLM để công bố.')
        pending(lm / 'negative_aspects.png', 'Khía cạnh cần cải thiện - chưa có kết quả LLM', 'Sẽ tổng hợp negative_aspects từ các dự đoán status=ok.\nKhông dùng baseline thay cho LLM.')
    else:
        all_rows = llm[llm.analysis_area.eq('ALL')]
        fig, ax = plt.subplots(figsize=(9, 3.5))
        ax.bar(all_rows.sentiment, all_rows.share_pct, color=[TEAL, ORANGE, BLUE])
        ax.set(ylabel='% dự đoán hợp lệ', title=f'LLM sentiment - {provenance["llm_status"]}')
        save(fig, lm / 'sentiment.png')
        a = aspects[aspects.analysis_area.eq('ALL')].sort_values('negative_mention_pct', ascending=True)
        fig, ax = plt.subplots(figsize=(9, 4))
        ax.barh(a.aspect, a.negative_mention_pct, color=ORANGE)
        ax.set(xlabel='% review dự đoán hợp lệ có nhắc tiêu cực', title=f'Negative aspects - {provenance["llm_status"]}')
        save(fig, lm / 'negative_aspects.png')




def run(config, paths):
    provenance = json.loads((paths.reports_dir / 'reporting_provenance.json').read_text(encoding='utf-8'))
    if provenance['config'] != config:
        raise ValueError('Config differs from KPI provenance: run src.kpi again')
    # Prevent changed inputs from being silently combined with stale KPI tables.
    for item in provenance['inputs'] + provenance['outputs'] + provenance.get('sources', []):
        p = paths.root / item['path']
        if portable_sha256(p) != item['sha256']:
            raise ValueError(f'Input changed after KPI generation: {item["path"]}')
    make_plots(paths, provenance)
    if config.get('story'):
        from src.story_viz import make_story_plots
        make_story_plots(paths, provenance)
    print(f'[VISUALIZATION] Figures generated: {provenance["status"]}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', default='configs/rome.yaml')
    args = parser.parse_args()
    run(load_config(args.config), PATHS)


if __name__ == '__main__':
    main()
