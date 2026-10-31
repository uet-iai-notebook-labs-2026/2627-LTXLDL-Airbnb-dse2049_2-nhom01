"""Read-only integration checks on generated N5 deliverables, without API/raw."""
import hashlib
import json
import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch
import pandas as pd
from src.paths import PATHS
from src.paths import ProjectPaths
from src import viz


class OutputTests(unittest.TestCase):
    def test_snapshot_assertions_and_no_price_time_series(self):
        temporal = pd.read_csv(PATHS.kpi_file('by_snapshot'))
        self.assertEqual(temporal.listing_count.tolist(), [1000]*4)
        self.assertEqual(temporal.entire_home_count.tolist(), [875]*4)
        self.assertEqual(temporal.zero_review_count.tolist(), [50,30,25,25])
        self.assertFalse(any('price' in col for col in temporal))
        self.assertTrue((temporal.calendar_rows == temporal.calendar_valid_days + temporal.calendar_excluded_days).all())

    def test_area_totals_and_missing_price(self):
        area = pd.read_csv(PATHS.kpi_file('by_area'))
        summary = pd.read_csv(PATHS.kpi_file('summary'))
        self.assertEqual(area.analysis_area.nunique(), 8)
        self.assertTrue(area.listing_count.between(120,130).all())
        self.assertEqual(area.listing_count.sum(), 1000)
        self.assertEqual(area.missing_price_count.sum(), 20)
        self.assertEqual((area.price_valid_count + area.price_excluded_outlier_count + area.missing_price_count).sum(), 1000)
        self.assertEqual(len(summary), 8)
        latest = summary.snapshot.iloc[0]
        raw = pd.read_csv(PATHS.processed_listings_file(latest), dtype={'listing_id':str})
        valid = raw.price.notna() & raw.price.gt(0) & ~raw.flag_price_outlier
        self.assertEqual(summary.loc[summary.kpi_id.eq('K03'),'value'].iloc[0], raw.loc[valid,'price'].median())

    def test_calendar_month_aggregates_to_latest(self):
        monthly = pd.read_csv(PATHS.kpi_file('calendar_month'))
        latest = pd.read_csv(PATHS.kpi_file('by_snapshot')).iloc[-1]
        self.assertEqual(monthly.calendar_valid_days.sum(), latest.calendar_valid_days)
        self.assertEqual(monthly.unavailable_days.sum(), latest.unavailable_days)

    def test_neighbourhood_totals_match_latest_sample(self):
        by_neighbourhood = pd.read_csv(PATHS.kpi_file('by_neighbourhood'))
        by_area = pd.read_csv(PATHS.kpi_file('by_area'))
        self.assertFalse(by_neighbourhood.neighbourhood_cleansed.duplicated().any())
        self.assertEqual(by_neighbourhood.snapshot.nunique(), 1)
        for column in ['listing_count', 'price_valid_count', 'missing_price_count', 'price_excluded_outlier_count']:
            self.assertEqual(by_neighbourhood[column].sum(), by_area[column].sum())

    def test_pending_llm_is_empty_not_fabricated_zero(self):
        provenance = json.loads((PATHS.reports_dir/'n5_provenance.json').read_text(encoding='utf-8'))
        sentiment = pd.read_csv(PATHS.kpi_file('llm_sentiment'))
        summary = pd.read_csv(PATHS.kpi_file('summary'))
        if provenance['llm_status'] == 'pending_n4':
            self.assertTrue(sentiment.empty)
            self.assertTrue(summary.loc[summary.kpi_id.eq('K08'),'value'].isna().all())
        else:
            all_rows = sentiment[sentiment.analysis_area.eq('ALL')]
            if all_rows.valid_predictions.iloc[0]:
                self.assertAlmostEqual(all_rows.share_pct.sum(), 100)
            else:
                self.assertTrue(all_rows.share_pct.isna().all())

    def test_pdf_figures_and_input_hashes_exist(self):
        self.assertTrue(PATHS.final_report_file.read_bytes().startswith(b'%PDF-'))
        figures = list(PATHS.figures_dir.glob('*/*.png'))
        self.assertEqual(len(figures), 9)
        for path in figures:
            self.assertTrue(path.read_bytes().startswith(b'\x89PNG\r\n\x1a\n'))
        provenance = json.loads((PATHS.reports_dir/'n5_provenance.json').read_text(encoding='utf-8'))
        for item in provenance['inputs'] + provenance['outputs'] + provenance['sources']:
            self.assertEqual(hashlib.sha256((PATHS.root/item['path']).read_bytes()).hexdigest(), item['sha256'])

    def test_changed_input_stops_visualization_before_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            paths = ProjectPaths(Path(directory))
            paths.reports_dir.mkdir(parents=True)
            (paths.root / 'source.csv').write_text('changed', encoding='utf-8')
            metadata = dict(config={}, inputs=[dict(path='source.csv', sha256=hashlib.sha256(b'original').hexdigest())], outputs=[])
            (paths.reports_dir / 'n5_provenance.json').write_text(json.dumps(metadata), encoding='utf-8')
            with patch.object(viz, 'make_plots') as plots:
                with self.assertRaisesRegex(ValueError, 'Input changed'):
                    viz.run({}, paths)
                plots.assert_not_called()


if __name__ == '__main__':
    unittest.main()
