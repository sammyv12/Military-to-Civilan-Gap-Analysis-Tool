"""Build the fictional demo profiles that the app can load with one click.

Each profile is assembled the same way the browser builds one: an MOS is chosen,
its skills are attached through /api/skills/automatic, and a responsibility, pay
grade and years in the job are recorded. Certifications and qualifications are added on top.
Each person also has a variant: the same military jobs, but with some suggested
skills removed and others added by hand, plus different certifications, so the
same background leads Discover to a different best-matching career.
The output uses the browser's saved-profile format, so it is also a valid backup
file for "Import backup".

Run: python -m src.build_demo_profiles
"""

import argparse
import json
from pathlib import Path
import uuid

from . import catalog, military
from .build_catalog import DEFAULT_DATABASE, ROOT
from .skill_picker import automatic_skills

OUTPUT = ROOT / "examples" / "demo_profiles.json"
NAMESPACE = uuid.UUID("6d1f3c4e-5b2a-4c8e-9f10-2b7a8d5e1c33")

# Fictional people. Codes, grades and credentials are realistic for the MOS.
PROFILES = [
    {
        "key": "it-specialist",
        "name": "Jordan Rivera (demo)",
        "summary": "Army 25B IT Specialist · E-6 team lead · Security+",
        "degree": ("associates", "Information technology"),
        "credentials": ["certification:0642"],  # CompTIA Network+
        "jobs": [
            {"branch": "Army", "code": "25B", "grade": "E6", "scope": "lead", "years": 8,
             "credentials": ["certification:3497"],  # CompTIA Security+ (DoD 8140 requirement)
             "qualifications": ["Basic Leader Course", "Information System Security Officer (ISSO) appointment"]},
        ],
    },
    {
        "key": "combat-medic",
        "name": "Maya Thompson (demo)",
        "summary": "Army 68W Combat Medic · E-5 · EMT certified",
        "degree": ("high_school", None),
        "credentials": [],
        "jobs": [
            {"branch": "Army", "code": "68W", "grade": "E5", "scope": "mid", "years": 5,
             "credentials": ["certification:0291", "certification:8650"],  # NREMT EMT, BLS
             "qualifications": ["Tactical Combat Casualty Care (TCCC)", "Combat Lifesaver Course instructor"]},
        ],
    },
    {
        "key": "mechanic-to-supply",
        "name": "Marcus Lee (demo)",
        "summary": "Army 91B Mechanic → 92Y Supply NCO · two jobs",
        "degree": ("high_school", None),
        "credentials": ["certification:6505"],  # Certified Logistics Associate
        "jobs": [
            {"branch": "Army", "code": "91B", "grade": "E4", "scope": "junior", "years": 4,
             "credentials": ["certification:5234"],  # ASE A1 Engine Repair
             "qualifications": ["Wheeled Vehicle Recovery Operations"]},
            {"branch": "Army", "code": "92Y", "grade": "E6", "scope": "lead", "years": 5,
             "credentials": [],
             "qualifications": ["Basic Leader Course", "Unit Supply Sergeant duty appointment"]},
        ],
    },
]

# Same person and military jobs as the original demo, with a different emphasis:
# "remove" drops suggested skills (as the person would with the remove button) and
# "add" holds skills, tasks and software the person picked by hand. Each variant's
# best Discover match differs from its original's (checked in tests/test_insights.py).
VARIANTS = [
    {
        "key": "it-specialist-security",
        "base": "it-specialist",
        "name": "Jordan Rivera · Variant (demo)",
        "summary": "Army 25B IT Specialist · E-6 · cybersecurity focus · Security+, CEH",
        "credentials": ["certification:11458"],  # Wireshark Certified Network Analyst
        "jobs": [
            {"credentials": ["certification:3497", "certification:9224"],  # Security+, Certified Ethical Hacker
             "qualifications": ["Information System Security Officer (ISSO) appointment", "Cyber Incident Response Team member"],
             "remove": ["element:2.B.3.l", "element:2.B.3.j", "element:4.A.3.b.5", "element:2.C.3.d", "element:2.C.9.a",
                        "software:d6fc15244e4566a230604cf1"],  # hardware repair, construction, telecom, IBM Notes
             "add": ["element:2.B.4.g", "element:2.B.4.h", "element:4.A.2.a.4", "element:4.A.2.a.3", "element:2.C.8.b",
                     "task:5313", "task:5316", "task:5319", "task:5320", "task:5321",
                     "software:06a4bad4d29c12682b68a863", "software:0d197eb3c01b7e168ec58fb1",
                     "software:00c71ffa049752ebc658cf68"]},  # network security auditing, virus scanning, VPN
        ],
    },
    {
        "key": "combat-medic-paramedic",
        "base": "combat-medic",
        "name": "Maya Thompson · Variant (demo)",
        "summary": "Army 68W Combat Medic · E-5 · prehospital emergency care · Advanced EMT",
        "credentials": [],
        "jobs": [
            {"credentials": ["certification:7947", "certification:14292"],  # Advanced EMT, Certified Tactical Paramedic
             "qualifications": ["Tactical Combat Casualty Care (TCCC)", "Military ambulance driver qualification"],
             "remove": ["element:4.A.4.b.3", "element:4.A.4.b.5", "element:2.C.6", "task:23802",
                        "software:b45dfaa7fc8f1653e03f4db0"],  # teaching and coaching, ship navigation, Excel
             "add": ["element:4.A.3.a.4", "element:4.A.3.a.1", "element:4.A.3.a.2", "element:2.C.8.a",
                     "task:22864", "task:22865", "task:22866", "task:22870", "task:22873", "task:22874",
                     "software:7d34f22acfa641904cea2009", "software:3c8ea6fac9d66d71278ad392"]},  # Pocket EKG, EMS field guide
        ],
    },
    {
        "key": "mechanic-to-supply-diesel",
        "base": "mechanic-to-supply",
        "name": "Marcus Lee · Variant (demo)",
        "summary": "Army 91B Mechanic → 92Y motor pool supply · diesel and fleet focus · ASE diesel",
        "credentials": [],
        "jobs": [
            {"credentials": ["certification:5234", "certification:15227", "certification:7742"],  # ASE A1, MIL2 Diesel, A9 Diesel
             "qualifications": ["Wheeled Vehicle Recovery Operations", "Army Maintenance Management (GCSS-Army)"],
             "remove": ["task:23802"],
             "add": ["element:2.B.3.l", "element:2.B.3.j", "element:4.A.1.b.2", "element:4.A.3.a.4",
                     "task:2982", "task:2983", "task:2984", "task:2986",
                     "software:c601e3177101a2caeb9f5e8a"]},  # engine diagnostic software
            {"credentials": [],
             "qualifications": ["Motor pool Prescribed Load List (PLL) clerk"],
             "remove": ["element:2.C.1.a", "element:2.B.5.b", "element:4.A.4.b.6", "element:2.C.1.c",
                        "element:4.A.4.c.3", "element:2.B.1.f", "element:2.C.1.e"],  # management, finance, customer service
             "add": ["software:0e688fb202d8244ef00a404a", "software:afa6877ba6fc77b82bcddd09"]},  # fleet management, CMMS
        ],
    },
]


def expand_variant(variant, originals):
    """A full profile spec: the original's jobs with the variant's changes."""
    base = originals[variant["base"]]
    if len(variant["jobs"]) != len(base["jobs"]):
        raise SystemExit(f"{variant['key']} must list a change for each of {variant['base']}'s jobs")
    jobs = [{**job, **change} for job, change in zip(base["jobs"], variant["jobs"])]
    return {**base, **{key: variant[key] for key in ("key", "name", "summary", "credentials")}, "jobs": jobs}


def all_profiles():
    originals = {spec["key"]: spec for spec in PROFILES}
    return PROFILES + [expand_variant(variant, originals) for variant in VARIANTS]


def as_map(entries):
    return {"kind": "Map", "entries": [list(item) for item in entries]}


def as_set(entries):
    return {"kind": "Set", "entries": list(entries)}


def find_code(db, branch, code):
    rows = military.search_codes(db, branch=branch, query=code, limit=25)["options"]
    match = next((row for row in rows if row["code"].upper() == code.upper()), None)
    if match is None:
        raise SystemExit(f"{branch} {code} is not in the catalog")
    return match


def credential(db, feature_id):
    row = db.execute("SELECT label FROM features WHERE feature_id=? AND category_id='certifications'",
                     (feature_id,)).fetchone()
    if row is None:
        raise SystemExit(f"Unknown certification {feature_id}")
    return feature_id, {"feature_id": feature_id, "label": row[0],
                        "category_id": "certifications", "status": "self_reported"}


def added_skill(db, feature_id):
    """A skill, task or software item the person picked by hand (not suggested)."""
    row = db.execute("SELECT label, category_id FROM features WHERE feature_id=? AND category_id<>'certifications'",
                     (feature_id,)).fetchone()
    if row is None:
        raise SystemExit(f"Unknown skill {feature_id}")
    return feature_id, {"feature_id": feature_id, "label": row[0], "category_id": row[1], "family": None,
                        "status": "self_reported", "level": None, "direct": True, "courses": as_set([])}


def build_job(db, spec, key):
    code = find_code(db, spec["branch"], spec["code"])
    code_id = code["military_code_id"]
    detail = military.profile(db, code_id, spec["grade"], spec["scope"])
    titles = [{"id": "mos", "label": detail["occupation"]["title"]}]
    skills = automatic_skills(db, code_id, spec["grade"], "mos", spec["scope"])
    remove = set(spec.get("remove", ()))
    missing = remove - {item["id"] for item in skills["options"]}
    if missing:
        raise SystemExit(f"{spec['code']} does not suggest {sorted(missing)}, so they cannot be removed")
    selections = [(item["id"], {
        "feature_id": item["id"], "label": item["label"], "category_id": item["category_id"],
        "family": item.get("family"), "status": "self_reported", "level": None, "direct": True,
        "courses": as_set([]), "automatic": True, "reason": item.get("reason"),
        "skillLevel": item.get("skill_level") or ""}) for item in skills["options"] if item["id"] not in remove]
    selections += [added_skill(db, fid) for fid in spec.get("add", ())]
    context = json.dumps([code_id, spec["grade"], "mos", spec["scope"]], separators=(",", ":"))
    entry = {
        "selections": as_map(selections), "scope": spec["scope"], "years": spec["years"], "title": "", "roleId": "mos",
        "credentials": as_map(credential(db, fid) for fid in spec["credentials"]),
        "qualifications": as_map((str(uuid.uuid5(NAMESPACE, key + label)), {"label": label, "status": "self_reported"})
                                 for label in spec["qualifications"]),
        "courseIds": as_set([]), "label": titles[0]["label"], "code": code, "grade": spec["grade"],
        "branch": spec["branch"], "titles": titles, "dismissedSkills": as_set(sorted(remove)),
        "automaticSkillContexts": [context],
    }
    return entry, code, titles, len(selections)


def build_profile(db, spec, posting):
    roles, last = [], None
    for index, job in enumerate(spec["jobs"]):
        key = str(uuid.uuid5(NAMESPACE, f"{spec['key']}:{index}"))
        entry, code, titles, count = build_job(db, job, key)
        roles.append((key, entry))
        last = (key, job, code, titles)
        print(f"  {job['branch']} {job['code']} {job['grade']} {job['scope']}: {count} skills attached")
    key, job, code, titles = last
    level, field = spec["degree"]
    state = {
        "fields": {"name": spec["name"], "branch": job["branch"], "grade": job["grade"], "custom-title": "",
                   "role-scope": job["scope"], "role-years": str(job["years"]), "degree": level, "degree-field": field or "",
                   "course-branch": job["branch"], "category": "all", "zip-code": ""},
        "manualSelections": as_map([]), "roleSelections": as_map(roles),
        "credentials": as_map(credential(db, fid) for fid in spec["credentials"]),
        "completedCourses": as_map([]), "targets": as_map([]), "savedMatches": as_map([]),
        "militaryCode": code, "militaryTitles": titles,
        "role": {"id": "mos", "label": titles[0]["label"], "key": key},
        "manual": False, "skillsReady": True, "listingAnswers": {}, "experienceYears": {},
        "posting": posting, "mode": "discover",
    }
    return {"id": str(uuid.uuid5(NAMESPACE, spec["key"])), "name": spec["name"], "demo": spec["key"],
            "summary": spec["summary"], "state": json.dumps(state, separators=(",", ":"))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=DEFAULT_DATABASE)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    posting = json.loads((ROOT / "examples" / "job_listing.json").read_text(encoding="utf-8"))
    profiles = []
    with catalog.connect(args.database) as db:
        for spec in all_profiles():
            print(spec["name"])
            profiles.append(build_profile(db, spec, posting))
    store = {"version": 1, "active": None, "profiles": profiles,
             "note": "Fictional demonstration profiles. Not real service members."}
    args.output.write_text(json.dumps(store, indent=1) + "\n", encoding="utf-8")
    print(f"Wrote {len(profiles)} profiles to {args.output}")


if __name__ == "__main__":
    main()
