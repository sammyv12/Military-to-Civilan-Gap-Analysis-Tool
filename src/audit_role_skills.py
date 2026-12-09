"""Report source-description skill coverage for every described military job title."""
import csv
import json
from .catalog import connect
from .build_catalog import ROOT, DEFAULT_DATABASE


def audit():
    with connect(DEFAULT_DATABASE) as db:
        rows = [dict(row) for row in db.execute("""
            SELECT d.description_id,d.branch,d.title,d.scope,d.scope_label,
                   s.url AS source_url,d.source_locator,
                   count(DISTINCT CASE WHEN f.category_id IN
                       ('essential_skills','transferable_skills','knowledge','work_activities',
                        'detailed_activities','tasks','software') THEN f.feature_id END) AS skill_count
            FROM military_descriptions d JOIN military_public_sources s USING(source_id)
            LEFT JOIN military_description_features m USING(description_id)
            LEFT JOIN features f USING(feature_id)
            WHERE d.scope<>'additional_qualification'
            GROUP BY d.description_id ORDER BY d.branch,d.title,d.scope_label
        """)]
        errors = []
        if db.execute('PRAGMA foreign_key_check').fetchone():
            errors.append('Dangling foreign key')
        if db.execute("SELECT 1 FROM military_description_features WHERE trim(evidence_text)='' LIMIT 1").fetchone():
            errors.append('Mapping without evidence')
        if db.execute("SELECT 1 FROM military_public_sources WHERE public_access<>1 OR url NOT LIKE 'https://%' LIMIT 1").fetchone():
            errors.append('Source without public HTTPS provenance')
    for row in rows:
        row['status'] = 'mapped_candidates' if row['skill_count'] else 'pending_supported_mapping'
    report = {'described_job_records':len(rows),
              'records_with_scored_skill_candidates':sum(bool(r['skill_count']) for r in rows),
              'pending_supported_mapping':sum(not r['skill_count'] for r in rows), 'errors':errors,
              'scope':'Every occupation, duty, and skill-level description. Qualification-only identifiers are excluded from default job skills. Candidates require user confirmation; pending records can include administrative codes or descriptions without mappable curriculum/duty content.'}
    (ROOT/'docs/military_job_title_skill_audit.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    with (ROOT/'docs/military_job_title_skill_audit.csv').open('w',encoding='utf-8-sig',newline='') as output:
        writer=csv.DictWriter(output,fieldnames=list(rows[0]))
        writer.writeheader(); writer.writerows(rows)
    print(json.dumps(report,indent=2))
    if errors: raise SystemExit(1)


if __name__=='__main__': audit()
