"""Read-only branch/code search and evidence-aware military profiles.

Examples:
python -m src.military --branch Army --query satellite
python -m src.military --branch Army --code 25S --grade E6
python -m src.military --branch "Marine Corps" --code 0311
"""

import argparse
import json
from pathlib import Path
import re

from .catalog import connect, pagination, records, search_pattern
from .build_catalog import DEFAULT_DATABASE


def coverage(db):
    return records(db.execute("SELECT branch,personnel_category,COUNT(*) AS codes,"
                              "SUM(source_status='obsolete_in_snapshot') AS obsolete_in_snapshot,"
                              "SUM(EXISTS(SELECT 1 FROM military_code_descriptions d WHERE d.military_code_id=c.military_code_id)) AS codes_with_descriptions "
                              "FROM military_codes c GROUP BY branch,personnel_category ORDER BY branch,personnel_category"))


# Responsibility in the role -> skill level. Each MOS is one entry; its skill
# levels are descriptions tagged in military_description_levels, and the chosen
# responsibility includes that level and every level below it.
RESPONSIBILITY_LEVELS = {
    'army': {'entry': 1, 'junior': 1, 'mid': 2, 'senior': 3, 'lead': 3, 'manager': 4, 'executive': 6},
    'officer': {'entry': 1, 'junior': 2, 'mid': 3, 'senior': 3, 'lead': 4, 'manager': 4, 'executive': 4},
    'enlisted': {'entry': 3, 'junior': 3, 'mid': 5, 'senior': 7, 'lead': 7, 'manager': 9, 'executive': 10},
}
RESPONSIBILITIES = ('entry', 'junior', 'mid', 'senior', 'lead', 'manager', 'executive')


def responsibility_rank(db, code_id, responsibility):
    """Highest skill level the responsibility reaches for this code, or None."""
    if responsibility in (None, '', 'unknown'):
        return None
    if responsibility not in RESPONSIBILITIES:
        raise ValueError('Choose your responsibility in this role.')
    row = db.execute('SELECT branch,personnel_category FROM military_codes WHERE military_code_id=?', (code_id,)).fetchone()
    if row is None:
        return None
    scheme = 'army' if row[0] == 'Army' else 'officer' if row[1] in ('officer', 'warrant_officer') else 'enlisted'
    return RESPONSIBILITY_LEVELS[scheme][responsibility]


def skill_levels(db, code_id, responsibility=None):
    """The MOS's tagged skill levels, marking those the responsibility includes."""
    rank = responsibility_rank(db, code_id, responsibility)
    return [{'rank': level, 'label': label, 'included': rank is not None and level <= rank}
            for level, label in db.execute(
                'SELECT DISTINCT l.level_rank,l.level_label FROM military_code_descriptions cd '
                'JOIN military_description_levels l USING(description_id) WHERE cd.military_code_id=? '
                'ORDER BY l.level_rank', (code_id,))]
# A merged (redundant) code number still finds the job it was merged into.
ALIAS_MATCH = ("EXISTS (SELECT 1 FROM military_code_aliases a WHERE a.canonical_code_id=c.military_code_id "
               "AND lower(a.alias_code) LIKE ? ESCAPE '\\')")


def resolve_code_id(db, code_id):
    """Current ID for a job code, following merges of redundant codes."""
    if not code_id or db.execute('SELECT 1 FROM military_codes WHERE military_code_id=?', (code_id,)).fetchone():
        return code_id
    row = db.execute('SELECT canonical_code_id FROM military_code_aliases WHERE alias_code_id=?', (code_id,)).fetchone()
    return row[0] if row else code_id


def search_codes(db, branch=None, query='', personnel_category=None, include_obsolete=False,
                 include_auxiliary=False, limit=50, offset=0):
    pagination(limit,offset)
    if personnel_category is not None and personnel_category not in ('enlisted','officer','warrant_officer','unspecified'):
        raise ValueError('Unknown personnel category')
    conditions=['(lower(c.code) LIKE ? ESCAPE \'\\\' OR lower(c.title) LIKE ? ESCAPE \'\\\' OR '+ALIAS_MATCH+')']
    params=[search_pattern(query),search_pattern(query),search_pattern(query)]
    if branch:
        conditions.append('lower(c.branch)=lower(?)');params.append(branch)
    if personnel_category:
        conditions.append('c.personnel_category=?');params.append(personnel_category)
    if not include_obsolete:
        conditions.append("c.source_status<>'obsolete_in_snapshot'")
    if not include_auxiliary:
        conditions.append('t.primary_occupation_family=1')
    where=' AND '.join(conditions)
    total=db.execute('SELECT COUNT(*) FROM military_codes c JOIN military_service_code_types t USING(service_code) WHERE '+where,params).fetchone()[0]
    options=records(db.execute('SELECT c.*,t.code_system,EXISTS(SELECT 1 FROM military_code_descriptions d WHERE d.military_code_id=c.military_code_id) AS has_description '
                              'FROM military_codes c JOIN military_service_code_types t USING(service_code) WHERE '+where+
                              ' ORDER BY c.branch,c.code,c.personnel_category,c.service_code LIMIT ? OFFSET ?',(*params,limit,offset)))
    return {'total':total,'offset':offset,'limit':limit,'has_more':offset+len(options)<total,'options':options,
            'status_note':'Status refers to the dated source snapshot; it is not confirmation of current recruiting availability.'}


def parse_grade(grade):
    if grade is None:
        return None,None
    match=re.fullmatch(r'([EWO])-?(10|[1-9])',grade.upper())
    if not match or (match[1]=='E' and int(match[2])>9) or (match[1]=='W' and int(match[2])>5):
        raise ValueError('Use a military pay grade such as E6, W3, or O2')
    return match[1],int(match[2])


def search_titles(db, branch=None, query='', limit=25, offset=0):
    """Search job titles before a person selects their MOS or pay grade."""
    pagination(limit, offset)
    params = [branch or '', branch or '', search_pattern(query), search_pattern(query), search_pattern(query)]
    cte = """
        WITH raw_titles AS (
          SELECT c.military_code_id, 'mos' AS role_id, c.title AS label FROM military_codes c
          UNION ALL
          -- Other published titles for the same job (duty titles, another
          -- source's name for it). Skill levels are not separate titles: the
          -- responsibility chosen for the role selects them.
          SELECT cd.military_code_id, d.description_id, d.title
          FROM military_code_descriptions cd JOIN military_descriptions d USING(description_id)
          JOIN military_codes c USING(military_code_id)
          WHERE d.scope IN ('occupation','duty')
            AND lower(replace(d.title,' ',''))<>lower(replace(c.title,' ',''))
        ),
        titles AS (
          SELECT military_code_id,
            CASE WHEN max(role_id='mos') THEN 'mos' ELSE min(role_id) END AS role_id,
            min(label) AS label
          FROM raw_titles GROUP BY military_code_id, lower(label)
        )
    """
    # One row per title in a branch: the code whose own title it is, then the
    # best-documented code. Choosing it suggests that MOS, which can be changed.
    cte += """,
        matched AS (
          SELECT c.*, t.role_id, t.label, row_number() OVER (
            PARTITION BY c.branch, lower(t.label)
            ORDER BY t.role_id='mos' DESC,
              EXISTS(SELECT 1 FROM military_code_descriptions x WHERE x.military_code_id=c.military_code_id) DESC,
              c.code) AS title_rank
          FROM titles t JOIN military_codes c USING(military_code_id)
          JOIN military_service_code_types s USING(service_code)
          WHERE c.source_status<>'obsolete_in_snapshot' AND s.primary_occupation_family=1
            AND (?='' OR c.branch=?)
            AND (lower(t.label) LIKE ? ESCAPE '\\' OR lower(c.code) LIKE ? ESCAPE '\\' OR """ + ALIAS_MATCH + """)
        )
    """
    total = db.execute(cte + 'SELECT COUNT(*) FROM matched WHERE title_rank=1', params).fetchone()[0]
    rows = records(db.execute(cte + 'SELECT * FROM matched WHERE title_rank=1 ORDER BY label,code,role_id LIMIT ? OFFSET ?',
                              (*params, limit, offset)))
    options = []
    for row in rows:
        role_id, label = row.pop('role_id'), row.pop('label')
        row.pop('title_rank')
        options.append({'id': role_id, 'label': label, 'occupation': row})
    return {'options': options, 'total': total, 'offset': offset,
            'has_more': offset + len(options) < total}


def skill_candidates(db, code_id, grade=None, description_ids=None, responsibility=None):
    family,number=parse_grade(grade)
    code_id=resolve_code_id(db,code_id)
    level=responsibility_rank(db,code_id,responsibility)
    code=db.execute('SELECT personnel_category FROM military_codes WHERE military_code_id=?',(code_id,)).fetchone()
    if code is None:
        return []
    if family is not None and {'enlisted':'E','officer':'O','warrant_officer':'W'}.get(code[0],family)!=family:
        raise ValueError('The selected pay grade does not match this code\'s personnel category')
    conditions=['c.military_code_id=?'];params=[code_id]
    if description_ids is not None:
        selected=list(dict.fromkeys(description_ids))
        if not selected:
            return []
        conditions.append('c.description_id IN ('+','.join('?' for _ in selected)+')');params.extend(selected)
    else:
        conditions.append("c.scope IN ('occupation','skill_level')")
    if level is not None:
        # The responsibility in the role selects its skill level and every level below.
        conditions.append("(c.scope<>'skill_level' OR l.level_rank<=?)");params.append(level)
    else:
        # Without one, Army level-specific duties appear only at the selected grade.
        conditions.append("(c.scope<>'skill_level' OR EXISTS (SELECT 1 FROM military_rank_evidence r "
                          "WHERE r.description_id=c.description_id AND r.grade_family=? AND ? BETWEEN r.minimum_grade AND r.maximum_grade))")
        params.extend((family,number))
    if grade is not None and level is None:
        conditions.append("NOT (c.scope='occupation' AND c.source_id='army_enlisted' AND EXISTS "
                          "(SELECT 1 FROM military_code_descriptions x JOIN military_descriptions d USING(description_id) "
                          "WHERE x.military_code_id=c.military_code_id AND d.scope='skill_level'))")
    return records(db.execute('SELECT c.*,s.url AS source_url,l.level_rank,l.level_label FROM military_skill_candidates c '
                              'JOIN military_public_sources s USING(source_id) '
                              'LEFT JOIN military_description_levels l ON l.description_id=c.description_id WHERE '+' AND '.join(conditions)+
                              ' ORDER BY c.scope,c.scope_label,c.category_id,c.label',params))


def role_skill_candidates(db, code_id, grade=None, description_id=None, responsibility=None):
    """Unique scored capabilities from the MOS baseline and selected duty text."""
    rows = skill_candidates(db, code_id, grade, responsibility=responsibility)
    if description_id and description_id != 'mos':
        rows += skill_candidates(db, code_id, grade, [description_id])
    categories = {'essential_skills','transferable_skills','knowledge',
                  'work_activities','detailed_activities','tasks','software'}
    result = {}
    for row in rows:
        if row['category_id'] not in categories:
            continue
        item = result.setdefault(row['feature_id'], {
            'feature_id': row['feature_id'], 'label': row['label'],
            'category_id': row['category_id'], 'evidence': []})
        evidence = {key: row[key] for key in
                    ('description_id','scope','scope_label','source_url','source_locator','evidence_text')}
        if evidence not in item['evidence']:
            item['evidence'].append(evidence)
    return sorted(result.values(), key=lambda item: (item['label'].casefold(), item['feature_id']))


def profile(db, code_id, grade=None, responsibility=None):
    parse_grade(grade)
    code_id=resolve_code_id(db,code_id)
    code=db.execute('SELECT c.*,t.code_system FROM military_codes c JOIN military_service_code_types t USING(service_code) '
                    'WHERE military_code_id=?',(code_id,)).fetchone()
    if code is None:
        return None
    descriptions=records(db.execute('SELECT d.*,s.url AS source_url,s.published_date FROM military_code_descriptions cd '
                                    'JOIN military_descriptions d USING(description_id) JOIN military_public_sources s USING(source_id) '
                                    'WHERE cd.military_code_id=? ORDER BY d.scope,d.scope_label',(code_id,)))
    return {'occupation':dict(code),'selected_grade':grade,'descriptions':descriptions,
            'rank_evidence':records(db.execute('SELECT r.*,s.url AS source_url FROM military_rank_evidence r JOIN military_public_sources s USING(source_id) WHERE military_code_id=?',(code_id,))),
            'skill_levels':skill_levels(db,code_id,responsibility),
            'skill_candidates':skill_candidates(db,code_id,grade,responsibility=responsibility),
            'civilian_crosswalk':records(db.execute('SELECT l.*,o.title,s.url AS source_url FROM military_civilian_links l LEFT JOIN occupations o USING(soc_code) JOIN military_public_sources s USING(source_id) WHERE military_code_id=? ORDER BY l.source_soc_code,l.source_id',(code_id,))),
            'coverage_issues':records(db.execute('SELECT kind,detail FROM military_coverage_issues WHERE military_code_id=?',(code_id,))),
            'interpretation':'Description mappings are inferred candidates. Crosswalk links do not prove possession of civilian skills. No proficiency, years of experience, or held credentials are assigned.'}


def projected_features(db,code_id,category_id=None,limit=50,offset=0):
    pagination(limit,offset)
    where='c.military_code_id=?';params=[code_id]
    if category_id:
        where+=' AND f.category_id=?';params.append(category_id)
    return records(db.execute('SELECT DISTINCT c.feature_id,f.label,f.category_id,c.soc_code,c.source_id,c.mapping_method,c.review_status '
                              'FROM military_crosswalk_feature_candidates c JOIN features f USING(feature_id) WHERE '+where+
                              ' ORDER BY f.category_id,f.label,c.soc_code LIMIT ? OFFSET ?',(*params,limit,offset)))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database',type=Path,default=DEFAULT_DATABASE)
    parser.add_argument('--branch')
    parser.add_argument('--code')
    parser.add_argument('--query',default='')
    parser.add_argument('--personnel',choices=['enlisted','officer','warrant_officer'])
    parser.add_argument('--grade')
    parser.add_argument('--include-obsolete',action='store_true')
    parser.add_argument('--include-auxiliary',action='store_true')
    parser.add_argument('--limit',type=int,default=50)
    parser.add_argument('--offset',type=int,default=0)
    args=parser.parse_args()
    with connect(args.database) as db:
        if args.code:
            query='SELECT military_code_id FROM military_codes WHERE upper(code)=upper(?)';params=[args.code]
            if args.branch:
                query+=' AND lower(branch)=lower(?)';params.append(args.branch)
            if args.personnel:
                query+=' AND personnel_category=?';params.append(args.personnel)
            result=[profile(db,row[0],args.grade) for row in db.execute(query,params).fetchall()]
        elif args.branch or args.query or args.personnel:
            result=search_codes(db,args.branch,args.query,args.personnel,args.include_obsolete,args.include_auxiliary,args.limit,args.offset)
        else:
            result=coverage(db)
        print(json.dumps(result,indent=2,ensure_ascii=True))


if __name__=='__main__':
    main()
