"""Search and suggest scored catalog features for the profile builder."""

from collections import defaultdict
import json

from . import catalog, military
from .career_matching import DEFAULT_WEIGHTS, GROUPS


SKILL_FAMILIES = {
    "all": "All skill categories",
    "leadership": "Leadership & management",
    "technical": "Technical & systems",
    "communication": "Communication & teamwork",
    "problem_solving": "Problem solving & learning",
    "activities": "Work activities & tasks",
    "knowledge": "Occupational knowledge",
    "tools": "Software & tools",
    "interests": "Career interests",
}
SCORED_CATEGORIES = tuple(
    category for category, group in GROUPS.items() if DEFAULT_WEIGHTS[group] > 0
)
RESEARCHED_REASON = "Typical of this job in public career sources"
FAMILY_SQL = """
    CASE
      WHEN f.element_id LIKE '2.B.5.%' OR f.element_id LIKE '4.A.4.b.%'
        OR f.element_id IN ('2.B.1.e', '2.C.1.a') THEN 'leadership'
      WHEN f.element_id LIKE '2.B.3.%' OR f.element_id IN ('2.B.4.g', '2.B.4.h')
        THEN 'technical'
      WHEN f.element_id LIKE '2.B.1.%'
        OR f.element_id IN ('2.A.1.a', '2.A.1.b', '2.A.1.c', '2.A.1.d')
        THEN 'communication'
      WHEN f.category_id IN ('essential_skills', 'transferable_skills') THEN 'problem_solving'
      WHEN f.category_id IN ('work_activities', 'detailed_activities', 'tasks') THEN 'activities'
      WHEN f.category_id='knowledge' THEN 'knowledge'
      WHEN f.category_id='software' THEN 'tools'
      ELSE 'interests'
    END
"""


def automatic_skills(db, code_id, grade=None, role=None, responsibility=None):
    """Skills to show for a selected MOS, with or without a recorded rank.

    Every skill the official description links to the MOS (and selected duty
    title) is returned, with the skill levels the person's responsibility in
    the role reaches (marked with `skill_level`), plus any source-cited research baseline for codes with
    thin descriptions. Families with fewer than three are topped up from the
    civilian occupations the MOS crosswalks to. When a code has neither, skills
    come from another code with exactly the same title. Users can remove any.
    """
    if not code_id:
        raise ValueError("Select an MOS to attach skills.")
    if grade in ("", "unknown"):
        grade = None
    military.parse_grade(grade)
    code_id = military.resolve_code_id(db, code_id)  # saved profiles may hold a merged code
    if not db.execute("SELECT 1 FROM military_codes WHERE military_code_id=?", (code_id,)).fetchone():
        raise ValueError("Choose a military occupation from the search results.")
    options = mos_starters(db, code_id, grade, role, responsibility)
    level_only = level_only_features(db, code_id, grade, responsibility)
    for item in options:
        if item["id"] in level_only:
            item["skill_level"] = level_only[item["id"]]
    direct = [item for item in options if item["relevance"] >= 8]
    source = ("description" if any(item["reason"] != RESEARCHED_REASON for item in direct)
              else "researched" if direct else "crosswalk" if options else "none")
    donor = None
    if not options:
        # Same exact title in another branch or code system, best-documented first.
        for row in db.execute("""
            SELECT o.military_code_id, o.branch, o.code, o.title
            FROM military_codes c JOIN military_codes o
              ON lower(o.title)=lower(c.title) AND o.military_code_id<>c.military_code_id
            WHERE c.military_code_id=?
            ORDER BY EXISTS(SELECT 1 FROM military_skill_candidates s WHERE s.military_code_id=o.military_code_id) DESC,
                     o.branch=c.branch DESC, o.source_status<>'obsolete_in_snapshot' DESC, o.military_code_id
            LIMIT 5
        """, (code_id,)).fetchall():
            options = mos_starters(db, row[0], None, None, None)
            if options:
                donor = {"military_code_id": row[0], "branch": row[1], "code": row[2], "title": row[3]}
                for item in options:
                    item["reason"] = f"From {row[1]} {row[2]}, which has the same job title"
                source = "same_title"
                break
    return {"options": options, "source": source, "donor": donor,
            "skill_levels": military.skill_levels(db, code_id, responsibility)}


def level_only_features(db, code_id, grade, responsibility):
    """Skills that only the selected responsibility's skill levels add, with the level."""
    base, levels = set(), {}
    if responsibility in (None, "", "unknown"):
        return {}
    for item in military.skill_candidates(db, code_id, grade, responsibility=responsibility):
        if item["scope"] == "skill_level" and item["level_label"]:
            # The lowest level that adds a skill is the one it is credited to.
            if item["level_rank"] < levels.get(item["feature_id"], (99, ""))[0]:
                levels[item["feature_id"]] = (item["level_rank"], item["level_label"])
        else:
            base.add(item["feature_id"])
    return {fid: label for fid, (_, label) in levels.items() if fid not in base}


def mos_starters(db, code_id, grade, role, responsibility=None):
    ranking = relevance(db, code_id, grade, role, (), responsibility)
    scores, reasons, _ = ranking
    # Crosswalk evidence: how important each capability is, on average, across the
    # civilian occupations linked to this MOS. O*NET rates every skill for every
    # occupation, so counting linked jobs alone ranked skills alphabetically.
    # Only items that matter in those jobs qualify (mean importance at least
    # mid-scale, or an association shared by at least half of the jobs).
    for fid, strength in db.execute("""
        WITH linked AS (SELECT DISTINCT soc_code FROM military_civilian_links
                        WHERE military_code_id=? AND soc_code IS NOT NULL),
        total AS (SELECT count(*) AS n FROM linked)
        SELECT r.feature_id, avg(MAX(0, (r.value-s.minimum)*1.0/(s.maximum-s.minimum)))
        FROM occupation_ratings r JOIN scales s USING(scale_id)
        WHERE r.soc_code IN linked AND r.scale_id='IM' AND s.maximum>s.minimum
          AND COALESCE(r.recommend_suppress,'N')<>'Y' AND COALESCE(r.not_relevant,'N')<>'Y'
        GROUP BY r.feature_id HAVING avg(MAX(0, (r.value-s.minimum)*1.0/(s.maximum-s.minimum)))>=0.5
        UNION ALL
        SELECT feature_id, count(DISTINCT soc_code)*1.0/(SELECT n FROM total)
        FROM occupation_features
        WHERE soc_code IN linked AND relation IN ('software','task_activity','task','emerging_task')
        GROUP BY feature_id HAVING count(DISTINCT soc_code)*2>=(SELECT n FROM total)
    """, (code_id,)):
        if fid not in scores:
            scores[fid] = 4 + 3 * min(strength, 1)
            reasons[fid] = "Important in civilian occupations linked to your MOS"
    options = []
    for family in SKILL_FAMILIES:
        if family in ("all", "interests"):
            continue
        # Keep every skill named in the job description (relevance 8+), then
        # top up thin families from the MOS civilian crosswalk.
        result = search_skills(db, "", family, strict_family=True, ranking=ranking)
        direct = [item for item in result["options"] if item["relevance"] >= 8]
        crosswalk = [item for item in result["options"] if 0 < item["relevance"] < 8]
        options += direct + crosswalk[:max(0, 3 - len(direct))]
    return options


def relevance(db, code_id, grade, role, selected, responsibility=None):
    scores = defaultdict(float)
    reasons = {}
    sources = {}
    if code_id:
        candidates = military.skill_candidates(db, code_id, grade, responsibility=responsibility)
        # The MOS's shared skills first; a skill level only explains skills it adds.
        for item in sorted(candidates, key=lambda item: item["scope"] == "skill_level"):
            fid = item["feature_id"]
            if fid in scores:
                continue
            scores[fid] = 8
            reasons[fid] = (f"Added for your responsibility: {item['level_label']}"
                            if responsibility and item["scope"] == "skill_level" and item["level_label"]
                            else "Linked to your MOS and pay grade")
            sources[fid] = item["source_url"]
        # Source-cited research baseline for codes whose description and
        # crosswalk links are thin. Description links take precedence.
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='military_researched_features'").fetchone():
            for fid, urls in db.execute(
                "SELECT feature_id, source_urls FROM military_researched_features "
                "WHERE military_code_id=? AND review_status<>'rejected'", (code_id,)
            ):
                if fid not in scores:
                    scores[fid] = 8
                    reasons[fid] = RESEARCHED_REASON
                    sources[fid] = json.loads(urls)[0]
        if role and role != "mos":
            for item in military.skill_candidates(db, code_id, grade, [role]):
                fid = item["feature_id"]
                scores[fid] = 12
                reasons[fid] = "Linked to your selected military role"
                sources[fid] = item["source_url"]
    if not selected:
        return scores, reasons, sources

    placeholders = ",".join("?" for _ in selected)
    # A shared catalog work activity is more specific than a shared category.
    for fid, links in db.execute(f"""
        WITH selected_links AS (
            SELECT DISTINCT to_feature_id FROM feature_relationships
            WHERE from_feature_id IN ({placeholders})
              AND relation IN ('Essential Skills to Work Activities', 'Transferable Skills to Work Activities')
        ),
        neighbors AS (
            SELECT from_feature_id AS feature_id, to_feature_id AS activity
            FROM feature_relationships
            WHERE to_feature_id IN (SELECT to_feature_id FROM selected_links)
              AND relation IN ('Essential Skills to Work Activities', 'Transferable Skills to Work Activities')
            UNION
            SELECT to_feature_id, to_feature_id FROM selected_links
        )
        SELECT feature_id, count(*) FROM neighbors GROUP BY feature_id
    """, selected):
        scores[fid] += 2 + min(links, 3)
        reasons.setdefault(fid, "Shares work activities with skills you added")

    # Knowledge and other rated features can relate through occupations where
    # both are important, even if the graph contains no explicit skill link.
    for fid, jobs in db.execute(f"""
        WITH related_jobs AS (
            SELECT soc_code FROM occupation_ratings
            WHERE feature_id IN ({placeholders}) AND scale_id='IM' AND value>=4
              AND COALESCE(recommend_suppress,'N')='N' AND COALESCE(not_relevant,'N')='N'
            GROUP BY soc_code ORDER BY count(DISTINCT feature_id) DESC, avg(value) DESC, soc_code LIMIT 20
        )
        SELECT feature_id, count(DISTINCT soc_code) FROM occupation_ratings
        JOIN related_jobs USING(soc_code)
        WHERE scale_id='IM' AND value>=4 AND COALESCE(recommend_suppress,'N')='N'
          AND COALESCE(not_relevant,'N')='N'
        GROUP BY feature_id HAVING count(DISTINCT soc_code)>=2
    """, selected):
        scores[fid] += min(jobs, 20) / 10
        reasons.setdefault(fid, "Important in occupations that use skills you added")
    return scores, reasons, sources


def search_skills(db, query, family, code_id=None, grade=None, role=None, selected=(), offset=0, suggest=False, exclude=(), strict_family=False, ranking=None, responsibility=None):
    if family not in SKILL_FAMILIES:
        raise ValueError("Choose a skill category.")
    catalog.pagination(25, offset)
    selected = tuple(dict.fromkeys(item for item in selected if item))[-24:]
    scores, reasons, sources = ranking if ranking is not None else relevance(db, code_id, grade, role, selected, responsibility)
    pattern = catalog.search_pattern(query)
    categories = ",".join("?" for _ in SCORED_CATEGORIES)
    ranked_json = json.dumps(dict(scores))
    limit = 6 if suggest else 25
    # Reserve room for both signals when the role has many direct links.
    diversity_order = """
        CASE WHEN row_number() OVER (
            PARTITION BY relevance >= 8 ORDER BY relevance DESC, label COLLATE NOCASE, id
        ) <= CASE WHEN relevance >= 8 THEN 4 ELSE 2 END THEN 0 ELSE 1 END,
    """ if suggest else ""
    rows = catalog.records(db.execute(rf"""
        WITH candidates AS (
            SELECT f.feature_id AS id, f.category_id, f.label, {FAMILY_SQL} AS family,
                   COALESCE(r.value, 0) AS relevance
            FROM features f LEFT JOIN json_each(?) r ON r.key=f.feature_id
            WHERE f.category_id IN ({categories})
              AND (f.search_text LIKE ? ESCAPE '\' OR EXISTS (
                  SELECT 1 FROM feature_keywords k WHERE k.feature_id=f.feature_id
                  AND lower(k.keyword) LIKE ? ESCAPE '\'
              ))
              AND (f.category_id NOT IN ('essential_skills','transferable_skills','knowledge')
                  OR NOT EXISTS (SELECT 1 FROM elements e WHERE e.parent_id=f.element_id))
        )
        SELECT * FROM candidates
        WHERE (?=1 OR ?='all' OR family=?)
          AND (?=0 OR (relevance>0 AND id NOT IN (SELECT value FROM json_each(?))))
        ORDER BY {diversity_order} CASE WHEN lower(label)=? THEN 0 ELSE 1 END,
                 relevance DESC, CASE WHEN family=? THEN 0 ELSE 1 END,
                 label COLLATE NOCASE, id
        LIMIT ? OFFSET ?
    """, (ranked_json, *SCORED_CATEGORIES, pattern, pattern,
          int(bool(query.strip()) and not strict_family), family, family,
          int(suggest), json.dumps(list(set(selected) | set(exclude[:200]))), query.strip().casefold(), family,
          limit + 1, offset)))
    for row in rows:
        row["reason"] = reasons.get(row["id"])
        row["source_url"] = sources.get(row["id"])
    return {"options": rows[:limit], "has_more": len(rows) > limit}
