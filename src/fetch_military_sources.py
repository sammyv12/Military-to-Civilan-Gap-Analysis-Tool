"""Download reproducible, public-only military source snapshots (no credentials)."""

from datetime import datetime, timezone
import argparse
import hashlib
import json
from pathlib import Path
import urllib.request
from urllib.parse import urljoin, urlparse
from html.parser import HTMLParser
from concurrent.futures import ThreadPoolExecutor

ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIR = ROOT / "sources" / "military"
SOURCES = {
    "navy_designators_oct26.xlsx": "https://www.mynavyhr.navy.mil/Portals/55/Reference/NOOCS/Vol1/EXCEL%20Spreadsheet%20for%20Designators_Oct.xlsx?ver=ym_wYAH7o7L_28H5RoNbYA%3d%3d",
    "navy_nobc_oct26.xlsx": "https://www.mynavyhr.navy.mil/Portals/55/Reference/NOOCS/Vol1/EXCEL%20Spreadsheet%20for%20NOBCs_Oct.xlsx?ver=heOfL3x8sajDUu0YVI2VPQ%3d%3d",
    "navy_aqd_oct26.xlsx": "https://www.mynavyhr.navy.mil/Portals/55/Reference/NOOCS/Vol1/EXCEL%20Spreadsheet%20for%20AQDs_Oct%20_26.xlsx?ver=fi9Rrl7Hy25ZI8jR2ZAFQw%3d%3d",
    "military_crosswalk.zip": "https://www.onetcenter.org/dl_files/2019/military_crosswalk.zip",
    "cool_supplemental_data.xlsx": "https://www.onetcenter.org/dl_files/2019/cool_supplemental_data.xlsx",
    "citm_supplemental_data.xlsx": "https://www.onetcenter.org/dl_files/2019/citm_supplemental_data.xlsx",
    "army_ksa_crosswalk.xlsx": "https://www.onetcenter.org/dl_files/2010/army_ksa_crosswalk.xlsx",
    "army_enlisted_specifications.pdf": "https://api.army.mil/e2/c/downloads/2025/12/04/20612de5/chapter-10c-enlisted-mos-specifications.pdf",
    "army_warrant_specifications.pdf": "https://api.army.mil/e2/c/downloads/2025/12/04/720183c2/chapter-8b-wo-specifications.pdf",
    "army_officer_specifications.pdf": "https://api.army.mil/e2/c/downloads/2025/12/04/e1190672/chapter-3-officer-branches-and-fas.pdf",
    "army_enlisted_classification.pdf": "https://api.army.mil/e2/c/downloads/2025/12/04/8f9be702/chapter-9-enlisted-classification-system.pdf",
    "marine_mos_manual_fy27.pdf": "https://www.marines.mil/Portals/1/Publications/NAVMC%201200.1M%20%28SECURED%29.pdf?ver=QvLxU3pzxGuEJ9nrIYZD5A%3D%3D",
    "air_force_officer_directory_2026.pdf": "https://tmd.texas.gov/Data/Sites/1/media/tmd-jobs/ang-dsg-vacancy/fy26/quarter-3/air-force-officer-classification-directory-afocd-30-april-2025.pdf",
    "space_force_specialty_crosswalk.xlsx": "https://www.spaceforce.mil/LinkClick.aspx?fileticket=csSHRIrRU8c%3D&portalid=1",
    "navy_neocs_index.html": "https://www.mynavyhr.navy.mil/References/NEOCS-Manual/NEOCS-Vol-I/",
    "navy_noocs_index.html": "https://www.mynavyhr.navy.mil/References/NOOCS-Manual/NOOCS-VOL-1/",
    "coast_guard_enlisted.html": "https://www.gocoastguard.com/careers/enlisted",
    "space_force_careers.html": "https://www.spaceforce.com/careers",
    "air_force_careers.html": "https://www.airforce.com/careers",
    "army_jobs.html": "https://www.goarmy.com/careers-and-jobs/browse-jobs",
    "coast_guard_officer.html": "https://www.gocoastguard.com/careers/officer",
    "navy_careers.html": "https://www.navy.com/careers-benefits/careers",
    "air_force_career_finder.html": "https://www.airforce.com/careers/career-finder",
    "texas_af_directories.html": "https://tmd.texas.gov/texas-ang-dsg-vacancy",
    "air_force_enlisted_directory_2026.pdf": "https://tmd.texas.gov/Data/Sites/1/media/tmd-jobs/ang-dsg-vacancy/fy26/quarter-3/air-force-enlisted-classification-directory-afecd-30-april-2025.pdf",
    "army_enlisted_www.pdf": "https://www.army.mil/e2/c/downloads/2025/12/04/20612de5/chapter-10c-enlisted-mos-specifications.pdf",
    "marine_mos_manual_direct.pdf": "https://www.marines.mil/Portals/1/Publications/NAVMC%201200.1M%20(SECURED).pdf",
    "army_site.js": "https://www.goarmy.com/etc.clientlibs/goarmy/clientlibs/clientlib-site.js",
    "air_force_careers.json": "https://www.airforce.com/bin/api/careers?careersRootPath=/content/airforce/en/careers&limit=1000",
    "army_alljobs.js": "https://www.goarmy.com/etc.clientlibs/goarmy/clientlibs/clientlib-site/resources/js/chunks/alljobs2.js",
}


def fetch(url, filename):
    SOURCE_DIR.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"})
    with urllib.request.urlopen(request, timeout=20) as response:
        payload = response.read()
        final_url = response.url
        content_type = response.headers.get("Content-Type")
    path = SOURCE_DIR / filename
    path.write_bytes(payload)
    info = {"url": url, "final_url": final_url,
            "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
            "sha256": hashlib.sha256(payload).hexdigest(), "bytes": len(payload),
            "content_type": content_type, "public_access": True}
    path.with_name(path.name + ".source.json").write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
    print(f"Fetched {filename}: {len(payload):,} bytes", flush=True)
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("filenames", nargs="*")
    parser.add_argument("--career-pages", action="store_true")
    parser.add_argument("--air-force-catalog", action="store_true")
    args = parser.parse_args()
    def download(filename):
        if (SOURCE_DIR / filename).exists():
            print(f"Using cached public snapshot: {filename}", flush=True)
            return
        try:
            fetch(SOURCES[filename], filename)
        except Exception as error:
            print(f"Unavailable {filename}: {error}", flush=True)
    if args.air_force_catalog:
        index = json.loads((SOURCE_DIR/'air_force_careers.json').read_text(encoding='utf-8'))
        total = index['pagination']['total']
        if not 1 <= total <= 1000:
            raise ValueError('Unexpected public Air Force career count')
        jobs = {f'af_careers_{offset:04d}.json':
                f'https://www.airforce.com/bin/api/careers?careersRootPath=/content/airforce/en/careers&limit=10&offset={offset}'
                for offset in range(0,total,10)}
        SOURCES.update(jobs)
        names = list(jobs)
    elif args.career_pages:
        jobs = {}
        class Links(HTMLParser):
            def handle_starttag(self, tag, attributes):
                attrs = dict(attributes)
                href = attrs.get("href", "")
                if tag != 'a':
                    return
                if ((base == 'https://www.gocoastguard.com' and
                     (href.startswith('/careers/enlisted/') or href.startswith('/careers/officer/')))
                    or (base == 'https://www.spaceforce.com' and
                        (href.startswith('/enlisted-careers/') or href.startswith('/officer-careers/')))
                    or (base == 'https://www.navy.com' and href.startswith('/careers-benefits/careers/') and href.count('/') >= 4)):
                    filename = prefix + '_' + href.rstrip('/').split('/')[-1] + '.html'
                    jobs[filename] = urljoin(base, href)
        for filename, base, prefix in [
            ('coast_guard_enlisted.html','https://www.gocoastguard.com','cg'),
            ('coast_guard_officer.html','https://www.gocoastguard.com','cg_officer'),
            ('space_force_careers.html','https://www.spaceforce.com','sf'),
            ('navy_careers.html','https://www.navy.com','navy')]:
            Links().feed((SOURCE_DIR/filename).read_text(encoding='utf-8'))
        SOURCES.update(jobs)
        names = list(jobs)
    else:
        names = args.filenames or SOURCES
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(download, names))
