"""Compare recorded task evidence, keeping O*NET importance unchanged."""

import math

from database import get_career_tasks, get_task_evidence, get_user_skills, task_matches_career


# Display labels remain separate from the experimental scoring values below.
STATUS_LABELS = {
    "supported": "Supported (recorded evidence)",
    "partial": "Partially supported",
    "unknown": "Not yet verified",
    "unsupported": "Unsupported (explicitly recorded)",
}

# Phase 3A experimental values, supplied by the project author.
# Unknown is intentionally absent: it is not the same as unsupported.
EVIDENCE_VALUES = {"supported": 1.0, "partial": 0.5, "unsupported": 0.0}


def classify_evidence(evidence_records):
    """Missing, unrecognized, or duplicate assessments need manual review."""
    if not evidence_records:
        return "unknown", "No recorded evidence for this user and task."
    if len(evidence_records) > 1:
        return "unknown", "Multiple evidence records for this user and task; resolve duplicates."
    status = evidence_records[0].get("evidence_status", "").strip().casefold()
    status_mapping = {
        "confirmed": "supported",
        "partial": "partial",
        "unknown": "unknown",
        "unsupported": "unsupported",
    }
    if status not in status_mapping:
        return "unknown", "Missing or unrecognized evidence status; requires review."
    if status == "unknown":
        return "unknown", "An evidence review exists, but support is not established."
    return status_mapping[status], "Based on the recorded assessment; see its review status."


def read_task_importance(task, issues):
    """Return a finite 0-100 IM weight, or report why it cannot be used."""
    task_id = task.get("local_task_id", "Unnamed task")
    raw_value = task.get("onet_importance_0_to_100")
    try:
        importance = float(raw_value)
    except (TypeError, ValueError, OverflowError):
        issues.append(f"{task_id}: missing or invalid importance {raw_value!r}; excluded from both metrics.")
        return None
    if isinstance(raw_value, bool) or not math.isfinite(importance) or not 0 <= importance <= 100:
        issues.append(f"{task_id}: importance {raw_value!r} must be finite and within 0-100; excluded from both metrics.")
        return None
    if task.get("scale") != "IM":
        issues.append(f"{task_id}: missing or unexpected importance scale; expected IM; excluded from both metrics.")
        return None
    return importance


def unique_career_items(task_results, career, issues):
    """Reject ambiguous IDs and foreign occupations even in direct scoring calls."""
    items_by_id = {}
    duplicate_ids = set()
    for item in task_results:
        task = item["task"]
        task_id = task.get("local_task_id", "")
        if not task_id or not task_id.strip():
            issues.append("Task missing local_task_id; excluded from both metrics.")
        elif task_id in items_by_id:
            if task_id not in duplicate_ids:
                issues.append(f"{task_id}: duplicate task ID; all occurrences excluded from both metrics.")
            duplicate_ids.add(task_id)
        else:
            items_by_id[task_id] = item
    valid_items = []
    for task_id, item in items_by_id.items():
        if task_id in duplicate_ids:
            continue
        if not career or not task_matches_career(item["task"], career):
            issues.append(f"{task_id}: does not match the selected occupation; excluded from both metrics.")
        else:
            valid_items.append(item)
    return valid_items


def preliminary_alignment_score(task_results, career):
    """Calculate experimental alignment among known evidence and its coverage."""
    issues = []
    total_importance = 0.0
    known_importance = 0.0
    weighted_evidence = 0.0
    valid_task_count = 0
    for item in unique_career_items(task_results, career, issues):
        importance = read_task_importance(item["task"], issues)
        if importance is None:
            continue
        valid_task_count += 1
        total_importance += importance
        status = item.get("status", "unknown")
        if status in EVIDENCE_VALUES:
            known_importance += importance
            weighted_evidence += importance * EVIDENCE_VALUES[status]

    alignment = None
    alignment_display = "Insufficient evidence"
    if known_importance > 0:
        alignment = 100 * weighted_evidence / known_importance
        alignment_display = f"{alignment:.2f}/100"
    coverage = None
    coverage_display = "Not available"
    if total_importance > 0:
        coverage = 100 * known_importance / total_importance
        coverage_display = f"{coverage:.2f}%"

    reason = (
        f"Alignment = 100 x {weighted_evidence:g} / {known_importance:g} (known-evidence importance). "
        f"Coverage = 100 x {known_importance:g} / {total_importance:g} (all valid task importance). "
        "Supported = 1.0, partial = 0.5, explicitly unsupported = 0.0. "
        "Unknown evidence affects coverage only; it is not a confirmed skill gap. "
        "Known means a recorded assessment, not independent verification."
    )
    if known_importance == 0:
        reason += " No positive importance weight has known evidence, so alignment is insufficient evidence."
    if total_importance == 0:
        reason += " No positive total importance is available, so coverage cannot be calculated."
    return {
        "value": alignment,
        "display": alignment_display,
        "coverage": coverage,
        "coverage_display": coverage_display,
        "weighted_evidence": weighted_evidence,
        "known_importance": known_importance,
        "total_importance": total_importance,
        "valid_task_count": valid_task_count,
        "issues": issues,
        "reason": reason,
    }


def compare_career(database, user_id, career_id):
    """Join only by the selected career's task IDs and the selected user's ID."""
    career = database["indexes"]["careers"].get(career_id)
    comparison = {
        "user_id": user_id,
        "career": career,
        "skills": get_user_skills(database, user_id),
        "tasks": [],
        "score": preliminary_alignment_score([], career),
        "notices": [],
    }
    if user_id not in database["indexes"]["profiles"]:
        comparison["notices"].append("User profile not found; no comparison performed.")
        return comparison
    if comparison["career"] is None:
        comparison["notices"].append("Career not found; no comparison performed.")
        return comparison
    for task in get_career_tasks(database, career_id):
        evidence = get_task_evidence(database, user_id, task["local_task_id"])
        status, explanation = classify_evidence(evidence)
        comparison["tasks"].append({
            "task": task,
            "evidence": evidence,
            "status": status,
            "explanation": explanation,
        })
    if not comparison["tasks"]:
        comparison["notices"].append("No valid task records available for this career.")
    comparison["score"] = preliminary_alignment_score(comparison["tasks"], career)
    comparison["notices"].extend(comparison["score"]["issues"])
    return comparison


if __name__ == "__main__":
    from database import get_careers, load_database

    loaded_database = load_database()
    for career in get_careers(loaded_database):
        result = compare_career(loaded_database, "U001", career["career_id"])
        print(f"\n{career['career_title']}")
        for item in result["tasks"]:
            print(f"  {item['task']['local_task_id']}: {STATUS_LABELS[item['status']]}")
        print(f"Experimental preliminary task alignment: {result['score']['display']}")
        print(f"Experimental evidence coverage: {result['score']['coverage_display']}")
        print(result["score"]["reason"])
        for notice in result["notices"]:
            print(f"Notice: {notice}")
