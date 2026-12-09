"""Military source identity, parsing, rank filtering, and evidence semantics."""

from pathlib import Path
import json
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src import build_military as build
from src import military
from src.catalog import connect


class MilitaryTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.db.row_factory=sqlite3.Row
        self.db.executescript((ROOT/'src/catalog_schema.sql').read_text(encoding='utf-8'))
        build.execute_schema(self.db)
        self.db.execute("INSERT INTO source_files VALUES (1,'fixture.xlsx','fixture',0,NULL)")
        self.db.execute("INSERT INTO source_sheets VALUES (1,1,'fixture','source_001','{}',1,0)")
        self.db.execute("INSERT INTO categories VALUES ('skills','Skills','Fixture skills')")
        self.db.execute("INSERT INTO features VALUES ('operate','skills','Operate','operate',NULL,NULL,1,2)")
        self.db.execute("INSERT INTO features VALUES ('plan','skills','Plan','plan',NULL,NULL,1,2)")
        self.db.execute("INSERT INTO military_public_sources VALUES ('fixture','Fixture','Test','https://example.test','fixture','hash','2026-11-09',NULL,1,'fixture','')")
        self.db.executemany('INSERT INTO military_service_code_types VALUES (?,?,?,?)',[(key,*values) for key,values in build.SERVICE_TYPES.items()])

    def tearDown(self):
        self.db.close()

    def code(self,svc='A',mpc='E',code='TEST',title='Example'):
        return build.ensure_code(self.db,svc,mpc,code,title,'fixture','Fixture row',status='supplemental_only')

    def test_branch_personnel_and_namespace_prevent_code_collisions(self):
        ids={self.code('N','E','1234'),self.code('N','O','1234'),self.code('P','O','1234'),self.code('M','E','1234')}
        self.assertEqual(len(ids),4)
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM military_codes').fetchone()[0],4)
        self.assertEqual(build.SERVICE_TYPES['H'][0],'Space Force')
        self.assertNotIn('G',build.SERVICE_TYPES)  # Civilian GS series are not MOSs.

    def test_identifier_parser_handles_joined_headers_and_stops_at_appendix(self):
        text=('Code: E1\nTitle: Marksmanship Master Trainer\nProponents: Infantry School\n'
              'a. Description of positions. Train instructors.\nb. Qualifications. Complete course.\n'
              'c. Restrictions. E5-E7 only.Code: T3\nTitle: GMD System\nProponent Army School\n'
              'a. Description of positions. Operate radar.\nb. Qualifications. Graduate.\n'
              'c. Restrictions. MOS 14E only.Table 12-3\nUnrelated appendix skills.')
        blocks=list(build.army_identifier_blocks(text))
        self.assertEqual([b['code'] for b in blocks],['E1','T3'])
        self.assertEqual(blocks[0]['title'],'Marksmanship Master Trainer')
        self.assertEqual(blocks[1]['title'],'GMD System')
        self.assertNotIn('Unrelated',blocks[1]['full_text'])
        self.assertNotIn('GMD',blocks[0]['full_text'])

    def test_military_course_name_does_not_imply_generic_civilian_credential(self):
        text='Complete the Marksmanship Master Trainer Course.'
        end=text.index('Master Trainer')+len('Master Trainer')
        self.assertTrue(build.credential_label_is_course_fragment(text,end,'Master Trainer'))
        text='Complete Flight Paramedic Certification course.'
        end=text.index('Certification')+len('Certification')
        self.assertFalse(build.credential_label_is_course_fragment(text,end,'Flight Paramedic Certification'))
        self.assertFalse(build.credential_label_is_course_fragment('Master Trainer certification',14,'Master Trainer'))

    def test_web_capture_loader_does_not_mix_documents_with_shared_prefix(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            captures=root/'sources/military/web_text'
            captures.mkdir(parents=True)
            for name,content in [('fixture_00000.json','Correct document'),('fixture_identifiers_00000.json','Other document')]:
                (captures/name).write_text(json.dumps({'url':'https://www.army.mil/test','retrieved_at_utc':'2026-11-09',
                                                      'lines':[{'line':0,'page':1,'text':content}]}),encoding='utf-8')
            with patch.dict(build.WEB_DOCUMENTS,{'fixture':('Test','Army','2025-12-04',1)}):
                text,_=build.load_web_document(self.db,root,'fixture')
            self.assertEqual(text,'Correct document')

    def test_identifiers_preserve_personnel_scope_and_do_not_grant_mos_skills(self):
        for sid in ('army_enlisted_identifiers','army_officer_identifiers'):
            self.db.execute('INSERT INTO military_public_sources SELECT ?,title,publisher,url,local_path,sha256,retrieved_at_utc,published_date,public_access,extraction_method,coverage_note FROM military_public_sources WHERE source_id=\'fixture\'',(sid,))
        enlisted=('Code: 2\nTitle: Training Developer\nProponent: School\n'
                  'a. Description of positions. Design lessons.\nb. Qualifications. Complete course.\n'
                  'c. Restrictions. Any MOS.\nCode: 1E\nTitle: Knowledge Management\nProponent: School\n'
                  'a. Description of positions. Manage knowledge.\nb. Qualifications. Complete training.\n'
                  'Code: ZZ (Effective 209901)\nTitle: Future role\nProponent: School\n'
                  'a. Description of positions. Future duties.\nb. Qualifications. Future training.')
        officer=('Code: 1E\nTitle: Officer Knowledge Management\nProponent: School\n'
                 'a. Description of positions. Coordinate planning.\nb. Qualifications. Complete officer course.')
        base=self.code('A','E','25S','Satellite Communication Systems Operator')
        with patch.object(build,'load_web_document',side_effect=[(enlisted,lambda p:f'line {p}'),(officer,lambda p:f'line {p}')]):
            build.import_army_identifiers(self.db,ROOT)
        self.assertIsNotNone(self.db.execute("SELECT 1 FROM military_codes WHERE military_code_id='Q:enlisted:2'").fetchone())
        rows=self.db.execute("SELECT personnel_category,scope,duties FROM military_descriptions WHERE code_pattern='1E' ORDER BY personnel_category").fetchall()
        self.assertEqual([(r[0],r[1]) for r in rows],[('enlisted','additional_qualification'),('officer','additional_qualification')])
        self.assertNotEqual(rows[0][2],rows[1][2])
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM military_code_descriptions WHERE military_code_id=?',(base,)).fetchone()[0],0)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM military_descriptions WHERE code_pattern='ZZ'").fetchone()[0],0)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM military_codes WHERE personnel_category='warrant_officer'").fetchone()[0],0)

    def test_explicit_marine_rank_ranges_and_warrant_ocr(self):
        self.assertEqual(build.marine_rank_range('Rifleman (Sgt to Pvt)')[:3],('E',1,5))
        self.assertEqual(build.marine_rank_range('Officer (LtCol to 2ndLt)')[:3],('O',1,5))
        self.assertEqual(build.marine_rank_range('Warrant (CW05 to WO)')[:3],('W',1,5))
        self.assertEqual(build.marine_rank_range('Warrant (CW05 to WO)')[3],'(CW05 to WO)')
        self.assertEqual(build.marine_rank_range('Specialist (Maj)')[:3],('O',4,4))
        self.assertIsNone(build.marine_rank_range('Basic Officer'))

    def test_army_skill_levels_come_from_source_table(self):
        table='Definition of Enlisted Skill Levels\n0 E1-E9 (PVT-SGM) Any\n1 E1-E4 (PVT-SPC) Entry\n2 E5 (SGT) Team\n3 E6 (SSG) First line\n4 E7 (SFC) Detailed\n5 E8 (MSG-1SG) Senior\n6 E9 (SGM-CSM) Organizational'
        grades=build.army_skill_grades(table)
        self.assertEqual(grades['5'][:2],(8,8))
        self.assertEqual(grades['6'][:2],(9,9))
        with self.assertRaises(ValueError):build.army_skill_grades('Missing source table')

    def test_rank_scoped_candidates_do_not_grant_supervisory_duties(self):
        cid=self.code()
        baseline=build.add_description(self.db,cid,'fixture','baseline','TEST','Example','All levels','All levels',scope_label='All levels')
        entry=build.add_description(self.db,cid,'fixture','entry','TEST','Example','','Operate equipment',scope='skill_level',scope_label='Level 1')
        planner=build.add_description(self.db,cid,'fixture','planner','TEST','Example','','Plan networks',scope='skill_level',scope_label='Level 3')
        build.add_rank(self.db,cid,entry,'skill_level_grade','E1-E4','fixture','table','E',1,4,'1')
        build.add_rank(self.db,cid,planner,'skill_level_grade','E6','fixture','table','E',6,6,'3')
        for did,fid in [(baseline,'operate'),(entry,'operate'),(planner,'plan')]:
            self.db.execute("INSERT INTO military_description_features VALUES (?,?,'description_rule','candidate','fixture','source evidence','inferred')",(did,fid))
        self.assertNotIn('plan',{r['feature_id'] for r in military.skill_candidates(self.db,cid,'E3')})
        self.assertIn('plan',{r['feature_id'] for r in military.skill_candidates(self.db,cid,'E6')})
        self.assertNotIn('plan',{r['feature_id'] for r in military.skill_candidates(self.db,cid)})
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM user_features').fetchone()[0],0)

    def test_qualification_level_does_not_become_pay_grade(self):
        cid=self.code('F','E','3E031')
        build.add_rank(self.db,cid,None,'qualification_level','AFSC 3E031, Apprentice','fixture','Header',level='Apprentice')
        row=self.db.execute('SELECT * FROM military_rank_evidence').fetchone()
        self.assertIsNone(row['grade_family'])
        self.assertIsNone(row['minimum_grade'])

    def test_search_paging_and_literal_input(self):
        self.code(code='TEST1',title='Network operations')
        self.code(code='TEST2',title='Network planning')
        result=military.search_codes(self.db,'Army','network',limit=1)
        self.assertEqual(result['total'],2)
        self.assertTrue(result['has_more'])
        self.assertEqual(military.search_codes(self.db,'Army',"' OR 1=1 --")['total'],0)
        self.assertEqual(military.search_codes(self.db,'Army','%')['total'],0)

    def test_obsolete_and_auxiliary_codes_are_explicit_opt_in(self):
        self.code(code='ACTIVE')
        obsolete=self.code(code='OLD')
        self.db.execute("UPDATE military_codes SET source_status='obsolete_in_snapshot' WHERE military_code_id=?",(obsolete,))
        self.code('J','E','ASI')
        self.assertEqual(military.search_codes(self.db,'Army')['total'],1)
        self.assertEqual(military.search_codes(self.db,'Army',include_obsolete=True,include_auxiliary=True)['total'],3)

    def test_grade_validation(self):
        self.assertEqual(military.parse_grade('E-6'),('E',6))
        self.assertEqual(military.parse_grade('O10'),('O',10))
        for value in ('E10','W6','O0','SSG','E6 OR 1=1'):
            with self.assertRaises(ValueError):military.parse_grade(value)

    def test_title_search_before_mos_or_grade(self):
        cid=self.code(code='00G',title='Assignment MOS')
        did=build.add_description(self.db,cid,'fixture','senior','00G','Operations Sergeant',
                                  '', 'Coordinate operations',scope='duty',scope_label='Operations Sergeant')
        self.code('N','E','OTHER','Operations sailor')
        result=military.search_titles(self.db,'Army','Operations')
        self.assertEqual(result['total'],1)
        self.assertEqual(result['options'][0]['id'],did)
        self.assertEqual(result['options'][0]['occupation']['code'],'00G')
        self.assertIn('Operations Sergeant',result['options'][0]['label'])
        self.assertEqual(military.search_titles(self.db,'Army','00G')['total'],2)
        first=military.search_titles(self.db,'Army','00G',limit=1)
        self.assertTrue(first['has_more'])
        second=military.search_titles(self.db,'Army','00G',limit=1,offset=1)
        self.assertNotEqual(first['options'][0]['id'],second['options'][0]['id'])
        self.assertEqual(military.search_titles(self.db,'Army',"' OR 1=1 --")['total'],0)
        self.assertEqual(military.search_titles(self.db,'Army','%')['total'],0)
        # Rank-related title remains selectable before rank is entered. It assigns no skills.
        from src.app import AppHandler
        profile=AppHandler.lookup(None,self.db,'/api/military/profile',{'id':cid,'role':did})
        self.assertIn(did,{title['id'] for title in profile['titles']})
        self.assertEqual(profile['role_skills'],[])

    def test_duty_specialties_require_explicit_selection(self):
        cid=self.code(code='SHARED')
        did=build.add_description(self.db,cid,'fixture','duty','SHARED','Planner','','Plan networks',scope='duty',scope_label='Planner')
        self.db.execute("INSERT INTO military_description_features VALUES (?,?,'description_rule','candidate','fixture','plan networks','inferred')",(did,'plan'))
        self.assertEqual(military.skill_candidates(self.db,cid),[])
        self.assertEqual(military.skill_candidates(self.db,cid,description_ids=[did])[0]['feature_id'],'plan')
        with self.assertRaises(ValueError):military.skill_candidates(self.db,cid,'O2')

    def test_role_skill_list_combines_baseline_and_selected_duty_once(self):
        self.db.execute("INSERT INTO categories VALUES ('transferable_skills','Skills','Skills')")
        self.db.execute("UPDATE features SET category_id='transferable_skills'")
        cid=self.code(code='ROLE')
        baseline=build.add_description(self.db,cid,'fixture','baseline','ROLE','Operator','','Operate systems')
        duty=build.add_description(self.db,cid,'fixture','planner','ROLE','Planner','','Plan operations',scope='duty')
        other=build.add_description(self.db,cid,'fixture','other','ROLE','Other','','Other duties',scope='duty')
        qualification=build.add_description(self.db,cid,'fixture','qualification','ROLE','Special qualification','','Special qualification',scope='additional_qualification')
        for did,fid in [(baseline,'operate'),(duty,'operate'),(duty,'plan'),(other,'plan'),(qualification,'plan')]:
            self.db.execute("INSERT INTO military_description_features VALUES (?,?,'description_rule','candidate','fixture','published evidence','inferred')",(did,fid))
        rows=military.role_skill_candidates(self.db,cid,description_id=duty)
        self.assertEqual({r['feature_id'] for r in rows},{'operate','plan'})
        self.assertEqual(len(rows),2)
        self.assertEqual(len(next(r for r in rows if r['feature_id']=='operate')['evidence']),2)
        self.assertEqual({r['feature_id'] for r in military.role_skill_candidates(self.db,cid)},{'operate'})
        self.assertNotIn(other,{e['description_id'] for r in rows for e in r['evidence']})
        self.assertNotIn(qualification,{e['description_id'] for r in rows for e in r['evidence']})

    def test_failed_refresh_preserves_previous_catalog_and_user_evidence(self):
        cid=self.code()
        self.db.execute("INSERT INTO user_features(user_id,feature_id,evidence_status) VALUES ('person','operate','verified')")
        self.db.commit()
        with self.assertRaises(RuntimeError),patch.object(build,'import_dmdc',side_effect=RuntimeError('Unavailable source')):
            with self.db:build.import_military(self.db,ROOT)
        self.assertIsNotNone(self.db.execute('SELECT 1 FROM military_codes WHERE military_code_id=?',(cid,)).fetchone())
        self.assertEqual(self.db.execute("SELECT evidence_status FROM user_features WHERE user_id='person'").fetchone()[0],'verified')


class PublicCatalogIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path=ROOT/'storage/matching.sqlite3'
        if not path.exists():raise unittest.SkipTest('Generated catalog not present')
        cls.db=connect(path)
        if not cls.db.execute("SELECT 1 FROM sqlite_master WHERE name='military_codes'").fetchone():
            cls.db.close();raise unittest.SkipTest('Military catalog not built')

    @classmethod
    def tearDownClass(cls):cls.db.close()

    def test_all_six_branches_and_source_provenance(self):
        branches={r[0] for r in self.db.execute('SELECT DISTINCT branch FROM military_codes')}
        self.assertEqual(branches,{'Army','Navy','Marine Corps','Air Force','Space Force','Coast Guard'})
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM military_public_sources WHERE public_access<>1 OR url NOT LIKE \'https://%\'').fetchone()[0],0)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM military_description_features WHERE review_status<>'candidate'").fetchone()[0],0)
        self.assertEqual(self.db.execute('PRAGMA foreign_key_check').fetchall(),[])

    def test_25s_descriptions_never_contain_other_mos_blocks(self):
        row=self.db.execute("SELECT military_code_id FROM military_codes WHERE service_code='A' AND personnel_category='enlisted' AND code='25S'").fetchone()
        profile=military.profile(self.db,row[0],'E6')
        self.assertTrue(profile['skill_candidates'])
        self.assertTrue(any(d['scope_label']=='Army skill level 3' for d in profile['descriptions']))
        for description in profile['descriptions']:
            self.assertNotIn('10-25U.',description['full_text'])
            self.assertNotIn('10-37F.',description['full_text'])
        for candidate in profile['skill_candidates']:
            self.assertNotEqual(candidate['scope_label'],'Army skill level 4')
            self.assertNotEqual(candidate['scope_label'],'Army skill level 1')
        entry={r['feature_id'] for r in military.skill_candidates(self.db,row[0],'E3')}
        senior={r['feature_id'] for r in profile['skill_candidates']}
        self.assertNotIn('element:4.A.2.b.6',entry)
        self.assertIn('element:4.A.2.b.6',senior)

    def test_navy_recruiting_descriptions_keep_published_personnel_category(self):
        values=self.db.execute("SELECT DISTINCT c.personnel_category FROM military_codes c JOIN military_code_descriptions cd USING(military_code_id) "
                               "JOIN military_descriptions d USING(description_id) WHERE d.source_id='web_navy_air-traffic-controller'").fetchall()
        self.assertEqual([v[0] for v in values],['enlisted'])

    def test_air_force_warrant_specialties_are_not_commissioned_officer(self):
        rows=self.db.execute("SELECT DISTINCT personnel_category FROM military_codes WHERE service_code='F' "
                             "AND (code LIKE '17W%' OR code LIKE '17Y%')").fetchall()
        self.assertEqual([r[0] for r in rows],['warrant_officer'])

    def test_each_specialty_is_one_mos_without_skill_levels(self):
        from collections import Counter
        from src.consolidate_military import air_force_level
        rows=self.db.execute("SELECT c.branch,c.personnel_category,c.code FROM military_codes c "
                             "JOIN military_service_code_types t USING(service_code) "
                             "WHERE c.source_status<>'obsolete_in_snapshot' AND t.primary_occupation_family=1 "
                             "AND c.branch IN ('Air Force','Space Force')").fetchall()
        stems=Counter()
        for branch,category,code in rows:
            parsed=air_force_level(branch,category,code)
            if parsed:
                self.assertIn(parsed[2],('generic','CEM'),code)  # no per-level codes remain
                stems[(branch,category,parsed[0],parsed[1])]+=1
        self.assertEqual([k for k,n in stems.items() if n>1],[])
        codes=[r[0] for r in self.db.execute("SELECT code||' - '||title FROM military_codes WHERE branch='Air Force' AND code LIKE '1C1%'")]
        self.assertIn('1C1X1 - Air Traffic Control',codes)
        for code in ('F:enlisted:1C151','F:enlisted:1C100','F:officer:42B3*'):
            self.assertNotEqual(military.resolve_code_id(self.db,code),code)

    def test_responsibility_adds_the_skill_level_skills_under_one_mos(self):
        code=military.resolve_code_id(self.db,'F:enlisted:1C171')
        self.assertEqual(code,military.resolve_code_id(self.db,'F:enlisted:1C131'))
        levels=[l['label'] for l in military.skill_levels(self.db,code,'senior') if l['included']]
        self.assertEqual(levels[-1],'Craftsman (7-level)')
        self.assertNotIn('Superintendent (9-level)',levels)
        skills={scope:{r['feature_id'] for r in military.skill_candidates(self.db,code,responsibility=scope)}
                for scope in (None,'entry','senior')}
        self.assertLessEqual(skills[None],skills['entry'])
        self.assertIn('element:4.A.4.b.1',skills['senior']-skills['entry'])  # experience supervising ATC
        with self.assertRaises(ValueError):
            military.skill_candidates(self.db,code,responsibility='boss')
        # Army skill levels follow the same responsibility choice.
        army={scope:{r['description_id'] for r in military.skill_candidates(self.db,'A:enlisted:25B',responsibility=scope)
                     if r['scope']=='skill_level'} for scope in ('entry','manager')}
        self.assertTrue(army['entry'] and army['entry']<army['manager'])

    def test_title_search_shows_each_simple_title_once(self):
        result=military.search_titles(self.db,'Air Force','air traffic control',limit=50)
        labels=[o['label'] for o in result['options']]
        self.assertEqual(len(labels),len({l.casefold() for l in labels}))
        self.assertIn('Air Traffic Control',labels)
        self.assertFalse([l for l in labels if '·' in l or 'level' in l.casefold()])


class AirForceLevelParsingTests(unittest.TestCase):
    def test_parses_levels_generic_and_identifiers(self):
        from src.consolidate_military import air_force_level
        self.assertEqual(air_force_level('Air Force','enlisted','1C151'),('1C11','','5'))
        self.assertEqual(air_force_level('Air Force','enlisted','1C1X1'),('1C11','','generic'))
        self.assertEqual(air_force_level('Air Force','enlisted','1C100'),('1C10','','CEM'))
        self.assertEqual(air_force_level('Air Force','enlisted','1A1X2A'),('1A12','A','generic'))
        self.assertEqual(air_force_level('Space Force','officer','42B3*'),('42B','','3'))
        self.assertIsNone(air_force_level('Air Force','enlisted','9W100'))  # reporting identifier, no levels
        self.assertIsNone(air_force_level('Army','enlisted','25B'))


if __name__=='__main__':unittest.main()
