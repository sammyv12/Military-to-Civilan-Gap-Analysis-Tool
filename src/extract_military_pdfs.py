"""Cache public PDF text for an offline, dependency-free military rebuild.

Run with a Python interpreter containing pypdf. This is read-only PDF extraction.
"""

import hashlib
import json
from pathlib import Path

from .fetch_military_sources import SOURCE_DIR


def extract(directory=SOURCE_DIR):
    from pypdf import PdfReader
    for name in ('air_force_enlisted_directory_2026.pdf','air_force_officer_directory_2026.pdf'):
        path=Path(directory)/name
        destination=path.with_name(path.name+'.pages.json')
        pages=[page.extract_text() for page in PdfReader(path).pages]
        destination.write_text(json.dumps(pages),encoding='utf-8')
        metadata={'source_pdf_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
                  'extracted_text_sha256':hashlib.sha256(destination.read_bytes()).hexdigest(),
                  'pages':len(pages),'method':'pypdf text extraction'}
        destination.with_name(destination.name+'.extraction.json').write_text(json.dumps(metadata,indent=2)+'\n',encoding='utf-8')
        print(f'{name}: {len(pages)} pages',flush=True)


if __name__=='__main__':extract()
