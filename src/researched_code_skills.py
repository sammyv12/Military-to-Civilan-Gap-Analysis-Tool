"""Load researched skill baselines into military_researched_features.

Runs as part of the military build, or on its own against an existing catalog:
python -m src.researched_code_skills
"""

import json
import sqlite3

from .build_catalog import DEFAULT_DATABASE
from .researched_code_skills_data import ENTRIES

RESEARCHED_ON = '2026-12-03'
LABEL_CATEGORIES = ('essential_skills', 'transferable_skills', 'knowledge', 'work_activities')
TABLE_SQL = """
CREATE TABLE IF NOT EXISTS military_researched_features (
    military_code_id TEXT NOT NULL REFERENCES military_codes,
    feature_id TEXT NOT NULL REFERENCES features,
    evidence_basis TEXT NOT NULL CHECK(evidence_basis IN ('official_text','official_web','program_context')),
    evidence_text TEXT NOT NULL, source_urls TEXT NOT NULL, researched_on TEXT NOT NULL,
    review_status TEXT NOT NULL DEFAULT 'candidate' CHECK(review_status IN ('candidate','reviewed','rejected')),
    PRIMARY KEY(military_code_id,feature_id)
)"""


def resolve(db, skill):
    """Return the feature ID for a catalog label (or pass through an explicit ID)."""
    if skill.startswith('element:'):
        if not db.execute('SELECT 1 FROM features WHERE feature_id=?', (skill,)).fetchone():
            raise ValueError(f'Unknown feature {skill}')
        return skill
    rows = db.execute(
        # Taxonomy parent headings (e.g. knowledge 2.C.3) share labels with leaves
        # and are hidden by the picker, so only leaf features qualify.
        f"SELECT feature_id FROM features f WHERE label=? AND category_id IN ({','.join('?' * len(LABEL_CATEGORIES))}) "
        "AND (f.category_id='work_activities' OR NOT EXISTS (SELECT 1 FROM elements e WHERE e.parent_id=f.element_id))",
        (skill, *LABEL_CATEGORIES)).fetchall()
    if len(rows) != 1:
        raise ValueError(f'Skill label {skill!r} matches {len(rows)} catalog features')
    return rows[0][0]


def apply(db):
    db.execute(TABLE_SQL)
    db.execute('DELETE FROM military_researched_features')
    missing = []
    for entry in ENTRIES:
        if len(entry['skills']) < 3 or not entry['sources'] or not entry['evidence'].strip():
            raise ValueError(f"Entry for {entry['codes']} needs 3+ skills, sources and evidence")
        features = list(dict.fromkeys(resolve(db, skill) for skill in entry['skills']))
        for code_id in entry['codes']:
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='military_code_aliases'").fetchone():
                alias = db.execute('SELECT canonical_code_id FROM military_code_aliases WHERE alias_code_id=?',
                                   (code_id,)).fetchone()
                code_id = alias[0] if alias else code_id
            if not db.execute('SELECT 1 FROM military_codes WHERE military_code_id=?', (code_id,)).fetchone():
                missing.append(code_id)
                continue
            db.executemany(
                'INSERT OR IGNORE INTO military_researched_features '
                '(military_code_id,feature_id,evidence_basis,evidence_text,source_urls,researched_on) VALUES (?,?,?,?,?,?)',
                [(code_id, fid, entry['basis'], entry['evidence'], json.dumps(entry['sources']), RESEARCHED_ON)
                 for fid in features])
    if missing:
        raise ValueError('Researched entries reference absent codes: ' + ', '.join(missing))
    return {'codes': db.execute('SELECT COUNT(DISTINCT military_code_id) FROM military_researched_features').fetchone()[0],
            'links': db.execute('SELECT COUNT(*) FROM military_researched_features').fetchone()[0]}


def main():
    db = sqlite3.connect(DEFAULT_DATABASE)
    db.execute('PRAGMA foreign_keys=ON')
    try:
        with db:
            print(json.dumps(apply(db)))
    finally:
        db.close()


if __name__ == '__main__':
    main()
