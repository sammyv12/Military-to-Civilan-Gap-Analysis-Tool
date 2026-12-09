PRAGMA foreign_keys=ON;
CREATE TABLE education_sources (
    source_id TEXT PRIMARY KEY, url TEXT NOT NULL, filename TEXT NOT NULL,
    sha256 TEXT NOT NULL, retrieved_at_utc TEXT NOT NULL, description TEXT NOT NULL
);
CREATE TABLE institutions (
    unitid TEXT PRIMARY KEY, name TEXT NOT NULL, address TEXT, city TEXT,
    state TEXT, postal_code TEXT, phone TEXT, website TEXT, admissions_url TEXT,
    latitude REAL, longitude REAL, degree_granting INTEGER NOT NULL,
    source_id TEXT NOT NULL REFERENCES education_sources, source_row INTEGER NOT NULL
);
CREATE INDEX institutions_zip ON institutions(postal_code);
CREATE TABLE program_subjects (
    cip_code TEXT PRIMARY KEY, title TEXT NOT NULL, normalized_title TEXT NOT NULL,
    definition TEXT, source_id TEXT NOT NULL REFERENCES education_sources, source_row INTEGER NOT NULL
);
CREATE INDEX program_subjects_title ON program_subjects(normalized_title);
CREATE TABLE subject_aliases (
    alias TEXT NOT NULL, cip_code TEXT NOT NULL REFERENCES program_subjects,
    PRIMARY KEY(alias,cip_code)
);
CREATE TABLE program_occupations (
    cip_code TEXT NOT NULL REFERENCES program_subjects, soc_code TEXT NOT NULL,
    occupation_title TEXT NOT NULL, source_id TEXT NOT NULL REFERENCES education_sources,
    source_row INTEGER NOT NULL, PRIMARY KEY(cip_code,soc_code)
);
CREATE INDEX program_occupations_soc ON program_occupations(soc_code,cip_code);
CREATE TABLE offered_programs (
    unitid TEXT NOT NULL REFERENCES institutions, cip_code TEXT NOT NULL REFERENCES program_subjects,
    award_level TEXT NOT NULL, award_title TEXT NOT NULL, program_count INTEGER NOT NULL CHECK(program_count>0),
    online_status TEXT NOT NULL CHECK(online_status IN ('all','some','none','unknown')),
    source_id TEXT NOT NULL REFERENCES education_sources, source_row INTEGER NOT NULL,
    PRIMARY KEY(unitid,cip_code,award_level)
);
CREATE INDEX offered_programs_subject ON offered_programs(cip_code,award_level,online_status);
CREATE TABLE education_metadata (key TEXT PRIMARY KEY,value TEXT NOT NULL);
