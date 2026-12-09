"""Strict, source-backed subject and degree matching for U.S. programs."""

import json
import math
from pathlib import Path
import re

from .build_education import DEFAULT_EDUCATION_DATABASE, normalize_subject
from .catalog import connect
from .career_matching import DEGREES

DEGREE_LEVELS = {
    'associates': ('associates',), 'bachelors': ('bachelors',), 'masters': ('masters',),
    'doctorate': ('doctorate_research', 'doctorate_professional', 'doctorate_other'),
}
CERTIFICATES = ('certificate_under_1_year', 'certificate_under_1_year_long',
                'certificate_1_to_2_years', 'certificate_2_to_4_years')
ONET_AWARDS = {
    '3': CERTIFICATES, '5': ('associates',), '6': ('bachelors',),
    '7': ('postbaccalaureate_certificate',), '8': ('masters',),
    '9': ('postmasters_certificate',), '10': ('doctorate_professional',),
    '11': ('doctorate_research',),
}


def subject_codes(db, fields=(), codes=()):
    """Resolve exact subject titles or explicit, reviewed aliases. Never fuzzy match."""
    resolved = set(codes)
    for value in fields:
        if re.fullmatch(r'\d{2}\.\d{4}', value.strip()):
            resolved.add(value.strip())
        key = normalize_subject(value)
        resolved.update(row[0] for row in db.execute(
            'SELECT cip_code FROM program_subjects WHERE normalized_title=? '
            'UNION SELECT cip_code FROM subject_aliases WHERE alias=?', (key, key)))
    return resolved


def education_target(matcher, listing=None):
    """Explicit posting degrees take precedence over occupational distributions."""
    required = [r for r in (listing or {}).get('hard_requirements', [])
                if r.get('required', True)]
    degrees = [r['value'] for r in required if r['kind'] == 'minimum_degree']
    fields = [r for r in required if r['kind'] == 'degree_field']
    if degrees:
        target = max(degrees, key=DEGREES.get)
        return {'levels': DEGREE_LEVELS.get(target, ()), 'level': target, 'fields': fields,
                'basis': f"Posting requires at least {target.replace('_', ' ')}. Programs shown are at that degree level in a job-linked subject.",
                'kind': 'posting_requirement'}
    return {'fields': fields, 'kind': 'occupation_guidance' if listing is None else 'field_requirement' if fields else 'exploration'}


def set_occupational_level(matcher, soc, target):
    row = matcher.db.execute("""
        SELECT r.category_code, r.value, f.label, r.sheet_id, r.row_number FROM occupation_ratings r
        JOIN response_categories rc ON rc.element_id='2.D.1' AND rc.scale_id=r.scale_id
             AND rc.category_code=r.category_code
        JOIN features f ON f.feature_id=rc.feature_id
        WHERE r.soc_code=? AND r.feature_id='element:2.D.1' AND r.scale_id IN ('RQ','RL')
          AND r.value>0 AND COALESCE(r.recommend_suppress,'N')<>'Y'
          AND COALESCE(r.not_relevant,'N')<>'Y'
        ORDER BY r.value DESC, CAST(r.category_code AS INTEGER) LIMIT 1
    """, (soc,)).fetchone()
    levels = ONET_AWARDS.get(row['category_code'], ()) if row else ()
    # When no degree is reported as the modal entry route, suggest subject-linked
    # short certificates for optional skill development, never a missing degree.
    target['levels'] = levels or CERTIFICATES
    if row:
        target['basis'] = (f"O*NET's most commonly reported education: {row['label'].split(': ', 1)[-1]} "
                           f"({row['value']:g}% of responses). This is occupation guidance, not this employer's degree requirement.")
        if not levels:
            target['basis'] += ' Short certificates are shown only for optional skill development.'
    else:
        target['basis'] = 'No explicit degree level or occupational education distribution is available. Subject-linked certificates are optional exploration.'


def zip_anchor(db, catalog_db, zipcode):
    points = [(row[0], row[1]) for row in db.execute(
        'SELECT latitude,longitude FROM institutions WHERE substr(postal_code,1,5)=? '
        'AND latitude IS NOT NULL AND longitude IS NOT NULL', (zipcode,))]
    if not points:
        for row in catalog_db.execute('SELECT details_json FROM career_resources WHERE substr(postal_code,1,5)=?', (zipcode,)):
            details = json.loads(row[0])
            try:
                lat = float(details.get('latitude') or details.get('latitiude'))
                lon = float(details.get('longitude'))
                if math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180:
                    points.append((lat, lon))
            except (TypeError, ValueError):
                continue
    if points:
        return tuple(sum(p[i] for p in points) / len(points) for i in range(2))
    return None


def miles_between(point, latitude, longitude):
    if point is None or latitude is None or longitude is None:
        return None
    lat1, lon1, lat2, lon2 = map(math.radians, (*point, latitude, longitude))
    value = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 3958.7613 * 2 * math.asin(math.sqrt(min(1, max(0, value))))


def select_programs(db, matcher, zipcode, soc, listing=None, more_limit=12):
    result = {'status': 'no_subject_match', 'in_person': [], 'online': [], 'more': [],
              'basis': '', 'subject_codes': [], 'counts': {'in_person': 0, 'online': 0},
              'note': 'Only exact six-digit CIP subjects linked to this occupation by NCES/BLS are eligible. Offered programs are an IPEDS 2023-24 snapshot; confirm current availability, delivery, admissions, and licensing eligibility with the school.'}
    if not isinstance(soc, str) or not re.fullmatch(r'\d{2}-\d{4}(?:\.\d{2})?', soc):
        result['basis'] = 'Select a catalog occupation to identify matching program subjects.'
        return result
    parent_soc = soc[:7]
    allowed = {r[0] for r in db.execute('SELECT cip_code FROM program_occupations WHERE soc_code=?', (parent_soc,))}
    if not allowed:
        result['basis'] = 'No official program-to-occupation subject mapping is available for this job. Unrelated programs are excluded.'
        return result
    target = education_target(matcher, listing)
    for field in target['fields']:
        # Every field requirement must hold; alternatives within one are OR.
        accepted = subject_codes(db, field.get('values', []), field.get('cip_codes', []))
        allowed &= accepted
    if not allowed:
        result['basis'] = 'The posting’s named fields could not be matched to an exact job-linked CIP subject. Use a precise subject title or six-digit cip_codes in its degree_field requirement. No broader subjects are substituted.'
        return result
    result['subject_codes'] = sorted(allowed)
    if 'levels' not in target:
        # Field-only postings use the held degree level where known, otherwise
        # source guidance supplies an explicitly labeled exploration level.
        held_level = matcher.profile.get('education', {}).get('level') if matcher.profile.get('education') else None
        if target['fields'] and held_level in DEGREE_LEVELS:
            target.update(levels=DEGREE_LEVELS[held_level], level=held_level,
                          basis='Posting field requirement, using your reported degree level. Only job-linked subjects in that field are shown.')
        else:
            set_occupational_level(matcher, soc, target)
    result['basis'] = target['basis']
    if len(soc) > 7 and not soc.endswith('.00'):
        result['basis'] += f' Subject links are for parent occupation {parent_soc}; confirm specialty-specific preparation.'
    # Do not invent a gap when a profile already records the relevant subject and
    # degree. A degree in an unrelated field never passes this subject check.
    education = matcher.profile.get('education') or {}
    held_subjects = subject_codes(db, [education['field']] if education.get('field') else [],
                                 [education['cip_code']] if education.get('cip_code') else [])
    requested_levels = target['levels']
    target_rank = DEGREES.get(target.get('level'))
    if target_rank is None:
        target_rank = next((DEGREES[level] for level, levels in DEGREE_LEVELS.items()
                            if set(requested_levels).issubset(levels)), None)
    if target_rank is not None and DEGREES.get(education.get('level'), -1) >= target_rank and held_subjects & allowed:
        result.update(status='already_reported', basis='Your profile already reports a degree at this level or above in a job-linked subject. No additional degree is recommended for this gap.')
        return result
    if not requested_levels:
        result.update(status='no_degree_target', basis='This posting does not require a postsecondary degree. No university degree is recommended as a missing qualification.')
        return result
    placeholders = ','.join('?' for _ in requested_levels)
    cips = ','.join('?' for _ in allowed)
    rows = db.execute(f"""
        SELECT p.*, s.title AS subject_title, i.name, i.city, i.state, i.postal_code,
               i.address, i.phone, i.website, i.admissions_url, i.latitude, i.longitude
        FROM offered_programs p JOIN institutions i USING(unitid) JOIN program_subjects s USING(cip_code)
        WHERE p.cip_code IN ({cips}) AND p.award_level IN ({placeholders})
          AND (i.website IS NOT NULL OR i.admissions_url IS NOT NULL)
    """, (*sorted(allowed), *requested_levels)).fetchall()
    anchor = zip_anchor(db, matcher.db, zipcode)
    local, online = [], []
    for row in rows:
        distance = miles_between(anchor, row['latitude'], row['longitude'])
        same_zip = (row['postal_code'] or '')[:5] == zipcode
        same_region = (row['postal_code'] or '')[:3] == zipcode[:3]
        nearby = (distance is not None and distance <= 100) or same_zip or (anchor is None and same_region)
        item = {'name': f"{row['name']} — {row['subject_title'].rstrip('.')}",
                'kind': row['award_title'],
                'reason': f"Subject match: CIP {row['cip_code']} ({row['subject_title'].rstrip('.')}) is linked to occupation {parent_soc} by NCES/BLS.",
                'address': ', '.join(str(v) for v in (row['address'], row['city'], row['state'], row['postal_code']) if v),
                'phone': row['phone'] or None, 'url': row['admissions_url'] or row['website'],
                'cip_code': row['cip_code'], 'subject_title': row['subject_title'],
                'award_level': row['award_level'], 'unitid': row['unitid'],
                'online_status': row['online_status'], 'distance_miles': round(distance, 1) if distance is not None else None,
                'source': f"IPEDS 2023-24 programs, row {row['source_row']}; NCES CIP 2020–SOC 2018 crosswalk; institution {row['unitid']} (2024-25)."}
        rank = (0 if same_zip else 1, distance if distance is not None else 100000, row['name'].casefold(), row['cip_code'], row['award_level'])
        if nearby and row['online_status'] == 'none':
            location = (f'About {distance:.0f} miles from a directory-based ZIP estimate; straight-line distance'
                        if distance is not None else 'Same ZIP code' if same_zip else 'Same three-digit ZIP region; distance unavailable')
            local.append((rank, {**item, 'location_basis': location + '. On-site coursework required; confirm the teaching location and format with admissions.'}))
        if row['online_status'] in ('all', 'some'):
            delivery = ('All programs in this subject and award level were reported fully distance-deliverable.'
                        if row['online_status'] == 'all' else
                        'At least one program in this subject and award level was reported fully distance-deliverable.')
            online.append((rank, {**item, 'location_basis': delivery + ' Confirm the exact program and state eligibility.'}))
    def distinct_institutions(options):
        selected, seen = [], set()
        for _, item in sorted(options, key=lambda pair: pair[0]):
            if item['unitid'] not in seen:
                selected.append(item)
                seen.add(item['unitid'])
        return selected
    local, online = distinct_institutions(local), distinct_institutions(online)
    result.update(status='available' if local or online else 'no_programs',
                  in_person=local[:2], online=online[:3],
                  more=(local[2:2 + more_limit // 2] + online[3:3 + more_limit // 2]),
                  counts={'in_person': len(local), 'online': len(online)},
                  location_note=('Nearby campus options are within 100 miles of an approximate ZIP location.' if anchor else
                                 'No exact ZIP location is available. Campus options are restricted to the same three-digit ZIP region; no distance is inferred.'))
    return result


def recommend_programs(matcher, zipcode, soc, listing=None, database=DEFAULT_EDUCATION_DATABASE):
    if not Path(database).is_file():
        return {'status': 'database_unavailable', 'basis': 'The university program database has not been built. Run python -m src.build_education.',
                'in_person': [], 'online': [], 'more': [], 'counts': {'in_person': 0, 'online': 0}, 'note': ''}
    with connect(database) as db:
        return select_programs(db, matcher, zipcode, soc, listing)
