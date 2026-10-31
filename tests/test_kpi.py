"""Small independent examples for denominators, windows and LLM ID contracts."""
import unittest
import pandas as pd
import numpy as np
from src.kpi import listing_metrics, calendar_metrics, llm_metrics, validate_keys


class ListingMetricTests(unittest.TestCase):
    def setUp(self):
        self.data = pd.DataFrame(dict(
            room_type=['Entire home/apt', 'Private room', 'Entire home/apt', 'Private room'],
            number_of_reviews=['0', '', '2', '0'], minimum_nights=['1', '3', '', '999'],
            price=['100', '200', '', '10000'], flag_price_outlier=['False', 'False', 'False', 'True']))

    def test_missing_and_outlier_have_different_denominators(self):
        m = listing_metrics(self.data, include_price=True, minimum_nights_max=365)
        self.assertEqual(m['price_median_eur'], 150)
        self.assertEqual(m['missing_price_count'], 1)
        self.assertEqual(m['price_excluded_outlier_count'], 1)
        self.assertEqual(m['price_valid_count'], 2)
        self.assertEqual(m['missing_price_pct'], 25)
        self.assertEqual(m['zero_review_pct'], 200/3)

    def test_price_never_enters_earlier_snapshot_metrics(self):
        # No price column at all is valid on earlier snapshots.
        m = listing_metrics(self.data.drop(columns=['price']), include_price=False, minimum_nights_max=365)
        self.assertFalse(any('price' in key for key in m))
        self.assertEqual(m['minimum_nights_median'], 2)

    def test_all_missing_price_stays_nan(self):
        self.data['price'] = ''
        m = listing_metrics(self.data, include_price=True, minimum_nights_max=365)
        self.assertTrue(np.isnan(m['price_median_eur']))
        self.assertEqual(m['price_valid_count'], 0)

    def test_nonpositive_price_is_excluded_even_without_flag(self):
        self.data['price'] = ['-1','0','','100']
        self.data['flag_price_outlier'] = 'False'
        m = listing_metrics(self.data, include_price=True, minimum_nights_max=365)
        self.assertEqual(m['price_median_eur'], 100)
        self.assertEqual(m['price_excluded_outlier_count'], 2)

    def test_whitespace_numeric_cell_is_missing_not_zero(self):
        self.data.loc[0, 'price'] = '  '
        m = listing_metrics(self.data, include_price=True, minimum_nights_max=365)
        self.assertEqual(m['missing_price_count'], 2)
        self.assertEqual(m['price_median_eur'], 200)

    def test_infinite_price_is_rejected(self):
        self.data.loc[0, 'price'] = 'inf'
        with self.assertRaisesRegex(ValueError, 'infinite'):
            listing_metrics(self.data, include_price=True, minimum_nights_max=365)

    def test_ids_above_float_precision_are_preserved_and_duplicate_rejected(self):
        d = pd.DataFrame({'listing_id':['9007199254740992','9007199254740993']})
        validate_keys(d, ['listing_id'], 'fixture')
        self.assertEqual(len(set(d.listing_id)), 2)
        with self.assertRaises(ValueError):
            validate_keys(pd.concat([d,d]), ['listing_id'], 'fixture')

    def test_blank_or_missing_id_is_rejected(self):
        for value in ['  ', None]:
            with self.assertRaises(ValueError):
                validate_keys(pd.DataFrame({'listing_id': ['123', value]}), ['listing_id'], 'fixture')


class CalendarTests(unittest.TestCase):
    def test_half_open_window_and_unknown_availability(self):
        data = pd.DataFrame(dict(snapshot=['2026-01-01']*5, listing_id=['1']*5,
                                 date=['2025-12-31','2026-01-01','2026-12-31','2027-01-01','2026-06-01'],
                                 available=['False','True','False','False','']))
        result, cleaned = calendar_metrics(data, '2026-01-01')
        self.assertEqual(result['calendar_valid_days'], 2)
        self.assertEqual(result['calendar_excluded_days'], 3)
        self.assertEqual(result['unavailable_pct'], 50)
        self.assertEqual(len(cleaned), 2)

    def test_duplicate_calendar_key_stops(self):
        data = pd.DataFrame(dict(snapshot=['2026-01-01']*2, listing_id=['1']*2,
                                 date=['2026-01-01']*2, available=['True','False']))
        with self.assertRaises(ValueError):
            calendar_metrics(data, '2026-01-01')

    def test_qa_flagged_invalid_date_is_excluded(self):
        data = pd.DataFrame(dict(snapshot=['2026-01-01']*2, listing_id=['1']*2,
                                 date=['2026-01-01', 'invalid'], available=['True','False'],
                                 flag_bad_date=['False', 'True']))
        metrics, _ = calendar_metrics(data, '2026-01-01')
        self.assertEqual(metrics['calendar_valid_days'], 1)
        self.assertEqual(metrics['calendar_excluded_days'], 1)
        self.assertEqual(metrics['unavailable_pct'], 0)
        data['flag_bad_date'] = 'False'
        with self.assertRaisesRegex(ValueError, 'invalid date'):
            calendar_metrics(data, '2026-01-01')


class LLMTests(unittest.TestCase):
    def setUp(self):
        self.assigned = pd.DataFrame({'review_id':['11','12','13'], 'listing_id':['1','2','1'], 'Mẫu LLM':['x','x','']})
        self.mapping = pd.DataFrame({'listing_id':['1','2'], 'analysis_area':['A01','A02']})
        self.pred = pd.DataFrame(dict(review_id=['11','12'], listing_id=['1','2'], status=['ok','ok'],
                                      sentiment=['negative','positive'], method=['llm','llm'],
                                      negative_aspects=['noise|host','']))

    def test_complete_sentiment_and_multi_aspect_count_once_per_review(self):
        sentiment, aspects = llm_metrics(self.pred, self.assigned, self.mapping)
        all_rows = sentiment[sentiment.analysis_area.eq('ALL')]
        self.assertEqual(all_rows.share_pct.sum(), 100)
        self.assertEqual(all_rows.coverage_pct.iloc[0], 100)
        noise = aspects[aspects.analysis_area.eq('ALL') & aspects.aspect.eq('noise')].iloc[0]
        self.assertEqual(noise.negative_mention_pct, 50)

    def test_failed_prediction_reduces_coverage_not_positive_share(self):
        self.pred.loc[1, ['status','sentiment']] = ['error','']
        with self.assertRaises(ValueError):
            llm_metrics(self.pred, self.assigned, self.mapping)
        sentiment, _ = llm_metrics(self.pred, self.assigned, self.mapping, allow_partial=True)
        row = sentiment[sentiment.analysis_area.eq('ALL') & sentiment.sentiment.eq('negative')].iloc[0]
        self.assertEqual(row.coverage_pct, 50)
        self.assertEqual(row.share_pct, 100)
        self.assertEqual(row.status, 'partial')

    def test_missing_prediction_is_not_complete(self):
        with self.assertRaises(ValueError):
            llm_metrics(self.pred.iloc[:1], self.assigned, self.mapping)

    def test_wrong_listing_join_rejected(self):
        self.pred.loc[0, 'listing_id'] = '2'
        with self.assertRaises(ValueError):
            llm_metrics(self.pred, self.assigned, self.mapping)

    def test_unassigned_review_rejected(self):
        self.pred.loc[0, 'review_id'] = '13'
        with self.assertRaises(ValueError):
            llm_metrics(self.pred, self.assigned, self.mapping)

    def test_baseline_cannot_impersonate_llm(self):
        self.pred['method'] = 'baseline'
        with self.assertRaises(ValueError):
            llm_metrics(self.pred, self.assigned, self.mapping)

    def test_unknown_sentiment_and_aspect_rejected(self):
        for column, value in [('sentiment','neutral'), ('negative_aspects','invented_aspect')]:
            data = self.pred.copy(); data.loc[0,column] = value
            with self.assertRaises(ValueError):
                llm_metrics(data, self.assigned, self.mapping)

    def test_duplicate_review_rejected(self):
        with self.assertRaises(ValueError):
            llm_metrics(pd.concat([self.pred,self.pred]), self.assigned, self.mapping)

    def test_duplicate_or_empty_area_mapping_rejected(self):
        bad = self.mapping.copy(); bad.loc[0, 'analysis_area'] = ''
        for mapping in [bad, pd.concat([self.mapping,self.mapping])]:
            with self.assertRaises(ValueError):
                llm_metrics(self.pred, self.assigned, mapping)

    def test_all_failed_llm_has_zero_coverage_and_nan_share(self):
        self.pred['status'] = 'error'
        self.pred['sentiment'] = ''
        sentiment, _ = llm_metrics(self.pred, self.assigned, self.mapping, allow_partial=True)
        overall = sentiment[sentiment.analysis_area.eq('ALL')]
        self.assertTrue(overall.coverage_pct.eq(0).all())
        self.assertTrue(overall.share_pct.isna().all())

    def test_empty_assigned_llm_sample_is_rejected(self):
        self.assigned['Mẫu LLM'] = ''
        with self.assertRaisesRegex(ValueError, 'No assigned'):
            llm_metrics(self.pred.iloc[:0], self.assigned, self.mapping)


if __name__ == '__main__':
    unittest.main()
