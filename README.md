# Military Career Match — Capstone Career Gap Analysis

A local web app that helps service members and veterans turn their actual military jobs, skills, courses and credentials into civilian career options, and shows the gap to close for each one. It can:

1. **Discover** civilian occupations ranked by relevance to the skills a person confirms.
2. **Compare** a profile against up to four chosen occupations, with a gap breakdown.
3. **Check a job posting**: mandatory requirements checklist plus a weighted, partial-credit score.
4. **Close gaps**: suggest degree and certificate programs near a ZIP code (plus online), American Job Centers and professional associations.
5. **Career insights**: summary of the top 25 matches, readiness by education level, strongest transferable skills and skills to build next.

It is an experimental capstone prototype, not a validated hiring predictor. Data comes from O\*NET 31.0, CareerOneStop, public military occupation catalogs and federal IPEDS/NCES education data.

## Quick start

Requires Python 3.11+ (standard library only, no pip installs) with SQLite FTS5.

```powershell
# 1. Build the generated databases (not stored in git; matching.sqlite3 is ~775 MB)
python -m src.build_catalog
python -m src.build_education

# 2. Run the app, then open http://127.0.0.1:8766/
python -m src.app --open
```

On Windows you can also double-click `Launch Career Match.cmd`. Try one of the six fictional demo profiles from **Try a demo profile**.

Tests: `python -m unittest discover -s tests -v` (Python) and `node tests/<name>.cjs` (UI/state suites).

## Repository layout

| Path | Contents |
|---|---|
| `app/` | Browser UI (vanilla JS, HTML, CSS, Public Sans fonts) |
| `src/` | Python server (`app.py`), matching engine (`career_matching.py`), insights, lookups and database builders |
| `tests/` | Python unit tests and Node UI/state tests |
| `*.xlsx` (root) | O\*NET 31.0 and CareerOneStop (`tcm24-*`) source workbooks used to build the catalog |
| `sources/` | Saved public military and education source snapshots used by the builders |
| `data/` | Legacy CSV prototype (terminal app in `src/main.py`) |
| `examples/` | Demo profiles and sample matching/posting inputs |
| `storage/` | Build reports (the `.sqlite3` databases are generated locally) |
| `docs/` | Matching algorithm, data sources, coverage and audit notes |
| `notes/` | Architecture overview and design diffs written during the project |
| `presentation/` | Final capstone deck, product demo video and the scripts that built the deck |

## The presentation

`presentation/gap-analysis-capstone.pptx` (15 slides) covers the problem (military skills lost in translation), positioning against existing tools, the approach from military job to gap plan, the explainable weighted scoring model (importance × level), national-scale results, demo profile case studies (Jordan Rivera, Maya Thompson, Marcus Lee) showing how changed skills change the top career, evaluation through tests and a user study, the product demo (`presentation/product-demo.mp4`), career insights, and a job-posting check.

Detailed feature documentation: [README.app.md](README.app.md) · [how the app and database work](notes/app-and-database-overview.md) · [matching algorithm](docs/matching_algorithm.md).

## Data licensing

O\*NET 31.0 content is licensed CC BY 4.0 (see `Read Me.txt`). Public Sans font license: `app/fonts/LICENSE.md`. Other source snapshots are public government data; see `docs/` for provenance.
