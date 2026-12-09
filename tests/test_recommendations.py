"""Recommendation evidence and directory fallback integration checks."""

import json
import unittest

from src import catalog
from src.build_catalog import DEFAULT_DATABASE, ROOT
from src.career_matching import CareerMatcher
from src.recommendations import recommend, safe_url


class RecommendationTests(unittest.TestCase):
    def setUp(self):
        self.db = catalog.connect(DEFAULT_DATABASE)
        self.listing = json.loads((ROOT / 'examples/job_listing.json').read_text())
        self.profile = json.loads((ROOT / 'examples/listing_profile.json').read_text())

    def tearDown(self):
        self.db.close()

    def test_career_gaps_exclude_held_and_programs_are_subject_matched(self):
        matcher = CareerMatcher(self.db, self.profile)
        result = recommend(matcher, '99503', self.listing['soc_code'])
        self.assertLessEqual(len(result['in_person']), 2)
        self.assertLessEqual(len(result['online']), 3)
        for program in result['in_person'] + result['online']:
            self.assertIn(program['cip_code'], result['education']['subject_codes'])
        self.assertEqual(result['support_resources'][0]['location_basis'], 'Same ZIP code')
        self.assertTrue(result['support_resources'][0]['phone'])
        held = {fid for fid, item in matcher.selections.items()
                if item['status'] in ('self_reported', 'verified')}
        self.assertFalse(held & {g['feature_id'] for g in result['gaps'] if g['status'] == 'unknown'})

    def test_listing_uses_only_explicit_unmet_or_unknown_criteria(self):
        matcher = CareerMatcher(self.db, self.profile)
        comparison = matcher.compare_listing(self.listing)
        result = recommend(matcher, '00501-1234', listing=self.listing)
        expected = [item for item in comparison['hard_requirements'] + comparison['graded_criteria']
                    if item['status'] != 'met']
        self.assertEqual(len(result['gaps']), len(expected))
        self.assertEqual(result['zip_code'], '00501')
        for gap in result['gaps']:
            self.assertIn(gap['status'], ('unknown', 'not_met', 'partially_met'))

    def test_required_certification_has_issuer_contact_and_held_cert_is_removed(self):
        cert = self.db.execute('SELECT feature_id FROM certifications WHERE url LIKE ? LIMIT 1',
                               ('https://%',)).fetchone()['feature_id']
        listing = {**self.listing, 'graded_criteria': [], 'hard_requirements': [
            {'kind': 'certification', 'feature_id': cert, 'source_reference': 'Test posting'}]}
        result = recommend(CareerMatcher(self.db, {}), '21201', listing=listing)
        self.assertEqual(result['gaps'][0]['status'], 'unknown')
        self.assertTrue(any(item['kind'] == 'Certification provider website' for item in result['support_resources']))
        held = recommend(CareerMatcher(self.db, {'selections': [cert]}), '21201', listing=listing)
        self.assertEqual(held['gaps'], [])
        self.assertFalse(any(item['kind'] == 'Certification provider website' for item in held['support_resources']))

    def test_unsupported_zip_is_explicit_search_fallback(self):
        result = recommend(CareerMatcher(self.db, {}), '00000', self.listing['soc_code'])
        self.assertEqual(result['in_person'], [])
        fallbacks = result['support_resources'][:2]
        self.assertTrue(all('Search near ZIP 00000' in item['location_basis'] for item in fallbacks))
        self.assertTrue(all('location=00000' in item['url'] for item in fallbacks))

    def test_focus_must_come_from_recomputed_gaps(self):
        matcher = CareerMatcher(self.db, {})
        result = recommend(matcher, '21201', self.listing['soc_code'])
        focus = result['gaps'][-1]['label']
        focused = recommend(matcher, '21201', self.listing['soc_code'], focus_label=focus)
        self.assertEqual(focused['focus'], focus)
        self.assertTrue(any(focus in item['name'] for item in focused['support_resources']))
        with self.assertRaises(ValueError):
            recommend(matcher, '21201', self.listing['soc_code'], focus_label='Invented skill')

    def test_invalid_inputs_and_unsafe_directory_links(self):
        matcher = CareerMatcher(self.db, {})
        for zip_code in (None, 12345, '', '1234', 'abcde', '123456'):
            with self.assertRaises(ValueError):
                recommend(matcher, zip_code, self.listing['soc_code'])
        with self.assertRaises(ValueError):
            recommend(matcher, '21201', 'not-a-job')
        self.assertIsNone(safe_url('javascript:alert(1)'))
        self.assertIsNone(safe_url('//example.com'))


if __name__ == '__main__':
    unittest.main()
