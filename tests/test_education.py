"""Subject, award-level, distance, and delivery exclusions matter more than count."""

from pathlib import Path
import sqlite3
import tempfile
import unittest
from types import SimpleNamespace

from src import catalog
from src.build_catalog import ROOT, discover
from src.build_education import normalize_subject, coordinates, clean_cip
from src.career_matching import CareerMatcher, validate_requirements
from src.education import select_programs, recommend_programs


class EducationTests(unittest.TestCase):
    def setUp(self):
        self.catalog = catalog.connect()
        self.db = sqlite3.connect(':memory:')
        self.db.row_factory = sqlite3.Row
        self.db.executescript((ROOT / 'src/education_schema.sql').read_text())
        self.db.execute("INSERT INTO education_sources VALUES ('fixture','https://example.edu/data','fixture','hash','2026-11-12','Test fixture')")
        for code, title in [('11.0701', 'Computer Science.'), ('11.1003', 'Computer and Information Systems Security/Auditing/Information Assurance.'),
                            ('51.3801', 'Registered Nursing/Registered Nurse.')]:
            self.db.execute('INSERT INTO program_subjects VALUES (?,?,?,?,?,?)',
                            (code, title, normalize_subject(title), '', 'fixture', 2))
        self.db.executemany('INSERT INTO subject_aliases VALUES (?,?)',
                            [('cybersecurity', '11.1003'), ('nursing', '51.3801')])
        self.db.executemany('INSERT INTO program_occupations VALUES (?,?,?,?,?)',
                            [('11.0701', '15-1252', 'Software Developers', 'fixture', 2),
                             ('11.1003', '15-1252', 'Software Developers', 'fixture', 3),
                             ('51.3801', '29-1141', 'Registered Nurses', 'fixture', 4)])
        # Two nearby campus schools, three online schools, plus disqualifying
        # wrong-subject, wrong-level, unknown-delivery, and far-away options.
        data = [
            ('campus1', '11.0701', 'bachelors', 'none', '21201', 39.29, -76.62),
            ('campus2', '11.0701', 'bachelors', 'none', '21202', 39.31, -76.60),
            ('online1', '11.0701', 'bachelors', 'all', '90001', 34, -118),
            ('online2', '11.0701', 'bachelors', 'some', '10001', 40.7, -74),
            ('online3', '11.1003', 'bachelors', 'all', '60601', 41.9, -87.6),
            ('nursing', '51.3801', 'bachelors', 'none', '21201', 39.29, -76.62),
            ('masters', '11.0701', 'masters', 'none', '21201', 39.29, -76.62),
            ('unknown', '11.0701', 'bachelors', 'unknown', '21201', 39.29, -76.62),
            ('distant', '11.0701', 'bachelors', 'none', '90001', 34, -118),
        ]
        for uid, cip, award, online, zipcode, lat, lon in data:
            self.db.execute('INSERT INTO institutions VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                            (uid, uid, '1 Campus Way', 'City', 'MD', zipcode, '5555550100',
                             'https://example.edu', 'https://example.edu/admissions', lat, lon, 1, 'fixture', 2))
            self.db.execute('INSERT INTO offered_programs VALUES (?,?,?,?,?,?,?,?)',
                            (uid, cip, award, award, 1, online, 'fixture', 2))
        self.matcher = SimpleNamespace(db=self.catalog, profile={})
        self.listing = {'hard_requirements': [{'kind': 'minimum_degree', 'value': 'bachelors'}]}

    def tearDown(self):
        self.db.close()
        self.catalog.close()

    def query(self, listing=None, zipcode='21201', soc='15-1252.00'):
        return select_programs(self.db, self.matcher, zipcode, soc, self.listing if listing is None else listing)

    def test_subject_filter_precedes_location_and_returns_two_and_three(self):
        result = self.query()
        self.assertEqual([p['unitid'] for p in result['in_person']], ['campus1', 'campus2'])
        self.assertEqual(len(result['online']), 3)
        self.assertEqual({p['cip_code'] for p in result['online']}, {'11.0701', '11.1003'})
        self.assertTrue(all(p['award_level'] == 'bachelors' for p in result['in_person'] + result['online']))
        self.assertNotIn('nursing', {p['unitid'] for p in result['in_person']})

    def test_explicit_subject_is_intersected_with_job_crosswalk(self):
        field = {'kind': 'degree_field', 'values': ['Computer Science']}
        result = self.query({'hard_requirements': self.listing['hard_requirements'] + [field]})
        self.assertEqual(result['subject_codes'], ['11.0701'])
        self.assertEqual(len(result['online']), 2, 'do not fill the third slot with another subject')
        unrelated = self.query({'hard_requirements': self.listing['hard_requirements'] + [
            {'kind': 'degree_field', 'values': ['nursing']}]})
        self.assertEqual(unrelated['status'], 'no_subject_match')
        self.assertFalse(unrelated['online'] or unrelated['in_person'])

    def test_exact_cip_and_aliases_and_unresolved_fields(self):
        for field in [{'cip_codes': ['11.1003']}, {'values': ['cybersecurity']}]:
            result = self.query({'hard_requirements': self.listing['hard_requirements'] + [{'kind': 'degree_field', **field}]})
            self.assertEqual(result['subject_codes'], ['11.1003'])
        unresolved = self.query({'hard_requirements': [{'kind': 'degree_field', 'values': ['technology related subjects']} ]})
        self.assertEqual(unresolved['status'], 'no_subject_match')

    def test_multiple_field_requirements_are_not_combined_as_alternatives(self):
        result = self.query({'hard_requirements': [
            {'kind': 'degree_field', 'values': ['Computer Science']},
            {'kind': 'degree_field', 'cip_codes': ['11.1003']}]})
        self.assertEqual(result['status'], 'no_subject_match')

    def test_held_degree_in_wrong_subject_does_not_close_gap(self):
        self.matcher.profile = {'education': {'level': 'masters', 'field': 'nursing'}}
        self.assertEqual(self.query()['status'], 'available')
        self.matcher.profile = {'education': {'level': 'masters', 'field': 'Computer Science'}}
        self.assertEqual(self.query()['status'], 'already_reported')

    def test_delivery_flags_are_not_inferred_from_institution(self):
        result = self.query()
        self.assertTrue(all(p['online_status'] == 'none' for p in result['in_person']))
        self.assertTrue(all(p['online_status'] in ('all', 'some') for p in result['online']))
        self.assertFalse(any(p['unitid'] == 'unknown' for p in result['in_person'] + result['online']))

    def test_unknown_zip_does_not_return_nationwide_campus_programs(self):
        result = self.query(zipcode='00000')
        self.assertFalse(result['in_person'])
        self.assertEqual(len(result['online']), 3)

    def test_unknown_occupation_has_no_fuzzy_subject_fallback(self):
        result = self.query(soc='99-9999.00')
        self.assertEqual(result['status'], 'no_subject_match')
        self.assertFalse(result['online'] or result['in_person'])

    def test_onet_rl_scale_supplies_labeled_guidance_without_posting_degree(self):
        result = self.query(listing={})
        self.assertTrue(result['in_person'])
        self.assertIn('Bachelor', result['basis'])
        self.assertIn('not this employer', result['basis'])

    def test_high_school_posting_is_not_promoted_to_a_degree(self):
        result = self.query({'hard_requirements': [{'kind': 'minimum_degree', 'value': 'high_school'}]})
        self.assertEqual(result['status'], 'no_degree_target')

    def test_cip_only_requirement_validation_and_profile_check(self):
        requirement = {'kind': 'degree_field', 'cip_codes': ['11.0701'], 'source_reference': 'Test posting'}
        validate_requirements(self.catalog, {'15-1252.00': [requirement]})
        listing = {'listing_id': 'test', 'title': 'Software Developer', 'soc_code': '15-1252.00',
                   'source_reference': 'Test posting', 'hard_requirements': [requirement], 'graded_criteria': []}
        held = CareerMatcher(self.catalog, {'education': {'level': 'bachelors', 'cip_code': '11.0701'}})
        self.assertEqual(held.compare_listing(listing)['qualification_status'], 'met')
        unassessed = CareerMatcher(self.catalog, {'education': {'level': 'bachelors', 'field': 'Computer Science'}})
        self.assertEqual(unassessed.compare_listing(listing)['qualification_status'], 'unknown')
        with self.assertRaises(ValueError):
            validate_requirements(self.catalog, {'15-1252.00': [{**requirement, 'cip_codes': ['11']} ]})

    def test_missing_database_and_identifier_cleaning(self):
        with tempfile.TemporaryDirectory() as root:
            result = recommend_programs(self.matcher, '21201', '15-1252.00', database=Path(root) / 'absent.sqlite3')
            self.assertEqual(result['status'], 'database_unavailable')
        self.assertEqual(clean_cip('="01.0000"'), '01.0000')
        self.assertEqual(coordinates('nan', '-76'), (None, None))

    def test_education_sources_are_excluded_from_onet_workbook_discovery(self):
        self.assertFalse(any('sources/education/' in p.relative_to(ROOT).as_posix() for p in discover(ROOT)))
