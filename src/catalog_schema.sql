PRAGMA foreign_keys = ON;
CREATE TABLE catalog_metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE source_files (
    file_id INTEGER PRIMARY KEY, relative_path TEXT NOT NULL UNIQUE,
    sha256 TEXT NOT NULL, bytes INTEGER NOT NULL,
    duplicate_of INTEGER REFERENCES source_files(file_id)
);
CREATE TABLE source_sheets (
    sheet_id INTEGER PRIMARY KEY, file_id INTEGER NOT NULL REFERENCES source_files,
    sheet_name TEXT NOT NULL, table_name TEXT NOT NULL UNIQUE,
    headers_json TEXT NOT NULL, row_count INTEGER NOT NULL DEFAULT 0,
    blank_rows INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE import_issues (
    issue_id INTEGER PRIMARY KEY, sheet_id INTEGER REFERENCES source_sheets,
    row_number INTEGER, kind TEXT NOT NULL, detail TEXT NOT NULL
);
CREATE TABLE occupations (
    soc_code TEXT PRIMARY KEY, title TEXT NOT NULL, description TEXT,
    sheet_id INTEGER NOT NULL REFERENCES source_sheets, row_number INTEGER NOT NULL
);
CREATE TABLE elements (
    element_id TEXT PRIMARY KEY, name TEXT NOT NULL, description TEXT,
    parent_id TEXT REFERENCES elements DEFERRABLE INITIALLY DEFERRED
);
CREATE TABLE scales (
    scale_id TEXT PRIMARY KEY, name TEXT NOT NULL,
    minimum REAL, maximum REAL, CHECK(minimum IS NULL OR maximum >= minimum)
);
CREATE TABLE categories (
    category_id TEXT PRIMARY KEY, label TEXT NOT NULL, description TEXT NOT NULL
);
CREATE TABLE features (
    feature_id TEXT PRIMARY KEY, category_id TEXT NOT NULL REFERENCES categories,
    label TEXT NOT NULL, search_text TEXT NOT NULL, description TEXT,
    element_id TEXT REFERENCES elements,
    sheet_id INTEGER NOT NULL REFERENCES source_sheets, row_number INTEGER NOT NULL
);
CREATE INDEX features_category ON features(category_id, label COLLATE NOCASE, feature_id);
CREATE TABLE response_categories (
    feature_id TEXT PRIMARY KEY REFERENCES features,
    element_id TEXT REFERENCES elements, scale_id TEXT NOT NULL REFERENCES scales,
    category_code TEXT NOT NULL,
    UNIQUE(element_id, scale_id, category_code)
);
CREATE TABLE occupation_ratings (
    rating_id INTEGER PRIMARY KEY, soc_code TEXT NOT NULL REFERENCES occupations,
    feature_id TEXT NOT NULL REFERENCES features, scale_id TEXT NOT NULL REFERENCES scales,
    category_code TEXT NOT NULL DEFAULT '', value REAL NOT NULL,
    sample_size INTEGER, standard_error REAL, lower_ci REAL, upper_ci REAL,
    recommend_suppress TEXT CHECK(recommend_suppress IS NULL OR recommend_suppress IN ('Y','N')),
    not_relevant TEXT CHECK(not_relevant IS NULL OR not_relevant IN ('Y','N')),
    date TEXT, domain_source TEXT,
    sheet_id INTEGER NOT NULL REFERENCES source_sheets, row_number INTEGER NOT NULL,
    UNIQUE(sheet_id, row_number)
);
CREATE INDEX ratings_feature ON occupation_ratings(feature_id, soc_code);
CREATE INDEX ratings_occupation ON occupation_ratings(soc_code, feature_id, scale_id);
CREATE TABLE occupation_features (
    soc_code TEXT NOT NULL REFERENCES occupations,
    feature_id TEXT NOT NULL REFERENCES features,
    relation TEXT NOT NULL, details_json TEXT,
    sheet_id INTEGER NOT NULL REFERENCES source_sheets, row_number INTEGER NOT NULL,
    PRIMARY KEY(soc_code, feature_id, relation, sheet_id, row_number)
);
CREATE INDEX occupation_features_feature ON occupation_features(feature_id, soc_code);
CREATE TABLE feature_relationships (
    from_feature_id TEXT NOT NULL REFERENCES features,
    to_feature_id TEXT NOT NULL REFERENCES features, relation TEXT NOT NULL,
    sheet_id INTEGER NOT NULL REFERENCES source_sheets, row_number INTEGER NOT NULL,
    PRIMARY KEY(from_feature_id, to_feature_id, relation, sheet_id, row_number)
);
CREATE TABLE occupation_titles (
    soc_code TEXT NOT NULL REFERENCES occupations, title TEXT NOT NULL,
    title_type TEXT NOT NULL, short_title TEXT,
    sheet_id INTEGER NOT NULL REFERENCES source_sheets, row_number INTEGER NOT NULL,
    PRIMARY KEY(soc_code, title, title_type, sheet_id, row_number)
);
CREATE INDEX occupation_titles_text ON occupation_titles(title COLLATE NOCASE);
CREATE TABLE related_occupations (
    soc_code TEXT NOT NULL REFERENCES occupations,
    related_soc_code TEXT NOT NULL REFERENCES occupations,
    tier TEXT NOT NULL, sort_order INTEGER,
    sheet_id INTEGER NOT NULL REFERENCES source_sheets, row_number INTEGER NOT NULL,
    PRIMARY KEY(soc_code, related_soc_code, tier)
);
CREATE TABLE certifications (
    certification_id TEXT PRIMARY KEY, feature_id TEXT NOT NULL REFERENCES features,
    acronym TEXT, organization_id TEXT, organization_name TEXT, url TEXT,
    details_json TEXT NOT NULL,
    sheet_id INTEGER NOT NULL REFERENCES source_sheets, row_number INTEGER NOT NULL
);
CREATE TABLE certification_types (
    certification_id TEXT NOT NULL REFERENCES certifications,
    type TEXT NOT NULL, sort_order TEXT,
    sheet_id INTEGER NOT NULL REFERENCES source_sheets, row_number INTEGER NOT NULL,
    PRIMARY KEY(certification_id,type)
);
CREATE TABLE career_resources (
    resource_id INTEGER PRIMARY KEY, resource_type TEXT NOT NULL,
    name TEXT, city TEXT, state TEXT, postal_code TEXT, url TEXT,
    source_soc_code TEXT, soc_code TEXT REFERENCES occupations,
    details_json TEXT NOT NULL,
    sheet_id INTEGER NOT NULL REFERENCES source_sheets, row_number INTEGER NOT NULL
);
CREATE TABLE feature_keywords (
    feature_id TEXT NOT NULL REFERENCES features, keyword TEXT NOT NULL,
    keyword_type TEXT, sheet_id INTEGER NOT NULL REFERENCES source_sheets,
    row_number INTEGER NOT NULL,
    PRIMARY KEY(feature_id, keyword, sheet_id, row_number)
);
CREATE TABLE scale_anchors (
    element_id TEXT NOT NULL REFERENCES elements, scale_id TEXT NOT NULL REFERENCES scales,
    value REAL NOT NULL, description TEXT NOT NULL,
    sheet_id INTEGER NOT NULL REFERENCES source_sheets, row_number INTEGER NOT NULL
);

-- Curated military knowledge is separate from civilian occupational averages.
-- Empty until an authoritative MOS/rank/duty source is supplied and reviewed.
CREATE TABLE military_occupations (
    military_occupation_id INTEGER PRIMARY KEY, branch TEXT NOT NULL,
    code TEXT NOT NULL, title TEXT NOT NULL, source_reference TEXT NOT NULL,
    UNIQUE(branch, code)
);
CREATE TABLE military_profiles (
    military_profile_id INTEGER PRIMARY KEY,
    military_occupation_id INTEGER NOT NULL REFERENCES military_occupations,
    profile_type TEXT NOT NULL CHECK(profile_type IN ('baseline','rank','duty')),
    name TEXT NOT NULL, pay_grade_family TEXT CHECK(pay_grade_family IN ('E','W','O')),
    minimum_grade INTEGER, maximum_grade INTEGER,
    source_reference TEXT NOT NULL,
    CHECK((minimum_grade IS NULL AND maximum_grade IS NULL) OR
          (pay_grade_family IS NOT NULL AND minimum_grade >= 1 AND maximum_grade >= minimum_grade)),
    CHECK(profile_type <> 'rank' OR minimum_grade IS NOT NULL)
);
CREATE TABLE military_feature_defaults (
    military_profile_id INTEGER NOT NULL REFERENCES military_profiles,
    feature_id TEXT NOT NULL REFERENCES features,
    suggested_level REAL, scale_id TEXT REFERENCES scales,
    status TEXT NOT NULL CHECK(status IN ('candidate','reviewed','retired')),
    source_reference TEXT NOT NULL, rationale TEXT NOT NULL,
    CHECK(suggested_level IS NULL OR scale_id IS NOT NULL),
    PRIMARY KEY(military_profile_id, feature_id)
);
CREATE TABLE user_experience (
    experience_id INTEGER PRIMARY KEY, user_id TEXT NOT NULL,
    military_occupation_id INTEGER REFERENCES military_occupations,
    military_profile_id INTEGER REFERENCES military_profiles,
    pay_grade TEXT, position_title TEXT, component TEXT,
    years_experience REAL CHECK(years_experience >= 0),
    personnel_supervised INTEGER CHECK(personnel_supervised >= 0),
    evidence_reference TEXT
);
CREATE TABLE user_features (
    user_id TEXT NOT NULL, feature_id TEXT NOT NULL REFERENCES features,
    experience_id INTEGER REFERENCES user_experience, proficiency REAL,
    scale_id TEXT REFERENCES scales,
    years_experience REAL CHECK(years_experience >= 0),
    evidence_status TEXT NOT NULL CHECK(evidence_status IN ('suggested','self_reported','verified','rejected')),
    evidence_reference TEXT, PRIMARY KEY(user_id, feature_id),
    CHECK(proficiency IS NULL OR scale_id IS NOT NULL)
);
CREATE VIEW matchable_occupation_features AS
SELECT soc_code, feature_id, scale_id, category_code, value,
       sheet_id, row_number, 'rating' AS relation
FROM occupation_ratings
WHERE COALESCE(recommend_suppress,'N') <> 'Y' AND COALESCE(not_relevant,'N') <> 'Y'
UNION ALL
SELECT soc_code, feature_id, NULL, '', NULL, sheet_id, row_number, relation
FROM occupation_features
WHERE relation <> 'response_distribution'
   OR (json_extract(details_json,'$.value') > 0
       AND COALESCE(json_extract(details_json,'$.recommend_suppress'),'N') <> 'Y'
       AND COALESCE(json_extract(details_json,'$.not_relevant'),'N') <> 'Y');
PRAGMA user_version = 1;
