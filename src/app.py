"""Serve the career matching prototype on this computer."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import sqlite3
import webbrowser
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import catalog, military
from .build_catalog import DEFAULT_DATABASE, ROOT
from .career_matching import CareerMatcher, DEGREES, GROUPS, normalize_profile
from .military_courses import search_courses
from .skill_picker import SKILL_FAMILIES, automatic_skills, search_skills
from .recommendations import recommend
from .insights import insights
from .education_directory import search_directory
from .rebuild_progress import read_status


ASSETS = {
    "/": ("index.html", "text/html"),
    "/app.js": ("app.js", "text/javascript"),
    "/styles.css": ("styles.css", "text/css"),
    "/directory": ("directory.html", "text/html"),
    "/directory.js": ("directory.js", "text/javascript"),
    "/fonts/PublicSans-Regular.woff2": ("fonts/PublicSans-Regular.woff2", "font/woff2"),
    "/fonts/PublicSans-Bold.woff2": ("fonts/PublicSans-Bold.woff2", "font/woff2"),
}


def example(name):
    return json.loads((ROOT / "examples" / name).read_text(encoding="utf-8"))


DATABASE_BUSY = "The career database is busy, possibly while it is being rebuilt."


class AppHandler(BaseHTTPRequestHandler):
    def send_content(self, status, content, media_type):
        self.send_response(status)
        self.send_header("Content-Type", media_type + "; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(content)

    def send_json(self, value, status=200):
        self.send_content(status, json.dumps(value, allow_nan=False).encode(), "application/json")

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path in ASSETS:
            filename, media_type = ASSETS[url.path]
            self.send_content(200, (ROOT / "app" / filename).read_bytes(), media_type)
            return
        if url.path == "/api/status":
            # Answered without opening the database, which a rebuild may hold locked.
            self.send_json(read_status(self.server.database))
            return
        query = {key: values[0] for key, values in parse_qs(url.query).items()}
        try:
            with catalog.connect(self.server.database) as db:
                # Saved profiles may reference a job code since merged as redundant.
                for key in ("id", "mos"):
                    if query.get(key) and url.path.startswith(("/api/military/profile", "/api/skills")):
                        query[key] = military.resolve_code_id(db, query[key])
                self.send_json(self.lookup(db, url.path, query))
        except KeyError:
            self.send_json({"error": "Page not found."}, 404)
        except ValueError as error:
            self.send_json({"error": str(error)}, 400)
        except sqlite3.OperationalError:
            self.send_json({"error": DATABASE_BUSY}, 503)

    def lookup(self, db, path, query):
        if path == "/api/demo-profiles":
            return example("demo_profiles.json")
        if path == "/api/directory":
            return search_directory(self.server.database, query)
        if path == "/api/setup":
            sample = example("matching_profile.json")
            posting_profile = example("listing_profile.json")
            for profile in (sample, posting_profile):
                profile["selections"] = list(normalize_profile(db, profile).values())
            return {
                "categories": catalog.list_categories(db),
                "groups": GROUPS,
                "skill_families": SKILL_FAMILIES,
                "anchors": catalog.records(db.execute(
                    "SELECT f.feature_id, a.value, a.description FROM scale_anchors a "
                    "JOIN features f USING(element_id) WHERE a.scale_id='LV' "
                    "ORDER BY f.feature_id, a.value"
                )),
                "degrees": list(DEGREES),
                "branches": [row[0] for row in db.execute(
                    "SELECT DISTINCT branch FROM military_codes ORDER BY branch"
                )],
                "sample": sample,
                "posting_profile": posting_profile,
                "posting": example("job_listing.json"),
            }
        offset = int(query.get("offset", "0"))
        search = query.get("q", "")[:150]
        if path == "/api/options":
            return catalog.search_options(db, query.get("category"), search, 25, offset)
        if path == "/api/skills/automatic":
            return automatic_skills(db, query.get("mos"), query.get("grade"), query.get("role"),
                                    query.get("responsibility"))
        if path == "/api/skills":
            return search_skills(db, search, query.get("family", "all"),
                                 code_id=query.get("mos"), grade=query.get("grade"),
                                 role=query.get("role"), selected=query.get("selected", "").split(","),
                                 offset=offset, suggest=query.get("suggest") == "1",
                                 exclude=query.get("exclude", "").split(","),
                                 strict_family=query.get("strict_family") == "1",
                                 responsibility=query.get("responsibility"))
        if path == "/api/courses":
            return search_courses(db, search, query.get("branch"), offset)
        if path == "/api/jobs":
            jobs = catalog.search_jobs(db, search, 26, offset)
            return {"options": jobs[:25], "has_more": len(jobs) > 25}
        if path == "/api/military":
            return military.search_codes(
                db, branch=query.get("branch"), query=search, limit=25, offset=offset
            )
        if path == "/api/military/titles":
            return military.search_titles(db, branch=query.get("branch"), query=search, offset=offset)
        if path == "/api/military/profile":
            code_id = query.get("id")
            grade = query.get("grade")
            responsibility = query.get("responsibility")
            result = military.profile(db, code_id, grade, responsibility)
            if result is None:
                raise ValueError("Choose a military occupation from the search results.")
            duties = [
                {"id": item["description_id"], "label": item["scope_label"] or item["title"]}
                for item in result["descriptions"] if item["scope"] == "duty"
            ]
            candidates = result["skill_candidates"]
            if query.get("duty"):
                if query["duty"] not in {duty["id"] for duty in duties}:
                    raise ValueError("Choose a duty from this occupation.")
                candidates += military.skill_candidates(
                    db, code_id, grade, [query["duty"]], responsibility
                )
            titles = [{"id": "mos", "label": result["occupation"]["title"]}]
            labels = {titles[0]["label"].casefold()}
            for item in result["descriptions"]:
                # Skill levels are chosen through responsibility, not as titles.
                if item["scope"] not in ("occupation", "duty"):
                    continue
                label = item["title"]
                if label.casefold() not in labels:
                    titles.append({"id": item["description_id"], "label": label})
                    labels.add(label.casefold())
            role = query.get("role")
            if role and role != "mos":
                if not db.execute(
                    "SELECT 1 FROM military_code_descriptions cd JOIN military_descriptions d USING(description_id) "
                    "WHERE cd.military_code_id=? AND d.description_id=? AND d.scope<>'additional_qualification'",
                    (code_id, role)
                ).fetchone():
                    raise ValueError("Choose a job title for this occupation.")
                candidates = military.skill_candidates(db, code_id, grade, [role], responsibility)
            return {
                "occupation": result["occupation"],
                "has_description": bool(result["descriptions"]),
                "candidates": candidates,
                "duties": duties,
                "titles": titles,
                "skill_levels": result["skill_levels"],
                "role_skills": military.role_skill_candidates(db, code_id, grade, role, responsibility),
            }
        raise KeyError(path)

    def do_POST(self):
        if self.path not in ("/api/discover", "/api/compare", "/api/posting", "/api/job-skills", "/api/recommendations", "/api/insights"):
            self.send_json({"error": "Page not found."}, 404)
            return
        try:
            if self.headers.get_content_type() != "application/json":
                raise ValueError("Expected JSON input.")
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 256_000:
                raise ValueError("Request is empty or too large.")
            body = json.loads(self.rfile.read(size))
            if not isinstance(body, dict):
                raise ValueError("Expected a JSON object.")
            with catalog.connect(self.server.database) as db:
                matcher = CareerMatcher(db, body.get("profile", {}))
                if self.path == "/api/recommendations":
                    result = recommend(matcher, body.get("zip_code"), body.get("soc_code"),
                                       body.get("listing"), body.get("focus_label"))
                elif self.path == "/api/job-skills":
                    result = {"options": matcher.missing_job_skills(body.get("soc_code"))}
                elif self.path == "/api/insights":
                    result = insights(matcher)
                elif self.path == "/api/discover":
                    result = matcher.rank(12, body.get("offset", 0))
                elif self.path == "/api/compare":
                    targets = body.get("targets")
                    if not isinstance(targets, list) or not 1 <= len(targets) <= 4:
                        raise ValueError("Choose one to four careers to compare.")
                    result = [matcher.compare(soc) for soc in targets]
                else:
                    result = matcher.compare_listing(body.get("listing"))
            self.send_json(result)
        except (ValueError, TypeError, AttributeError, OverflowError) as error:
            self.send_json({"error": str(error)}, 400)
        except sqlite3.OperationalError:
            self.send_json({"error": DATABASE_BUSY}, 503)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--open", action="store_true", help="Open the app in your default browser")
    parser.add_argument("--database", type=Path, default=DEFAULT_DATABASE)
    args = parser.parse_args()
    if not args.database.is_file():
        parser.error("Catalog database missing. Run python -m src.build_catalog first.")
    with ThreadingHTTPServer(("127.0.0.1", args.port), AppHandler) as server:
        server.database = args.database
        print(f"Military Career Match is available at http://127.0.0.1:{server.server_port}/", flush=True)
        if args.open:
            webbrowser.open(f"http://127.0.0.1:{server.server_port}/")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
