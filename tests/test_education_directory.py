import unittest

from src.build_catalog import DEFAULT_DATABASE
from src.education_directory import search_directory


class DirectoryTests(unittest.TestCase):
    def search(self, **query):
        return search_directory(DEFAULT_DATABASE, query)

    def test_nationwide_search_and_stable_ten_per_page(self):
        first = self.search()
        second = self.search(page='2')
        self.assertEqual(len(first['options']), 10)
        self.assertEqual(len(second['options']), 10)
        self.assertGreater(first['total'], 267408)
        self.assertFalse(first['has_previous'])
        self.assertTrue(first['has_next'])
        self.assertFalse({r['id'] for r in first['options']} & {r['id'] for r in second['options']})
        self.assertEqual(first['options'], self.search()['options'])

    def test_school_name_degree_and_subject_filters(self):
        result = self.search(school='Loyola', degree='bachelors', q='Computer Science', type='degree')
        self.assertGreater(result['total'], 0)
        for row in result['options']:
            self.assertIn('loyola', row['school'].lower())
            self.assertEqual(row['award_level'], 'bachelors')
            self.assertEqual(row['kind'], 'degree')

    def test_exact_and_regional_zip_filters(self):
        for scope, length in [('exact', 5), ('region', 3)]:
            result = self.search(zip='21201', zip_scope=scope)
            self.assertGreater(result['total'], 0)
            self.assertTrue(all(row['postal_code'][:length] == '21201'[:length] for row in result['options']))
        self.assertEqual(self.search(zip='00000')['total'], 0)

    def test_professional_certifications_are_searchable_nationwide(self):
        result = self.search(type='professional_certification', q='Security+')
        self.assertGreater(result['total'], 0)
        self.assertTrue(all(row['kind'] == 'professional_certification' for row in result['options']))
        self.assertEqual(self.search(type='professional_certification', zip='21201')['total'], 0)

    def test_academic_certificates_and_delivery(self):
        result = self.search(type='academic_certificate', delivery='online')
        self.assertGreater(result['total'], 0)
        self.assertTrue(all(row['kind'] == 'academic_certificate' and row['online_status'] in ('all', 'some') for row in result['options']))
        campus = self.search(delivery='onsite', school_type='degree_granting')
        self.assertTrue(all(row['online_status'] == 'none' and row['degree_granting'] == 1 for row in campus['options']))

    def test_optional_job_subject_filter_does_not_limit_full_directory(self):
        all_programs = self.search(type='degree')
        job = self.search(type='degree', soc='15-1252.00')
        self.assertGreater(all_programs['total'], job['total'])
        self.assertEqual(job['occupation'], 'Software Developers')
        self.assertTrue(all(row['cip_code'] for row in job['options']))
        self.assertEqual(self.search(type='professional_certification', soc='15-1252.00')['total'], 0)

    def test_validation_literal_search_and_out_of_range_pages(self):
        for query in [dict(page='0'), dict(page='x'), dict(type='unknown'), dict(degree='phd'),
                      dict(delivery='hybrid'), dict(zip='abc'), dict(zip_scope='nearest'), dict(soc='bad')]:
            with self.assertRaises(ValueError):
                self.search(**query)
        self.assertEqual(self.search(school='unlikely_school_%_name')['total'], 0)
        final = self.search(school='Loyola', degree='bachelors', q='Computer Science', page='99999')
        self.assertEqual(final['page'], final['pages'])
        self.assertFalse(final['has_next'])
