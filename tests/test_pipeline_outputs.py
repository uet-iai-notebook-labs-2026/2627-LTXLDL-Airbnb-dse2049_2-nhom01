"""Read-only integration checks on generated reporting artifacts, without API/raw."""
import json
import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch
import pandas as pd
from src.paths import PATHS
from src.paths import ProjectPaths
from src import viz
from src.utils.hashing import portable_sha256


class OutputTests(unittest.TestCase):
    def test_real_qa_calendar_window_agrees_with_kpi(self):
        qa_report = pd.read_csv(PATHS.qa_report_file)
        timeline = pd.read_csv(PATHS.kpi_file('by_snapshot'))
        for row in timeline.itertuples():
            frame = pd.read_csv(PATHS.processed_calendar_file(row.snapshot),
                                usecols=['date', 'available', 'flag_date_outside_window'])
            dates = pd.to_datetime(frame.date, errors='coerce')
            start = pd.Timestamp(row.snapshot)
            expected = dates.lt(start) | dates.ge(start + pd.Timedelta(days=365))
            self.assertEqual(frame.flag_date_outside_window.tolist(), expected.tolist())
            recorded = qa_report[(qa_report.snapshot == row.snapshot) &
                                 (qa_report.table == 'calendar') & (qa_report.rule_name == 'date_outside_window')].iloc[0]
            self.assertEqual(recorded.affected_rows, int(expected.sum()))
            self.assertEqual(recorded.metric_after, int((dates.notna() & ~expected).sum()))
            # Current real data have valid dates/states, so exclusions are exactly the window flags.
            self.assertTrue(dates.notna().all())
            self.assertTrue(frame.available.isin([True, False]).all())
            self.assertEqual(row.calendar_excluded_days, int(expected.sum()))

    def test_llm_outputs_match_saved_predictions_and_assignment(self):
        from src.kpi import read_strings, llm_metrics
        from src.llm import load_cache
        config = json.loads((PATHS.reports_dir/'reporting_provenance.json').read_text())['config']
        predictions = read_strings(PATHS.llm_predictions_file)
        expected_s, expected_a = llm_metrics(
            predictions,
            read_strings(PATHS.root/config['sampling']['review_ids_file']),
            read_strings(PATHS.root/config['sampling']['listing_ids_file']))
        for name, expected in [('llm_sentiment', expected_s), ('llm_aspects', expected_a)]:
            actual = pd.read_csv(PATHS.kpi_file(name))
            pd.testing.assert_frame_equal(actual, expected, check_dtype=False)
        summary = pd.read_csv(PATHS.kpi_file('summary'))
        negative = expected_s[expected_s.analysis_area.eq('ALL') & expected_s.sentiment.eq('negative')].iloc[0]
        self.assertEqual(summary.loc[summary.kpi_id.eq('K08'), 'value'].iloc[0], negative.share_pct)
        records = load_cache(PATHS.root/config['llm']['cache_file'])
        by_review = {}
        for record in records.values():
            by_review.setdefault(record['review_id'], []).append(record)
        for prediction in predictions.to_dict('records'):
            matches = [record for record in by_review.get(prediction['review_id'], [])
                       if (record.get('model_version') or record['model']) == prediction['model']
                       and record['prompt_version'] == prediction['prompt_version']]
            self.assertTrue(any(all(record['result'][key] == prediction[key]
                for key in ['sentiment', 'language', 'positive_aspects', 'negative_aspects'])
                for record in matches), prediction['review_id'])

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
        provenance = json.loads((PATHS.reports_dir/'reporting_provenance.json').read_text(encoding='utf-8'))
        sentiment = pd.read_csv(PATHS.kpi_file('llm_sentiment'))
        summary = pd.read_csv(PATHS.kpi_file('summary'))
        if provenance['llm_status'] == 'pending_llm':
            self.assertTrue(sentiment.empty)
            self.assertTrue(summary.loc[summary.kpi_id.eq('K08'),'value'].isna().all())
        else:
            all_rows = sentiment[sentiment.analysis_area.eq('ALL')]
            if all_rows.valid_predictions.iloc[0]:
                self.assertAlmostEqual(all_rows.share_pct.sum(), 100)
            else:
                self.assertTrue(all_rows.share_pct.isna().all())

    def test_figures_and_input_hashes_exist(self):
        figures = list(PATHS.figures_dir.glob('*/*.png'))
        required = ['spatial/area_grid.png', 'spatial/price_by_area.png',
                    'spatial/missing_price_by_area.png', 'spatial/neighbourhood_supply.png',
                    'temporal/calendar_month.png', 'temporal/unavailable.png', 'temporal/zero_reviews.png',
                    'llm/sentiment.png', 'llm/negative_aspects.png']
        provenance = json.loads((PATHS.reports_dir/'reporting_provenance.json').read_text(encoding='utf-8'))
        if provenance['config'].get('story'):
            required += ['spatial/story_groups_map.png', 'spatial/story_price_occupancy.png',
                         'temporal/story_occupancy.png', 'llm/story_aspects.png']
        for name in required:
            self.assertTrue((PATHS.figures_dir/name).is_file(), name)
        for path in figures:
            self.assertTrue(path.read_bytes().startswith(b'\x89PNG\r\n\x1a\n'))
        provenance = json.loads((PATHS.reports_dir/'reporting_provenance.json').read_text(encoding='utf-8'))
        for item in provenance['inputs'] + provenance['outputs'] + provenance['sources']:
            self.assertEqual(portable_sha256(PATHS.root/item['path']), item['sha256'])

    def test_visualization_never_creates_or_overwrites_manual_report(self):
        for manual_content in [None, b'manually authored report']:
            with self.subTest(manual_content=manual_content), tempfile.TemporaryDirectory() as directory:
                paths = ProjectPaths(Path(directory))
                paths.reports_dir.mkdir(parents=True)
                metadata = dict(config={}, inputs=[], outputs=[], sources=[], status='complete')
                (paths.reports_dir / 'reporting_provenance.json').write_text(json.dumps(metadata), encoding='utf-8')
                if manual_content is not None:
                    paths.final_report_file.write_bytes(manual_content)
                with patch.object(viz, 'make_plots') as plots:
                    viz.run({}, paths)
                    plots.assert_called_once()
                if manual_content is None:
                    self.assertFalse(paths.final_report_file.exists())
                else:
                    self.assertEqual(paths.final_report_file.read_bytes(), manual_content)

    def test_changed_input_stops_visualization_before_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            paths = ProjectPaths(Path(directory))
            paths.reports_dir.mkdir(parents=True)
            (paths.root / 'source.csv').write_text('changed', encoding='utf-8')
            original = paths.root / 'original.csv'
            original.write_text('original', encoding='utf-8')
            metadata = dict(config={}, inputs=[dict(path='source.csv', sha256=portable_sha256(original))], outputs=[])
            (paths.reports_dir / 'reporting_provenance.json').write_text(json.dumps(metadata), encoding='utf-8')
            with patch.object(viz, 'make_plots') as plots:
                with self.assertRaisesRegex(ValueError, 'Input changed'):
                    viz.run({}, paths)
                plots.assert_not_called()


if __name__ == '__main__':
    unittest.main()
