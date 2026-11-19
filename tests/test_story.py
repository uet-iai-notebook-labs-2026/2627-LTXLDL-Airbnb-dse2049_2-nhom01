"""Independent invariants and hand-calculated checks for story evidence."""
import unittest
import numpy as np
import pandas as pd
from src.story import groups, metrics
from src.paths import PATHS


class StoryTests(unittest.TestCase):
    def test_central_membership_takes_priority_over_assigned_rectangle(self):
        frame=pd.DataFrame({'neighbourhood_cleansed':['I Centro Storico','VII','II','I Centro Storico'],
                            'analysis_area':['A03','A03','A04','A08']})
        result=groups(frame,dict(central_neighbourhood='I Centro Storico',candidate_area='A03'))
        self.assertEqual(result.tolist(),['Centro Storico','A03_outer','Other_outer','Centro Storico'])

    def test_price_exclusions_and_denominators(self):
        d=pd.DataFrame(dict(estimated_occupancy_l365d=['0','365',''], review_scores_value=['4','5',''],
                            review_scores_cleanliness=['4','5',''],host_is_superhost=['t','f',''],
                            price=['100','9000',''],flag_price_outlier=['false','true','false'],
                            accommodates=['2','4','0'],room_type=['Entire home/apt']*3))
        m=metrics(d,True)
        self.assertEqual(m['price_valid_count'],1)
        self.assertEqual(m['price_median_eur'],100)
        self.assertEqual(m['price_per_accommodate_median_eur'],50)
        self.assertEqual(m['occupancy_valid_count'],2)
        self.assertEqual(m['estimated_occupancy_pct'],50)
        self.assertEqual(m['superhost_known_count'],2)
        self.assertEqual(m['superhost_pct'],50)
        self.assertNotIn('price_median_eur',metrics(d,False))

    def test_real_artifacts_are_a_partition_and_llm_counts_match(self):
        locations=pd.read_csv(PATHS.kpi_file('story_locations'),dtype={'listing_id':str})
        self.assertEqual(len(locations),1000)
        self.assertFalse(locations.listing_id.duplicated().any())
        groups_frame=pd.read_csv(PATHS.kpi_file('story_groups')).set_index('story_group')
        self.assertEqual(groups_frame.listing_count.sum(),1000)
        for name,part in locations.groupby('story_group'):
            self.assertEqual(len(part),groups_frame.loc[name,'listing_count'])
        self.assertTrue(locations.loc[locations.story_group.eq('Centro Storico'),'neighbourhood_cleansed'].eq('I Centro Storico').all())
        self.assertFalse(locations.loc[locations.story_group.eq('A03_outer'),'neighbourhood_cleansed'].eq('I Centro Storico').any())
        timeline=pd.read_csv(PATHS.kpi_file('story_occupancy'))
        self.assertEqual(len(timeline),12)
        self.assertEqual(timeline.groupby('snapshot').listing_count.sum().tolist(),[1000]*4)
        self.assertFalse(any('price' in col for col in timeline))
        coverage=pd.read_csv(PATHS.kpi_file('story_llm_coverage')).set_index('story_group')
        self.assertEqual(coverage.review_count.sum(),1000)
        aspects=pd.read_csv(PATHS.kpi_file('story_llm_aspects'))
        for r in aspects.itertuples():
            self.assertEqual(r.review_count,coverage.loc[r.story_group,'review_count'])
            self.assertAlmostEqual(r.mention_pct,100*r.mention_count/r.review_count)
        cost=pd.read_csv(PATHS.kpi_file('story_city_cost')).iloc[0]
        self.assertGreater(cost.city_review_count,5000)
        self.assertAlmostEqual(cost.projected_city_cost_usd,
                               cost.sample_cost_usd*cost.city_review_count/cost.sample_review_count)


if __name__=='__main__': unittest.main()
