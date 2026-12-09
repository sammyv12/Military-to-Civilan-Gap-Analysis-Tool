"""Check discovery, sparse evidence, and target qualification behavior."""

import sqlite3
from pathlib import Path
import unittest

from src.career_matching import CareerMatcher

ROOT=Path(__file__).resolve().parents[1]


class CareerMatchingTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.db.row_factory=sqlite3.Row
        self.db.executescript((ROOT/'src/catalog_schema.sql').read_text(encoding='utf-8'))
        self.db.execute("INSERT INTO source_files VALUES (1,'fixture.xlsx','hash',0,NULL)")
        self.db.execute("INSERT INTO source_sheets VALUES (1,1,'fixture','fixture','{}',1,0)")
        for soc,title in [('A','Technical'),('B','Alternative'),('C','No source profile')]:
            self.db.execute('INSERT INTO occupations VALUES (?,?,?,1,1)',(soc,title,title))
        self.db.executemany('INSERT INTO scales VALUES (?,?,?,?)',[('IM','Importance',1,5),('LV','Level',0,7),('OI','Interest',1,7)])
        for category in ['transferable_skills','knowledge','work_activities','software','certifications','career_interests','work_context','abilities']:
            self.db.execute('INSERT INTO categories VALUES (?,?,?)',(category,category,category))
        for fid,category in [('skill','transferable_skills'),('other','transferable_skills'),('suppressed','transferable_skills'),
                             ('know','knowledge'),('activity','work_activities'),('tool','software'),('cert','certifications'),
                             ('interest','career_interests'),('context','work_context'),('ability','abilities')]:
            self.db.execute('INSERT INTO elements VALUES (?,?,NULL,NULL)',(fid,fid))
            self.db.execute('INSERT INTO features VALUES (?,?,?,?,NULL,?,1,1)',(fid,category,fid,fid,fid))
        self.db.execute("INSERT INTO elements VALUES ('detail','Detailed activity',NULL,'activity')")
        values=[('A','skill','IM',5),('A','skill','LV',4),('A','other','IM',3),('A','other','LV',6),
                ('A','know','IM',5),('A','activity','IM',3),('A','interest','OI',7),
                ('B','skill','IM',3),('B','skill','LV',2),('B','other','IM',5),('B','other','LV',5),
                ('B','know','IM',1),('B','activity','IM',5),('B','interest','OI',1),('A','suppressed','IM',5)]
        for index,(soc,fid,scale,value) in enumerate(values,1):
            self.db.execute('INSERT INTO occupation_ratings(soc_code,feature_id,scale_id,value,sheet_id,row_number,recommend_suppress) VALUES (?,?,?,?,1,?,?)',
                            (soc,fid,scale,value,index,'Y' if fid=='suppressed' else 'N'))
        self.db.execute("INSERT INTO occupation_features VALUES ('A','tool','software',NULL,1,50)")

    def tearDown(self):
        self.db.close()

    def matcher(self,selections=None,**kwargs):
        return CareerMatcher(self.db,{'selections':selections or []},**kwargs)

    def test_custom_role_section_search_stays_in_its_category(self):
        from src.skill_picker import search_skills
        self.db.executemany("INSERT INTO elements VALUES (?,?,NULL,NULL)", [('2.B.5.d','Personnel management'),('2.B.3.j','Equipment maintenance')])
        self.db.execute("UPDATE features SET label='Equipment leadership', search_text='equipment leadership', element_id='2.B.5.d' WHERE feature_id='skill'")
        self.db.execute("UPDATE features SET label='Equipment maintenance', search_text='equipment maintenance', element_id='2.B.3.j' WHERE feature_id='other'")
        section=search_skills(self.db,'Equipment','leadership',strict_family=True)
        self.assertEqual([r['id'] for r in section['options']],['skill'])
        global_search=search_skills(self.db,'Equipment','leadership')
        self.assertEqual({r['id'] for r in global_search['options']},{'skill','other'})
        technical=search_skills(self.db,'Equipment','technical',strict_family=True)
        self.assertEqual([r['id'] for r in technical['options']],['other'])

    def test_component_weights_and_source_scale_normalization(self):
        m=self.matcher(['skill','know'])
        self.assertEqual(m.compare('A')['relevance_score'],100)
        self.assertEqual(m.compare('B')['relevance_score'],30)
        self.assertEqual(m.compare('A')['groups']['skills']['effective_weight_pct'],60)
        self.assertEqual(m.compare('A')['features'][0]['source_reference']['scale_id'],'IM')

    def test_duplicate_selection_cannot_increase_score(self):
        self.assertEqual(self.matcher(['skill','know']).compare('B')['relevance_score'],
                         self.matcher(['skill','skill','know']).compare('B')['relevance_score'])
        with self.assertRaises(ValueError):
            self.matcher(['skill',{'feature_id':'skill','status':'not_held'}])

    def test_missing_evidence_is_not_a_confirmed_gap(self):
        r=self.matcher(['skill']).compare('A')
        self.assertEqual(r['relevance_score'],100)
        self.assertLess(r['assessment']['assessed_importance_coverage_pct'],50)
        self.assertEqual(r['assessment']['confirmed_or_reported_gaps'],[])
        self.assertIn('other',{x['feature_id'] for x in r['assessment']['important_unassessed_features']})

    def test_missing_job_skills_includes_all_supported_categories_and_excludes_held(self):
        rows = self.matcher(['skill']).missing_job_skills('A')
        ids = {row['feature_id'] for row in rows}
        self.assertEqual(ids, {'other', 'know', 'activity', 'tool'})
        self.assertTrue(all(row['category_id'] for row in rows))
        # An explicit absence or unknown can be corrected by a user's confirmation.
        rows = self.matcher([{'feature_id':'skill','status':'not_held'}]).missing_job_skills('A')
        self.assertIn('skill', {row['feature_id'] for row in rows})
        self.assertNotIn('know', {row['feature_id'] for row in self.matcher().missing_job_skills('B')})
        with self.assertRaises(ValueError):
            self.matcher().missing_job_skills('missing')

    def test_missing_job_skills_is_not_limited_to_top_twenty(self):
        for i in range(30):
            fid = f'additional-{i}'
            self.db.execute("INSERT INTO features VALUES (?,'transferable_skills',?,?,NULL,NULL,1,1)",
                            (fid, fid, fid))
            self.db.execute("INSERT INTO occupation_ratings(soc_code,feature_id,scale_id,value,sheet_id,row_number) VALUES ('A',?,'IM',4,1,?)",
                            (fid, 100+i))
        rows = self.matcher().missing_job_skills('A')
        self.assertEqual(len(rows), 35)
        self.assertEqual(len({r['feature_id'] for r in rows}), len(rows))

    def test_suggestions_cannot_become_possessed_skills(self):
        for status in ['suggested','unknown','rejected']:
            r=self.matcher([{'feature_id':'skill','status':status}]).compare('A')
            self.assertIsNone(r['relevance_score'])
            self.assertEqual(r['assessment']['assessed_importance_coverage_pct'],0)

    def test_explicit_absence_is_separate_from_unknown(self):
        r=self.matcher(['skill',{'feature_id':'other','status':'not_held'}]).compare('A')
        self.assertEqual(r['assessment']['confirmed_or_reported_gaps'][0]['reason'],'explicitly_not_held')
        self.assertEqual(r['assessment']['assessed_importance_coverage_pct'],50)
        self.assertAlmostEqual(r['assessment']['alignment_among_assessed_pct'],66.6667,places=4)

    def test_proficiency_uses_explicit_compatible_scale_and_is_capped(self):
        m=self.matcher([{'feature_id':'skill','level':2,'scale_id':'LV'}])
        self.assertEqual(m.compare('A')['relevance_score'],50)
        self.assertEqual(m.compare('B')['relevance_score'],50)
        self.assertEqual(m.compare('A')['assessment']['confirmed_or_reported_gaps'][0]['reason'],'reported_level_below_target')
        with self.assertRaises(ValueError):
            self.matcher([{'feature_id':'skill','level':4,'scale_id':'IM'}])

    def test_suppression_and_unknown_source_association_do_not_fabricate_links(self):
        r=self.matcher(['suppressed']).compare('A')
        self.assertEqual(r['relevance_score'],0)
        self.assertIsNone(r['features'][0]['source_reference'])
        self.assertNotIn('suppressed',{x['feature_id'] for x in r['assessment']['important_unassessed_features']})

    def test_software_uses_published_association(self):
        self.assertEqual(self.matcher(['tool']).compare('A')['relevance_score'],100)
        self.assertEqual(self.matcher(['tool']).compare('B')['relevance_score'],0)

    def test_general_activity_with_children_is_a_measured_domain(self):
        r=self.matcher(['activity']).compare('A')
        self.assertEqual(r['relevance_score'],50)
        self.assertIn('activities',r['groups'])
        self.assertEqual(r['assessment']['assessed_importance_coverage_pct'],16.6667)

    def test_discovery_and_selected_target_use_same_score(self):
        m=self.matcher(['skill','know'])
        ranked=m.rank(1)
        self.assertTrue(ranked['has_more'])
        self.assertEqual(ranked['results'][0]['score'],m.compare(ranked['results'][0]['soc_code'])['score'])
        self.assertEqual(m.rank(1,1)['results'][0]['soc_code'],'B')
        self.assertEqual(m.compare('C')['relevance_score'],0)

    def test_coverage_is_blended_into_score_and_matches_assessment(self):
        m=self.matcher(['skill','know'])
        r=m.compare('A')
        self.assertAlmostEqual(r['coverage_pct'],r['assessment']['documented_support_pct'],places=4)
        self.assertAlmostEqual(r['score'],0.5*r['relevance_score']+0.5*r['coverage_pct'],places=3)
        self.assertEqual(self.matcher(['skill','know'],coverage_share=0).compare('A')['score'],r['relevance_score'])
        with self.assertRaises(ValueError):
            self.matcher(['skill'],coverage_share=1.5)

    def test_broad_coverage_outranks_narrow_relevance(self):
        # A: both held items are top-importance, but A also rates ten other important skills.
        # D: the held items are less important but are everything D rates.
        for i in range(10):
            fid=f'wide-{i}'
            self.db.execute("INSERT INTO features VALUES (?,'transferable_skills',?,?,NULL,NULL,1,1)",(fid,fid,fid))
            self.db.execute("INSERT INTO occupation_ratings(soc_code,feature_id,scale_id,value,sheet_id,row_number) VALUES ('A',?,'IM',5,1,?)",(fid,200+i))
        self.db.execute("INSERT INTO occupations VALUES ('D','Narrow profile','Narrow profile',1,1)")
        self.db.executemany("INSERT INTO occupation_ratings(soc_code,feature_id,scale_id,value,sheet_id,row_number) VALUES ('D',?,'IM',4,1,?)",
                            [('skill',300),('know',301)])
        m=self.matcher(['skill','know'])
        a,d=m.compare('A'),m.compare('D')
        self.assertGreater(a['relevance_score'],d['relevance_score'])
        self.assertGreater(d['coverage_pct'],a['coverage_pct'])
        self.assertEqual(m.rank(1)['results'][0]['soc_code'],'D')
        self.assertEqual(self.matcher(['skill','know'],coverage_share=0).rank(1)['results'][0]['soc_code'],'A')

    def test_occupation_without_rated_profile_gets_no_coverage_credit(self):
        r=self.matcher(['tool']).compare('A')
        self.assertEqual(r['relevance_score'],100)
        self.assertEqual(r['coverage_pct'],0)
        self.assertEqual(r['score'],50)
        self.assertIsNone(self.matcher(['skill']).compare('C')['coverage_pct'])

    def test_education_does_not_get_a_bonus_without_target_criteria(self):
        m=CareerMatcher(self.db,{'selections':['skill'],'education':{'level':'bachelors','field':'history'}})
        self.assertEqual(m.compare('A')['education_status'],'unassessed')
        self.assertNotIn('education',m.compare('A')['groups'])
        self.assertEqual(m.compare('A')['qualification_status'],'not_assessed')

    def test_related_degree_and_unknown_degree_have_distinct_outcomes(self):
        requirements={'A':[{'kind':'minimum_degree','value':'bachelors','source_reference':'Target job specification'},
                           {'kind':'degree_field','values':['computer science'],'required':False,'source_reference':'Target preferred fields'}]}
        related=CareerMatcher(self.db,{'selections':['skill'],'education':{'level':'bachelors','field':'Computer Science'}},requirements=requirements).compare('A')
        unrelated=CareerMatcher(self.db,{'selections':['skill'],'education':{'level':'bachelors','field':'history'}},requirements=requirements).compare('A')
        none=CareerMatcher(self.db,{'selections':['skill'],'education':{'level':'none'}},requirements=requirements).compare('A')
        unknown=self.matcher(['skill'],requirements=requirements).compare('A')
        self.assertEqual([r['relevance_score'] for r in (related,unrelated,none,unknown)],[100]*4)
        self.assertEqual(related['qualification_checks'][1]['status'],'met')
        self.assertEqual(unrelated['qualification_checks'][1]['status'],'not_met')
        self.assertEqual(none['qualification_checks'][0]['status'],'not_met')
        self.assertEqual(none['qualification_status'],'not_met')
        self.assertEqual(unknown['qualification_status'],'unknown')
        self.assertNotIn('education',unknown['groups'])

    def test_high_relevance_cannot_erase_required_credential_flag(self):
        req={'A':[{'kind':'certification','feature_id':'cert','source_reference':'Published target license criteria'}]}
        r=self.matcher(['skill',{'feature_id':'cert','status':'not_held'}],requirements=req).compare('A')
        self.assertEqual(r['relevance_score'],100)
        self.assertEqual(r['qualification_status'],'not_met')
        self.assertEqual(self.matcher(['skill'],requirements=req).compare('A')['qualification_status'],'unknown')

    def test_years_of_service_are_not_automatically_related_experience(self):
        req={'B':[{'kind':'related_experience_years','value':3,'source_reference':'Target experience criteria'}]}
        m=CareerMatcher(self.db,{'selections':['skill'],'related_experience_years_by_soc':{'A':10}},requirements=req)
        self.assertEqual(m.compare('B')['qualification_status'],'unknown')

    def add_experience_fixture(self):
        """A needs 4 years (median RW category 8); 11-1011.00 is a top executive needing 10."""
        self.db.execute("INSERT INTO occupations VALUES ('11-1011.00','Chief Executives','Chief Executives',1,1)")
        self.db.execute("INSERT INTO occupations VALUES ('D','No experience ratings','No experience ratings',1,1)")
        self.db.execute("INSERT INTO scales VALUES ('RW','Related work experience',1,11)")
        self.db.execute("INSERT INTO elements VALUES ('3.A.1','Related Work Experience',NULL,NULL)")
        self.db.execute("INSERT INTO categories VALUES ('job_zones','job_zones','job_zones')")
        self.db.execute("INSERT INTO categories VALUES ('training_experience','training_experience','training_experience')")
        self.db.execute("INSERT INTO features VALUES ('element:3.A.1','training_experience','Related Work Experience','related work experience',NULL,'3.A.1',1,1)")
        for zone in ('job_zone:3',):
            self.db.execute('INSERT INTO features VALUES (?,?,?,?,NULL,NULL,1,1)',(zone,'job_zones',zone,zone))
        rows=[('A','7',20),('A','8',40),('A','9',40),('11-1011.00','9',30),('11-1011.00','11',70)]
        for index,(soc,category,value) in enumerate(rows,100):
            self.db.execute("INSERT INTO occupation_ratings(soc_code,feature_id,scale_id,category_code,value,sheet_id,row_number) "
                            "VALUES (?,'element:3.A.1','RW',?,?,1,?)",(soc,category,value,index))
        self.db.execute("INSERT INTO occupation_ratings(soc_code,feature_id,scale_id,value,sheet_id,row_number) VALUES ('11-1011.00','skill','IM',5,1,200)")
        self.db.execute("INSERT INTO occupation_ratings(soc_code,feature_id,scale_id,value,sheet_id,row_number) VALUES ('D','skill','IM',5,1,201)")
        for soc,row in (('A',300),('D',301)):
            self.db.execute("INSERT INTO occupation_features VALUES (?,'job_zone:3','job_zone',NULL,1,?)",(soc,row))

    def experienced(self,jobs,**kwargs):
        return CareerMatcher(self.db,{'selections':['skill'],'work_experience':jobs},**kwargs)

    def test_experience_is_unassessed_without_years(self):
        self.add_experience_fixture()
        r=self.matcher(['skill']).compare('A')
        self.assertEqual(r['experience']['status'],'unassessed')
        self.assertEqual(r['experience']['typical_years'],4)
        self.assertEqual(r['score'],r['skill_score'])
        blank=self.experienced([{'years':None,'responsibility':'lead'}]).compare('A')
        self.assertEqual(blank['experience']['status'],'unassessed')

    def test_years_below_typical_experience_reduce_the_score(self):
        self.add_experience_fixture()
        short=self.experienced([{'years':2,'responsibility':'mid'}]).compare('A')
        self.assertEqual(short['experience']['fit'],0.5)
        self.assertEqual(short['experience']['multiplier'],0.75)
        self.assertEqual(short['experience']['status'],'below_typical')
        self.assertAlmostEqual(short['score'],short['skill_score']*0.75,places=3)
        enough=self.experienced([{'years':3,'responsibility':'junior'},{'years':1.5,'responsibility':'mid'}]).compare('A')
        self.assertEqual(enough['experience']['status'],'met')
        self.assertEqual(enough['experience']['total_years'],4.5)
        self.assertEqual(enough['score'],enough['skill_score'])

    def test_executive_roles_count_lower_level_years_at_half_credit(self):
        self.add_experience_fixture()
        lead=self.experienced([{'years':4,'responsibility':'junior'},{'years':5,'responsibility':'lead'}]).compare('11-1011.00')
        self.assertEqual(lead['experience']['responsibility_level'],'executive')
        self.assertEqual(lead['experience']['typical_years'],10)
        self.assertEqual(lead['experience']['qualifying_years'],4.5)
        self.assertEqual(lead['experience']['multiplier'],0.725)
        executive=self.experienced([{'years':10,'responsibility':'executive'}]).compare('11-1011.00')
        self.assertEqual(executive['experience']['status'],'met')
        # The same years fully qualify for a career without a leadership level.
        self.assertEqual(self.experienced([{'years':4,'responsibility':'junior'}]).compare('A')['experience']['fit'],1)

    def test_experience_moves_an_executive_below_a_better_fitting_career(self):
        self.add_experience_fixture()
        jobs=[{'years':4,'responsibility':'junior'},{'years':5,'responsibility':'lead'}]
        without=[r['soc_code'] for r in self.matcher(['skill']).rank(5)['results']]
        self.assertEqual(without[0],'11-1011.00')
        ranked=[r['soc_code'] for r in self.experienced(jobs).rank(5)['results']]
        self.assertEqual(ranked[0],'D')  # same skill score, but no executive-level years needed
        self.assertLess(ranked.index('D'),ranked.index('11-1011.00'))
        unadjusted=[r['soc_code'] for r in self.experienced(jobs,experience_share=0).rank(5)['results']]
        self.assertEqual(unadjusted,without)

    def test_target_specific_related_years_replace_the_work_history_estimate(self):
        self.add_experience_fixture()
        profile={'selections':['skill'],'work_experience':[{'years':20,'responsibility':'executive'}],
                 'related_experience_years_by_soc':{'11-1011.00':2}}
        r=CareerMatcher(self.db,profile).compare('11-1011.00')
        self.assertEqual(r['experience']['qualifying_basis'],'user_report_for_target')
        self.assertEqual(r['experience']['fit'],0.2)

    def test_occupations_without_ratings_use_their_job_zone_median(self):
        self.add_experience_fixture()
        r=self.experienced([{'years':1,'responsibility':'mid'}]).compare('D')
        self.assertEqual(r['experience']['typical_years'],4)
        self.assertEqual(r['experience']['typical_years_basis'],'job_zone_median')
        self.assertEqual(self.matcher(['skill']).compare('B')['experience']['typical_years'],None)

    def test_invalid_work_experience_is_rejected(self):
        for work in ['5',[5],[{'years':-1}],[{'years':float('nan')}],[{'years':3,'responsibility':'boss'}],[{'years':True}]]:
            with self.assertRaises(ValueError):
                CareerMatcher(self.db,{'selections':['skill'],'work_experience':work})

    def test_invalid_numeric_values_sources_and_unknown_ids_are_rejected(self):
        for profile in [{'selections':['missing']},{'selections':[{'feature_id':'skill','level':float('nan'),'scale_id':'LV'}]},
                        {'selections':[{'feature_id':'skill','priority':True}]}]:
            with self.assertRaises(ValueError):CareerMatcher(self.db,profile)
        with self.assertRaises(ValueError):self.matcher(['skill'],weights={'skills':float('inf')})
        with self.assertRaises(ValueError):self.matcher(['skill'],requirements={'A':[{'kind':'minimum_degree','value':'bachelors'}]})
        with self.assertRaises(ValueError):self.matcher(['skill'],weights={'unsupported':10})
        with self.assertRaises(ValueError):self.matcher(['skill']).compare('unknown')

    def test_unmodeled_categories_are_visible_and_read_only(self):
        changes=self.db.total_changes
        r=self.matcher(['context','skill']).compare('A')
        self.assertIn('context',r['unscored_selections'])
        self.assertEqual(changes,self.db.total_changes)

    def listing(self):
        return {'listing_id':'posting-1','title':'Technical vacancy','soc_code':'A',
                'source_reference':'Synthetic posting',
                'hard_requirements':[{'kind':'certification','feature_id':'cert',
                                      'source_reference':'Synthetic posting: mandatory credential'}],
                'graded_criteria':[
                    {'criterion_id':'skill','listing_text':'Advanced technical skill','kind':'proficiency',
                     'feature_id':'skill','target_level':4,'weight':60},
                    {'criterion_id':'years','listing_text':'Preferred related experience','kind':'experience_years',
                     'target_years':4,'weight':20},
                    {'criterion_id':'planning','listing_text':'Plan independent projects','kind':'rubric',
                     'anchors':['No experience','Assisted a planner','Planned independently'],'weight':20}]}

    def test_listing_grade_is_partial_and_hard_credential_does_not_change_it(self):
        profile={'selections':[{'feature_id':'skill','level':2,'scale_id':'LV'},
                               {'feature_id':'cert','status':'not_held'}],
                 'listing_assessments':{'posting-1':{'years':3,'planning':1}}}
        result=CareerMatcher(self.db,profile).compare_listing(self.listing())
        self.assertEqual(result['qualification_status'],'not_met')
        self.assertEqual(result['score'],55)
        self.assertEqual(result['assessed_weight_pct'],100)
        self.assertEqual([row['status'] for row in result['graded_criteria']],['partially_met']*3)
        profile['selections'][1]['status']='self_reported'
        qualified=CareerMatcher(self.db,profile).compare_listing(self.listing())
        self.assertEqual(qualified['qualification_status'],'met')
        self.assertEqual(result['score'],qualified['score'])

    def test_listing_unknown_is_not_failure_or_full_credit(self):
        profile={'selections':['skill'],'listing_assessments':{'posting-1':{'planning':2}}}
        result=CareerMatcher(self.db,profile).compare_listing(self.listing())
        self.assertEqual(result['qualification_status'],'unknown')
        self.assertEqual(result['graded_criteria'][0]['status'],'unknown')
        self.assertEqual(result['score'],100)
        self.assertEqual(result['assessed_weight_pct'],20)
        self.assertEqual(result['documented_points_out_of_100'],20)
        self.assertIsNone(self.matcher(['skill']).compare_listing(self.listing())['score'])

    def test_listing_rubric_is_specific_to_posting_not_occupation_average(self):
        profile={'selections':[{'feature_id':'skill','level':2,'scale_id':'LV'}],
                 'listing_assessments':{'posting-1':{'years':3}}}
        first=self.listing()
        second=self.listing()
        second['listing_id']='posting-2'
        second['graded_criteria'][0]['target_level']=2
        matcher=CareerMatcher(self.db,profile)
        a=matcher.compare_listing(first)
        b=matcher.compare_listing(second)
        self.assertEqual(a['graded_criteria'][0]['fit_pct'],50)
        self.assertEqual(b['graded_criteria'][0]['fit_pct'],100)
        self.assertEqual(b['graded_criteria'][1]['status'],'unknown')

    def test_listing_checks_only_and_validation(self):
        listing=self.listing()
        listing['graded_criteria']=[]
        result=self.matcher(['skill']).compare_listing(listing)
        self.assertIsNone(result['score'])
        self.assertIsNone(result['assessed_weight_pct'])
        listing=self.listing()
        listing['graded_criteria'].append(listing['graded_criteria'][0])
        with self.assertRaises(ValueError):
            self.matcher(['skill']).compare_listing(listing)


if __name__=='__main__':
    unittest.main()
