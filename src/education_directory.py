"""Paged search of all school programs and professional certifications."""

from pathlib import Path
import re

from .build_education import DEFAULT_EDUCATION_DATABASE
from .catalog import connect, search_pattern
from .recommendations import safe_url


def search_directory(catalog_database, query, education_database=DEFAULT_EDUCATION_DATABASE):
    if not Path(education_database).is_file():
        raise ValueError('The school directory is unavailable. Build the education database and try again.')
    try:
        page = int(query.get('page', '1'))
    except (TypeError, ValueError):
        raise ValueError('Page must be a positive integer.') from None
    if page < 1:
        raise ValueError('Page must be a positive integer.')
    kind = query.get('type', '')
    degree = query.get('degree', '')
    delivery = query.get('delivery', '')
    school_type = query.get('school_type', '')
    zipcode = query.get('zip', '').strip()
    zip_scope = query.get('zip_scope', 'exact')
    soc = query.get('soc', '')
    if kind not in ('', 'degree', 'academic_certificate', 'professional_certification'):
        raise ValueError('Choose a supported program type.')
    if degree not in ('', 'associates', 'bachelors', 'masters', 'doctorate'):
        raise ValueError('Choose a supported degree level.')
    if delivery not in ('', 'online', 'onsite') or school_type not in ('', 'degree_granting', 'other'):
        raise ValueError('Choose a supported delivery or school type.')
    if zipcode and not re.fullmatch(r'\d{5}(?:-\d{4})?', zipcode):
        raise ValueError('Enter a five-digit US ZIP code or ZIP+4.')
    if zip_scope not in ('exact', 'region'):
        raise ValueError('Choose exact ZIP or three-digit ZIP region.')
    if soc and not re.fullmatch(r'\d{2}-\d{4}(?:\.\d{2})?', soc):
        raise ValueError('Choose a valid occupation code.')
    filters, parameters = [], []
    for key, columns in [('q', ('title', 'description')), ('school', ('school',))]:
        value = query.get(key, '').strip()
        if len(value) > 150:
            raise ValueError('Search terms must be 150 characters or fewer.')
        if value:
            filters.append('(' + ' OR '.join(f"lower({column}) LIKE ? ESCAPE '\\'" for column in columns) + ')')
            parameters.extend([search_pattern(value)] * len(columns))
    if kind:
        filters.append('kind=?'); parameters.append(kind)
    if degree:
        filters.append("award_level LIKE 'doctorate_%'" if degree == 'doctorate' else 'award_level=?')
        if degree != 'doctorate':
            parameters.append(degree)
    if delivery:
        filters.append("online_status IN ('all','some')" if delivery == 'online' else "online_status='none'")
    if school_type:
        filters.append('degree_granting=?'); parameters.append(int(school_type == 'degree_granting'))
    if zipcode:
        length = 3 if zip_scope == 'region' else 5
        filters.append(f'substr(postal_code,1,{length})=?'); parameters.append(zipcode[:length])
    if soc:
        filters.append('cip_code IN (SELECT cip_code FROM program_occupations WHERE soc_code=?)')
        parameters.append(soc[:7])
    where = ' WHERE ' + ' AND '.join(filters) if filters else ''
    cte = """
        WITH directory AS (
          SELECT 'program:'||p.unitid||':'||p.cip_code||':'||p.award_level AS id,
                 CASE WHEN p.award_level IN ('associates','bachelors','masters') OR p.award_level LIKE 'doctorate_%'
                      THEN 'degree' ELSE 'academic_certificate' END AS kind,
                 s.title AS title, COALESCE(s.definition,'') AS description, i.name AS school,
                 p.award_level, p.award_title, p.cip_code, i.postal_code, i.city, i.state,
                 i.address, i.phone, NULL AS email, COALESCE(i.admissions_url,i.website) AS url,
                 p.online_status, i.degree_granting, 'IPEDS 2023-24 programs / 2024-25 institutions' AS source
          FROM offered_programs p JOIN program_subjects s USING(cip_code) JOIN institutions i USING(unitid)
          UNION ALL
          SELECT 'certification:'||c.certification_id, 'professional_certification',
                 f.label, COALESCE(json_extract(c.details_json,'$.cert_description'),''),
                 COALESCE(c.organization_name,''), NULL, 'Professional certification', NULL, NULL, NULL, NULL,
                 json_extract(c.details_json,'$.org_addres'), json_extract(c.details_json,'$.org_phone1'),
                 json_extract(c.details_json,'$.org_email'), c.url, 'unknown', NULL,
                 'Supplied certification directory snapshot; delivery unconfirmed'
          FROM credentials.certifications c JOIN credentials.features f USING(feature_id)
        )
    """
    with connect(education_database) as db:
        db.execute('ATTACH DATABASE ? AS credentials', (Path(catalog_database).resolve().as_uri() + '?mode=ro',))
        occupation = None
        if soc:
            occupation = db.execute('SELECT title FROM credentials.occupations WHERE soc_code=?', (soc,)).fetchone()
            if occupation is None:
                raise ValueError('The selected occupation is not in the catalog.')
        total = db.execute(cte + 'SELECT count(*) FROM directory' + where, parameters).fetchone()[0]
        pages = max(1, (total + 9) // 10)
        page = min(page, pages)
        rows = db.execute(cte + 'SELECT * FROM directory' + where +
                          ' ORDER BY school COLLATE NOCASE,title COLLATE NOCASE,award_level,id LIMIT 10 OFFSET ?',
                          (*parameters, (page - 1) * 10)).fetchall()
        options = []
        for row in rows:
            item = dict(row)
            # Only web links are rendered as actions; source content remains text.
            item['url'] = safe_url(item['url'])
            options.append(item)
    return {'options': options, 'total': total, 'page': page, 'pages': pages, 'page_size': 10,
            'has_previous': page > 1, 'has_next': page < pages,
            'occupation': occupation['title'] if occupation else None}
