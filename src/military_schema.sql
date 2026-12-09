-- Public-source military knowledge, versioned separately from personal evidence.
CREATE INDEX IF NOT EXISTS elements_parent ON elements(parent_id);
CREATE TABLE IF NOT EXISTS military_public_sources (
    source_id TEXT PRIMARY KEY, title TEXT NOT NULL, publisher TEXT NOT NULL,
    url TEXT NOT NULL, local_path TEXT NOT NULL, sha256 TEXT NOT NULL,
    retrieved_at_utc TEXT NOT NULL, published_date TEXT,
    public_access INTEGER NOT NULL CHECK(public_access=1),
    extraction_method TEXT NOT NULL, coverage_note TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS military_service_code_types (
    service_code TEXT PRIMARY KEY, branch TEXT NOT NULL,
    code_system TEXT NOT NULL, primary_occupation_family INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS military_codes (
    military_code_id TEXT PRIMARY KEY,
    service_code TEXT NOT NULL REFERENCES military_service_code_types,
    branch TEXT NOT NULL, code TEXT NOT NULL,
    personnel_category TEXT NOT NULL CHECK(personnel_category IN ('enlisted','officer','warrant_officer','unspecified')),
    title TEXT NOT NULL,
    source_status TEXT NOT NULL CHECK(source_status IN ('active_in_snapshot','obsolete_in_snapshot','listed_in_manual','supplemental_only')),
    status_as_of TEXT, primary_source_id TEXT NOT NULL REFERENCES military_public_sources,
    source_locator TEXT NOT NULL,
    UNIQUE(service_code,personnel_category,code)
);
CREATE INDEX IF NOT EXISTS military_codes_lookup ON military_codes(branch,code,personnel_category);
CREATE TABLE IF NOT EXISTS military_code_observations (
    observation_id INTEGER PRIMARY KEY, military_code_id TEXT REFERENCES military_codes,
    source_id TEXT NOT NULL REFERENCES military_public_sources, locator TEXT NOT NULL,
    source_title TEXT NOT NULL, source_status TEXT, start_date TEXT, end_date TEXT,
    raw_json TEXT NOT NULL, UNIQUE(source_id,locator)
);
CREATE TABLE IF NOT EXISTS military_descriptions (
    description_id TEXT PRIMARY KEY, branch TEXT NOT NULL, personnel_category TEXT NOT NULL,
    code_pattern TEXT NOT NULL, title TEXT NOT NULL,
    scope TEXT NOT NULL CHECK(scope IN ('occupation','skill_level','duty','additional_qualification')),
    scope_label TEXT, summary TEXT NOT NULL, duties TEXT NOT NULL,
    qualifications TEXT NOT NULL, full_text TEXT NOT NULL,
    source_id TEXT NOT NULL REFERENCES military_public_sources, source_locator TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS military_code_descriptions (
    military_code_id TEXT NOT NULL REFERENCES military_codes,
    description_id TEXT NOT NULL REFERENCES military_descriptions,
    link_method TEXT NOT NULL, PRIMARY KEY(military_code_id,description_id)
);
CREATE INDEX IF NOT EXISTS military_code_descriptions_desc ON military_code_descriptions(description_id);
CREATE TABLE IF NOT EXISTS military_rank_evidence (
    rank_evidence_id INTEGER PRIMARY KEY,
    military_code_id TEXT NOT NULL REFERENCES military_codes,
    description_id TEXT REFERENCES military_descriptions,
    evidence_kind TEXT NOT NULL CHECK(evidence_kind IN ('occupation_rank_range','skill_level_grade','prerequisite','qualification_level','unparsed_rank_statement')),
    grade_family TEXT CHECK(grade_family IN ('E','W','O')),
    minimum_grade INTEGER, maximum_grade INTEGER,
    qualification_level TEXT, source_statement TEXT NOT NULL,
    source_id TEXT NOT NULL REFERENCES military_public_sources, source_locator TEXT NOT NULL,
    CHECK(minimum_grade IS NULL OR maximum_grade >= minimum_grade)
);
CREATE INDEX IF NOT EXISTS military_rank_evidence_code ON military_rank_evidence(military_code_id);
CREATE TABLE IF NOT EXISTS military_civilian_links (
    military_code_id TEXT NOT NULL REFERENCES military_codes,
    source_soc_code TEXT NOT NULL, soc_code TEXT REFERENCES occupations,
    source_id TEXT NOT NULL REFERENCES military_public_sources,
    source_locator TEXT NOT NULL, relationship TEXT NOT NULL,
    PRIMARY KEY(military_code_id,source_soc_code,source_id)
);
CREATE INDEX IF NOT EXISTS military_civilian_links_soc ON military_civilian_links(soc_code);
CREATE TABLE IF NOT EXISTS military_description_features (
    description_id TEXT NOT NULL REFERENCES military_descriptions,
    feature_id TEXT NOT NULL REFERENCES features,
    mapping_method TEXT NOT NULL CHECK(mapping_method IN ('description_rule','exact_qualification_mention')),
    review_status TEXT NOT NULL CHECK(review_status IN ('candidate','reviewed','rejected')),
    rule_id TEXT NOT NULL, evidence_text TEXT NOT NULL, rationale TEXT NOT NULL,
    PRIMARY KEY(description_id,feature_id,mapping_method)
);
CREATE INDEX IF NOT EXISTS military_description_features_feature ON military_description_features(feature_id);
-- Curated, source-cited baselines for codes that otherwise get fewer than 3 skills.
-- Kept apart from official descriptions; every row is a candidate the user confirms.
CREATE TABLE IF NOT EXISTS military_researched_features (
    military_code_id TEXT NOT NULL REFERENCES military_codes,
    feature_id TEXT NOT NULL REFERENCES features,
    evidence_basis TEXT NOT NULL CHECK(evidence_basis IN ('official_text','official_web','program_context')),
    evidence_text TEXT NOT NULL, source_urls TEXT NOT NULL, researched_on TEXT NOT NULL,
    review_status TEXT NOT NULL DEFAULT 'candidate' CHECK(review_status IN ('candidate','reviewed','rejected')),
    PRIMARY KEY(military_code_id,feature_id)
);
CREATE TABLE IF NOT EXISTS military_code_aliases (
    alias_code_id TEXT PRIMARY KEY, canonical_code_id TEXT NOT NULL REFERENCES military_codes,
    alias_code TEXT NOT NULL, alias_title TEXT NOT NULL, reason TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS military_code_aliases_canonical ON military_code_aliases(canonical_code_id);
-- Skill-level requirements attached under one MOS; the person's responsibility
-- in the role selects which levels apply (that level and every level below).
CREATE TABLE IF NOT EXISTS military_description_levels (
    description_id TEXT PRIMARY KEY REFERENCES military_descriptions,
    level_rank INTEGER NOT NULL, level_label TEXT NOT NULL
);
DROP TABLE IF EXISTS military_code_levels;
CREATE TABLE IF NOT EXISTS military_coverage_issues (
    issue_id INTEGER PRIMARY KEY, military_code_id TEXT REFERENCES military_codes,
    source_id TEXT REFERENCES military_public_sources,
    kind TEXT NOT NULL, detail TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS military_build_metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE VIEW IF NOT EXISTS military_skill_candidates AS
SELECT cd.military_code_id,d.description_id,d.scope,d.scope_label,
       df.feature_id,f.category_id,f.label,df.mapping_method,df.review_status,
       df.rule_id,df.evidence_text,df.rationale,d.source_id,d.source_locator
FROM military_code_descriptions cd
JOIN military_descriptions d USING(description_id)
JOIN military_description_features df USING(description_id)
JOIN features f USING(feature_id);
CREATE VIEW IF NOT EXISTS military_crosswalk_feature_candidates AS
SELECT DISTINCT l.military_code_id,m.feature_id,l.soc_code,
       l.source_id,l.source_locator,'crosswalk_projection' AS mapping_method,
       'candidate' AS review_status
FROM military_civilian_links l
JOIN matchable_occupation_features m ON m.soc_code=l.soc_code
WHERE m.relation NOT IN ('illustrative_interest','response_distribution')
  AND (m.value IS NULL OR m.value>0);
