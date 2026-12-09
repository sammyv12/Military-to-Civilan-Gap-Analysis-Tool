"""Terminal interface: run python src/main.py from the project root."""

import argparse
import textwrap

from database import DATA_DIRECTORY, get_careers, get_user_bundle, load_database
from gap_analysis import analyze_gaps
from matching import EVIDENCE_VALUES, STATUS_LABELS, compare_career


def display_value(value):
    if value is None or value == "":
        return "Not recorded"
    return value


def print_detail(label, value):
    text = f"{label}: {display_value(value)}"
    print(textwrap.fill(text, width=100, initial_indent="  ", subsequent_indent="    "))


def display_profile(bundle):
    profile = bundle["profile"]
    print("\nMILITARY PROFILE")
    profile_fields = [
        ("User ID", "user_id"), ("Branch", "branch"), ("MOS", "mos"),
        ("Rank", "current_rank"), ("Unit context", "unit_context"),
        ("Current component", "current_component"),
        ("Active duty years", "active_duty_years"),
        ("Reserve years", "reserve_years"), ("Total service years", "total_service_years"),
    ]
    for label, field in profile_fields:
        print_detail(label, profile.get(field))
    print("\nService history")
    if not bundle["service_periods"]:
        print("  Not recorded")
    for period in bundle["service_periods"]:
        print_detail("Component", period.get("component"))
        print_detail("Years", period.get("years"))
        print_detail("Unit context", period.get("unit_context"))
        print_detail("Notes", period.get("notes"))
    display_leadership_and_credentials(bundle)


def display_leadership_and_credentials(bundle):
    print("\nLeadership")
    if not bundle["leadership"]:
        print("  Not recorded")
    for role in bundle["leadership"]:
        print_detail("Role", role.get("role"))
        print_detail("Personnel supervised", role.get("personnel_supervised"))
        print_detail("Years in role", role.get("years_in_role"))
        print_detail("Source", role.get("source"))
    print("\nCertifications and other credentials")
    if not bundle["credentials"]:
        print("  Not recorded")
    for credential in bundle["credentials"]:
        print_detail("Credential", credential.get("credential_name"))
        print_detail("Type", credential.get("credential_type"))
        print_detail("Status", credential.get("status"))
        print_detail("Verification method", credential.get("verification_method"))


def display_skills(linked_skills):
    print("\nSTANDARDIZED SKILLS")
    if not linked_skills:
        print("  No valid linked skills recorded")
    skills_by_category = {}
    for linked in linked_skills:
        category = linked["skill"].get("category") or "Not recorded"
        if category not in skills_by_category:
            skills_by_category[category] = []
        skills_by_category[category].append(linked)
    for category in sorted(skills_by_category):
        print(f"\nCategory: {category}")
        for linked in skills_by_category[category]:
            display_skill(linked)


def display_skill(linked):
    skill = linked["skill"]
    record = linked["user_skill"]
    print(f"  {skill['skill_id']}: {display_value(skill.get('skill_name'))}")
    print_detail("Proficiency (0-5)", record.get("proficiency_0_to_5"))
    print_detail("Skill-specific years", record.get("years_experience"))
    print_detail("Evidence source", record.get("evidence_source"))
    print_detail("Verification", record.get("verification_status"))
    if record.get("notes"):
        print_detail("Notes", record["notes"])


def display_task(item):
    task = item["task"]
    print(f"\n{task['local_task_id']}")
    print_detail("Task", task.get("onet_task_text"))
    print_detail("O*NET importance (0-100, original CSV value)", task.get("onet_importance_0_to_100"))
    print_detail("O*NET scale", task.get("scale"))
    print_detail("Task category", task.get("task_category"))
    print_detail("Source edition", task.get("source_edition"))
    print_detail("Source URL", task.get("source_url"))
    print_detail("Evidence result", STATUS_LABELS[item["status"]])
    print_detail("Explanation", item["explanation"])
    for evidence in item["evidence"]:
        print_detail("Recorded personal evidence status", evidence.get("evidence_status"))
        print_detail("Evidence notes", evidence.get("evidence_notes"))
        print_detail("Evidence source", evidence.get("evidence_source"))
        print_detail("Review status", evidence.get("review_status"))


def display_gap_analysis(gaps):
    print("\nGAP ANALYSIS")
    for category, label in STATUS_LABELS.items():
        print(f"\n{label}: {len(gaps[category])}")
        for item in gaps[category]:
            print_detail(item["task"]["local_task_id"], item["task"].get("onet_task_text"))
    print(f"\nTasks with no recorded evidence: {len(gaps['no_recorded_evidence'])}")
    for item in gaps["no_recorded_evidence"]:
        print(f"  {item['task']['local_task_id']}: Not yet verified")
    print("  This is a subset of 'Not yet verified', not an additional task count.")
    print("  Missing evidence does not establish that a skill is lacking.")
    print(f"\nPreliminary or unreviewed evidence records: {len(gaps['evidence_needing_review'])} tasks")
    print("  Supporting evidence remains subject to its recorded review status.")
    print("\nProfile details requiring further verification (not career requirements)")
    for check in gaps["profile_verification"]:
        print(textwrap.fill(check, width=100, initial_indent="  - ", subsequent_indent="    "))
    print_detail("Qualification requirements", gaps["requirements_note"])


def display_alignment_summary(comparison):
    """Keep the algorithm's results visible after the detailed evidence report."""
    career = comparison["career"]
    if career:
        print(f"\nCAREER: {career['career_title']}")
        print(f"O*NET: {career['onet_soc_code']}")
    counts = {"supported": 0, "partial": 0, "unsupported": 0, "unknown": 0}
    for item in comparison["tasks"]:
        counts[item["status"]] += 1
    score = comparison["score"]
    print("\nEXPERIMENTAL METRICS - SAMPLED O*NET TASKS ONLY")
    print(f"Sampled O*NET Tasks: {len(comparison['tasks'])}")
    print(f"Supported Tasks: {counts['supported']}")
    print(f"Partially Supported Tasks: {counts['partial']}")
    print(f"Explicitly Unsupported Tasks: {counts['unsupported']}")
    print(f"Unknown or Unverified Tasks: {counts['unknown']}")
    print(f"Preliminary Task Alignment (experimental): {score['display']}")
    print(f"Evidence Coverage (experimental): {score['coverage_display']}")
    print(f"Tasks with valid importance used in metrics: {score['valid_task_count']}")
    print_detail("Calculation explanation", score["reason"])
    print("This is a preliminary comparison based on a subset of O*NET occupational tasks,")
    print("not an employment eligibility determination.")


def display_comparison(database, user_id, career_id):
    comparison = compare_career(database, user_id, career_id)
    career = comparison["career"]
    if career:
        print(f"\nTASK EVIDENCE: {career['career_title']} [{career['onet_soc_code']}]")
    for notice in comparison["notices"]:
        print(f"Notice: {notice}")
    for item in comparison["tasks"]:
        display_task(item)
    # Finish with the scores so they remain visible beside the navigation prompt.
    display_alignment_summary(comparison)


def read_command(prompt):
    """Exit cleanly if terminal input ends or the user presses Ctrl+C."""
    try:
        return input(prompt).strip().casefold()
    except (EOFError, KeyboardInterrupt):
        print()
        return "q"


def select_career(database):
    """Share one career selector between individual analysis and gap analysis."""
    careers = get_careers(database)
    if not careers:
        print("No careers available. Check careers.csv.")
        return None
    while True:
        print("\nCIVILIAN CAREERS")
        for number, career in enumerate(careers, start=1):
            print(f"{number}. {career['career_title']} [{career['onet_soc_code']}]")
        choice = read_command(f"Select a career (1-{len(careers)}) or 0 to return to the main menu: ")
        if choice in ("0", "q", "quit", "exit"):
            return None
        try:
            selected_number = int(choice)
        except ValueError:
            print("Please enter a listed career number or 0.")
            continue
        if not 1 <= selected_number <= len(careers):
            print("Please enter a listed career number or 0.")
            continue
        return careers[selected_number - 1]


def view_military_profile(database, user_id):
    display_profile(get_user_bundle(database, user_id))


def view_standardized_skills(database, user_id):
    display_skills(get_user_bundle(database, user_id)["skills"])


def alignment_sort_value(comparison):
    """Unavailable scores sort below a genuine score of zero."""
    value = comparison["score"]["value"]
    return -1 if value is None else value


def get_all_career_comparisons(database, user_id):
    comparisons = []
    for career in get_careers(database):
        # Reuse the same occupation-specific joins and calculation as individual analysis.
        comparison = compare_career(database, user_id, career["career_id"])
        assessed_count = 0
        for item in comparison["tasks"]:
            if item["status"] in EVIDENCE_VALUES:
                assessed_count += 1
        comparison["assessed_task_count"] = assessed_count
        comparisons.append(comparison)
    comparisons.sort(key=alignment_sort_value, reverse=True)
    return comparisons


def display_career_row(comparison):
    career = comparison["career"]
    score = comparison["score"]
    alignment = "N/A" if score["value"] is None else score["display"]
    coverage = "N/A" if score["coverage"] is None else score["coverage_display"]
    # Wrap long titles without losing the original career name.
    title_lines = textwrap.wrap(display_value(career.get("career_title")), width=48)
    print(f"{title_lines[0]:<48} | {career['onet_soc_code']:<11} | {alignment:>10} | "
          f"{coverage:>9} | {comparison['assessed_task_count']:>8} | {len(comparison['tasks']):>7}")
    for line in title_lines[1:]:
        print(line)


def compare_all_careers(database, user_id):
    print("\nALL CIVILIAN CAREERS - EXPERIMENTAL COMPARISON")
    comparisons = get_all_career_comparisons(database, user_id)
    if not comparisons:
        print("No careers available. Check careers.csv.")
        return
    print(f"{'Career title':<48} | {'O*NET code':<11} | {'Alignment':>10} | "
          f"{'Coverage':>9} | {'Assessed':>8} | {'Sampled':>7}")
    print("-" * 118)
    for comparison in comparisons:
        display_career_row(comparison)
    print("\nSorted by alignment (0-100), highest first; N/A scores appear last.")
    print("Assessed = supported, partial, or explicitly unsupported; unknown tasks are not assessed.")
    print("Assessed is a task count; coverage uses valid importance weights. N/A means no valid metric.")
    print("These experimental rankings use sampled O*NET tasks and preliminary evidence.")
    print("They do not represent actual hiring eligibility. Unknown evidence is not a confirmed gap.")
    for comparison in comparisons:
        for notice in comparison["notices"]:
            print(f"Notice [{comparison['career']['onet_soc_code']}]: {notice}")


def analyze_individual_career(database, user_id):
    career = select_career(database)
    if career:
        display_comparison(database, user_id, career["career_id"])


def view_career_gap_analysis(database, user_id):
    career = select_career(database)
    if career:
        comparison = compare_career(database, user_id, career["career_id"])
        print(f"\nCAREER: {career['career_title']} [{career['onet_soc_code']}]")
        for notice in comparison["notices"]:
            print(f"Notice: {notice}")
        display_gap_analysis(analyze_gaps(database, comparison))


def exit_program():
    print("Goodbye.")


def main_menu(database, user_id):
    while True:
        print("\nMAIN MENU")
        print("1. View Military Profile")
        print("2. View Standardized Skills")
        print("3. Compare All Civilian Careers")
        print("4. Analyze Individual Career")
        print("5. View Career Gap Analysis")
        print("6. Exit")
        choice = read_command("Select an option (1-6): ")
        if choice == "1":
            view_military_profile(database, user_id)
        elif choice == "2":
            view_standardized_skills(database, user_id)
        elif choice == "3":
            compare_all_careers(database, user_id)
        elif choice == "4":
            analyze_individual_career(database, user_id)
        elif choice == "5":
            view_career_gap_analysis(database, user_id)
        elif choice in ("6", "q", "quit", "exit"):
            exit_program()
            return
        else:
            print("Please enter a number from 1 to 6.")


def main(user_id="U001", data_directory=DATA_DIRECTORY):
    database = load_database(data_directory)
    for warning in database["warnings"]:
        print(f"Data notice: {warning}")
    bundle = get_user_bundle(database, user_id)
    if bundle["profile"] is None:
        print(f"Profile '{user_id}' not found. Check profiles.csv and its user_id values.")
        return
    print("\nMILITARY-TO-CIVILIAN CAREER GAP ANALYSIS TOOL")
    main_menu(database, user_id)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Compare a veteran's recorded evidence with O*NET tasks.")
    parser.add_argument("--user-id", default="U001", help="Profile ID from profiles.csv (default: U001)")
    arguments = parser.parse_args()
    main(arguments.user_id)
