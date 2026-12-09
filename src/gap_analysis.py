"""Identify evidence gaps without treating unrecorded experience as absent."""

from database import get_user_bundle


def find_profile_verification_items(database, user_id):
    """These are profile checks, not invented requirements for a career."""
    bundle = get_user_bundle(database, user_id)
    checks = []
    if not bundle["profile"]:
        return ["User profile is missing."]
    incomplete_skills = []
    for linked in bundle["skills"]:
        record = linked["user_skill"]
        if not record.get("proficiency_0_to_5") or not record.get("years_experience"):
            incomplete_skills.append(linked["skill"]["skill_id"])
        if record.get("verification_status", "").strip().casefold() != "user confirmed":
            checks.append(f"{linked['skill']['skill_name']}: review the skill verification status.")
    if incomplete_skills:
        checks.append(
            "Skill proficiency and/or skill-specific years need entry and verification: "
            + ", ".join(incomplete_skills)
            + ". Total military service is not used to fill these values."
        )
    if not bundle["skills"]:
        checks.append("No user skills could be linked to standardized skill IDs.")
    for credential in bundle["credentials"]:
        method = credential.get("verification_method") or "Not recorded"
        status = credential.get("status") or "Not recorded"
        checks.append(
            f"Credential {credential.get('credential_name') or 'Unnamed'}: "
            f"status '{status}', verification '{method}'. Confirm details before using it in scoring."
        )
    if not bundle["credentials"]:
        checks.append("No credentials recorded; this does not establish that the user has none.")
    for role in bundle["leadership"]:
        if not role.get("personnel_supervised") or not role.get("years_in_role"):
            checks.append(
                f"Leadership role '{role.get('role') or 'Unnamed'}': "
                "personnel count and/or years in role are not recorded."
            )
    checks.append("V1.2 has no education field or education records; education alignment is not assessed.")
    return checks


def analyze_gaps(database, comparison):
    """Group tasks while retaining their task text, evidence, and importance."""
    groups = {
        "supported": [],
        "partial": [],
        "unknown": [],
        "unsupported": [],
        "no_recorded_evidence": [],
        "evidence_needing_review": [],
    }
    for item in comparison["tasks"]:
        groups[item["status"]].append(item)
        if not item["evidence"]:
            groups["no_recorded_evidence"].append(item)
        for evidence in item["evidence"]:
            review_status = evidence.get("review_status", "").strip().casefold()
            # No existing row says reviewed; preliminary rows remain visible here.
            if not review_status or "requires review" in review_status or "preliminary" in review_status:
                groups["evidence_needing_review"].append(item)
                break
    groups["profile_verification"] = find_profile_verification_items(database, comparison["user_id"])
    career = comparison["career"]
    requirements = []
    if career:
        for requirement in database["career_requirements"]:
            if requirement.get("career_id") == career["career_id"]:
                requirements.append(requirement)
    if requirements:
        groups["requirements_note"] = (
            f"{len(requirements)} career requirement records exist; qualification matching is not implemented yet."
        )
    else:
        groups["requirements_note"] = (
            "No career requirement records available. Degree, certification, and licensing requirements are not assessed."
        )
    return groups


if __name__ == "__main__":
    from database import get_careers, load_database
    from matching import compare_career

    loaded_database = load_database()
    for career in get_careers(loaded_database):
        comparison = compare_career(loaded_database, "U001", career["career_id"])
        gaps = analyze_gaps(loaded_database, comparison)
        print(f"\n{career['career_title']}")
        for category in ("supported", "partial", "unknown", "unsupported", "no_recorded_evidence"):
            print(f"  {category}: {len(gaps[category])}")
        print(gaps["requirements_note"])
