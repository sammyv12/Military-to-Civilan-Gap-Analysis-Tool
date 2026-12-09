# Matching algorithm: research and initial implementation

Initial decision: November 9, 2026. Posting rubric update: November 10, 2026.
Implementation: `src/career_matching.py`.
This is an experimental career-exploration model. It has not been validated as
a predictor of hiring, job performance, or career satisfaction.

## What the research supports

There is no universal research-backed allocation in which a related bachelor's
degree contributes 30%, an unrelated degree 20%, and no degree 5% of a job match.
The sources below do not establish those coefficients or a universal ordering
of categories across all occupations. Importance depends on the job, whether
the goal is immediate transition or retraining, and what outcome is measured.

| Primary source | Finding and design implication |
| --- | --- |
| [O*NET/HumRRO, Development and Evaluation of a New Related Occupations Matrix, 2012](https://www.onetcenter.org/dl_files/Related.pdf), pp. 11–14, Table 2 and Appendix B | The historical career-change model combined knowledge, skills, general work activities, work context, and preparation level. It standardized domain distances before aggregation, using a 1.3 multiplier for Job Zone to address its lower effective weight. This is an occupation-to-occupation method; it does not establish degree percentages for individuals. Use it as a comparator and rationale for multiple domains, rather than transplanting its coefficients into sparse dropdown input. |
| [O*NET Content Model](https://www.onetcenter.org/content.html) | Separates skills, knowledge, abilities, education, interests, work activities, and context. Retain these distinctions instead of interpreting every dropdown category as a skill. |
| [OPM Training and Experience Evaluations](https://www.opm.gov/policy-data-oversight/assessment-and-selection/other-assessment-methods/training-and-experience-evaluations/) | Factors should come from job analysis. Traditional education/experience rating schedules generally have weak relationships with later performance. Accomplishments and verification provide useful additional evidence. Do not equate degree level or years served with demonstrated competence. |
| [OPM Work Samples and Simulations](https://www.opm.gov/policy-data-oversight/assessment-and-selection/other-assessment-methods/work-samples-and-simulations/) | Representative job tasks can provide strong evidence about entry competence. A checkbox claiming a skill is not a work-sample assessment. Later support examples, assessments, and evidence attachments. |
| [OPM Job Knowledge Tests](https://www.opm.gov/policy-data-oversight/assessment-and-selection/other-assessment-methods/job-knowledge-tests/) | Job-specific knowledge assessment concerns what a person knows for the particular job. It supports keeping knowledge distinct from a generic credential bonus. |
| [O*NET Education Categories, version 31.0](https://www.onetcenter.org/dictionary/31.0/excel/education_categories.html) | Education ratings represent percentages of respondents selecting categories. They are not the probability a particular person qualifies and do not supply degree-field equivalencies or employer requirements. |

These sources support the structure of the model. They do not validate the
initial app weights below. Hiring selection validity is also a different
outcome from useful career-exploration recommendations.

## Starting weights to evaluate

| Component | Initial weight | Inputs |
| --- | ---: | --- |
| Skills | 30 | Essential and transferable skill selections |
| Knowledge | 20 | Relevant knowledge selections |
| Activities / task experience | 20 | Work activities, detailed activities, and task selections |
| Software / tools | 10 | Published software associations |
| Interests | 10 | Explicit user interests and occupational interest ratings |
| Abilities | 0, opt-in | Explicit user selections; never derived from MOS or rank |

The 30/20/20/10/10 figures are relative weights for occupation discovery.
They are a configurable product hypothesis. Evaluate equal-domain weighting
as a baseline. Effective weights are normalized across supplied input groups;
every result reports the effective weights and contributed points. Education
is reported on the qualification checklist and has no score weight.
Do not compare scores from different profiles or weight settings as though
they used a common assessment instrument.

Work styles, work-context response categories, training/education response
distributions, job titles, job zones, taxonomy headings, and software-category
headings are not silently turned into competence scores. They remain available
in the catalog. Their matching behavior requires a future scale-specific design.
Certifications are checked only against explicit target requirements because
the supplied civilian credential directory has no occupation crosswalk.

## Occupation discovery, career comparison, and posting comparison

1. **Discover careers:** rank occupations using the relevance of confirmed or
   self-reported dropdown selections. An inferred military suggestion only
   becomes a scoring input after user confirmation.
2. **Compare selected careers:** run the identical score against explicitly
   selected SOCs, including careers with zero or unavailable scores. Add the
   target's important unassessed skills, reported gaps, and qualification checks.
3. **Compare a job posting:** use the posting's own hard checklist and graded
   rubric. Occupation averages and discovery weights do not enter this score.

The code operates read-only on the SQLite catalog and does not alter user
records, military descriptions, or occupational importance values.

## Scoring definition

Each feature is identified by its stable catalog ID. Search keywords help the
user find that ID; raw keyword repetition never increases a score. Identical
selections are deduplicated, and contradictory duplicates are rejected.

For selected positive feature `i` and occupation `j`:

```
salience_ji = (catalog_rating - scale_minimum) / (scale_maximum - scale_minimum)
adequacy_ji = min(1, reported_LV / occupational_LV)  # only with both LV values
contribution_ji = salience_ji * adequacy_ji
group_score_gj = 100 * sum(priority_i * contribution_ji) / sum(priority_i)
relevance_j = sum(group_weight_g * group_score_gj) / sum(active_group_weight_g)
coverage_j = 100 * sum(importance_k * adequacy_jk for held k) / sum(importance_k)
skill_score_j = (1 - c) * relevance_j + c * coverage_j  # c = coverage share, default 0.5
score_j = skill_score_j * experience_multiplier_j       # 1 when experience is unassessed; see below
```

**Coverage (added December 2, 2026, `career-matching-v3`).** Relevance alone
averages the importance of the items a person *holds*, so a job where they hold
3 of 40 important skills could outrank one where they hold 30 of 40. Coverage
fixes that: `k` runs over the occupation's importance-rated skills, knowledge,
and general work activities (`importance_k` is the normalized IM rating). Held
items count at their LV adequacy; unknown, suggested, and not-held items count
as zero. This equals the comparison's *documented support* figure. An
occupation with no rated profile gets zero coverage credit. Results report
`score`, `relevance_score`, `coverage_pct`, and `coverage_share`. The 0.5 share
is a product hypothesis like the group weights; change it with
`--coverage-share` or `CareerMatcher(..., coverage_share=...)`, where 0 restores
the earlier relevance-only ranking.

Ratings use IM importance, or OI/DS for interests. Values are normalized using
the recorded scale limits. Associations such as software or task/activity
links receive binary salience 1 where there is no usable importance rating.
There is no evidence for a continuous importance value for those associations.
Within-group weights prevent a long list of software from automatically
overwhelming knowledge or skills merely because it has more entries.
Related tasks and activities can still be correlated: semantic redundancy
needs testing and later concept-level deduplication.

Absent published associations produce no relevance contribution. This means
the catalog does not substantiate that connection; it does not establish that
the job never uses that skill. Suggested, unknown, and rejected inputs do not
add positive contributions. An explicitly not-held skill appears in target-gap
analysis when the target has a positive importance rating for it.

The default LV adequacy is neutral when no comparable proficiency was entered.
Consequently **the relevance component is selected-input relevance, not overall
qualification, a hiring probability, or a complete skill match**. One very
relevant input can produce a high relevance score while coverage is very low.
Display coverage beside the score; never label this simply “90% qualified.”

For rated leaf skills, knowledge, and general activities, target comparison
also reports three separate, importance-weighted quantities:

- **Assessed coverage:** proportion of target importance with a self-reported,
  verified, or explicitly not-held assessment.
- **Alignment among assessed:** support within only the assessed portion.
- **Documented support:** support divided by the full rated target profile.

Unassessed items remain unassessed. They are shown as questions to answer,
separately from explicit absence or a reported LV below the target average.
Self-report and verified evidence retain their labels; neither receives an
invented confidence multiplier. The LV comparison is itself a modeling
assumption to evaluate, not a validated conversion from military training.

## Education, credentials, and years of experience

The database currently has no job-specific accepted-degree-field table and no
published civilian certification-to-occupation mapping. Education distributions
are retained as context, not transformed into minimum employer requirements.
Without explicit target criteria, education is unassessed and carries no
numerical bonus or penalty. The same applies when required user data is unknown.

For sourced target criteria, minimum degree and exact accepted-field checks
receive met/not-met/unknown outcomes. Those checks carry no score weight.
Unknown is never silently converted to failure.
The supported degree ordering covers none, high school, associate's, bachelor's,
master's, and doctorate. It does not establish professional-license equivalence.
Multiple degrees and equivalent-experience substitutions need a later model.

If an accepted field is mandatory, a failed check is clearly flagged;
other skills cannot erase the requirement. No automatic judgment of “related”
is made from text similarity between degree names. A professional credential
must use its own source-backed criterion. Related experience years must be
entered for the particular target SOC; total military tenure is not substituted
in that mandatory checklist.

### Experience adjustment in discovery (added December 9, 2026, `career-matching-v4`)

Skills alone ranked Chief Executives first for the Marcus Lee demo (a 91B
mechanic turned 92Y supply team lead), because his leadership skills overlap a
chief executive's rated profile. Real executive roles also expect many years of
related experience at that level, so discovery now compares work history with
the experience each occupation typically needs:

```
typical_years_j  = median of O*NET RW (element 3.A.1) responses for j,
                   at each category's lower bound ("Over 10 years" -> 10);
                   occupations without RW ratings use their Job Zone's median
qualifying_years = sum over jobs of years * credit
credit           = 1 if the job's responsibility reaches j's level, else 0.5
fit_j            = min(1, qualifying_years / typical_years_j)
score_j          = skill_score_j * (1 - e * (1 - fit_j))   # e = experience share, default 0.5
```

The responsibility level comes from the SOC: top executives (11-1000) need
`executive`, other management occupations (11-xxxx) need `manager`, and
first-line supervisors need `lead`; other occupations accept years at any level.
Years the user enters for a specific target (`related_experience_years_by_soc`)
replace the estimate for that target. If no job has years entered, experience is
unassessed and the score is unchanged, so missing data is never a penalty.
The half credit, the SOC-based levels and the 0.5 share are product hypotheses
like the weights; `--experience-share 0` (or `experience_share=0`) turns the
adjustment off. Results report `skill_score`, `experience` (typical, total and
qualifying years, fit, status and multiplier) and `experience_share`.

With 4 years as a junior 91B and 5 as a 92Y team lead, Marcus has 4.5 qualifying
years for a role whose typical requirement is 10, so Chief Executives drops from
first (52.3) to 37.9 and Security Managers (51.4) becomes his top match. The
other demo profiles keep the same top career.

Mandatory checks remain visible independently of relevance. A missing mandatory
qualification does not hide the occupation from someone exploring retraining.
The app should allow filtering to known-met requirements, while unknown status
must stay visible rather than being treated as qualified.

## Posting rubric and partial credit

Each posting has a unique `listing_id`, title, SOC, source reference, optional
`hard_requirements`, and optional `graded_criteria`. Record each graded
criterion's posting text, target, and positive weight. A reviewer assigns the
weights and anchors if the employer has not supplied them. The engine accepts
structured criteria; it does not extract or interpret raw posting text.

| Graded criterion | Evidence input | Partial credit |
| --- | --- | --- |
| Proficiency | Selected catalog capability with a reported LV level, or explicitly not held | Reported LV ÷ target LV, capped at full credit |
| Preferred experience | Related years entered for this specific posting criterion | Reported years ÷ target years, capped at full credit |
| Responsibility rubric | Index of an ordered, labeled anchor for this posting criterion | Anchor index ÷ highest anchor index |

Enter experience and rubric evidence under `listing_assessments[listing_id][criterion_id]`.
A bare skill selection without a reported level leaves proficiency unknown.
Rubric anchors run from zero credit to the target, such as “never performed,”
“assisted,” and “performed independently.” Equal spacing is a scoring
assumption for this first version.

Show the mandatory checklist beside the graded score. A known missing
credential cannot be made up by a higher graded score; meeting it also cannot
inflate the score. The graded score divides earned weight by assessed weight.
Show assessed weight as a share of the full rubric, and optionally earned
points on that full rubric. No assessed criteria means no graded score.

The fictional example earns 48/60 for automation proficiency, 10/20 for
preferred experience, and 10/20 for change planning: **68/100**, with all
criteria assessed. Its mandatory credential still shows as missing.

```powershell
python -m src.career_matching --profile examples/listing_profile.json --listing examples/job_listing.json
```

## Validation before assigning stronger meaning to the scores

The current tests verify numerical behavior, source joins, duplicate handling,
unknown evidence, and qualification checks. They do not establish predictive
validity. Next, build a consented, de-identified evaluation set of varied
profiles, target careers, and expert relevance/gap judgments. Include people
with no degree, unrelated degrees, multiple military branches, career changes,
and sparse profiles. Keep evaluation profiles independent of weight tuning.

Compare equal-domain weights, the proposed weighted model, overlap-only search,
and the catalog's published related-occupation links. Published occupation
relationships are useful comparators, not ground truth about individual fit.
Measure nDCG@10, precision@10, rank stability under small input changes, expert
gap agreement, user usefulness, and important differences across profile types.
Use a separate test set and version weight changes. Calibrate a hiring or
success probability only if appropriate longitudinal outcome data becomes
available; relevance judgments alone cannot provide that calibration.

## Run the foundation

```powershell
python -m src.career_matching --profile examples/matching_profile.json --limit 10
python -m src.career_matching --profile examples/matching_profile.json --target 15-1244.00 --target 15-1212.00
```

Use `--weights path.json` to override named component weights. Use
`--requirements path.json` with an object keyed by target SOC, each containing
criteria with `kind`, a value, `required`, and a nonempty `source_reference`.
Supported kinds are `minimum_degree`, `degree_field`, `certification`, and
`related_experience_years`. Requirement-source authenticity remains the caller's
responsibility; the scorer requires attribution but does not authenticate a URL.
See the tests for self-contained requirement examples. No employer-specific
requirements are invented for the example profile.

Validation on November 10, 2026: all 90 project tests passed, including 20
matching tests. The fictional posting produced 68/100 with its missing
mandatory credential reported separately. The earlier discovery example produced results and two
target comparisons in approximately 0.2 seconds on this workspace. This is a
smoke-test observation, not a production performance benchmark. The captured
output is [matching_result.json](../examples/matching_result.json); the example
weights are [matching_weights.json](../examples/matching_weights.json).
