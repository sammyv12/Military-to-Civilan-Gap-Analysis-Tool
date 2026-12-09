"""Build a separate, reproducible nationwide IPEDS program directory.

Run python -m src.build_education --download to refresh public source snapshots,
or omit --download to rebuild offline from the checked source files.
"""

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import unicodedata
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from zipfile import ZipFile

from .build_catalog import ROOT
from .xlsx_reader import iter_rows, open_workbook

DEFAULT_EDUCATION_DATABASE = ROOT / 'storage/education.sqlite3'
SOURCE_ROOT = ROOT / 'sources/education'
SOURCES = {
    'hd2024.zip': ('https://nces.ed.gov/ipeds/datacenter/data/HD2024.zip', 'IPEDS HD2024 institution directory, 2024-25'),
    'c2024dep.zip': ('https://nces.ed.gov/ipeds/datacenter/data/C2024DEP.zip', 'IPEDS C2024DEP programs offered, 2023-24; provisional release'),
    'cip2020.csv': ('https://nces.ed.gov/ipeds/cipcode/Files/CIPCode2020.csv', 'NCES CIP 2020 six-digit subject titles and definitions'),
    'cip_soc_2020.xlsx': ('https://nces.ed.gov/ipeds/cipcode/Files/CIP2020_SOC2018_Crosswalk.xlsx', 'NCES/BLS CIP 2020 to SOC 2018 crosswalk'),
    'c2024dep_dict.zip': ('https://nces.ed.gov/ipeds/datacenter/data/C2024DEP_Dict.zip', 'IPEDS program/delivery variable definitions'),
    'hd2024_dict.zip': ('https://nces.ed.gov/ipeds/datacenter/data/HD2024_Dict.zip', 'IPEDS institution variable definitions'),
}
# IPEDS award-level variables, not a fabricated degree hierarchy.
AWARDS = {
    'PASSOC': ('associates', 'Associate’s degree'),
    'PBACHL': ('bachelors', 'Bachelor’s degree'),
    'PMASTR': ('masters', 'Master’s degree'),
    'PDOCRS': ('doctorate_research', 'Doctorate — research/scholarship'),
    'PDOCPP': ('doctorate_professional', 'Doctorate — professional practice'),
    'PDOCOT': ('doctorate_other', 'Doctorate — other'),
    'PCERT1A': ('certificate_under_1_year', 'Certificate — less than one year (shorter program)'),
    'PCERT1B': ('certificate_under_1_year_long', 'Certificate — less than one year (longer program)'),
    'PCERT2': ('certificate_1_to_2_years', 'Certificate — one to less than two years'),
    'PCERT4': ('certificate_2_to_4_years', 'Certificate — two to less than four years'),
    'PPBACC': ('postbaccalaureate_certificate', 'Postbaccalaureate certificate'),
    'PPMAST': ('postmasters_certificate', 'Post-master’s certificate'),
}


def normalize_subject(value):
    return ' '.join(re.sub(r'[^\w\s]', ' ', unicodedata.normalize('NFKC', value).casefold().replace('&', ' and ')).split())


def clean_cip(value):
    # NCES wraps identifier strings as ="01.0000" in its CSV. Do not evaluate them.
    return value.strip().removeprefix('="').removesuffix('"')


def website(value):
    value = (value or '').strip()
    if not value or value.startswith('-'):
        return None
    if '://' not in value:
        value = 'https://' + value
    parsed = urlsplit(value)
    return value if parsed.scheme in ('http', 'https') and parsed.netloc and not parsed.username else None


def coordinates(latitude, longitude):
    try:
        lat, lon = float(latitude), float(longitude)
        if math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180:
            return lat, lon
    except (TypeError, ValueError):
        pass
    return None, None


def zipped_csv(path):
    with ZipFile(path) as archive:
        names = [name for name in archive.namelist() if name.lower().endswith('.csv')]
        if len(names) != 1:
            raise ValueError(f'Expected one CSV in {path}')
        with archive.open(names[0]) as stream:
            yield from csv.DictReader(io.TextIOWrapper(stream, encoding='utf-8-sig'))


def download_sources(root=SOURCE_ROOT):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    for name, (url, _) in SOURCES.items():
        print(f'Downloading {name}...', flush=True)
        request = Request(url, headers={'User-Agent': 'MilitaryCareerMatch/1.0 (public education catalog)'})
        with urlopen(request, timeout=90) as response:
            content = response.read(30_000_000)
            if not content or (name != 'cip2020.csv' and content[:2] != b'PK'):
                raise ValueError(f'Unexpected source response for {name}')
        temporary = root / (name + '.download')
        temporary.write_bytes(content)
        os.replace(temporary, root / name)
    write_manifest(root)


def write_manifest(root=SOURCE_ROOT):
    root = Path(root)
    manifest = {'retrieved_at_utc': datetime.now(timezone.utc).isoformat(), 'sources': []}
    for name, (url, description) in SOURCES.items():
        path = root / name
        manifest['sources'].append({'filename': name, 'url': url, 'description': description,
                                    'sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'bytes': path.stat().st_size})
    path = root / 'subject_aliases.json'
    manifest['sources'].append({'filename': path.name, 'url': 'project:subject_aliases.json',
                                'description': 'Project-maintained exact field-name aliases',
                                'sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'bytes': path.stat().st_size})
    (root / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    return manifest


def import_education(db, root=SOURCE_ROOT):
    root = Path(root)
    db.executescript(Path(__file__).with_name('education_schema.sql').read_text())
    manifest = json.loads((root / 'manifest.json').read_text(encoding='utf-8'))
    for source in manifest['sources']:
        digest = hashlib.sha256((root / source['filename']).read_bytes()).hexdigest()
        if digest != source['sha256']:
            raise ValueError(f"Source hash changed: {source['filename']}; refresh manifest intentionally")
        db.execute('INSERT INTO education_sources VALUES (?,?,?,?,?,?)',
                   (source['filename'], source['url'], source['filename'], digest,
                    manifest['retrieved_at_utc'], source['description']))
    subjects = set()
    with (root / 'cip2020.csv').open(encoding='utf-8-sig', newline='') as stream:
        for row_number, row in enumerate(csv.DictReader(stream), 2):
            code = clean_cip(row['CIPCode'])
            if re.fullmatch(r'\d{2}\.\d{4}', code):
                db.execute('INSERT INTO program_subjects VALUES (?,?,?,?,?,?)',
                           (code, row['CIPTitle'], normalize_subject(row['CIPTitle']), row['CIPDefinition'],
                            'cip2020.csv', row_number))
                subjects.add(code)
    aliases = json.loads((root / 'subject_aliases.json').read_text(encoding='utf-8'))['aliases']
    for alias, codes in aliases.items():
        for code in codes:
            db.execute('INSERT INTO subject_aliases VALUES (?,?)', (normalize_subject(alias), code))
    with open_workbook(root / 'cip_soc_2020.xlsx') as (archive, strings, sheets):
        path = dict(sheets)['CIP-SOC']
        for row_number, row in iter_rows(archive, strings, path):
            if row_number == 1:
                continue
            cip, _, soc, title = row[:4]
            if cip in subjects and soc != '99-9999' and re.fullmatch(r'\d{2}-\d{4}', soc or ''):
                db.execute('INSERT INTO program_occupations VALUES (?,?,?,?,?)',
                           (cip, soc, title, 'cip_soc_2020.xlsx', row_number))
    institutions = set()
    # Exclude closed/merged schools and non-public-admission institutions in the snapshot.
    for row_number, row in enumerate(zipped_csv(root / 'hd2024.zip'), 2):
        if row['ACT'] not in ('A', 'N', 'R') or row['OPENPUBL'] != '1':
            continue
        unitid = row['UNITID']
        db.execute('INSERT INTO institutions VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                   (unitid, row['INSTNM'], row['ADDR'], row['CITY'], row['STABBR'], row['ZIP'],
                    row['GENTELE'].strip(), website(row['WEBADDR']), website(row['ADMINURL']),
                    *coordinates(row['LATITUDE'], row['LONGITUD']), int(row['DEGGRANT'] == '1'),
                    'hd2024.zip', row_number))
        institutions.add(unitid)
    unknown_subjects = set()
    for row_number, row in enumerate(zipped_csv(root / 'c2024dep.zip'), 2):
        cip = row['CIPCODE']
        if not re.fullmatch(r'\d{2}\.\d{4}', cip) or row['UNITID'] not in institutions:
            continue
        if cip not in subjects:
            unknown_subjects.add(cip)
            continue
        for prefix, (level, title) in AWARDS.items():
            offered = int(row[prefix])
            if offered <= 0:
                continue
            all_online, some_online = int(row[prefix + 'DE']), int(row[prefix + 'DES'])
            online = ('all' if all_online > 0 else 'some' if some_online > 0 else
                      'none' if all_online == 0 and some_online == 0 else 'unknown')
            db.execute('INSERT INTO offered_programs VALUES (?,?,?,?,?,?,?,?)',
                       (row['UNITID'], cip, level, title, offered, online, 'c2024dep.zip', row_number))
    counts = {table: db.execute(f'SELECT count(*) FROM {table}').fetchone()[0]
              for table in ('institutions', 'program_subjects', 'program_occupations', 'offered_programs')}
    report = {'counts': counts, 'unknown_subjects_excluded': sorted(unknown_subjects),
              'program_year': '2023-24', 'institution_year': '2024-25',
              'mapping': 'CIP 2020 / SOC 2018', 'retrieved_at_utc': manifest['retrieved_at_utc']}
    db.execute('INSERT INTO education_metadata VALUES (?,?)', ('report', json.dumps(report)))
    return report


def build_education(root=SOURCE_ROOT, output=DEFAULT_EDUCATION_DATABASE):
    output = Path(output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_name(output.name + '.building')
    if temporary.exists():
        temporary.unlink()
    db = sqlite3.connect(temporary)
    try:
        report = import_education(db, root)
        if db.execute('PRAGMA foreign_key_check').fetchall() or db.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
            raise ValueError('Education database integrity checks failed')
        db.commit()
        db.close()
        os.replace(temporary, output)
        output.with_suffix('.report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
        return report
    except BaseException:
        db.close()
        if temporary.exists():
            temporary.unlink()
        raise


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--download', action='store_true')
    parser.add_argument('--source-root', type=Path, default=SOURCE_ROOT)
    parser.add_argument('--output', type=Path, default=DEFAULT_EDUCATION_DATABASE)
    args = parser.parse_args()
    if args.download:
        download_sources(args.source_root)
    print(json.dumps(build_education(args.source_root, args.output), indent=2))
