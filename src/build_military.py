"""Import public military code snapshots and source-grounded skill candidates.

Run offline after fetching sources: python -m src.build_military
Only generated military tables are refreshed. Civilian and user records survive.
"""

import argparse
import bisect
from collections import defaultdict
import csv
from datetime import datetime, timezone
import fnmatch
import hashlib
import html
from html.parser import HTMLParser
import io
import json
from pathlib import Path
import re
import sqlite3
from zipfile import ZipFile

from .build_catalog import DEFAULT_DATABASE, ROOT, clean
from .military_rules import RULES, VERSION
from .rebuild_progress import Progress
from .xlsx_reader import iter_rows, open_workbook

SERVICE_TYPES = {
    'A': ('Army', 'Army AOC / MOS / reporting code', 1),
    'C': ('Coast Guard', 'Coast Guard occupation code', 1),
    'F': ('Air Force', 'Air Force specialty code', 1),
    'H': ('Space Force', 'Space Force specialty code', 1),
    'J': ('Army', 'Additional skill identifier', 0),
    'L': ('Space Force', 'Prefix', 0),
    'M': ('Marine Corps', 'Military occupational specialty', 1),
    'N': ('Navy', 'Rating / NEC / NEBC / NOBC', 1),
    'O': ('Space Force', 'Officer activity code', 0),
    'P': ('Navy', 'Officer designator', 1),
    'Q': ('Army', 'Special qualification identifier', 0),
    'S': ('Navy', 'Officer subspecialty', 0),
    'U': ('Space Force', 'Special experience identifier', 0),
    'V': ('Navy', 'Additional qualification designator', 0),
    'X': ('Air Force', 'Prefix', 0),
    'Y': ('Air Force', 'Special experience identifier', 0),
    'Z': ('Air Force', 'Officer activity code', 0),
}
PERSONNEL = {'E': 'enlisted', 'O': 'officer', 'W': 'warrant_officer'}
WEB_DOCUMENTS = {
    'army_enlisted_identifiers': ('Army Chapter 12, enlisted SQI and ASI specifications', 'U.S. Army', '2025-12-04', 5506),
    'army_officer_identifiers': ('Army Chapter 4, officer skill identifier specifications', 'U.S. Army', '2025-12-04', 5095),
    'army_enlisted': ('Army enlisted MOS specifications, public consolidation', 'U.S. Army', '2025-12-04', 14120),
    'army_warrant': ('Army warrant officer MOS specifications', 'U.S. Army', '2025-12-04', 6987),
    'army_officer': ('Army officer branches and functional areas', 'U.S. Army', '2025-12-04', 8273),
    'army_classification': ('Army enlisted classification system, Table 9-2', 'U.S. Army', '2025-12-04', 2341),
    'marine_fy27': ('NAVMC 1200.1M, effective October 1, 2026', 'U.S. Marine Corps', '2026-03-02', 33539),
    'navy_nec': ('NAVPERS 18068F Volume II, April 2025 archive', 'U.S. Navy', '2025-04', 29744),
}
MARINE_GRADES = {
    'pvt':('E',1),'pfc':('E',2),'lcpl':('E',3),'cpl':('E',4),'sgt':('E',5),
    'ssgt':('E',6),'gysgt':('E',7),'msgt':('E',8),'1stsgt':('E',8),
    'mgysgt':('E',9),'sgtmaj':('E',9),'wo':('W',1),'wo1':('W',1),
    'cwo2':('W',2),'cwo3':('W',3),'cwo4':('W',4),'cwo5':('W',5),
    '2ndlt':('O',1),'1stlt':('O',2),'capt':('O',3),'maj':('O',4),
    'ltcol':('O',5),'col':('O',6),'bgen':('O',7),'majgen':('O',8),
    'ltgen':('O',9),'gen':('O',10),
}


# PDF change markers (★ and private-use glyphs such as U+F0EA) are not part of titles or text.
CHANGE_MARKERS = {code: None for code in [0x2605, *range(0xF000, 0xF100)]}


def compact(text):
    return ' '.join((text or '').replace('\x02','-').translate(CHANGE_MARKERS).split())


def identity(svc, personnel, code):
    return f'{svc}:{personnel}:{code}'


def title_key(text):
    return re.sub(r'[^a-z0-9]', '', text.casefold())


class PlainText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ('script','style','nav','footer','header','select'):
            self.skip += 1
        if not self.skip and tag in ('h1','h2','h3','h4','p','li','br','section'):
            self.parts.append('\n')

    def handle_endtag(self, tag):
        if tag in ('script','style','nav','footer','header','select'):
            self.skip = max(0,self.skip-1)

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def plain(text):
    parser = PlainText()
    parser.feed(text)
    return '\n'.join(compact(line) for line in ''.join(parser.parts).splitlines() if compact(line))


def execute_schema(db):
    statement = ''
    for line in Path(__file__).with_name('military_schema.sql').read_text(encoding='utf-8').splitlines():
        statement += line + '\n'
        if sqlite3.complete_statement(statement):
            db.execute(statement)
            statement = ''


def source(db, root, source_id, path, title, publisher, date=None, method='download', url=None, note=''):
    path = Path(path)
    sidecar = path.with_name(path.name+'.source.json')
    metadata = json.loads(sidecar.read_text(encoding='utf-8')) if sidecar.exists() else {}
    if method == 'public_web_text':
        metadata = json.loads(path.read_text(encoding='utf-8'))
    with path.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    if metadata.get('sha256') and metadata['sha256'] != digest:
        raise ValueError(f'Source hash mismatch: {path}')
    db.execute('INSERT OR IGNORE INTO military_public_sources VALUES (?,?,?,?,?,?,?,?,?,?,?)',
               (source_id,title,publisher,url or metadata['url'],str(path.relative_to(root)),digest,
                metadata.get('retrieved_at_utc',datetime.now(timezone.utc).isoformat()),date,1,method,note))
    return source_id


def load_web_document(db, root, key):
    title, publisher, date, total = WEB_DOCUMENTS[key]
    directory = root/'sources/military'
    lines = {}
    metadata = None
    for path in sorted((directory/'web_text').glob(key+'_*.json')):
        if not re.fullmatch(re.escape(key)+r'_\d+\.json',path.name):
            continue
        item = json.loads(path.read_text(encoding='utf-8'))
        metadata = item
        for line in item['lines']:
            old = lines.get(line['line'])
            if old and old['text'] != line['text']:
                raise ValueError(f'Conflicting source extraction: {key} line {line["line"]}')
            lines[line['line']] = line
    missing = [i for i in range(total) if i not in lines]
    if missing:
        raise ValueError(f'{key}: incomplete public document extraction; {len(missing)} missing lines')
    snapshot = directory/(key+'.web.json')
    snapshot.write_text(json.dumps({'url':metadata['url'],'retrieved_at_utc':metadata['retrieved_at_utc'],
                                    'total_lines':total,'lines':[lines[i] for i in range(total)]},ensure_ascii=False),encoding='utf-8')
    source(db,root,key,snapshot,title,publisher,date,'public_web_text',metadata['url'],
           'Complete indexed public text, checked for missing lines. SHA-256 applies to extracted snapshot, not the PDF bytes.')
    text = '\n'.join(lines[i]['text'] for i in range(total))
    offsets, count = [], 0
    for i in range(total):
        offsets.append(count)
        count += len(lines[i]['text'])+1
    def locator(position):
        index = max(0,bisect.bisect_right(offsets,position)-1)
        page = lines[index].get('page')
        return f'PDF page {page}; extracted line {index}' if page else f'Extracted line {index}'
    return text, locator


def ensure_code(db, svc, mpc, code, title, sid, locator, status='listed_in_manual', date=None):
    if svc not in SERVICE_TYPES or not code or not title:
        raise ValueError(f'Invalid military code: {svc}/{mpc}/{code}/{title}')
    category = PERSONNEL.get(mpc,mpc if mpc in PERSONNEL.values() else 'unspecified')
    cid = identity(svc,category,code)
    db.execute('INSERT OR IGNORE INTO military_codes VALUES (?,?,?,?,?,?,?,?,?,?)',
               (cid,svc,SERVICE_TYPES[svc][0],code,category,compact(title),status,date,sid,locator))
    if status == 'listed_in_manual':
        db.execute("UPDATE military_codes SET title=?,source_status='listed_in_manual',status_as_of=?,primary_source_id=?,source_locator=? WHERE military_code_id=?",
                   (compact(title),date,sid,locator,cid))
    return cid


def add_description(db, cid, sid, locator, pattern, title, summary, duties, qualifications='', full_text=None,
                    scope='occupation', scope_label=None, link_method='exact_code'):
    branch, category = db.execute('SELECT branch,personnel_category FROM military_codes WHERE military_code_id=?',(cid,)).fetchone()
    did = sid+':'+hashlib.sha256(f'{branch}|{category}|{pattern}|{locator}|{scope}|{scope_label}'.encode()).hexdigest()[:24]
    db.execute('INSERT OR IGNORE INTO military_descriptions VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
               (did,branch,category,pattern,compact(title),scope,scope_label,compact(summary),compact(duties),
                compact(qualifications),full_text or summary+'\n'+duties+'\n'+qualifications,sid,locator))
    db.execute('INSERT OR IGNORE INTO military_code_descriptions VALUES (?,?,?)',(cid,did,link_method))
    return did


def add_rank(db,cid,did,kind,statement,sid,locator,family=None,minimum=None,maximum=None,level=None):
    db.execute('INSERT INTO military_rank_evidence(military_code_id,description_id,evidence_kind,grade_family,minimum_grade,maximum_grade,qualification_level,source_statement,source_id,source_locator) VALUES (?,?,?,?,?,?,?,?,?,?)',
               (cid,did,kind,family,minimum,maximum,level,compact(statement),sid,locator))


def add_civilian_link(db,cid,soc,sid,locator,relationship='published_crosswalk'):
    soc = clean(soc)
    if not soc or soc == '-':
        return
    resolved = db.execute('SELECT soc_code FROM occupations WHERE soc_code=?',(soc,)).fetchone()
    db.execute('INSERT OR IGNORE INTO military_civilian_links VALUES (?,?,?,?,?,?)',
               (cid,soc,resolved[0] if resolved else None,sid,locator,relationship))


def import_dmdc(db,root):
    path = root/'sources/military/military_crosswalk.zip'
    sid = source(db,root,'dmdc_2024',path,'DMDC Military Occupational Classification crosswalk, July 2024 / August 2024 release',
                 'Defense Manpower Data Center via O*NET','2024-08',note='Status A/O is as of this snapshot, not a current recruiting availability claim.')
    with ZipFile(path) as archive:
        name = next(n for n in archive.namelist() if n.lower().endswith('.csv'))
        rows = list(csv.DictReader(io.StringIO(archive.read(name).decode('utf-8-sig'))))
    grouped = defaultdict(list)
    for rownum,row in enumerate(rows,2):
        if row['SVC'] in SERVICE_TYPES and row['MPC'] in PERSONNEL:
            grouped[(row['SVC'],row['MPC'],row['MOC'])].append((rownum,row))
    for (svc,mpc,code), versions in grouped.items():
        rownum,best = max(versions,key=lambda item:(item[1]['STATUS']=='A',item[1]['SDATE'],item[1]['EDATE'],item[1]['XDATE']))
        cid = ensure_code(db,svc,mpc,code,best['MOC_TITLE'],sid,f'{name} row {rownum}',
                          'active_in_snapshot' if best['STATUS']=='A' else 'obsolete_in_snapshot','2024-08')
        for rownum,row in versions:
            locator=f'{name} row {rownum}'
            db.execute('INSERT INTO military_code_observations(military_code_id,source_id,locator,source_title,source_status,start_date,end_date,raw_json) VALUES (?,?,?,?,?,?,?,?)',
                       (cid,sid,locator,row['MOC_TITLE'],row['STATUS'],row['SDATE'],row['EDATE'],json.dumps(row)))
            for number in range(1,5):
                add_civilian_link(db,cid,row[f'ONET{number}'],sid,locator)
    db.execute('INSERT INTO military_build_metadata VALUES (?,?)',('dmdc_raw_rows',str(len(rows))))
    db.execute('INSERT INTO military_build_metadata VALUES (?,?)',('dmdc_nonmilitary_rows_excluded',str(len(rows)-sum(map(len,grouped.values())))))


def import_supplements(db,root):
    for filename,sid,label,date in [
        ('cool_supplemental_data.xlsx','cool_2024','DoD COOL supplemental codes and civilian links','2024-08'),
        ('citm_supplemental_data.xlsx','citm_2024','ASVAB Careers in the Military supplemental codes and links','2024-08'),
        ('army_ksa_crosswalk.xlsx','army_ksa_2017','RAND Army KSA civilian crosswalk','2017')]:
        path=root/'sources/military'/filename
        source(db,root,sid,path,label,'O*NET / U.S. Department of Labor',date)
        with open_workbook(path) as (archive,strings,sheets):
            for sheet,target in sheets:
                iterator=iter_rows(archive,strings,target)
                _,headers=next(iterator)
                for rownum,values in iterator:
                    row=dict(zip(headers,values))
                    svc,mpc,code,title=(('A','E',row['Army MOS Code'],row['Army MOS Title']) if sid=='army_ksa_2017'
                                        else (row['SVC'],row['MPC'],row['Code'],row['Title']))
                    if svc not in SERVICE_TYPES or mpc not in PERSONNEL:
                        raise ValueError(f'Unexpected supplemental service/category: {svc}/{mpc}')
                    locator=f'{sheet}!row {rownum}'
                    cid=ensure_code(db,svc,mpc,code,title,sid,locator,'supplemental_only',date)
                    db.execute('INSERT INTO military_code_observations(military_code_id,source_id,locator,source_title,raw_json) VALUES (?,?,?,?,?)',
                               (cid,sid,locator,title,json.dumps(row)))
                    if row.get('O*NET-SOC Code'):
                        add_civilian_link(db,cid,row['O*NET-SOC Code'],sid,locator)


def army_skill_grades(text):
    """Parse Table 9-2; do not assume historical E8/E9 groupings."""
    result={}
    start=text.rfind('Definition of Enlisted Skill Levels')
    if start<0:
        raise ValueError('Army Table 9-2 missing')
    for m in re.finditer(r'(?m)^([0-6])\s+E([1-9])(?:\s*[-–]\s*E?([1-9]))?\s+\([^\n]+',text[start:start+6000]):
        result[m[1]]=(int(m[2]),int(m[3] or m[2]),m[0])
    if set(result)!=set('0123456'):
        raise ValueError(f'Incomplete Army skill-level grade table: {result}')
    return result


def import_army(db,root):
    classification,_=load_web_document(db,root,'army_classification')
    grades=army_skill_grades(classification)
    for key,mpc,pattern in [
        ('army_enlisted','E',r'\b10-([0-9]{2}[A-Z])\.\s*'),
        ('army_warrant','W',r'\b8-([0-9]{3}[A-Z])\.\s*')]:
        text,locate=load_web_document(db,root,key)
        headings=list(re.finditer(pattern,text))
        for index,heading in enumerate(headings):
            block=text[heading.end():headings[index+1].start() if index+1<len(headings) else len(text)]
            # Every heading is a boundary even when its title format differs.
            # Requiring a repeated MOS code previously missed ordinary headings.
            if mpc=='E':
                title_end=re.search(r'\ba\.\s*Major duties\.?\s*',block,re.I)
                if not title_end or title_end.start()>1500:
                    continue
                title=compact(block[:title_end.start()])
            else:
                if len(block)<100:
                    continue
                title=compact(block.split('\n',1)[0])
            title=re.sub(r'^(?:(?:Military Occupational Specialty|MOS)\s+)?'+heading[1]+r'\s*[-–—]+\s*','',title)
            code=heading[1];locator=locate(heading.start())
            cid=ensure_code(db,'A',mpc,code,title,key,locator,date='2025-12-04')
            if mpc=='E':
                major=re.search(r'\ba\.\s*Major duties\.?\s*',block,re.I)
                stop=re.search(r'\bb\.\s+',block,re.I)
                duty=block[major.end() if major else 0:stop.start() if stop else len(block)]
                qualifications=block[stop.start():] if stop else ''
                levels=list(re.finditer(r'(?:\(\d+\)\s*)?MOSC\s+'+re.escape(code)+r'([1-6])[A-Z0-9]\.?\s*',duty))
                summary=duty[:levels[0].start()] if levels else duty
                add_description(db,cid,key,locator,code,title,summary,summary,qualifications,block,
                                scope_label='Occupation summary across skill levels; not a personal baseline')
                for n,level in enumerate(levels):
                    segment=duty[level.end():levels[n+1].start() if n+1<len(levels) else len(duty)]
                    did=add_description(db,cid,key,locator+f'; MOSC {code}{level[1]}',code,title,'',segment,'',segment,
                                        'skill_level','Army skill level '+level[1])
                    low,high,statement=grades[level[1]]
                    add_rank(db,cid,did,'skill_level_grade',statement,'army_classification','Table 9-2','E',low,high,level[1])
            else:
                duties=re.search(r'\b[a-z]\.\s*(?:MOS\s+)?Duties(?: and responsibilities)?\.?\s*',block,re.I)
                # Qualifications/feeder MOS prose is not treated as performed duties.
                duty=block[duties.end():] if duties else ''
                qualifications=block[:duties.start()] if duties else block
                add_description(db,cid,key,locator,code,title,'',duty,qualifications,block)
    text,locate=load_web_document(db,root,'army_officer')
    headings=list(re.finditer(r'(?m)^\s*[a-z]\.\s+([^\n]{2,120}?)\s*\(([0-9]{2}[A-Z])\)\.?',text))
    for index,heading in enumerate(headings):
        end=headings[index+1].start() if index+1<len(headings) else len(text)
        # A new branch section must never leak into the previous AOC.
        next_branch=re.search(r'\b3-\d{2}[. ]',text[heading.end():end])
        if next_branch:
            end=heading.end()+next_branch.start()
        block=text[heading.end():end]
        duties=re.search(r'Description of duties\.?\s*',block,re.I)
        if not duties:
            continue
        after=block[duties.end():]
        cutoff=re.search(r'\(?[2-9]\)?[. ]+\s*(?:Special qualifications|Physical demands|Qualifications|Special grading|Unique duty)',after,re.I)
        duty=after[:cutoff.start()] if cutoff else after
        locator=locate(heading.start());code=heading[2];title=heading[1]
        cid=ensure_code(db,'A','O',code,title,'army_officer',locator,date='2025-12-04')
        did=add_description(db,cid,'army_officer',locator,code,title,'',duty,after[len(duty):],block)
        for m in re.finditer(r'(?m)^'+re.escape(code)+r'\s+([1-9])-([1-9])\s+([^\n]+)',text):
            add_rank(db,cid,did,'occupation_rank_range',m[0],'army_officer',locate(m.start()),'O',int(m[1]),int(m[2]))


def marine_rank_range(title):
    original_title=title
    title=re.sub(r'\bCW0([2-5])\b',r'CWO\1',title,flags=re.I)
    for m in re.finditer(r'\(([^()]+)\s+to\s+([^()]+)\)',title,re.I):
        a=MARINE_GRADES.get(re.sub(r'[^a-z0-9]','',m[1].casefold()))
        b=MARINE_GRADES.get(re.sub(r'[^a-z0-9]','',m[2].casefold()))
        if a and b and a[0]==b[0]:
            return a[0],min(a[1],b[1]),max(a[1],b[1]),original_title[m.start():m.end()]
    for token in re.findall(r'\(([^()]+)\)',title):
        rank=MARINE_GRADES.get(re.sub(r'[^a-z0-9]','',token.casefold()))
        if rank:
            return rank[0],rank[1],rank[1],f'({token})'
    return None


def import_marines(db,root):
    text,locate=load_web_document(db,root,'marine_fy27')
    # Some source headings omit the numbered list prefix.
    candidates=list(re.finditer(r'(?m)^\s*(?:\d+\.\s*)?MOS\s+(\d{4})\s*[, ]\s*',text))
    summary_pattern=r'\ba\.\s*\*{0,2}Summary\.?\*{0,2}\s*'
    # Wrapped prose can start with "MOS 6002, ..." too. Only actual titled
    # summary entries may delimit a record; references inside prose may not.
    headings=[]
    for index,heading in enumerate(candidates):
        end=candidates[index+1].start() if index+1<len(candidates) else len(text)
        prefix=text[heading.end():end]
        if re.search(summary_pattern,prefix,re.I):
            headings.append(heading)
    count=0
    for index,heading in enumerate(headings):
        block=text[heading.end():headings[index+1].start() if index+1<len(headings) else len(text)]
        summary=re.search(summary_pattern,block,re.I)
        if not summary:
            continue
        title=compact(block[:summary.start()])
        grade=marine_rank_range(title)
        if not grade:
            categories={r[0] for r in db.execute("SELECT personnel_category FROM military_codes WHERE service_code='M' AND code=?",(heading[1],))}
            personnel=list(sorted(categories)) if categories else ['officer' if 'officer' in title.casefold() else 'unspecified']
        else:
            personnel=[grade[0]]
        after=block[summary.end():]
        end=re.search(r'\bb\.\s*\*{0,2}(?:Prerequisites|Requirements|Qualifications)',after,re.I)
        duty=after[:end.start()] if end else after
        for mpc in personnel:
            cid=ensure_code(db,'M',mpc,heading[1],title,'marine_fy27',locate(heading.start()),date='2026-10-01')
            did=add_description(db,cid,'marine_fy27',locate(heading.start()),heading[1],title,'',duty,
                                after[end.start():] if end else '',block)
            if grade:
                add_rank(db,cid,did,'occupation_rank_range',grade[3],'marine_fy27',locate(heading.start()),*grade[:3])
            else:
                add_rank(db,cid,did,'unparsed_rank_statement',title,'marine_fy27',locate(heading.start()))
                db.execute('INSERT INTO military_coverage_issues(military_code_id,source_id,kind,detail) VALUES (?,?,?,?)',
                           (cid,'marine_fy27','no_normalized_rank_range_in_marine_header',title[:300]))
        count+=1
    if count<750:
        raise ValueError(f'Unexpectedly low Marine MOS extraction: {count}')


def import_navy_nec(db,root):
    text,locate=load_web_document(db,root,'navy_nec')
    headings=list(re.finditer(r'(?m)^\s*([A-Z0-9]{4})\s*[-–—]\s*([^\n]+)',text))
    for index,heading in enumerate(headings):
        block=text[heading.end():headings[index+1].start() if index+1<len(headings) else len(text)]
        source_rating=re.search(r'Source Rating\s*:',block,re.I)
        if not source_rating or source_rating.start()>10000:
            continue
        code,title=heading[1],heading[2];locator=locate(heading.start())
        cid=ensure_code(db,'N','E',code,title,'navy_nec',locator,date='2025-04')
        did=add_description(db,cid,'navy_nec',locator,code,title,'',block[:source_rating.start()],
                            block[source_rating.start():],block,scope='additional_qualification',scope_label='Navy NEC; not held by every member of its source rating')
        for m in re.finditer(r'(Personnel|Billet) Paygrades\s*:\s*(E[1-9](?:\s*[-–]\s*E?[1-9])?)',block,re.I):
            values=[int(v) for v in re.findall(r'[1-9]',m[2])]
            add_rank(db,cid,did,'occupation_rank_range' if m[1].lower()=='billet' else 'prerequisite',
                     m[0],'navy_nec',locator,'E',min(values),max(values))


def level_statements(qualifications,code):
    """Numbered qualification items (3.x / 3.x.y) that are about this exact AFSC.

    An item counts only when it starts with the code ("3.4.2. 1C171. ...") or
    with "For award [and retention] of AFSC <code>". Items that merely cite the
    code as a prerequisite of a higher level ("1C191. Qualification in ...
    AFSC 1C171") belong to that other level.
    """
    target=re.escape(code.rstrip('*'))+r'\*?(?![0-9A-Z/])'
    head=re.compile(r'3\.\d+(?:\.\d+)*\.?\s+(?:(?:Knowledge|Education|Training|Experience|Other)[.:]?\s+)?'
                    r'(?:For (?:entry into,? )?(?:award|upgrade)(?: and retention)? (?:of|to) (?:the )?AFSCs? )?'+target,re.I)
    items=re.split(r'(?=(?<![\d.])3\.\d+(?:\.\d+)*\.?\s)',compact(qualifications))
    return [item.strip() for item in items if head.match(item)]


def import_air_force(db,root):
    for kind,mpc in [('enlisted','E'),('officer','O')]:
        filename=f'air_force_{kind}_directory_2026.pdf'
        path=root/'sources/military'/filename
        sid='daf_'+kind+'_2026'
        source(db,root,sid,path,'Department of the Air Force '+kind+' classification directory, April 30, 2026',
               'U.S. Department of the Air Force; public Texas Military Department copy','2026-04-30')
        pages=json.loads(path.with_name(filename+'.pages.json').read_text(encoding='utf-8'))
        extraction_path=path.with_name(filename+'.pages.json.extraction.json')
        if extraction_path.exists():
            extraction=json.loads(extraction_path.read_text(encoding='utf-8'))
            if extraction['source_pdf_sha256']!=hashlib.sha256(path.read_bytes()).hexdigest() or extraction['extracted_text_sha256']!=hashlib.sha256(path.with_name(filename+'.pages.json').read_bytes()).hexdigest():
                raise ValueError(f'PDF extraction lineage mismatch: {filename}')
        starts=[]
        for n,page in enumerate(pages):
            summary=re.search(r'1\.\s*Specialty Summary[.:]?',page,re.I)
            if summary and re.search(r'(?:AFSC|SFSC|SDI|RI|CEM Code)\s+[0-9]',page[:summary.start()]):
                starts.append(n)
        for i,start in enumerate(starts):
            stop=starts[i+1] if i+1<len(starts) else len(pages)
            block='\n'.join(pages[start:stop])
            summary=re.search(r'1\.\s*Specialty Summary[.:]?\s*',block,re.I)
            header=block[:summary.start()]
            code_matches=list(re.finditer(r'(?:AFSC|SFSC|SDI|RI|CEM Code)\s+([0-9][A-Z0-9*/]{2,9})(?:\s*,\s*([^\n]+))?',header))
            if not code_matches:
                continue
            title_lines=header[code_matches[-1].end():].splitlines()
            title=compact(' '.join(line for line in title_lines if line.strip() and not re.search(r'\b(?:Changed|Changes|Established|Effective)\b',line)))
            if not title:
                title=compact(header.splitlines()[-1])
            end_qual=re.search(r'3\.\s*Specialty Qualifications[.:]?',block,re.I)
            end_duty=re.search(r'2\.\s*Duties and Responsibilities[.:]?',block,re.I)
            summary_text=block[summary.end():end_duty.start() if end_duty else end_qual.start() if end_qual else len(block)]
            duty=block[end_duty.end():end_qual.start() if end_qual else len(block)] if end_duty else summary_text
            qualifications=block[end_qual.end():] if end_qual else ''
            knowledge=re.search(r'3\.1\.\s*Knowledge[.:]?\s*(.*?)(?=3\.2\.|\Z)',qualifications,re.S|re.I)
            if knowledge:
                duty+='\nPublished knowledge requirements: '+knowledge[1]
            for match in code_matches:
                pattern=match[1]
                if '/' in pattern:
                    continue  # Retain in full source, without guessing compressed code expansions.
                # The officer directory also contains warrant specialties.
                # Use its explicit "17W/17Y warrant officers" prose, not the
                # directory name or an assumed meaning of the code letters.
                block_mpc='W' if mpc=='O' and re.search(re.escape(pattern[:3])+r'\s+warrant officers',compact(qualifications),re.I) else mpc
                svc='H' if ('USSF' in title or (block_mpc=='E' and pattern.startswith(('5C','5I','5S','5Z')))) else 'F'
                locator=f'PDF pages {start+1}-{stop}'
                cid=ensure_code(db,svc,block_mpc,pattern,title,sid,locator,date='2026-04-30')
                did=add_description(db,cid,sid,locator,pattern,title,summary_text,duty,qualifications,block,
                                    scope_label='Shared specialty description; proficiency variant does not establish rank')
                if match[2]:
                    add_rank(db,cid,did,'qualification_level',match[0],sid,locator,level=compact(match[2]))
                # Training/experience items that name this exact code are what
                # distinguish one skill level from another; keep them as the
                # level's own description so its skills can differ.
                statements=level_statements(qualifications,pattern)
                if statements:
                    level_name=compact(match[2]) if match[2] else 'Skill level'
                    add_description(db,cid,sid,locator,pattern,title,'',' '.join(statements),' '.join(statements),
                                    ' '.join(statements),scope='skill_level',scope_label=f'{level_name} ({pattern}) requirements')
                wildcard=pattern.replace('X','?').replace('*','?')
                for related_id,related_code in db.execute('SELECT military_code_id,code FROM military_codes WHERE service_code=? AND personnel_category=?',
                                                         (svc,PERSONNEL[block_mpc])).fetchall():
                    if related_id!=cid and fnmatch.fnmatchcase(related_code,wildcard):
                        db.execute('INSERT OR IGNORE INTO military_code_descriptions VALUES (?,?,?)',(related_id,did,'specialty_pattern'))


def import_air_force_recruiting(db,root):
    paths=[p for p in sorted((root/'sources/military').glob('af_careers_*.json')) if not p.name.endswith('.source.json')]
    if not paths:
        return
    seen_links=set()
    expected=None
    code_titles=defaultdict(set)
    for path in paths:
        for item in json.loads(path.read_text(encoding='utf-8'))['data']:
            if item.get('afscCode'):
                code_titles[item['afscCode'].strip()].add(item['title'].strip())
    for path in paths:
        payload=json.loads(path.read_text(encoding='utf-8'))
        expected=payload['pagination']['total']
        sid='public_'+path.stem
        source(db,root,sid,path,'Official Air Force public career catalog page','U.S. Air Force recruiting',method='public_json')
        for index,item in enumerate(payload['data']):
            seen_links.add(item['link']['url'])
            code=(item.get('afscCode') or '').strip()
            rank_values=[v.get('name','').strip().lower() for card in item.get('informationCard',{}).get('infoCardNavItems',[])
                         if card.get('title','').strip().lower().rstrip(':')=='rank' for v in card.get('items',[])]
            category=rank_values[0] if len(set(rank_values))==1 else (item.get('mustache') or '').strip().lower()
            if not code or category not in ('enlisted','officer'):
                continue
            title=item['title']
            description='\n'.join(b.get('contentHeading',{}).get('description','') for b in item.get('inspirationalBanners',[])[:1])
            duties='\n'.join(v.get('name','') for card in item.get('informationCard',{}).get('informationCards',[]) for v in card.get('items',[]))
            qualifications='\n'.join(str(v.get('title',''))+'\n'+plain(v.get('content','')) for v in item.get('requirementsTable',{}).get('accordionItems',[]))
            # Preserve compound source codes rather than inventing an expansion.
            locator=f'JSON data[{index}], {item["link"]["url"]}'
            cid=ensure_code(db,'F',category,code,title,sid,locator,date=None)
            did=add_description(db,cid,sid,locator,code,title,description,duties,qualifications,description+'\n'+duties+'\n'+qualifications,
                                scope='duty' if len(code_titles[code])>1 else 'occupation',
                                scope_label=title if len(code_titles[code])>1 else None)
            wildcard=code.replace('X','?').replace('*','?')
            for other_id,other_code in db.execute("SELECT military_code_id,code FROM military_codes WHERE service_code='F' AND personnel_category=?",(category,)).fetchall():
                if other_id!=cid and fnmatch.fnmatchcase(other_code,wildcard):
                    db.execute('INSERT OR IGNORE INTO military_code_descriptions VALUES (?,?,?)',(other_id,did,'recruiting_specialty_pattern'))
    if len(seen_links)!=expected:
        raise ValueError(f'Public Air Force career pagination incomplete: {len(seen_links)} of {expected}')
    db.execute('INSERT INTO military_build_metadata VALUES (?,?)',('air_force_public_career_pages',str(len(seen_links))))


def army_identifier_blocks(text):
    """Read specification headers, including headers joined by PDF extraction.

    Cross-reference-only entries are deliberately left without invented prose.
    Appendix tables terminate the final specification instead of leaking into it.
    """
    headers=list(re.finditer(r'(?<!Proficiency )\bCode:\s*([A-Z0-9]{1,2})\b([^\n]*)\nTitle:\s*',text))
    for index,match in enumerate(headers):
        end=headers[index+1].start() if index+1<len(headers) else len(text)
        block=re.split(r'(?m)(?:^|(?<=\.))Table \d+-\d+\b',text[match.start():end],maxsplit=1)[0]
        title=re.search(r'Title:\s*(.*?)\s*Proponents?\b\s*:?\s*',block,re.S)
        duty=re.search(r'\ba\.\s*Description[^.]*\.\s*(.*?)(?=\bb\.\s*Qualifications\b|$)',block,re.S|re.I)
        qualification=re.search(r'\bb\.\s*Qualifications\b[.:]?\s*(.*)',block,re.S|re.I)
        yield {'code':match[1],'header':match[2],'title':compact(title[1]) if title else '',
               'duties':compact(duty[1]) if duty else '',
               'qualifications':compact(qualification[1]) if qualification else '',
               'full_text':block,'offset':match.start()}


def import_army_identifiers(db,root):
    # Chapter 12 is enlisted; Chapter 4 is commissioned officer. Warrant
    # applicability is not inferred from an identical identifier or title.
    month=datetime.now(timezone.utc).strftime('%Y%m')
    for key,mpc in (('army_enlisted_identifiers','E'),('army_officer_identifiers','O')):
        text,loc=load_web_document(db,root,key)
        for entry in army_identifier_blocks(text):
            code=entry['code']; locator=loc(entry['offset'])
            svc='Q' if mpc=='E' and len(code)==1 else 'J'
            if not entry['title']:
                raise ValueError(f'{key}: missing title at {locator}')
            effective=re.search(r'\b(?:Effective|Eff)\s+(\d{6})',entry['header'],re.I)
            rescind=re.search(r'\bRescind\s+(\d{6})',entry['header'],re.I)
            unavailable=(effective and effective[1]>month) or (rescind and rescind[1]<=month) or 'pending' in entry['title'].casefold()
            cid=ensure_code(db,svc,mpc,code,entry['title'],key,locator,
                            status='supplemental_only' if unavailable else 'listed_in_manual',date='2025-12-04')
            db.execute('INSERT OR IGNORE INTO military_code_observations(military_code_id,source_id,locator,source_title,source_status,start_date,end_date,raw_json) VALUES (?,?,?,?,?,?,?,?)',
                       (cid,key,locator,entry['title'],'not_current_in_manual' if unavailable else 'listed_in_manual',
                        effective[1] if effective else None,rescind[1] if rescind else None,json.dumps(entry,ensure_ascii=False)))
            if unavailable or not entry['duties']:
                kind='identifier_not_current' if unavailable else 'identifier_requires_referenced_table'
                db.execute('INSERT INTO military_coverage_issues(military_code_id,source_id,kind,detail) VALUES (?,?,?,?)',
                           (cid,key,kind,entry['full_text']))
                continue
            did=add_description(db,cid,key,locator,code,entry['title'],'',entry['duties'],entry['qualifications'],entry['full_text'],
                                scope='additional_qualification',scope_label='SQI' if svc=='Q' else 'ASI' if mpc=='E' else 'Officer SI')
            # Retain rank restrictions as source statements. They may describe
            # prerequisite service or billets rather than the holder's rank.
            for statement in re.split(r'\n|(?<=\.)\s+',entry['full_text']):
                if re.search(r'\bgrades?\b',statement,re.I):
                    add_rank(db,cid,did,'prerequisite',statement,key,locator)


def import_career_pages(db,root):
    directory=root/'sources/military'
    title_index=defaultdict(list)
    for cid,branch,category,title,code in db.execute('SELECT military_code_id,branch,personnel_category,title,code FROM military_codes'):
        title_index[(branch,title_key(title))].append(cid)
    for path in sorted(directory.glob('*.html')):
        if not path.name.startswith(('cg_','sf_','navy_')) or not path.with_name(path.name+'.source.json').exists():
            continue
        raw=path.read_text(encoding='utf-8')
        h1=re.search(r'<h1\b[^>]*>(.*?)</h1>',raw,re.S|re.I)
        if not h1:
            continue
        title=plain(h1[1])
        source_categories=set()
        if path.name.startswith('sf_'):
            next_data=re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>',raw,re.S)
            if not next_data:
                continue
            data=json.loads(next_data[1])['props']['pageProps'].get('data',{})
            if data.get('__typename')!='CareerDetailPage':
                continue
            summary=data.get('overviewContent') or data.get('description') or ''
            duty=data.get('dutiesContent') or ''
            qualifications=data.get('qualificationsContent') or ''
            branch='Space Force'
            source_categories={data.get('guardianType',{}).get('title','').casefold()}
        else:
            start=raw.find(h1[0]);end=raw.find('<footer',start)
            body=plain(raw[start:end if end!=-1 else len(raw)])
            if path.name.startswith('cg_'):
                branch='Coast Guard'
                source_categories={'officer' if path.name.startswith('cg_officer_') else 'enlisted'}
                body=re.split(r'Related Civilian Jobs|Choose another',body,flags=re.I)[0]
                sections=re.split(r'Are You\.\.\.|Skills You.ll Learn|Training You.ll Get',body,maxsplit=1,flags=re.I)
                summary=duty=sections[0]
                qualifications=sections[1] if len(sections)>1 else ''
            else:
                branch='Navy'
                source_categories={plain(v).casefold() for v in re.findall(r'class="(?:left|right)-side-toggle"[^>]*>(.*?)</span>',raw,re.S)} & {'enlisted','officer'}
                parts=re.split(r'\nResponsibilities\n',body,maxsplit=1,flags=re.I)
                summary=parts[0][-4000:]
                duty=re.split(r'\n(?:Work Environment|Training|Education|Qualifications)',parts[1],maxsplit=1,flags=re.I)[0] if len(parts)>1 else ''
                qualifications='\n'.join(re.findall(r'<div[^>]*field--name-field-sub-comp-accordion-content[^>]*>(.*?)</div>',raw,re.S))
                qualifications=plain(qualifications)
        if not compact(duty):
            continue
        sid='web_'+path.stem
        source(db,root,sid,path,title+' — official public career description',branch+' recruiting',method='public_html')
        ids=list(title_index.get((branch,title_key(title)),[]))
        if source_categories:
            ids=[cid for cid in ids if db.execute('SELECT personnel_category FROM military_codes WHERE military_code_id=?',(cid,)).fetchone()[0] in source_categories]
        if path.name.startswith('cg_') and not path.name.startswith('cg_officer_'):
            code=path.stem[3:].upper()
            ids=list(dict.fromkeys([ensure_code(db,'C','E',code,title,sid,'Career heading and description',date=None),*ids]))
        for cid in ids:
            add_description(db,cid,sid,'Career heading, responsibilities, and qualifications',
                            db.execute('SELECT code FROM military_codes WHERE military_code_id=?',(cid,)).fetchone()[0],
                            title,summary,duty,qualifications,summary+'\n'+duty+'\n'+qualifications,
                            link_method='published_rating_code' if cid==identity('C','enlisted',path.stem[3:].upper())
                            else 'exact_recruiting_title')
        if not ids:
            db.execute('INSERT INTO military_coverage_issues(source_id,kind,detail) VALUES (?,?,?)',
                       (sid,'career_page_without_exact_code_link',title+'; no code guessed from the career title'))


def credential_label_is_course_fragment(text,end,label):
    """A generic name inside a military course title is not a civilian credential.

    Keep specifically named credentials such as Flight Paramedic Certification;
    exclude collisions such as Marksmanship Master Trainer Course -> Master Trainer.
    """
    return (not re.search(r'certif|licens|registered',label,re.I)
            and bool(re.match(r'\s*(?:\([^)]{0,60}\))?\s*course\b',text[end:],re.I)))


def map_description_features(db):
    compiled=[('element:'+element,re.compile(pattern,re.I),element) for element,pattern in RULES.items()]
    ids={row[0] for row in db.execute('SELECT feature_id FROM features')}
    if any(fid not in ids for fid,_,_ in compiled):
        raise ValueError('A military mapping rule references an absent civilian feature')
    # Exact multiword labels cover abilities, styles, specific tasks and software
    # when they are explicitly named. Taxonomy parent headings are excluded.
    trie={}
    rows=db.execute("SELECT f.feature_id,f.label,f.category_id FROM features f WHERE "
                    "NOT EXISTS (SELECT 1 FROM elements e WHERE e.parent_id=f.element_id) "
                    "AND f.category_id NOT IN ('job_titles','job_zones','career_interests','specific_interests','content_model','education','training_experience','work_context','software_categories')").fetchall()
    for fid,label,category in rows:
        words=re.findall(r'[a-z0-9]+',label.casefold())
        if len(words)<2 or len(words)>30:
            continue
        node=trie
        for word in words:
            node=node.setdefault(word,{})
        node.setdefault(None,[]).append((fid,category,label))
    for did,summary,duties,qualifications in db.execute('SELECT description_id,summary,duties,qualifications FROM military_descriptions').fetchall():
        text=compact(duties or summary)
        for fid,pattern,rule in compiled:
            match=pattern.search(text)
            if match:
                evidence=text[max(0,match.start()-90):min(len(text),match.end()+120)]
                db.execute("INSERT OR IGNORE INTO military_description_features VALUES (?,?,'description_rule','candidate',?,?,?)",
                           (did,fid,VERSION+':'+rule,evidence,'Inferred from the published duty/knowledge text using a documented concept rule; not a DoD proficiency rating.'))
        for candidate_text,qualification_only in ((text,False),(compact(qualifications),True)):
            tokens=list(re.finditer(r'[a-z0-9]+',candidate_text.casefold()))
            for start in range(len(tokens)):
                node=trie
                for index in range(start,min(len(tokens),start+30)):
                    node=node.get(tokens[index][0])
                    if node is None:
                        break
                    for fid,category,label in node.get(None,[]):
                        if qualification_only and category not in ('certifications','abilities','work_styles'):
                            continue
                        if not qualification_only and category=='certifications':
                            continue
                        begin,end=tokens[start].start(),tokens[index].end()
                        if category=='certifications' and credential_label_is_course_fragment(candidate_text,end,label):
                            continue
                        evidence=candidate_text[max(0,begin-100):min(len(candidate_text),end+140)]
                        if re.search(r'\b(?:not required|not necessary|no requirement|none)\b',evidence,re.I):
                            continue
                        method='exact_qualification_mention' if qualification_only else 'description_rule'
                        db.execute('INSERT OR IGNORE INTO military_description_features VALUES (?,?,?,?,?,?,?)',
                                   (did,fid,method,'candidate',VERSION+':exact_label',evidence,
                                    'Exact catalog label appears in public qualification prose; this is a mention, not proof the qualification is held.' if qualification_only
                                    else 'Exact catalog label appears in the published duty text; candidate association requiring review.'))


REBUILD_STEPS=(
    'Clearing previous military data','Importing the DMDC military catalog','Adding supplemental civilian links',
    'Reading Army job descriptions','Reading Army skill identifiers','Reading Marine Corps job descriptions',
    'Reading Navy NEC descriptions','Reading Air and Space Force descriptions','Reading Air Force recruiting pages',
    'Reading branch career pages','Mapping duty text to civilian skills','Loading researched skill baselines',
    'Merging redundant job codes','Recording coverage and build report','Checking database integrity','Saving the rebuilt database')


def import_military(db,root=ROOT,progress=None):
    step=progress.advance if progress else (lambda label=None: None)
    root=Path(root).resolve()
    step()
    execute_schema(db)
    for table in ('military_description_levels','military_code_aliases','military_researched_features','military_description_features','military_rank_evidence','military_code_descriptions','military_descriptions',
                  'military_civilian_links','military_code_observations','military_coverage_issues','military_codes',
                  'military_service_code_types','military_public_sources','military_build_metadata'):
        db.execute('DELETE FROM '+table)
    db.executemany('INSERT INTO military_service_code_types VALUES (?,?,?,?)',[(svc,*values) for svc,values in SERVICE_TYPES.items()])
    print('Importing published DMDC catalog and supplemental civilian links...',flush=True)
    step();import_dmdc(db,root)
    step();import_supplements(db,root)
    print('Extracting sourced Army, Marine Corps, Navy, and Air/Space Force descriptions...',flush=True)
    step();import_army(db,root)
    step();import_army_identifiers(db,root)
    step();import_marines(db,root)
    step();import_navy_nec(db,root)
    step();import_air_force(db,root)
    step();import_air_force_recruiting(db,root)
    step();import_career_pages(db,root)
    print('Mapping duty text to existing civilian feature IDs...',flush=True)
    step();map_description_features(db)
    print('Loading researched skill baselines for thin codes...',flush=True)
    from .researched_code_skills import apply as apply_researched
    step();apply_researched(db)
    print('Merging redundant job codes (one per job and skill level)...',flush=True)
    from .consolidate_military import consolidate
    step();consolidation=consolidate(db)
    step()
    db.execute("INSERT INTO military_coverage_issues(military_code_id,kind,detail) SELECT military_code_id,'no_public_description_imported',"
               "'Catalog title imported; no exact, complete description linked. Do not infer skills from the title alone.' FROM military_codes c "
               "WHERE NOT EXISTS (SELECT 1 FROM military_code_descriptions d WHERE d.military_code_id=c.military_code_id)")
    db.execute("INSERT INTO military_coverage_issues(military_code_id,kind,detail) SELECT military_code_id,'no_explicit_pay_grade_evidence',"
               "'Personnel category is known; no exact MOS-specific pay-grade range was extracted. Qualification levels are not military ranks.' FROM military_codes c "
               "WHERE NOT EXISTS (SELECT 1 FROM military_rank_evidence r WHERE r.military_code_id=c.military_code_id AND r.grade_family IS NOT NULL)")
    db.executemany('INSERT INTO military_build_metadata VALUES (?,?)',[
        ('built_at_utc',datetime.now(timezone.utc).isoformat()),('mapping_rules_version',VERSION),
        ('coverage_claim','Complete import of saved public snapshots; not a guarantee of every currently authorized military occupation.'),
        ('mapping_status','All inferred description links remain candidates; published crosswalk links are separate; no personal credentials or proficiency awarded.')])
    db.execute("UPDATE catalog_metadata SET value='Public military data available through military_codes and military_skill_candidates; all inferred mappings are candidates' WHERE key='military_status'")
    if db.execute('PRAGMA foreign_key_check').fetchone():
        raise ValueError('Military import contains foreign key violations')
    report={'counts':{table:db.execute('SELECT COUNT(*) FROM '+table).fetchone()[0] for table in (
        'military_public_sources','military_codes','military_code_observations','military_descriptions',
        'military_code_descriptions','military_rank_evidence','military_civilian_links','military_description_features')},
        'branches':[], 'issues':dict(db.execute('SELECT kind,COUNT(*) FROM military_coverage_issues GROUP BY kind')),
        'unresolved_civilian_links':db.execute('SELECT COUNT(*) FROM military_civilian_links WHERE soc_code IS NULL').fetchone()[0],
        'consolidation':consolidation,'rules_version':VERSION,'snapshot_scope':'Public DMDC 2024 catalog plus saved public branch manuals and recruiting descriptions. Historical and auxiliary codes retained.',
        'sources':[dict(zip(('source_id','title','publisher','url','published_date','extraction_method','coverage_note'),row)) for row in db.execute('SELECT source_id,title,publisher,url,published_date,extraction_method,coverage_note FROM military_public_sources ORDER BY source_id')]}
    for branch,count,described in db.execute('SELECT branch,COUNT(*),SUM(EXISTS(SELECT 1 FROM military_code_descriptions d WHERE d.military_code_id=c.military_code_id)) FROM military_codes c GROUP BY branch ORDER BY branch'):
        statuses=dict(db.execute('SELECT source_status,COUNT(*) FROM military_codes WHERE branch=? GROUP BY source_status',(branch,)))
        report['branches'].append({'branch':branch,'codes':count,'codes_with_descriptions':described,'codes_without_descriptions':count-described,'source_status_counts':statuses})
    return report


def build_military(database=DEFAULT_DATABASE,source_root=ROOT):
    path=Path(database).resolve()
    if not path.exists():
        raise ValueError('Build the civilian SQLite catalog first')
    db=sqlite3.connect(path)
    db.execute('PRAGMA foreign_keys=ON')
    try:
        with Progress(path,REBUILD_STEPS) as progress:
            with db:
                report=import_military(db,source_root,progress)
                progress.advance()
                if db.execute('PRAGMA integrity_check').fetchone()[0]!='ok':
                    raise ValueError('Database integrity check failed')
                progress.advance()
    finally:
        db.close()
    path.with_name('military.report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    catalog_report=path.with_name('matching.report.json')
    if catalog_report.exists():
        combined=json.loads(catalog_report.read_text(encoding='utf-8'))
        combined['military']=report
        catalog_report.write_text(json.dumps(combined,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k not in ('sources',)},indent=2),flush=True)
    return report


def refresh_rule(database,element_id):
    """Refresh one documented concept rule without reimporting public sources."""
    if element_id not in RULES:
        raise ValueError('Unknown mapping rule')
    feature_id='element:'+element_id
    pattern=re.compile(RULES[element_id],re.I)
    db=sqlite3.connect(database)
    db.execute('PRAGMA foreign_keys=ON')
    try:
        with db:
            db.execute("DELETE FROM military_description_features WHERE feature_id=? AND rule_id=?",(feature_id,VERSION+':'+element_id))
            for did,summary,duties in db.execute('SELECT description_id,summary,duties FROM military_descriptions').fetchall():
                text=compact(duties or summary);match=pattern.search(text)
                if match:
                    evidence=text[max(0,match.start()-90):min(len(text),match.end()+120)]
                    db.execute("INSERT OR IGNORE INTO military_description_features VALUES (?,?,'description_rule','candidate',?,?,?)",
                               (did,feature_id,VERSION+':'+element_id,evidence,'Inferred from the published duty/knowledge text using a documented concept rule; not a DoD proficiency rating.'))
            count=db.execute('SELECT COUNT(*) FROM military_description_features').fetchone()[0]
    finally:
        db.close()
    for filename in ('military.report.json','matching.report.json'):
        path=Path(database).with_name(filename)
        if path.exists():
            report=json.loads(path.read_text(encoding='utf-8'))
            target=report.get('military') if filename=='matching.report.json' else report
            if target is not None:
                target['counts']['military_description_features']=count
            path.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(f'Refreshed {element_id}; total description-feature mappings: {count}',flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database',type=Path,default=DEFAULT_DATABASE)
    parser.add_argument('--source-root',type=Path,default=ROOT)
    parser.add_argument('--refresh-rule')
    args=parser.parse_args()
    if args.refresh_rule:
        refresh_rule(args.database,args.refresh_rule)
    else:
        build_military(args.database,args.source_root)
