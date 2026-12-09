"""Profile statistics across every scored occupation (experimental).

Answers the questions a counselor asks after a match: where does this profile
fit, how ready is the person for those careers, which held skills carry the most
weight, and which missing skills would close the most gaps. Every figure comes
from the same O*NET ratings and scores as Discover; nothing here is a hiring
probability.
"""

from collections import defaultdict

from .career_matching import COVERAGE_CATEGORIES, DEGREES, HELD

SOC_MAJOR_GROUPS = {
    "11": "Management", "13": "Business and financial operations", "15": "Computer and mathematical",
    "17": "Architecture and engineering", "19": "Life, physical, and social science",
    "21": "Community and social service", "23": "Legal", "25": "Education, training, and library",
    "27": "Arts, design, media, and sports", "29": "Healthcare practitioners and technical",
    "31": "Healthcare support", "33": "Protective service", "35": "Food preparation and serving",
    "37": "Building and grounds maintenance", "39": "Personal care and service", "41": "Sales",
    "43": "Office and administrative support", "45": "Farming, fishing, and forestry",
    "47": "Construction and extraction", "49": "Installation, maintenance, and repair",
    "51": "Production", "53": "Transportation and material moving", "55": "Military specific",
}
# O*NET Job Zones describe the typical preparation for an occupation. The degree
# is the usual education at that zone, used here as a rough readiness check.
JOB_ZONES = {
    2: {"label": "Little to some preparation", "typical": "High school diploma or less", "degree": "high_school"},
    3: {"label": "Medium preparation", "typical": "Vocational training, an associate's degree, or a certificate", "degree": "associates"},
    4: {"label": "Considerable preparation", "typical": "Bachelor's degree", "degree": "bachelors"},
    5: {"label": "Extensive preparation", "typical": "Graduate or professional degree", "degree": "masters"},
}
PROFILE_AREAS = {
    "essential_skills": "Skills", "transferable_skills": "Skills", "knowledge": "Knowledge",
    "work_activities": "Work activities", "detailed_activities": "Work activities", "tasks": "Work activities",
    "software": "Tools and software", "certifications": "Certifications",
    "career_interests": "Interests", "specific_interests": "Interests", "abilities": "Abilities",
}
TRAINABLE = ("essential_skills", "transferable_skills", "knowledge")
# Normalized importance of 0.625 is 3.5 on O*NET's 1-5 importance scale.
IMPORTANT = 0.625


def job_zones(db):
    return {row[0]: int(row[1].split(":")[1]) for row in db.execute(
        "SELECT soc_code, feature_id FROM occupation_features WHERE relation='job_zone'")}


def readiness(zone, education, vocational=False):
    """How the person's degree compares with the zone's typical education.

    Job Zone 3 counts vocational training and certificates, so a held
    certification meets it even without an associate's degree.
    """
    if zone is None:
        return "unknown"
    if education is None:
        return "unassessed"
    level = max(DEGREES[education], DEGREES["associates"] if vocational else 0)
    gap = DEGREES[JOB_ZONES[zone]["degree"]] - level
    return "ready" if gap <= 0 else "one_step" if gap == 1 else "more_preparation"


def insights(matcher, top=25):
    db = matcher.db
    rows = [matcher.compare(soc, include_gaps=False) for soc in matcher.jobs]
    scored = sorted((r for r in rows if r["score"] is not None and r["score"] > 0),
                    key=lambda r: (-r["score"], r["title"], r["soc_code"]))
    leaders = scored[:top]
    zones = job_zones(db)
    education = (matcher.profile.get("education") or {}).get("level")
    held = {fid: item for fid, item in matcher.selections.items() if item["status"] in HELD}
    vocational = any(item["category_id"] == "certifications" for item in held.values())

    # What the profile contains.
    areas = defaultdict(int)
    for item in held.values():
        areas[PROFILE_AREAS.get(item["category_id"], "Other")] += 1
    composition = [{"area": area, "count": areas[area]} for area in
                   ("Skills", "Knowledge", "Work activities", "Tools and software", "Certifications", "Interests", "Abilities", "Other")
                   if areas[area]]

    # Career fields among the strongest matches.
    fields = defaultdict(list)
    for row in leaders:
        fields[row["soc_code"][:2]].append(row)
    career_fields = sorted(({
        "code": code, "label": SOC_MAJOR_GROUPS.get(code, "Other"), "count": len(items),
        "best_score": round(items[0]["score"], 1), "best_title": items[0]["title"],
    } for code, items in fields.items()), key=lambda x: (-x["count"], -x["best_score"]))

    # Readiness by typical preparation.
    tiers = {key: [] for key in ("ready", "one_step", "more_preparation", "unassessed", "unknown")}
    for row in leaders:
        zone = zones.get(row["soc_code"])
        tiers[readiness(zone, education, vocational)].append({"soc_code": row["soc_code"], "title": row["title"],
                                                  "score": round(row["score"], 1), "job_zone": zone})
    # The strongest matches at each readiness level, across every scored career.
    best_by_readiness = defaultdict(list)
    for row in scored:
        zone = zones.get(row["soc_code"])
        tier = readiness(zone, education, vocational)
        if len(best_by_readiness[tier]) < 5:
            best_by_readiness[tier].append({"soc_code": row["soc_code"], "title": row["title"],
                                            "score": round(row["score"], 1), "job_zone": zone})
    by_zone = [{"job_zone": zone, **info, "count": sum(zones.get(r["soc_code"]) == zone for r in leaders)}
               for zone, info in JOB_ZONES.items()]

    # Importance of every rated requirement in the leading careers.
    socs = [row["soc_code"] for row in leaders]
    totals = matcher.importance_totals()
    requirement = defaultdict(dict)
    labels = {}
    if socs:
        marks = ",".join("?" for _ in socs)
        categories = ",".join("?" for _ in COVERAGE_CATEGORIES)
        for soc, fid, label, category, value, low, high in db.execute(
                "SELECT r.soc_code, f.feature_id, f.label, f.category_id, r.value, s.minimum, s.maximum "
                "FROM occupation_ratings r JOIN features f USING(feature_id) JOIN scales s USING(scale_id) "
                f"WHERE r.scale_id='IM' AND s.maximum>s.minimum AND r.soc_code IN ({marks}) "
                f"AND f.category_id IN ({categories}) "
                "AND COALESCE(r.recommend_suppress,'N')<>'Y' AND COALESCE(r.not_relevant,'N')<>'Y'",
                (*socs, *COVERAGE_CATEGORIES)):
            requirement[fid][soc] = max(0.0, (value - low) / (high - low))
            labels[fid] = (label, category)

    def summarize(fid, adequacy=1.0):
        weights = requirement[fid]
        gain = sum(100 * weight * adequacy / totals[soc] for soc, weight in weights.items() if totals.get(soc))
        label, category = labels[fid]
        return {"feature_id": fid, "label": label, "category_id": category,
                "important_in": sum(weight >= IMPORTANT for weight in weights.values()),
                "coverage_points": round(gain / len(socs), 2)}

    # Held skills that carry the most coverage across the leading careers.
    strengths = sorted((summarize(fid) for fid in held if fid in requirement),
                       key=lambda x: (-x["coverage_points"], x["label"]))
    # Missing skills that would add the most coverage if gained at the required level.
    # Work activities describe what a job does; skills and knowledge are what training can add.
    gaps = sorted((summarize(fid) for fid in requirement
                   if fid not in held and labels[fid][1] in TRAINABLE),
                  key=lambda x: (-x["coverage_points"], x["label"]))

    coverages = [row["coverage_pct"] for row in leaders[:10] if row["coverage_pct"] is not None]
    best = leaders[0] if leaders else None
    return {
        "careers_scored": len(scored), "careers_total": len(matcher.jobs), "top_n": len(leaders),
        "best_match": {"soc_code": best["soc_code"], "title": best["title"], "score": round(best["score"], 1),
                       "coverage_pct": round(best["coverage_pct"] or 0, 1)} if best else None,
        "top10_average_coverage_pct": round(sum(coverages) / len(coverages), 1) if coverages else None,
        "held_count": len(held), "composition": composition,
        "career_fields": career_fields,
        "education": education,
        "certification_counts_as_training": vocational,
        "readiness": {key: value for key, value in tiers.items()},
        "best_by_readiness": dict(best_by_readiness),
        "job_zones": by_zone,
        "strengths": strengths[:8],
        "skills_to_build": gaps[:8],
        "interpretation": ("Statistics cover your top matches from Discover. Readiness compares your highest degree with "
                           "the education typical of each career's O*NET Job Zone, and a held certification counts as the "
                           "vocational training Job Zone 3 describes. Military training and experience can substitute in practice. Coverage points are the average rise in skill coverage across your top "
                           "matches if a skill were held at the required level."),
    }
