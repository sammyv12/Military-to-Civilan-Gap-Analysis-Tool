"""Explain profile gaps and suggest catalog contacts and explicit search routes.

The supplied catalog is a directory snapshot, not a live program inventory.
ZIP prefixes group directory records; they are never treated as distances.
"""

import json
import re
from urllib.parse import urlencode, urlsplit

from .education import recommend_programs


def safe_url(value):
    if not isinstance(value, str):
        return None
    parsed = urlsplit(value.strip())
    return value.strip() if parsed.scheme in ('http', 'https') and parsed.netloc else None


def search_link(path, **query):
    return 'https://www.careeronestop.org/' + path + '?' + urlencode(query)


def recommend(matcher, postal_code, soc=None, listing=None, focus_label=None):
    """Recompute gaps server-side; never trust a client's claimed missing skills."""
    if not isinstance(postal_code, str) or not re.fullmatch(r'\d{5}(?:-\d{4})?', postal_code.strip()):
        raise ValueError('Enter a five-digit US ZIP code (or ZIP+4).')
    zipcode = postal_code.strip()[:5]
    if listing is not None:
        comparison = matcher.compare_listing(listing)
        soc, title = comparison['soc_code'], comparison['title']
        gaps = []
        for item in comparison['hard_requirements'] + comparison['graded_criteria']:
            if item['status'] == 'met':
                continue
            feature = matcher.db.execute('SELECT label FROM features WHERE feature_id=?',
                                         (item.get('feature_id'),)).fetchone()
            label = (feature['label'] if feature else item.get('listing_text') or
                     ', '.join(item.get('values', []) or item.get('cip_codes', [])) or
                     (item['kind'].replace('_', ' ') + ': ' + str(item.get('value', '')).replace('_', ' ')))
            gaps.append({'label': label, 'feature_id': item.get('feature_id'),
                         'status': item['status'], 'kind': item['kind']})
    else:
        comparison = matcher.compare(soc)
        title = comparison['title']
        assessment = comparison['assessment']
        gaps = [{**item, 'status': 'not_met', 'kind': 'skill'}
                for item in assessment['confirmed_or_reported_gaps']]
        seen = {item['feature_id'] for item in gaps}
        gaps += [{**item, 'status': 'unknown', 'kind': 'skill'}
                 for item in matcher.missing_job_skills(soc) if item['feature_id'] not in seen]

    # Focus on a reported gap before an unassessed qualification.
    gaps.sort(key=lambda item: item['status'] == 'unknown')
    focus = gaps[0]['label'] if gaps else title
    if focus_label is not None:
        if focus_label not in {item['label'] for item in gaps}:
            raise ValueError('Choose a qualification from the current gap list.')
        focus = focus_label
    purpose = f'Ask about training, certification preparation, or work experience for {focus}.'
    local = []
    seen = set()
    for row in matcher.db.execute("""
        SELECT * FROM career_resources WHERE resource_type='job_center'
        AND substr(postal_code,1,3)=?
        ORDER BY CASE WHEN substr(postal_code,1,5)=? THEN 0 ELSE 1 END,
                 name COLLATE NOCASE, resource_id
    """, (zipcode[:3], zipcode)):
        details = json.loads(row['details_json'])
        if str(details.get('center_closure_y_n') or '').upper() == 'Y':
            continue
        address = ', '.join(str(value) for value in
                            [details.get('address1'), details.get('address2'), row['city'],
                             row['state'], row['postal_code']] if value)
        key = ((row['name'] or '').casefold(), address.casefold())
        if key in seen:
            continue
        seen.add(key)
        local.append({'name': row['name'], 'kind': 'Training and job-search referral',
                      'reason': purpose, 'address': address,
                      'phone': details.get('phone'), 'email': details.get('email_address'),
                      'url': safe_url(row['url']),
                      'location_basis': ('Same ZIP code' if (row['postal_code'] or '')[:5] == zipcode
                                         else 'Same three-digit ZIP region; distance unavailable'),
                      'source': f"Catalog directory · sheet {row['sheet_id']}, row {row['row_number']}"})
        if len(local) == 2:
            break

    training = {'name': 'Find local schools and training programs', 'kind': 'Local program search',
                'reason': f'Explore programs for {title} near {zipcode}; ask about {focus}.',
                'url': search_link('Toolkit/Training/find-local-training.aspx', keyword=soc or title,
                                   location=zipcode),
                'location_basis': f'Search near ZIP {zipcode}; choose in-person delivery on the provider site',
                'source': 'CareerOneStop search · no local program record in this catalog'}
    if len(local) < 2:
        local.append(training)
    if len(local) < 2:
        local.append({'name': 'Find an American Job Center', 'kind': 'Local contact search',
                      'reason': purpose,
                      'url': search_link('LocalHelp/AmericanJobCenters/find-american-job-centers.aspx',
                                         location=zipcode),
                      'location_basis': f'Search near ZIP {zipcode}; local contact not available in catalog',
                      'source': 'CareerOneStop search'})

    online = []
    for gap in gaps:
        if gap['kind'] != 'certification':
            continue
        cert = matcher.db.execute('SELECT * FROM certifications WHERE feature_id=?',
                                  (gap['feature_id'],)).fetchone()
        if cert is None or not safe_url(cert['url']):
            continue
        details = json.loads(cert['details_json'])
        online.append({'name': gap['label'], 'kind': 'Certification provider website',
                       'reason': f"{'Unassessed' if gap['status'] == 'unknown' else 'Missing'} posting credential. Contact the issuer about preparation and exam options; online delivery is unconfirmed.",
                       'organization': cert['organization_name'], 'url': safe_url(cert['url']),
                       'phone': details.get('org_phone1'), 'email': details.get('org_email'),
                       'source': f"Catalog certification · sheet {cert['sheet_id']}, row {cert['row_number']}"})
        break
    online += [
        {'name': f'Explore online learning for {focus}', 'kind': 'Online course search',
         'reason': 'Search this profile gap and compare course content, cost, and prerequisites.',
         'url': 'https://www.coursera.org/search?' + urlencode({'query': title + ' ' + focus}),
         'source': 'Coursera search · course suitability has not been verified'},
        {'name': 'Explore certification options', 'kind': 'Certification search',
         'reason': f'Look for credentials related to {focus}. Check delivery format with each issuer.',
         'url': search_link('Toolkit/Training/find-certifications.aspx', keyword=title + ' ' + focus),
         'source': 'CareerOneStop search · certifications are not automatically job requirements'},
        {'name': f'Explore jobs and experience near {zipcode}', 'kind': 'Online job board',
         'reason': f'Explore {title} postings and ask about entry routes or supervised experience.',
         'url': search_link('Toolkit/Jobs/find-jobs.aspx', keyword=title, location=zipcode),
         'source': 'CareerOneStop job search · openings are not stored in this catalog'},
    ]
    # Always include learning and job exploration alongside a required issuer.
    if len(online) > 3:
        online.pop(2)
    programs = recommend_programs(matcher, zipcode, soc, listing)
    return {'zip_code': zipcode, 'title': title, 'gaps': gaps, 'focus': focus,
            'in_person': programs['in_person'], 'online': programs['online'],
            'explore_more': programs['more'], 'education': programs,
            'support_resources': local + online + [training],
            'note': 'Unknown means unassessed, not missing. University programs are filtered by the job’s official subject mapping and any stated degree and field requirements. A program link does not establish admission, licensure, or employer acceptance. Contact schools to confirm current offerings and costs.'}
