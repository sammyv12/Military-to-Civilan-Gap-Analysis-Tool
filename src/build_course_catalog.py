"""Build course records from saved, official public training documents."""

import argparse
from collections import defaultdict
import hashlib
from html import unescape
import json
from pathlib import Path
import re

from .military_rules import RULES


ROOT = Path(__file__).resolve().parents[1] / "sources/military"
# Generic references to a classroom, administration, a plan, or analysis
# occur in nearly every catalog. Require a more specific match for these.
WEAK_RULES = {"2.A.2.b", "2.C.1.a", "2.C.6", "4.A.2.a.4", "4.A.2.b.6",
              "4.A.4.b.3", "4.A.4.b.6", "4.A.3.a.2"}
COURSE_RULES = {key: re.compile(pattern, re.I) for key, pattern in RULES.items() if key not in WEAK_RULES}
COURSE_RULES.update({
    "2.C.1.a": re.compile(r"\b(?:management (?:theory|functions|skills)|organizational (?:leadership|management|structure)|strategic leadership|leadership (?:theory|styles)|strategic planning|organizational planning)\b", re.I),
    "2.B.5.d": re.compile(RULES["2.B.5.d"] + r"|\blead\w* (?:[\w-]+\s+){0,3}(?:teams|subordinates|personnel)\b", re.I),
    "2.A.2.a": re.compile(RULES["2.A.2.a"] + r"|\b(?:think critically|thinking critically|critical thinkers|critically analyz\w*)\b", re.I),
    "2.C.3.a": re.compile(RULES["2.C.3.a"] + r"|\b(?:data science|artificial intelligence|virtual reality|circuitry|electrical theory)\b", re.I),
    "2.C.4.e": re.compile(RULES["2.C.4.e"] + r"|\b(?:organizational behavio[u]?r|human behavio[u]?r|organizational motivation)\b", re.I),
    "2.C.8.b": re.compile(RULES["2.C.8.b"] + r"|\b(?:Constitution|constitutional law)\b", re.I),
    "2.B.3.m": re.compile(RULES["2.B.3.m"] + r"|\b(?:flight testing|handling qualities testing)\b", re.I),
    # Course delivery and faculty actions do not establish learner capabilities.
    "2.B.1.e": re.compile(r"\b(?:instructor training|instructional techniques|teaching methods|deliver instruction|facilitat\w* (?:adult |student )?learning|train.the.trainer)\b", re.I),
    "4.A.4.b.1": re.compile(r"\b(?:supervis\w* (?:personnel|staff|teams|subordinates|operations)|coordinat\w* (?:personnel|teams|activities|operations))\b", re.I),
    "4.A.3.b.1": re.compile(r"\b(?:us\w*|operat\w*|configur\w*|program\w*|troubleshoot\w*)\s+(?:\w+\s+){0,3}(?:computers?|software|computer systems)\b", re.I),
    "4.A.1.a.1": re.compile(r"\b(?:collect\w* (?:data|information|intelligence)|gather\w* (?:data|information)|(?:conduct|perform|pursue|design|complete)\w* (?:\w+\s+){0,3}research|research (?:project|methods|methodology|design))\b", re.I),
    "2.C.3.c": re.compile(r"\b(?:blueprints?|technical drawings?|computer.aided design|engineering drafting|design specifications)\b", re.I),
    "4.A.3.b.2": re.compile(r"\b(?:technical drawings?|blueprints?|computer.aided design|engineering drafting|design specifications)\b", re.I),
    "2.C.3.d": re.compile(r"\b(?:building construction|construction (?:methods|materials|techniques|projects)|carpentry|masonry|plumbing|building maintenance|building materials)\b", re.I),
    "2.C.3.e": re.compile(r"\b(?:mechanical|engines?|hydraulic\w*|pneumatic\w*|machinery|propulsion|pistons|turbochargers|aircraft (?:flight )?mechanics)\b", re.I),
    "2.C.4.b": re.compile(RULES["2.C.4.b"] + r"|\b(?:orbital mechanics|astrodynamics|rigid body motion|equations of motion)\b", re.I),
    "2.C.5.a": re.compile(r"\b(?:medicine|medical|dentistry|dental|nursing|patient care|surgical (?:care|procedures|techniques)|surgery|pharmacy|paramedic)\b", re.I),
    "2.C.7.b": re.compile(r"\b(?:foreign language|(?:French|Spanish|German|Arabic|Chinese|Russian) language|language interpretation|translation techniques)\b", re.I),
    "2.C.7.d": re.compile(r"\b(?:history|historical (?:development|analysis|research|perspective|vignettes)|archeology|archaeology)\b", re.I),
    "4.A.3.b.6": re.compile(r"\b(?:writ\w*|prepar\w*|produc\w*|maintain\w*)\s+(?:\w+\s+){0,3}(?:reports?|records|documentation)\b|\brecord\w* (?:data|information)\b", re.I),
    "2.A.1.d": re.compile(r"\b(?:present\w*|deliver\w*|conduct\w*|prepar\w*|produc\w*)\s+(?:\w+\s+){0,3}(?:briefings?|presentations?)\b|\b(?:oral presentations?|oral communication|out briefs|speaking engagements)\b", re.I),
    "4.A.4.a.2": re.compile(r"\b(?:communicat\w* with|communication with|brief\w* (?:commanders|personnel|supervisors)|perform\w* liaison|liaison duties)\b", re.I),
    "2.B.3.j": re.compile(RULES["2.B.3.j"] + r"|\bmaintenance(?:,? and repair)? of (?:the )?(?:[A-Za-z0-9-]+\s+){0,5}(?:systems?|equipment)\b", re.I),
    "2.B.3.l": re.compile(RULES["2.B.3.l"] + r"|\brepair of (?:the )?(?:[A-Za-z0-9-]+\s+){0,5}(?:systems?|equipment)\b", re.I),
    "2.B.3.h": re.compile(RULES["2.B.3.h"] + r"|\boperating and maintaining (?:small arms|machine guns)\b", re.I),
    "2.C.8.a": re.compile(RULES["2.C.8.a"] + r"|\b(?:public health|safe use of pesticides)\b", re.I),
    "2.C.6": re.compile(r"\b(?:adult learning|instructional design|curriculum development|lesson planning)\b", re.I),
    "2.C.5.b": re.compile(r"\b(?:psychotherapy|clinical counsel(?:ing|ling)|physical therapy|occupational therapy|therapeutic rehabilitation)\b", re.I),
    "2.C.7.c": re.compile(r"\b(?:photography|photojournalism|graphic design|video production|visual storytelling)\b", re.I),
    "4.A.2.b.6": re.compile(r"\b(?:mission planning|operational planning|staff planning|search planning|joint planning|space planning process|plan operations|plan the effective employment|developing a response plan|planning considerations across all six warfighting functions)\b", re.I),
    "4.A.2.a.3": re.compile(RULES["4.A.2.a.3"] + r"|\b(?:sanitation (?:certification )?inspections?|food safety inspections?)\b", re.I),
    "4.A.4.b.3": re.compile(r"\b(?:teaching methods|lesson plans?|instructional techniques|deliver instruction)\b", re.I),
})
CIN = r"[A-Z]-\d{3}-[A-Z0-9]{4}"
CID = r"M[A-Z0-9]{6}"


def clean(value):
    value = unescape(re.sub(r"<[^>]+>", " ", value))
    value = value.replace("�A�", '"A"').replace("�C�", '"C"')
    value = re.sub(r"(?<=\w)�(?=s\b)", "'", value)
    return " ".join(value.replace("**", "").replace("�", "–").split())


def slug(value):
    return re.sub(r"[^a-z0-9]+", "-", value.casefold()).strip("-")


def document(name):
    path = ROOT / f"{name}.web.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = {row["line"]: row for row in data["lines"]}
    if name == "air_university_2425":
        for row in json.loads((ROOT / "air_university_2425_gap.json").read_text(encoding="utf-8")):
            rows[row["line"]] = row
    if set(rows) != set(range(data["total_lines"])):
        raise ValueError(f"Incomplete text snapshot: {name}")
    return data["url"], [rows[i]["text"] for i in range(data["total_lines"])], rows


def course(branch, school, title, source, locator, edition, identifier="", aliases="", description="", key=None):
    description = clean(description)
    title = clean(title)
    # Only course content enters the rules. Titles, prerequisites, and MOS/NEC
    # descriptions are metadata rather than evidence of a course's curriculum.
    skills = {}
    for element, rule in COURSE_RULES.items():
        match = rule.search(description)
        if match:
            start = max(0, match.start() - 55)
            stop = min(len(description), match.end() + 80)
            skills[element] = description[start:stop].strip()
    return {
        "id": key or f"{slug(branch)}-{slug(identifier or title)}",
        "branch": branch, "school": school, "title": title, "search": clean(identifier + " " + aliases),
        "source": source, "locator": locator, "edition": edition,
        "identifier": identifier, "description": description, "skills": skills,
        "record_type": "course" if description else "published_reference",
    }


def coast_guard():
    url, lines, _ = document("coast_guard_ith")
    numeric_index = next(i for i, line in enumerate(lines) if "Course Listing - Numerically by Course MASL" in line)
    for line in lines[numeric_index:]:
        match = re.match(r"\|\s*(P[0-9]{6})\s*\|\s*([^|]+)\|\s*([^|]+)\|\s*([^|]+)\|\s*(\d+)\s*\|", line)
        if not match:
            continue
        code, title, category, topic, page = (group.strip() for group in match.groups())
        description = ""
        school = "U.S. Coast Guard"
        # Match the course's own table, not occurrences in another course's prerequisites.
        for index, text in enumerate(lines[:numeric_index]):
            if not re.match(rf"^\|\s*\*\*{code}\*\*<br>|^<td><strong>{code}</strong><br>", text):
                continue
            block = " ".join(lines[index:index+12]).split("</table>", 1)[0]
            location = re.search(r"(?:TRACEN|Training Center|MARLEA|ATTC|SMTC|USCG Academy)\s*[^<*|]{0,58}", text, re.I)
            if location:
                school = clean(location[0])
            marker = "|" if text.startswith("|") else "</td>"
            body = block.split(marker, 2)[-1] if marker == "|" else block.split(marker, 1)[-1]
            description = re.split(r"(?:Pre[- ]?requisite|Course Requirements|Notes:)", body, maxsplit=1, flags=re.I)[0]
            break
        yield course("Coast Guard", school, title, url, f"Printed page {page}; MASL {code}",
                     "International Training Handbook 2026", code, f"{category} {topic}", description)


def air_university():
    url, lines, _ = document("air_university_2425")
    header = re.compile(
        r"^\s*\*{0,2}([A-Z]{2,10}[ -]?\d{3,5}[A-Z]?)\s+(.*?)"
        r"(?:\s*[—–�]\s*|\s{2,}|\*\*\s*)\*{0,2}(\d+(?:\.\d+)?\s+(?:Credit|Semester) Hour)", re.I
    )
    headings = [(i, header.match(text)) for i, text in enumerate(lines) if header.match(text)]
    page_endings = [(i, text.split("|")[-1].strip()) for i, text in enumerate(lines) if re.match(r"^AU-10\s*\|\s*\d+", text)]
    schools = (
        (25, "Air Command and Staff College"), (41, "Air Force Culture and Language Center"),
        (45, "Air Force Institute of Technology"), (47, "Air War College"),
        (79, "Barnes Center for Enlisted Education"), (95, "Community College of the Air Force"),
        (97, "Center for Strategy and Technology"), (103, "Eaker Center for Leadership Development"),
        (105, "Commanders’ Professional Development School"), (109, "Force Support Professional Development School"),
        (113, "Civilian Leadership Development School"), (116, "Defense Financial Management and Comptroller School"),
        (118, "Air Force Chaplain Corps College"), (120, "Air University"),
        (139, "Global College of Professional Military Education"), (179, "International Officer School"),
        (203, "School of Advanced Air and Space Studies"), (211, "Squadron Officer School"),
        (217, "USAF Test Pilot School"),
    )
    for index, (start, match) in enumerate(headings):
        identifier, title = match[1].replace(" ", "").upper(), match[2].strip()
        end = headings[index+1][0] if index+1 < len(headings) else len(lines)
        body = []
        for text in lines[start+1:end]:
            if re.match(r"^AU-10\s*\||^\d+\s*\|", text):
                continue
            if (re.match(r"^#{1,4} |^\s*<table|^\s*\||^https?://", text)
                    or (text.isupper() and len(re.sub(r"[^A-Z]", "", text)) > 8)):
                break
            if text.strip():
                body.append(text)
        page = next((number for i, number in page_endings if i >= start), "")
        school = next((name for first, name in reversed(schools) if page.isdigit() and int(page)>=first),
                      "Air University")
        locator = f"Printed page {page}; {identifier}" if page else f"Extracted line {start}; {identifier}"
        if len(title) >= 4:
            row = course("Air Force", school, title, url, locator, "Academic year 2024–25",
                         identifier, "AU", " ".join(body), key="air-force-au-" + slug(identifier))
            if title.casefold() == "general electives":
                # Transfer-credit policy lists possible subjects, not a common syllabus.
                row["skills"] = {}
                row["record_type"] = "published_reference"
            yield row


def space_force():
    url, lines, _ = document("space_force_nssi")
    toc = re.compile(r"^(.+?)(?: \[([^\]]+)\])?\x08\D+(\d+)$")
    for text in lines[17:42]:
        match = toc.fullmatch(text)
        if not match:
            continue
        title, identifier, printed = match[1], match[2] or match[1], int(match[3])
        ends = [i for i, value in enumerate(lines) if value.strip() == str(printed)
                and i+1 < len(lines) and lines[i+1].strip().casefold() == identifier.casefold()]
        body = []
        if ends:
            end = ends[0]
            start = max((i for i in range(end) if lines[i].strip() == str(printed-1)), default=max(87, end-40))
            for value in lines[start+1:end]:
                if re.match(r"^(?:Prerequisite|Required Reading)", value, re.I):
                    break
                if "|" not in value and not re.fullmatch(r"\s*\d+\.?\s*", value):
                    body.append(value)
        description = re.sub(r"-\s+(?=[a-z])", "", " ".join(body[1:]))
        yield course("Space Force", "National Security Space Institute", title, url,
                     f"Printed page {printed}; {identifier}", "Academic year 2025",
                     identifier, "NSSI", description)


def marine_mountain():
    url, lines, _ = document("marine_mwtc_2015")
    for index, text in enumerate(lines):
        match = re.match(rf"^[A-Z]\.\s+CID:\s*({CID})\b", text)
        if not match:
            continue
        heading = next((lines[i].strip() for i in range(index-1, max(175,index-8), -1)
                        if lines[i].strip() and lines[i].strip().isupper()
                        and "COURSE DETAIL" not in lines[i] and not re.match(r"^[A-Z]\.", lines[i])), "")
        if "COURSE" not in heading and "LEADER" not in heading:
            continue
        block = " ".join(lines[index+1:index+33])
        scope = re.search(r"(?i)PURPOSE:\s*(.*?)(?=\sPREREQUISITES?\s*:|$)", block)
        yield course("Marine Corps", "Mountain Warfare Training Center", heading.title(), url,
                     f"Course detail, CID {match[1]}", "FY2015 archive", match[1], "MWTC Bridgeport",
                     scope[1] if scope else "", key="marine-cid-" + slug(match[1]))


def dinfos():
    url, lines, _ = document("dinfos_fy21")
    titles = {"BRTSM": "Broadcast Radio and Television System Maintenance Course"}
    for text in lines[18:69]:
        match = re.fullmatch(r"(.+? Course(?: for International Students)?) \(([A-Z-]+)\)", text)
        if match:
            titles[match[2]] = match[1]
    starts = {}
    for identifier in titles:
        starts[identifier] = next((i for i, text in enumerate(lines[180:], 180)
                                   if re.search(rf"\({identifier}\).{{0,36}}\b\d+\s*days", text, re.I)), None)
    for identifier, title in titles.items():
        start = starts[identifier]
        body = ""
        locator = f"Table of contents, {identifier}"
        if start is not None:
            stop = min([start+12, *(i for i in starts.values() if i is not None and i>start)])
            body = re.split(r"(?i)ACE credit recommendation|DINFOS PAVILION", " ".join(lines[start+1:stop]), maxsplit=1)[0]
            locator = f"Course entry {identifier}; extracted line {start}"
        yield course("Joint", "Defense Information School", title, url, locator,
                     "FY2021 prospectus archive", identifier, "DINFOS Fort Meade", body)


def navy_public_health():
    url, lines, _ = document("navy_nepmu6_fy26")
    for index, line in enumerate(lines):
        match = re.match(rf"^Course Title ({CIN}) (.*?) \| Course Content/ Description (.*)", line)
        if match:
            body = match[3].split(" | ", 1)[0]
            yield course("Navy", "Navy Environmental and Preventive Medicine Unit Six", match[2], url,
                         f"FY26 course listing, CIN {match[1]}; extracted line {index}", "FY2026", match[1],
                         "NEPMU-6 Hawaii", body, key="navy-cin-" + slug(match[1]))


def navy_references():
    url, lines, rows = document("navy_nec")
    associations = defaultdict(dict)
    heading = None
    for index, text in enumerate(lines):
        match = re.match(r"^\s*([A-Z0-9]{4})\s*[-–—]\s*(.+)$", text)
        if match:
            heading = f"NEC {match[1]} {match[2]}"
        match = re.search(r"(?i)\bCIN\s*:\s*(.+?)(?=\s*\||\s+CDP\s*:|$)", text)
        if heading and match:
            for identifier in re.findall(rf"\b{CIN}\b", match[1]):
                page = rows[index]["page"]
                associations[identifier].setdefault(heading, f"PDF page {page}" if page else f"Extracted line {index}")
    for identifier, refs in sorted(associations.items()):
        locator = "; ".join(f"{name} ({page})" for name, page in list(refs.items())[:8])
        result = course("Navy", "School not listed", f"Navy training course {identifier}", url,
                        locator, "NEOCS April 2025 archive", identifier, " ".join(refs), key="navy-cin-" + slug(identifier))
        result["record_type"] = "identifier_only"
        yield result


def recruiting_page(path):
    from .build_military import plain

    raw = path.read_bytes()
    meta = json.loads(path.with_name(path.name + ".source.json").read_text(encoding="utf-8"))
    if hashlib.sha256(raw).hexdigest() != meta["sha256"]:
        raise ValueError(f"Source hash mismatch: {path}")
    html = raw.decode("utf-8")
    title = re.search(r"<h1\b[^>]*>(.*?)</h1>", html, re.S | re.I)
    return (plain(title[1]) if title else ""), plain(html), meta["url"]


def coast_guard_recruiting():
    # Already indexed by MASL in the handbook, or shared with another service.
    skip = {"ast", "bm", "cs", "dc", "em", "et", "gm", "hs", "mk", "mst", "os", "cms", "dv", "pa"}
    locations = {
        "aet": "Aviation Technical Training Center", "amt": "Aviation Technical Training Center",
        "is": "TRACEN Yorktown, VA", "it": "TRACEN Petaluma, CA", "me": "Maritime Law Enforcement Academy",
        "sk": "TRACEN Petaluma, CA", "yn": "TRACEN Petaluma, CA",
    }
    for path in sorted(ROOT.glob("cg_*.html")):
        code = path.stem[3:]
        if code not in locations or code in skip:
            continue
        title, page, url = recruiting_page(path)
        match = re.search(r"(?im)^Training You.ll Get\s*\n([^\n]+)", page)
        if title and match:
            yield course("Coast Guard", locations[code], title + ' rating training', url,
                         "Training You’ll Get, first rating-training paragraph", "Public recruiting snapshot",
                         aliases=code.upper() + ' A School', description=match[1])


def navy_recruiting():
    stage = re.compile(
        r"""^(.{4,125}?(?:School|Course|Common Core|Electrical Core))\s+"""
        r"""(\(\d[^)]{2,40}\)\s+(?:in|at)\s+.{3,120}?|(?:in|at)\s+.{3,120}?)"""
        r"""(?=,?\s+for\s+(?:specialized\s+)?training\b|,?\s+where\b|$)(.*)$""", re.I
    )
    for path in sorted(ROOT.glob("navy_*.html")):
        if not path.with_name(path.name + ".source.json").exists():
            continue
        role, page, url = recruiting_page(path)
        match = re.search(r"(?im)^Training (?:&|and) Advancement\s*\n", page)
        if not role or not match:
            continue
        training_lines = page[match.end():].splitlines()
        for index, line in enumerate(training_lines):
            if re.match(r"(?i)^(?:education opportunities|post-service opportunities|work environment|pay and benefits|qualifications)", line):
                break
            parsed = stage.match(line)
            if not parsed or re.match(r"(?i)^(?:after|upon|once|before|you |the navy|additional)", parsed[1]):
                continue
            title = clean(parsed[1])
            if re.fullmatch(r"""(?i)Class\s+["'“”]?[ABC]["'“”]?(?: Technical)? School""", title):
                title = f"{role} — {title}"
            location = re.sub(r"^\([^)]*\)\s*", "", parsed[2]).strip(" ,")
            description = parsed[3]
            if description.rstrip().endswith(":"):
                # Public recruiting pages put curriculum lists on separate lines.
                # Stop before the next stage or narrative about subsequent duties.
                bullets = []
                for following in training_lines[index+1:]:
                    if (not following.strip() or len(following) > 180 or stage.match(following)
                            or re.match(r"(?i)^(?:fleet training|upon |after |advanced training|education opportunities|post-service)", following)):
                        break
                    bullets.append(following)
                description += " " + "; ".join(bullets)
            yield course("Navy", "School not listed", title, url, "Training & Advancement",
                         "Public recruiting snapshot", aliases=role + " " + location, description=description)


def air_force_training():
    for path in sorted(ROOT.glob("af_careers_*.json")):
        if path.name.endswith(".source.json"):
            continue
        for item in json.loads(path.read_text(encoding="utf-8"))["data"]:
            training = {row.get("trainingName", "").strip().upper(): row.get("trainingDuration", "")
                        for row in (item.get("trainingInfo") or {}).get("trainings") or []}
            duration = training.get("TECHNICAL TRAINING", "").strip()
            site = training.get("TECH SCHOOL LOCATION", "").strip()
            if not duration or not site or not re.search(r"\b(?:day|week|month|year)s?\b", duration, re.I):
                continue
            url = item["link"]["url"]
            if url.startswith("/"):
                url = "https://www.airforce.com" + url.removeprefix("/content/airforce/en").removesuffix(".html")
            if not url.startswith("https://www.airforce.com/"):
                continue
            identifier = item.get("afscCode") or ""
            yield course("Air Force", site, item["title"] + " — Technical training", url,
                         "Training & Education, technical training and tech school location",
                         "Public recruiting snapshot", aliases=f"{identifier} {duration}")


# Capture course names in explicit completion statements. A MOS or identifier
# description establishes the reference, not the syllabus or course provider.
COURSE_NAME = re.compile(
    r"(?i:\b(?:successfully\s+(?:complete(?:d)?|graduate(?:d)?(?:\s+from)?)|"
    r"must\s+graduate\s+from|completion\s+of|graduation\s+from)\s+(?:the\s+)?)"
    r"((?:[A-Z0-9][A-Za-z0-9&/'’.-]*|of|for|and|in|the)(?:\s+(?:[A-Z0-9][A-Za-z0-9&/'’.-]*|of|for|and|in|the)){1,14}?\s+(?:Course|School))\b"
    rf"(?:\s+\((({CID})|[A-Z0-9][A-Z0-9-]{{1,14}})\))?"
)


def named_references():
    for key, branch, edition in (
        ("army_enlisted", "Army", "Public Army MOS specifications, 2025"),
        ("army_officer", "Army", "Public Army officer specifications, 2025"),
        ("army_warrant", "Army", "Public Army warrant officer specifications, 2025"),
        ("army_enlisted_identifiers", "Army", "Army Chapter 12, 2025"),
        ("army_officer_identifiers", "Army", "Army Chapter 4, 2025"),
        ("marine_fy27", "Marine Corps", "Marine MOS Manual FY2027"),
    ):
        url, lines, rows = document(key)
        for index, line in enumerate(lines):
            if not re.search(r"(?i)successfully|graduat|completion|must", line):
                continue
            following = " ".join(lines[index:index+4])
            for match in COURSE_NAME.finditer(following):
                if match.start() >= len(line):
                    break
                title = clean(match[1])
                if re.search(r"^(?:MOS|AOC|ASI|Satisfactory|Required|Any|This|That)\b", title, re.I):
                    continue
                identifier = match[2] or ""
                locator = f"PDF page {rows[index]['page']}; extracted line {index}"
                canonical = "marine-cid-" + slug(identifier) if branch == "Marine Corps" and match[3] else None
                yield course(branch, "School not listed", title, url, locator, edition,
                             identifier, "Published training reference", key=canonical or f"{slug(branch)}-{slug(title)}")


def build():
    rows = {}
    seeds = json.loads((ROOT / "courses.json").read_text(encoding="utf-8"))
    names = {(row["branch"], slug(row["title"])) for row in seeds}
    for group in (verified, coast_guard, coast_guard_recruiting, air_university, air_force_training,
                  space_force, marine_mountain, dinfos, navy_public_health, navy_recruiting,
                  navy_references, named_references):
        for record in group():
            name = (record["branch"], slug(record["title"]))
            if record["id"] in rows or name in names:
                continue
            rows[record["id"]] = record
            names.add(name)
    result = sorted(rows.values(), key=lambda row: (row["branch"], row["title"], row["id"]))
    path = ROOT / "courses_public.json"
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(result)} public course entries, {sum(bool(row['skills']) for row in result)} with candidate mappings")
    print(f"SHA-256 {hashlib.sha256(path.read_bytes()).hexdigest()}")


def verified():
    """Reviewed course descriptions from additional public school pages."""
    for row in json.loads((ROOT / "course_supplements.json").read_text(encoding="utf-8")):
        result = course(row["branch"], row["school"], row["title"], row["source"], row["locator"],
                        row.get("edition", "Public school listing"), row.get("identifier", ""),
                        row.get("search", ""), row.get("description", ""), key=row.get("id"))
        result["skills"].update(row.get("skills", {}))
        yield result


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    build()
