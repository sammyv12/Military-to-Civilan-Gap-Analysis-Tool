"""Explainable SQLite career discovery and target comparison (experimental v1).

Scores blend selected-input relevance with coverage of the target's rated
profile. They are not a hiring probability or proof of readiness.
Run: python -m src.career_matching --profile examples/matching_profile.json
"""

import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import re

from .catalog import connect, pagination
from .build_catalog import DEFAULT_DATABASE

VERSION = 'career-matching-v4'
# Product hypotheses, not coefficients established by research.
DEFAULT_WEIGHTS = {'skills':30, 'knowledge':20, 'activities':20, 'tools':10,
                   'interests':10, 'abilities':0}
GROUPS = {'essential_skills':'skills', 'transferable_skills':'skills',
          'knowledge':'knowledge', 'work_activities':'activities',
          'detailed_activities':'activities', 'tasks':'activities',
          'software':'tools', 'career_interests':'interests',
          'specific_interests':'interests', 'abilities':'abilities'}
HELD = {'self_reported', 'verified'}
STATUSES = HELD | {'not_held', 'unknown', 'suggested', 'rejected'}
# Share of the final score taken by coverage of the occupation's importance-rated
# skills, knowledge, and work activities. The rest is selected-input relevance.
# Without it, a job where the user holds 3 of 40 important skills can outrank one
# where they hold 30 of 40. 0.5 is a product hypothesis to evaluate, like the weights.
DEFAULT_COVERAGE_SHARE = 0.5
COVERAGE_CATEGORIES = ('essential_skills','transferable_skills','knowledge','work_activities')
_TOTALS_CACHE = {}
DEGREES = {'none':0, 'high_school':1, 'associates':2, 'bachelors':3,
           'masters':4, 'doctorate':5}

# Years of related work experience (O*NET 31.0 Training and Experience, element
# 3.A.1, scale RW). Each response category maps to the years at its lower bound,
# so "Over 10 years" means at least 10.
RW_CATEGORY_YEARS = {1:0, 2:0, 3:1/12, 4:0.25, 5:0.5, 6:1, 7:2, 8:4, 9:6, 10:8, 11:10}
RELATED_EXPERIENCE_ELEMENT = 'element:3.A.1'
# Responsibility levels recorded for each job, lowest to highest. "unknown" has no rank.
RESPONSIBILITY_RANK = {'entry':0, 'junior':1, 'mid':2, 'senior':3, 'lead':4, 'manager':5, 'executive':6}
# Years in a job below the responsibility level a career is built on (for example
# team-lead years toward a chief executive role) count at this share. Product
# hypothesis, like the weights.
BELOW_LEVEL_CREDIT = 0.5
# Share of the score an experience shortfall can remove: score * (1 - s*(1 - fit)),
# where fit = min(1, qualifying years / typical years). 0 turns the adjustment off.
DEFAULT_EXPERIENCE_SHARE = 0.5
_EXPERIENCE_CACHE = {}


def number(value, name, minimum=0, maximum=None):
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value):
        raise ValueError(f'{name} must be a finite number')
    if value < minimum or (maximum is not None and value > maximum):
        raise ValueError(f'{name} outside allowed range')
    return float(value)


def normalize_profile(db, profile):
    if not isinstance(profile,dict) or not isinstance(profile.get('selections',[]),list):
        raise ValueError('Profile must contain a selections list')
    selections={}
    for raw in profile.get('selections',[]):
        item={'feature_id':raw} if isinstance(raw,str) else dict(raw)
        fid=item.get('feature_id')
        feature=db.execute("SELECT f.*, (EXISTS(SELECT 1 FROM elements e WHERE e.parent_id=f.element_id) "
                           "AND NOT EXISTS(SELECT 1 FROM occupation_ratings r WHERE r.feature_id=f.feature_id AND r.scale_id IN ('IM','OI','DS')) "
                           "AND NOT EXISTS(SELECT 1 FROM occupation_features o WHERE o.feature_id=f.feature_id AND o.relation IN ('software','task_activity','task','emerging_task'))) "
                           "AS is_heading FROM features f WHERE feature_id=?",(fid,)).fetchone()
        if feature is None:
            raise ValueError(f'Unknown feature ID: {fid}')
        item={'feature_id':fid,'status':item.get('status','self_reported'),
              'priority':number(item.get('priority',1),'priority',0.01,10),
              'level':item.get('level'),'scale_id':item.get('scale_id'),
              'label':feature['label'],'category_id':feature['category_id'],
              'group':None if feature['is_heading'] else GROUPS.get(feature['category_id'])}
        if item['status'] not in STATUSES:
            raise ValueError('Unrecognized evidence status')
        if item['level'] is not None:
            if item['scale_id']!='LV':
                raise ValueError('Proficiency currently requires the explicit O*NET LV 0-7 scale')
            item['level']=number(item['level'],'level',0,7)
        if fid in selections and selections[fid]!=item:
            raise ValueError(f'Conflicting duplicate selection: {fid}')
        selections[fid]=item
    if len(selections)>200:
        raise ValueError('At most 200 distinct selections per profile')
    education=profile.get('education')
    if education is not None:
        if not isinstance(education,dict) or education.get('level') not in DEGREES:
            raise ValueError('Education requires a supported level; professional licenses are separate requirements')
        if education.get('field') is not None and not isinstance(education['field'],str):
            raise ValueError('Education field must be text')
        if education.get('cip_code') is not None and (not isinstance(education['cip_code'],str) or
                not re.fullmatch(r'\d{2}\.\d{4}',education['cip_code'])):
            raise ValueError('Education cip_code must be a six-digit CIP code such as 11.0701')
    experience=profile.get('related_experience_years_by_soc',{})
    if not isinstance(experience,dict):
        raise ValueError('Related experience must be entered separately for each target SOC')
    for value in experience.values():
        number(value,'related experience years')
    work=profile.get('work_experience',[])
    if not isinstance(work,list) or len(work)>50:
        raise ValueError('work_experience must be a list of at most 50 jobs')
    for job in work:
        if not isinstance(job,dict):
            raise ValueError('Each work_experience entry must be an object')
        if job.get('years') is not None:
            number(job['years'],'years in a job',0,70)
        if job.get('responsibility') not in (None,'','unknown',*RESPONSIBILITY_RANK):
            raise ValueError('Unrecognized responsibility level')
    return selections


def required_responsibility(soc,title):
    """The responsibility level a career is built on, from its SOC group.

    Top executives (SOC 11-1000) need executive experience, other management
    occupations (SOC 11) need manager experience, and first-line supervisors need
    team-lead experience. Other careers accept years at any level.
    """
    if soc.startswith('11-1'):
        return 'executive'
    if soc.startswith('11-'):
        return 'manager'
    if title.startswith('First-Line Supervisors'):
        return 'lead'
    return None


def typical_experience_years(db):
    """Median years of related work experience O*NET respondents report per occupation.

    Occupations without RW ratings use the median of their Job Zone. Returns
    {soc: (years, basis)}; occupations with neither are left out.
    """
    path=next((row[2] for row in db.execute('PRAGMA database_list') if row[1]=='main'),'')
    key=(path,Path(path).stat().st_mtime_ns) if path and Path(path).is_file() else None
    if key in _EXPERIENCE_CACHE:
        return _EXPERIENCE_CACHE[key]
    distributions=defaultdict(dict)
    for row in db.execute("SELECT soc_code,category_code,value FROM occupation_ratings "
                          "WHERE feature_id=? AND scale_id='RW' AND COALESCE(recommend_suppress,'N')<>'Y'",
                          (RELATED_EXPERIENCE_ELEMENT,)):
        try:
            category=int(row[1])
        except (TypeError,ValueError):
            continue
        if category in RW_CATEGORY_YEARS and row[2] is not None:
            distributions[row[0]][category]=row[2]
    result={}
    for soc,distribution in distributions.items():
        total=sum(distribution.values())
        if total<=0:
            continue
        running=0.0
        for category in sorted(distribution):
            running+=distribution[category]
            if running>=total/2:
                result[soc]=(RW_CATEGORY_YEARS[category],'onet_related_work_experience')
                break
    zones={row[0]:row[1] for row in db.execute(
        "SELECT soc_code,feature_id FROM occupation_features WHERE relation='job_zone'")}
    by_zone=defaultdict(list)
    for soc,(years,_) in result.items():
        if soc in zones:
            by_zone[zones[soc]].append(years)
    for soc,zone in zones.items():
        if soc not in result and by_zone.get(zone):
            values=sorted(by_zone[zone])
            result[soc]=(values[(len(values)-1)//2],'job_zone_median')
    if key is not None:
        _EXPERIENCE_CACHE.clear()
        _EXPERIENCE_CACHE[key]=result
    return result


def validate_requirements(db, requirements):
    if requirements is not None and not isinstance(requirements,dict):
        raise ValueError('Requirements must be an object keyed by target SOC')
    result={}
    for soc,items in (requirements or {}).items():
        if not db.execute('SELECT 1 FROM occupations WHERE soc_code=?',(soc,)).fetchone():
            raise ValueError(f'Unknown requirement occupation: {soc}')
        if not isinstance(items,list):
            raise ValueError('Target requirements must be a list')
        result[soc]=[]
        for raw in items:
            item=dict(raw)
            if not isinstance(item.get('source_reference'),str) or not item['source_reference'].strip():
                raise ValueError('Every target requirement needs a source_reference')
            if not isinstance(item.get('required',True),bool):
                raise ValueError('required must be boolean')
            item['required']=item.get('required',True)
            kind=item.get('kind')
            if kind=='minimum_degree':
                if item.get('value') not in DEGREES:
                    raise ValueError('Unknown degree level')
            elif kind=='degree_field':
                values, codes = item.get('values',[]), item.get('cip_codes',[])
                if (not isinstance(values,list) or not isinstance(codes,list) or not (values or codes) or
                        any(not isinstance(v,str) or not v.strip() for v in values) or
                        any(not isinstance(v,str) or not re.fullmatch(r'\d{2}\.\d{4}',v) for v in codes)):
                    raise ValueError('Degree field requirement needs accepted field names or six-digit cip_codes')
            elif kind=='certification':
                row=db.execute("SELECT 1 FROM features WHERE feature_id=? AND category_id='certifications'",(item.get('feature_id'),)).fetchone()
                if not row:
                    raise ValueError('Credential requirement must use an existing certification feature ID')
            elif kind=='related_experience_years':
                number(item.get('value'),'required related years')
            else:
                raise ValueError(f'Unsupported requirement kind: {kind}')
            result[soc].append(item)
    return result


def qualification_checks(profile,selections,requirements,soc):
    checks=[]
    for requirement in requirements:
        kind=requirement['kind']; met=None
        education=profile.get('education')
        if kind=='minimum_degree' and education is not None:
            met=DEGREES[education['level']]>=DEGREES[requirement['value']]
        elif kind=='degree_field' and education is not None:
            if education['level']=='none':
                met=False
            elif education.get('field') or education.get('cip_code'):
                field_match=bool(education.get('field')) and education['field'].strip().casefold() in {v.strip().casefold() for v in requirement.get('values',[])}
                code_match=bool(education.get('cip_code')) and education['cip_code'] in requirement.get('cip_codes',[])
                # A named field alone cannot disprove an unresolved CIP-only check.
                if field_match or code_match:
                    met=True
                elif (education.get('field') and requirement.get('values')) or (education.get('cip_code') and requirement.get('cip_codes')):
                    met=False
        elif kind=='certification':
            item=selections.get(requirement['feature_id'])
            if item and item['status'] in HELD | {'not_held'}:
                met=item['status'] in HELD
        elif kind=='related_experience_years':
            years=profile.get('related_experience_years_by_soc',{}).get(soc)
            if years is not None:
                met=years>=requirement['value']
        checks.append({**requirement,'status':'unknown' if met is None else 'met' if met else 'not_met',
                       'basis':'user_report' if met is not None else 'unassessed'})
    return checks


def qualification_status(checks):
    required=[c for c in checks if c['required']]
    if any(c['status']=='not_met' for c in required):
        return 'not_met'
    if any(c['status']=='unknown' for c in required):
        return 'unknown'
    return 'met' if required else 'not_assessed'


def nonblank(value, name):
    if not isinstance(value,str) or not value.strip():
        raise ValueError(f'{name} must be nonempty text')
    return value.strip()


class CareerMatcher:
    def __init__(self,db,profile,weights=None,requirements=None,coverage_share=DEFAULT_COVERAGE_SHARE,
                 experience_share=DEFAULT_EXPERIENCE_SHARE):
        self.db=db;self.profile=profile
        self.coverage_share=number(coverage_share,'coverage_share',0,1)
        self.experience_share=number(experience_share,'experience_share',0,1)
        self._typical_years=None
        self._importance_totals=None
        self.selections=normalize_profile(db,profile)
        self.weights=dict(DEFAULT_WEIGHTS)
        if weights is not None and not isinstance(weights,dict):
            raise ValueError('Weights must be an object keyed by component name')
        for group,value in (weights or {}).items():
            if group not in DEFAULT_WEIGHTS:
                raise ValueError(f'Unknown scoring group: {group}')
            self.weights[group]=number(value,'weight',0)
        if not sum(self.weights.values()):
            raise ValueError('At least one weight must be positive')
        self.requirements=validate_requirements(db,requirements)
        self.jobs={r['soc_code']:dict(r) for r in db.execute('SELECT soc_code,title,description FROM occupations')}
        self.evidence=defaultdict(dict)
        ids=list(self.selections)
        if ids:
            placeholders=','.join('?' for _ in ids)
            query=("SELECT r.soc_code,r.feature_id,r.scale_id,r.value,s.minimum,s.maximum,r.sheet_id,r.row_number "
                   "FROM occupation_ratings r JOIN scales s USING(scale_id) "
                   f"WHERE r.feature_id IN ({placeholders}) AND r.scale_id IN ('IM','LV','OI','DS') "
                   "AND COALESCE(r.recommend_suppress,'N')<>'Y' AND COALESCE(r.not_relevant,'N')<>'Y'")
            for row in db.execute(query,ids):
                entry=self.evidence[row['soc_code']].setdefault(row['feature_id'],{})
                entry[row['scale_id']]=dict(row)
            # These are published associations, not mandatory requirements.
            for row in db.execute(f"SELECT soc_code,feature_id,sheet_id,row_number,relation FROM occupation_features WHERE feature_id IN ({placeholders}) AND relation IN ('software','task_activity','task','emerging_task')",ids):
                self.evidence[row['soc_code']].setdefault(row['feature_id'],{}).setdefault('association',dict(row))

    def feature_match(self,soc,item):
        entry=self.evidence[soc].get(item['feature_id'],{})
        rating=next((entry[s] for s in ('IM','OI','DS') if s in entry),None)
        if rating:
            span=rating['maximum']-rating['minimum']
            salience=max(0,min(1,(rating['value']-rating['minimum'])/span)) if span else 0
            reference={key:rating[key] for key in ('scale_id','value','sheet_id','row_number')}
        elif 'association' in entry:
            salience=1.0;reference=entry['association']
        else:
            salience=0.0;reference=None
        required_level=entry.get('LV',{}).get('value')
        assessed=item['level'] is not None and required_level is not None
        adequacy=min(1,item['level']/required_level) if assessed and required_level>0 else 1.0
        return {'feature_id':item['feature_id'],'label':item['label'],'group':item['group'],
                'status':item['status'],'priority':item['priority'],'catalog_salience':salience,
                'level_adequacy':adequacy,'level_assessed':assessed,
                'target_level':required_level,'source_reference':reference,
                'level_source_reference':entry.get('LV'),
                'contribution':salience*adequacy if item['status'] in HELD else 0.0}

    def importance_totals(self):
        """Normalized importance mass of each occupation's rated coverage profile."""
        if self._importance_totals is None:
            # The catalog is read-only, so cache per database file and modification
            # time; a rebuilt catalog gets a fresh total. In-memory databases are not cached.
            path=next((row[2] for row in self.db.execute('PRAGMA database_list') if row[1]=='main'),'')
            key=(path,Path(path).stat().st_mtime_ns) if path and Path(path).is_file() else None
            if key in _TOTALS_CACHE:
                self._importance_totals=_TOTALS_CACHE[key]
                return self._importance_totals
            placeholders=','.join('?' for _ in COVERAGE_CATEGORIES)
            self._importance_totals={row[0]:row[1] for row in self.db.execute(
                "SELECT r.soc_code, SUM(MAX(0, (r.value-s.minimum)*1.0/(s.maximum-s.minimum))) "
                "FROM occupation_ratings r JOIN features f USING(feature_id) JOIN scales s USING(scale_id) "
                f"WHERE r.scale_id='IM' AND s.maximum>s.minimum AND f.category_id IN ({placeholders}) "
                "AND COALESCE(r.recommend_suppress,'N')<>'Y' AND COALESCE(r.not_relevant,'N')<>'Y' "
                "GROUP BY r.soc_code",COVERAGE_CATEGORIES)}
            if key is not None:
                _TOTALS_CACHE.clear()
                _TOTALS_CACHE[key]=self._importance_totals
        return self._importance_totals

    def experience(self,soc):
        """Compare the user's years of work with the years the occupation typically needs.

        Years in jobs at or above the occupation's responsibility level count in
        full; years below it count at BELOW_LEVEL_CREDIT. Years the user entered
        for this exact target (related_experience_years_by_soc) replace that
        estimate. None for fit means experience is unassessed: no adjustment.
        """
        if self._typical_years is None:
            self._typical_years=typical_experience_years(self.db)
        required,basis=self._typical_years.get(soc,(None,None))
        level=required_responsibility(soc,self.jobs[soc]['title'])
        jobs=[j for j in self.profile.get('work_experience',[]) if j.get('years') is not None]
        reported=self.profile.get('related_experience_years_by_soc',{}).get(soc)
        if reported is not None:
            qualifying,source=float(reported),'user_report_for_target'
        elif jobs:
            needed=RESPONSIBILITY_RANK.get(level)
            qualifying=sum(j['years']*(1.0 if needed is None or RESPONSIBILITY_RANK.get(j.get('responsibility'),-1)>=needed
                                       else BELOW_LEVEL_CREDIT) for j in jobs)
            source='work_history'
        else:
            qualifying,source=None,None
        if required is None or qualifying is None:
            fit=None
        else:
            fit=1.0 if required<=0 else min(1.0,qualifying/required)
        return {'typical_years':required,'typical_years_basis':basis,'responsibility_level':level,
                'total_years':sum(j['years'] for j in jobs) if jobs else None,
                'qualifying_years':None if qualifying is None else round(qualifying,4),
                'qualifying_basis':source,'fit':None if fit is None else round(fit,4),
                'status':'unassessed' if fit is None else 'met' if fit>=1 else 'below_typical',
                'multiplier':1.0 if fit is None else round(1-self.experience_share*(1-fit),4)}

    def coverage(self,soc):
        """Importance-weighted share of the target's rated profile the user holds.

        Matches assessment()['documented_support_pct']: held items count at their
        level adequacy; unknown, suggested, and not-held items count as zero.
        None means the occupation has no importance-rated profile to cover.
        """
        total=self.importance_totals().get(soc)
        if not total:
            return None
        supported=0.0
        for item in self.selections.values():
            if item['status'] not in HELD or item['category_id'] not in COVERAGE_CATEGORIES:
                continue
            rating=self.evidence[soc].get(item['feature_id'],{}).get('IM')
            if not rating or rating['maximum']<=rating['minimum']:
                continue
            weight=max(0,(rating['value']-rating['minimum'])/(rating['maximum']-rating['minimum']))
            supported+=weight*self.feature_match(soc,item)['level_adequacy']
        return 100*supported/total

    def compare(self,soc,include_gaps=True):
        if soc not in self.jobs:
            raise ValueError(f'Unknown occupation: {soc}')
        features=[self.feature_match(soc,item) for item in self.selections.values()]
        groups={}
        for group,weight in self.weights.items():
            positive=[r for r in features if r['group']==group and r['status'] in HELD]
            if positive and weight>0:
                denominator=sum(r['priority'] for r in positive)
                groups[group]={'score':100*sum(r['priority']*r['contribution'] for r in positive)/denominator,
                               'weight':weight,'selected_count':len(positive),
                               'catalog_linked_count':sum(r['source_reference'] is not None for r in positive)}
        checks=qualification_checks(self.profile,self.selections,self.requirements.get(soc,[]),soc)
        education=[c for c in checks if c['kind'] in ('minimum_degree','degree_field')]
        denominator=sum(g['weight'] for g in groups.values())
        relevance=sum(g['weight']*g['score'] for g in groups.values())/denominator if denominator else None
        coverage=self.coverage(soc)
        # An occupation without a rated profile earns no coverage credit, rather than
        # being ranked on relevance alone from a handful of unrated associations.
        skill_score=None if relevance is None else (1-self.coverage_share)*relevance+self.coverage_share*(coverage or 0)
        experience=self.experience(soc)
        score=None if skill_score is None else skill_score*experience['multiplier']
        for group in groups.values():
            group['effective_weight_pct']=100*group['weight']/denominator
            group['points']=group['score']*group['weight']/denominator
            group['score']=round(group['score'],4)
        result={**self.jobs[soc],'algorithm_version':VERSION,
                'score':round(score,4) if score is not None else None,
                'score_kind':'relevance_and_coverage',
                'relevance_score':round(relevance,4) if relevance is not None else None,
                'coverage_pct':round(coverage,4) if coverage is not None else None,
                'coverage_share':self.coverage_share,
                'skill_score':round(skill_score,4) if skill_score is not None else None,
                'experience':experience,'experience_share':self.experience_share,'groups':groups,
                'qualification_status':qualification_status(checks),'qualification_checks':checks,
                'education_status':'assessed' if education and all(c['status']!='unknown' for c in education) else 'unassessed',
                'features':features,'unscored_selections':[i['feature_id'] for i in self.selections.values() if i['group'] is None or self.weights.get(i['group'],0)==0],
                'interpretation':'Experimental score blending selected-input relevance with coverage of the occupation\'s importance-rated skills, knowledge, and activities, reduced when the years of work entered fall short of the related experience the occupation typically needs. Not a hiring probability or proof of readiness. Missing catalog associations are not confirmed skill gaps. Effective weights, the coverage share, and the experience adjustment are shown.'}
        if include_gaps:
            result['assessment']=self.assessment(soc)
        return result

    def compare_listing(self, listing):
        """Score one posting's explicit rubric; never use catalog averages as its criteria."""
        if not isinstance(listing,dict):
            raise ValueError('Listing must be an object')
        listing_id=nonblank(listing.get('listing_id'),'listing_id')
        title=nonblank(listing.get('title'),'listing title')
        source=nonblank(listing.get('source_reference'),'listing source_reference')
        soc=listing.get('soc_code')
        hard=validate_requirements(self.db,{soc:listing.get('hard_requirements',[])})[soc]
        if any(not c['required'] for c in hard):
            raise ValueError('Only mandatory criteria belong in hard_requirements')
        checks=qualification_checks(self.profile,self.selections,hard,soc)
        criteria=listing.get('graded_criteria',[])
        if not isinstance(criteria,list) or len(criteria)>200:
            raise ValueError('graded_criteria must be a list of at most 200 criteria')
        evidence=self.profile.get('listing_assessments',{})
        if not isinstance(evidence,dict) or not isinstance(evidence.get(listing_id,{}),dict):
            raise ValueError('listing_assessments must map listing IDs to criterion values')
        submitted=evidence.get(listing_id,{})
        seen=set()
        proficiency_ids=set()
        assessed=[]
        for criterion in criteria:
            if not isinstance(criterion,dict):
                raise ValueError('Graded criteria must be objects')
            cid=nonblank(criterion.get('criterion_id'),'criterion_id')
            if cid in seen:
                raise ValueError(f'Duplicate criterion ID: {cid}')
            seen.add(cid)
            description=nonblank(criterion.get('listing_text'),'criterion listing_text')
            weight=number(criterion.get('weight'),'criterion weight',0.000001,1e6)
            kind=criterion.get('kind')
            observed=None
            basis='unassessed'
            if kind=='proficiency':
                fid=criterion.get('feature_id')
                feature=self.db.execute('SELECT label,category_id FROM features WHERE feature_id=?',(fid,)).fetchone()
                if not feature or feature['category_id'] not in {
                    'essential_skills','transferable_skills','knowledge','abilities','work_activities'
                }:
                    raise ValueError('Use proficiency for LV capability features; use a rubric for other criteria')
                if fid in proficiency_ids:
                    raise ValueError(f'Duplicate proficiency feature: {fid}')
                if cid in submitted:
                    raise ValueError('Enter proficiency as a catalog selection with an LV level')
                proficiency_ids.add(fid)
                target=number(criterion.get('target_level'),'target LV level',0.01,7)
                item=self.selections.get(fid)
                if item and item['status']=='not_held':
                    observed=0.0
                    basis='not_held'
                elif item and item['status'] in HELD and item['level'] is not None:
                    observed=item['level']
                    basis=item['status']
            elif kind=='experience_years':
                target=number(criterion.get('target_years'),'target experience years',0.01)
                if submitted.get(cid) is not None:
                    observed=number(submitted[cid],'criterion-specific years')
                    basis='self_reported'
            elif kind=='rubric':
                anchors=criterion.get('anchors')
                if not isinstance(anchors,list) or not 2<=len(anchors)<=10:
                    raise ValueError('A rubric needs 2–10 ordered anchors from no evidence to target performance')
                for anchor in anchors:
                    nonblank(anchor,'rubric anchor')
                target=len(anchors)-1
                if submitted.get(cid) is not None:
                    observed=submitted[cid]
                    if type(observed) is not int or not 0<=observed<=target:
                        raise ValueError('Rubric assessment must be an integer anchor index')
                    basis='self_reported'
            else:
                raise ValueError(f'Unsupported graded criterion: {kind}')
            fit=None if observed is None else min(1,observed/target)
            status=('unknown' if fit is None else 'met' if fit==1 else
                    'not_met' if fit==0 else 'partially_met')
            assessed.append({**criterion,'criterion_id':cid,'listing_text':description,
                             'source_reference':source,'weight':weight,'target':target,
                             'observed':observed,'basis':basis,'status':status,
                             'fit_pct':None if fit is None else round(100*fit,4),
                             'earned_weight':None if fit is None else weight*fit})
        if submitted.keys()-seen:
            raise ValueError('Listing assessment refers to an unknown criterion ID')
        total=sum(c['weight'] for c in assessed)
        known=sum(c['weight'] for c in assessed if c['earned_weight'] is not None)
        earned=sum(c['earned_weight'] for c in assessed if c['earned_weight'] is not None)
        return {'listing_id':listing_id,'soc_code':soc,'title':title,'source_reference':source,
                'algorithm_version':VERSION,'score_kind':'listing_graded_fit_among_assessed',
                'score':round(100*earned/known,4) if known else None,
                'assessed_weight_pct':round(100*known/total,4) if total else None,
                'documented_points_out_of_100':round(100*earned/total,4) if total else None,
                'qualification_status':qualification_status(checks),'hard_requirements':checks,
                'graded_criteria':assessed,
                'interpretation':'Hard requirements are a separate checklist. The score covers assessed graded criteria only; review coverage and unknown criteria alongside it.'}

    def missing_job_skills(self, soc):
        """All supported career capabilities not reported as held, without a top-N cap."""
        if soc not in self.jobs:
            raise ValueError(f'Unknown occupation: {soc}')
        rows = self.db.execute("""
            WITH linked AS (
                SELECT r.feature_id, r.value AS importance
                FROM occupation_ratings r JOIN scales s USING(scale_id)
                WHERE r.soc_code=? AND r.scale_id='IM' AND r.value>s.minimum
                  AND COALESCE(r.recommend_suppress,'N')<>'Y'
                  AND COALESCE(r.not_relevant,'N')<>'Y'
                UNION ALL
                SELECT feature_id, NULL FROM occupation_features
                WHERE soc_code=? AND relation IN ('software','task_activity','task','emerging_task')
            )
            SELECT f.feature_id, f.label, f.category_id, max(l.importance) AS importance
            FROM linked l JOIN features f USING(feature_id)
            WHERE f.category_id IN ('essential_skills','transferable_skills','knowledge',
                                   'work_activities','detailed_activities','tasks','software')
              AND (f.category_id NOT IN ('essential_skills','transferable_skills','knowledge')
                   OR NOT EXISTS (SELECT 1 FROM elements e WHERE e.parent_id=f.element_id))
            GROUP BY f.feature_id, f.label, f.category_id
            ORDER BY importance DESC, f.label COLLATE NOCASE, f.feature_id
        """, (soc, soc))
        return [dict(row) for row in rows
                if self.selections.get(row['feature_id'], {}).get('status') not in HELD]

    def assessment(self,soc):
        # A different denominator answers how much of a target's rated skill/
        # knowledge/activity profile has actually been assessed by the user.
        total=known=supported=0.0;unassessed=[];gaps=[]
        rows=self.db.execute("SELECT f.feature_id,f.label,f.category_id,r.value,s.minimum,s.maximum,r.sheet_id,r.row_number "
                             "FROM occupation_ratings r JOIN features f USING(feature_id) JOIN scales s USING(scale_id) "
                             "WHERE soc_code=? AND r.scale_id='IM' AND f.category_id IN ('essential_skills','transferable_skills','knowledge','work_activities') "
                             "AND COALESCE(r.recommend_suppress,'N')<>'Y' AND COALESCE(r.not_relevant,'N')<>'Y'",(soc,))
        for row in rows:
            weight=max(0,(row['value']-row['minimum'])/(row['maximum']-row['minimum']))
            if not weight:
                continue
            total+=weight
            item=self.selections.get(row['feature_id'])
            detail={'feature_id':row['feature_id'],'label':row['label'],'importance':row['value'],
                    'sheet_id':row['sheet_id'],'row_number':row['row_number']}
            if item and item['status'] in HELD | {'not_held'}:
                known+=weight
                match=self.feature_match(soc,item)
                fit=match['level_adequacy'] if item['status'] in HELD else 0
                supported+=weight*fit
                if fit<1:
                    gaps.append({**detail,'reason':'explicitly_not_held' if item['status']=='not_held' else 'reported_level_below_target'})
            else:
                unassessed.append(detail)
        return {'assessed_importance_coverage_pct':round(100*known/total,4) if total else None,
                'alignment_among_assessed_pct':round(100*supported/known,4) if known else None,
                'documented_support_pct':round(100*supported/total,4) if total else None,
                'confirmed_or_reported_gaps':sorted(gaps,key=lambda x:-x['importance']),
                'important_unassessed_features':sorted(unassessed,key=lambda x:(-x['importance'],x['feature_id']))[:20],
                'scope':'Importance-rated leaf skills, knowledge, and general activities only. Self-reported presence does not establish tested proficiency.'}

    def rank(self,limit=20,offset=0):
        pagination(limit,offset)
        rows=[self.compare(soc,include_gaps=False) for soc in self.jobs]
        rows=[r for r in rows if r['score'] is not None and r['score']>0]
        rows.sort(key=lambda r:(-r['score'],r['title'],r['soc_code']))
        page=rows[offset:offset+limit]
        for item in page:
            item['assessment']=self.assessment(item['soc_code'])
        return {'algorithm_version':VERSION,'total':len(rows),'limit':limit,'offset':offset,
                'has_more':offset+len(page)<len(rows),'results':page,
                'note':'Mandatory qualification flags are shown without hiding career-change options. Compare explicit target SOCs to inspect zero-score or unscorable occupations.'}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database',type=Path,default=DEFAULT_DATABASE)
    parser.add_argument('--profile',type=Path,required=True)
    parser.add_argument('--requirements',type=Path)
    parser.add_argument('--weights',type=Path)
    parser.add_argument('--target',action='append',default=[])
    parser.add_argument('--listing',type=Path,action='append',default=[])
    parser.add_argument('--limit',type=int,default=20)
    parser.add_argument('--offset',type=int,default=0)
    parser.add_argument('--coverage-share',type=float,default=DEFAULT_COVERAGE_SHARE,
                        help='Share of the score from target coverage, 0 to 1 (default 0.5)')
    parser.add_argument('--experience-share',type=float,default=DEFAULT_EXPERIENCE_SHARE,
                        help='Largest share of the score an experience shortfall removes, 0 to 1 (default 0.5)')
    args=parser.parse_args()
    if args.listing and args.target:
        parser.error('Choose --listing for posting comparison or --target for occupation comparison')
    if args.listing and (args.requirements or args.weights):
        parser.error('Listing comparisons take their criteria and weights from the listing file')
    read=lambda path: json.loads(path.read_text(encoding='utf-8')) if path else None
    with connect(args.database) as db:
        matcher=CareerMatcher(db,read(args.profile),read(args.weights),read(args.requirements),args.coverage_share,
                             args.experience_share)
        if args.listing:
            result=[matcher.compare_listing(read(path)) for path in args.listing]
        else:
            result=[matcher.compare(soc) for soc in args.target] if args.target else matcher.rank(args.limit,args.offset)
    print(json.dumps(result,indent=2,allow_nan=False))


if __name__=='__main__':
    main()
