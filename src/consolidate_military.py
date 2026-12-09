"""Merge redundant military job codes so each job appears once, as one MOS.

A job code is redundant when another active code in the same branch and
personnel category is the same job:

- every skill level of an Air/Space Force specialty (1C111, 1C131 ... 1C191,
  CEM 1C100, the generic 1C1X1 and directory copies such as 42B1*) is one
  specialty, kept as one MOS shown with its full code (1C1X1, 42BX);
- shredout variants that carry no description of their own (61C1M ... 61C4Z
  repeat the 61CX text) fold into their specialty;
- the same rating or NEC listed under two code systems (Coast Guard 100/BM,
  Navy 001307/AC).

What differs between skill levels is kept, under the one MOS: each level's
published requirements become a skill-level description tagged in
military_description_levels with its level. The person's responsibility in the
role (entry ... executive) picks the level, so higher responsibility adds that
level's skills on top of the specialty's shared ones. Army skill levels 1-6 are
tagged the same way.

Codes that share a title but carry different official descriptions (e.g. Army
140A/140K/140L) are not merged. Merged codes keep nothing of their own:
descriptions, civilian links, rank evidence, observations and researched skills
move to the kept code, and the removed ID is recorded in military_code_aliases
so saved profiles and searches for the old code still resolve.
Obsolete and auxiliary (non-occupation) code systems are left untouched.
"""

from collections import defaultdict
import json
import re
import sqlite3

from .build_catalog import DEFAULT_DATABASE

ENLISTED_LEVELS = {'1': (1, 'Helper (1-level)'), '3': (3, 'Apprentice (3-level)'), '5': (5, 'Journeyman (5-level)'),
                   '7': (7, 'Craftsman (7-level)'), '9': (9, 'Superintendent (9-level)'),
                   'CEM': (10, 'Chief Enlisted Manager (CEM)')}
OFFICER_LEVELS = {'1': (1, 'Entry (1)'), '2': (2, 'Intermediate (2)'), '3': (3, 'Qualified (3)'), '4': (4, 'Staff (4)')}
LEVEL_WORDS = r'(?<=\w)\s+(?:Helper|Apprentice|Journeyman|Craftsman|Superintendent|Manager|Chief Enlisted Manager|CEM)\s*$'
CODE_PREFIX = r'^\d[A-Z]\d{3}[A-Z]?,\s*'
SMALL_WORDS = {'a', 'an', 'and', 'as', 'at', 'by', 'for', 'in', 'of', 'on', 'or', 'the', 'to', 'with'}

TABLES_SQL = """
CREATE TABLE IF NOT EXISTS military_code_aliases (
    alias_code_id TEXT PRIMARY KEY, canonical_code_id TEXT NOT NULL REFERENCES military_codes,
    alias_code TEXT NOT NULL, alias_title TEXT NOT NULL, reason TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS military_code_aliases_canonical ON military_code_aliases(canonical_code_id);
CREATE TABLE IF NOT EXISTS military_description_levels (
    description_id TEXT PRIMARY KEY REFERENCES military_descriptions,
    level_rank INTEGER NOT NULL, level_label TEXT NOT NULL
);
DROP TABLE IF EXISTS military_code_levels;
-- Merging moves and deletes thousands of codes; without these, each delete
-- scans every table that references military_codes.
CREATE INDEX IF NOT EXISTS military_rank_evidence_code ON military_rank_evidence(military_code_id);
CREATE INDEX IF NOT EXISTS military_code_observations_code ON military_code_observations(military_code_id);
CREATE INDEX IF NOT EXISTS military_coverage_issues_code ON military_coverage_issues(military_code_id);
CREATE INDEX IF NOT EXISTS military_civilian_links_code ON military_civilian_links(military_code_id);
"""


def normalize_title(title):
    title = re.sub(r'\(\s*effective \d+\s*\)', '', title.casefold())
    return re.sub(r'[^a-z0-9]+', ' ', title).strip()


def air_force_level(branch, category, code):
    """(stem, shredout, level) for an Air/Space Force AFSC, or None if not one.

    The stem is the code without its skill-level digit and "*" (1C151 -> 1C11),
    so every level of one specialty shares a stem whatever its printed title.

    Level is 'generic' for X codes. Special duty and reporting identifiers
    (8xxxx/9xxxx) have no skill levels and return None.
    """
    if branch not in ('Air Force', 'Space Force'):
        return None
    code = code.strip()
    if category == 'enlisted':
        match = re.fullmatch(r'([1-7][A-Z]\d)([0-9X])([0-9X])([A-Z]?)\*?', code)
        if not match:
            return None
        stem = match[1] + match[3]
        if match[2] == 'X':
            return stem, match[4], 'generic'
        if match[2] == '0' and match[3] == '0':
            return stem, match[4], 'CEM'
        return (stem, match[4], match[2]) if match[2] in ENLISTED_LEVELS else None
    match = re.fullmatch(r'(\d\d[A-Z])([0-9X])\*?([A-Z]?)\*?', code)
    if not match:
        return None
    return match[1], match[3], 'generic' if match[2] == 'X' else match[2]


def specialty_code(category, stem, shredout):
    """The full specialty code without a skill level: 1C11 -> 1C1X1, 42B -> 42BX."""
    return (stem[:3] + 'X' + stem[3] if category == 'enlisted' else stem + 'X') + shredout


def level_label(category, level):
    table = ENLISTED_LEVELS if category == 'enlisted' else OFFICER_LEVELS
    return table.get(level)


def known_acronyms(db):
    """Upper-case words that titles never write any other way (IT, RPA, CBRN).

    A word also written in lower or title case somewhere (AIRCRAFT/Aircraft) is
    an ordinary word printed in capitals, not an acronym.
    """
    upper, other = set(), set()
    for (title,) in db.execute('SELECT title FROM military_codes UNION SELECT title FROM military_descriptions'):
        mixed = bool(re.search(r'[a-z]', title))
        for word in re.findall(r"[A-Za-z0-9']+", title):
            if word.isupper() and len(word) > 1:
                if mixed:
                    upper.add(word)
            else:
                other.add(word.casefold())
    return {word for word in upper if word.casefold() not in other and word.casefold() not in SMALL_WORDS}


def simplify_title(title, acronyms):
    """Plain job title: no branch suffix or effective date, and title case for ALL-CAPS text."""
    title = re.sub(r'\s*\(\s*effective[^)]*\)', '', title, flags=re.I)
    title = re.sub(r'\s+-\s+U\.?\s?S\.? (?:Air Force|Army|Navy|Marine Corps|Space Force|Coast Guard)\s*$', '', title)
    title = re.sub(CODE_PREFIX, '', title)  # "1A114, Helper ..." from PDF extraction
    title = re.sub(r'\s+', ' ', title).strip()
    all_caps = not re.search(r'[a-z]', title)

    def word(match):
        text = match.group(0)
        # Capitals stay for acronyms, codes and, in a mixed-case title, short words.
        if text in acronyms or re.search(r'\d', text) or not text.isupper() or (not all_caps and len(text) <= 3):
            return text
        if text.casefold() in SMALL_WORDS and match.start() > 0:
            return text.casefold()
        return text.capitalize()
    return re.sub(r"[A-Za-z0-9']+", word, title)


def own_descriptions(db, code_id):
    """Description content (source and text), so one page stored twice counts once."""
    return {row for row in db.execute(
        "SELECT d.source_id, d.duties FROM military_code_descriptions JOIN military_descriptions d USING(description_id) "
        "WHERE military_code_id=? AND d.scope IN ('occupation','skill_level')", (code_id,))}


def preference(db, row):
    """Sort key: the code people recognize and the best-documented record wins."""
    code_id, code, status = row['id'], row['code'], row['status']
    links = db.execute('SELECT COUNT(*) FROM military_code_descriptions WHERE military_code_id=?', (code_id,)).fetchone()[0]
    return ('*' in code, -links, not re.search(r'[A-Z]', code), status != 'active_in_snapshot', len(code), code)


def move(db, alias, canonical):
    """Give canonical every record attached to alias, then delete alias's rows.

    A description whose text the canonical code already has (each skill level
    stores its own copy of the shared specialty text) is not linked twice.
    """
    db.execute("""
        INSERT OR IGNORE INTO military_code_descriptions
        SELECT ?, a.description_id, a.link_method
        FROM military_code_descriptions a JOIN military_descriptions d USING(description_id)
        WHERE a.military_code_id=? AND NOT EXISTS (
          SELECT 1 FROM military_code_descriptions k JOIN military_descriptions e USING(description_id)
          WHERE k.military_code_id=? AND e.source_id=d.source_id AND e.scope=d.scope
            AND e.duties=d.duties AND e.qualifications=d.qualifications)
    """, (canonical, alias, canonical))
    db.execute('INSERT OR IGNORE INTO military_civilian_links SELECT ?,source_soc_code,soc_code,source_id,source_locator,relationship '
               'FROM military_civilian_links WHERE military_code_id=?', (canonical, alias))
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='military_researched_features'").fetchone():
        db.execute('INSERT OR IGNORE INTO military_researched_features SELECT ?,feature_id,evidence_basis,evidence_text,'
                   'source_urls,researched_on,review_status FROM military_researched_features WHERE military_code_id=?',
                   (canonical, alias))
    db.execute('UPDATE military_rank_evidence SET military_code_id=? WHERE military_code_id=?', (canonical, alias))
    db.execute('UPDATE military_code_observations SET military_code_id=? WHERE military_code_id=?', (canonical, alias))
    db.execute('UPDATE military_coverage_issues SET military_code_id=? WHERE military_code_id=?', (canonical, alias))
    for table in ('military_code_descriptions', 'military_civilian_links', 'military_researched_features'):
        if db.execute('SELECT 1 FROM sqlite_master WHERE name=?', (table,)).fetchone():
            db.execute(f'DELETE FROM {table} WHERE military_code_id=?', (alias,))


def remove(db, alias, canonical, reason):
    code, title = db.execute('SELECT code,title FROM military_codes WHERE military_code_id=?', (alias,)).fetchone()
    move(db, alias, canonical)
    db.execute('UPDATE military_code_aliases SET canonical_code_id=? WHERE canonical_code_id=?', (canonical, alias))
    db.execute('INSERT OR REPLACE INTO military_code_aliases VALUES (?,?,?,?,?)', (alias, canonical, code, title, reason))
    db.execute('DELETE FROM military_codes WHERE military_code_id=?', (alias,))


def tag_levels(db, code_id, category, level):
    """Tag a skill-level code's own requirement text with its level before it merges."""
    label = level_label(category, level)
    if not label:
        return
    db.execute("""
        INSERT OR IGNORE INTO military_description_levels
        SELECT description_id, ?, ? FROM military_code_descriptions JOIN military_descriptions d USING(description_id)
        WHERE military_code_id=? AND d.scope='skill_level'
    """, (*label, code_id))


def merge_specialty(db, members, category, stem, shredout):
    """Every level of one AFSC becomes one MOS; returns the kept row."""
    generics = sorted((row for row in members if row['level'] == 'generic'), key=lambda row: preference(db, row))
    leveled = sorted((row for row in members if row['level'] != 'generic'),
                     key=lambda row: ((level_label(category, row['level']) or (99,))[0], preference(db, row)))
    for row in leveled:
        tag_levels(db, row['id'], category, row['level'])
    canonical = (generics or leveled)[0]
    # A level's printed title often names the level ("Airfield Management Helper").
    titles = [re.sub(CODE_PREFIX, '', row['title']) for row in [canonical, *members]]
    titles = [re.sub(LEVEL_WORDS, '', title, flags=re.I) or title for title in titles]
    titles = sorted(dict.fromkeys(titles), key=lambda title: (not re.search(r'[a-z]', title),
                                                             len(re.findall(r'\b[A-Z]{4,}\b', title))))
    for row in members:
        if row is not canonical:
            remove(db, row['id'], canonical['id'], 'Skill level or copy of specialty ' + specialty_code(category, stem, shredout))
    code = specialty_code(category, stem, shredout)
    clash = db.execute('SELECT 1 FROM military_codes WHERE code=? AND branch=? AND personnel_category=? AND military_code_id<>?',
                       (code, canonical['branch'], category, canonical['id'])).fetchone()
    db.execute('UPDATE military_codes SET code=?, title=? WHERE military_code_id=?',
               (canonical['code'] if clash else code, titles[0], canonical['id']))
    canonical.update(code=code, title=titles[0])
    return canonical, len(members) - 1


def consolidate(db):
    db.executescript(TABLES_SQL)
    db.execute('DELETE FROM military_code_aliases')
    db.execute('DELETE FROM military_description_levels')
    rows = [dict(zip(('id', 'branch', 'category', 'code', 'title', 'status'), row)) for row in db.execute(
        "SELECT c.military_code_id,c.branch,c.personnel_category,c.code,c.title,c.source_status "
        "FROM military_codes c JOIN military_service_code_types t USING(service_code) "
        "WHERE c.source_status<>'obsolete_in_snapshot' AND t.primary_occupation_family=1")]
    specialties, same_title, cems = defaultdict(list), defaultdict(list), []
    for row in rows:
        parsed = air_force_level(row['branch'], row['category'], row['code'])
        row['level'] = parsed[2] if parsed else None
        # Air/Space Force specialties group by code structure (titles vary by
        # source and PDF extraction); everything else by exact job title.
        if parsed and parsed[2] == 'CEM':
            cems.append(row)
        elif parsed:
            specialties[(row['branch'], row['category'], parsed[0], parsed[1])].append(row)
        else:
            same_title[(row['branch'], row['category'], normalize_title(row['title']))].append(row)

    removed = defaultdict(int)
    kept = {}
    for (branch, category, stem, shredout), members in specialties.items():
        kept[(branch, category, stem, shredout)], count = merge_specialty(db, members, category, stem, shredout)
        removed[branch] += count
    # A Chief Enlisted Manager code (1C100) caps the specialties sharing its
    # first three characters; when that is a single specialty it is its top level.
    for row in cems:
        # Same stem first (2A300 -> 2A3X0), else the one specialty with its prefix.
        stem = air_force_level(row['branch'], row['category'], row['code'])[0]
        targets = [kept[key] for key in kept if key == (row['branch'], row['category'], stem, '')]
        targets = targets or [kept[key] for key in kept if key[:2] == (row['branch'], row['category'])
                              and key[2][:3] == row['code'][:3] and not key[3]]
        if len(targets) == 1:
            tag_levels(db, row['id'], row['category'], 'CEM')
            remove(db, row['id'], targets[0]['id'], 'Chief Enlisted Manager level of ' + targets[0]['code'])
            removed[row['branch']] += 1
        else:
            # A CEM over several specialties stays its own MOS; copies (1A100*) merge.
            same = kept.setdefault((row['branch'], row['category'], stem, 'CEM'), row)
            if same is not row:
                keep, drop = sorted((same, row), key=lambda item: preference(db, item))
                remove(db, drop['id'], keep['id'], 'Same job as ' + keep['code'])
                kept[(row['branch'], row['category'], stem, 'CEM')] = keep
                removed[row['branch']] += 1
    # Shredouts without a description of their own are the specialty itself.
    for (branch, category, stem, shredout), row in kept.items():
        base = kept.get((branch, category, stem, ''))
        if shredout and base and own_descriptions(db, row['id']) <= own_descriptions(db, base['id']):
            remove(db, row['id'], base['id'], 'Shredout with the same description as ' + base['code'])
            removed[branch] += 1

    for (branch, *_), members in same_title.items():
        if len(members) < 2:
            continue
        members.sort(key=lambda row: preference(db, row))
        canonical, canonical_descriptions = members[0], own_descriptions(db, members[0]['id'])
        for row in members[1:]:
            descriptions = own_descriptions(db, row['id'])
            # Only merge when the records do not carry different official
            # descriptions of their own (Army 140A/140K/140L stay apart).
            if descriptions and canonical_descriptions and not descriptions & canonical_descriptions:
                continue
            remove(db, row['id'], canonical['id'], 'Same job as ' + canonical['code'])
            canonical_descriptions |= descriptions
            removed[branch] += 1

    # Army skill levels 1-6 stay descriptions of the one MOS, tagged by level.
    db.execute("""
        INSERT OR IGNORE INTO military_description_levels
        SELECT description_id, CAST(substr(scope_label, 18) AS INTEGER), 'Skill level ' || substr(scope_label, 18)
        FROM military_descriptions WHERE scope='skill_level' AND scope_label GLOB 'Army skill level [1-9]'
    """)

    acronyms = known_acronyms(db)
    for table, key in (('military_codes', 'military_code_id'), ('military_descriptions', 'description_id')):
        for row_id, title in db.execute(f'SELECT {key}, title FROM {table}').fetchall():
            simple = simplify_title(title, acronyms)
            if simple != title:
                db.execute(f'UPDATE {table} SET title=? WHERE {key}=?', (simple, row_id))
    return {'removed_by_branch': dict(sorted(removed.items())),
            'removed': sum(removed.values()),
            'level_descriptions': db.execute('SELECT COUNT(*) FROM military_description_levels').fetchone()[0]}


def main():
    db = sqlite3.connect(DEFAULT_DATABASE)
    db.execute('PRAGMA foreign_keys=ON')
    try:
        with db:
            report = consolidate(db)
            if db.execute('PRAGMA foreign_key_check').fetchone():
                raise ValueError('Consolidation left dangling references')
            print(json.dumps(report, indent=2))
    finally:
        db.close()


if __name__ == '__main__':
    main()
