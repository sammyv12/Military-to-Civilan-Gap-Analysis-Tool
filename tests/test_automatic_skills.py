"""Exercise MOS skill attachment against the actual catalog when available."""
from collections import Counter
from pathlib import Path
import unittest

from src import catalog
from src.skill_picker import automatic_skills

DATABASE = Path(__file__).resolve().parents[1] / 'storage/matching.sqlite3'


class AutomaticSkillsTests(unittest.TestCase):
    def test_requires_mos_and_a_valid_rank_if_given(self):
        for code, grade in ((None, 'E5'), ('', None), ('test', 'X9')):
            with self.assertRaises(ValueError):
                automatic_skills(None, code, grade)

    def catalog(self):
        if not DATABASE.exists():
            self.skipTest('Built military catalog is unavailable')
        return catalog.connect(DATABASE)

    def test_description_skills_are_all_attached_with_or_without_rank(self):
        with self.catalog() as db:
            for grade in ('E5', None, 'unknown'):
                result = automatic_skills(db, 'A:enlisted:25B', grade)
                options = result['options']
                self.assertEqual(result['source'], 'description')
                self.assertEqual(set(Counter(item['family'] for item in options)),
                                 {'leadership', 'technical', 'communication', 'problem_solving',
                                  'activities', 'knowledge', 'tools'})
                self.assertEqual(len(options), len({item['id'] for item in options}))
                self.assertTrue(all(item['relevance'] > 0 and item['reason'] for item in options))
            direct = [item for item in automatic_skills(db, 'A:enlisted:25B', 'E5')['options'] if item['relevance'] >= 8]
            self.assertTrue(direct)
            self.assertTrue(any(item['reason'] == 'Linked to your MOS and pay grade' for item in direct))

    def test_crosswalk_skills_are_ranked_by_importance_not_alphabet(self):
        with self.catalog() as db:
            result = automatic_skills(db, 'N:officer:250', None)  # Judge Advocate General Corps
            labels = {item['label'] for item in result['options']}
            self.assertEqual(result['source'], 'crosswalk')
            self.assertIn('Law and Government', labels)
            self.assertNotIn('Equipment Maintenance', labels)

    def test_code_without_mappings_borrows_from_same_title(self):
        with self.catalog() as db:
            # Space Force inherits this identifier from the Air Force without its own description.
            result = automatic_skills(db, 'H:enlisted:8L100', None)
            self.assertEqual(result['source'], 'same_title')
            self.assertEqual(result['donor']['military_code_id'], 'F:enlisted:8L100')
            self.assertTrue(result['options'])
            self.assertTrue(all('same job title' in item['reason'] for item in result['options']))

    def test_responsibility_adds_marked_skill_level_skills(self):
        with self.catalog() as db:
            # 1C171 is now a skill level of the single 1C1X1 Air Traffic Control MOS.
            base = automatic_skills(db, 'F:enlisted:1C171', None, 'mos')
            senior = automatic_skills(db, 'F:enlisted:1C171', None, 'mos', 'senior')
            self.assertFalse([item for item in base['options'] if item.get('skill_level')])
            added = {item['label']: item['skill_level'] for item in senior['options'] if item.get('skill_level')}
            self.assertEqual(added.get('Coordinating the Work and Activities of Others'), 'Craftsman (7-level)')
            self.assertTrue(all(item['reason'].startswith('Added for your responsibility')
                                for item in senior['options'] if item.get('skill_level')))
            # A pay grade alone never claims a responsibility.
            self.assertFalse([item for item in automatic_skills(db, 'A:enlisted:25B', 'E5')['options']
                              if 'responsibility' in item['reason']])

    def test_merged_navy_code_uses_the_kept_code(self):
        with self.catalog() as db:
            # Designator P:250 and billet code N:250 are the same JAG Corps job.
            result = automatic_skills(db, 'P:officer:250', None)
            self.assertEqual(result['source'], 'crosswalk')
            self.assertIn('Law and Government', {item['label'] for item in result['options']})


class ResearchedBaselineTests(unittest.TestCase):
    def test_every_researched_entry_is_sourced_and_has_three_skills(self):
        from src.researched_code_skills_data import ENTRIES
        for entry in ENTRIES:
            self.assertGreaterEqual(len(set(entry['skills'])), 3, entry['codes'])
            self.assertTrue(entry['sources'] and all(url.startswith('https://') for url in entry['sources']))
            self.assertIn(entry['basis'], ('official_text', 'official_web', 'program_context'))
            self.assertTrue(entry['evidence'].strip())

    def test_thin_code_gets_researched_skills(self):
        if not DATABASE.exists():
            self.skipTest('Built military catalog is unavailable')
        with catalog.connect(DATABASE) as db:
            if not db.execute("SELECT 1 FROM sqlite_master WHERE name='military_researched_features'").fetchone():
                self.skipTest('Researched baselines not loaded')
            result = automatic_skills(db, 'N:enlisted:L50B', None)  # EMT (Paramedic) NEC
            self.assertEqual(result['source'], 'researched')
            self.assertGreaterEqual(len(result['options']), 3)
            self.assertTrue(all(item['source_url'] for item in result['options']))
            # Status codes such as Patient stay empty rather than receive invented skills.
            self.assertEqual(automatic_skills(db, 'F:enlisted:9P000', None)['options'], [])
