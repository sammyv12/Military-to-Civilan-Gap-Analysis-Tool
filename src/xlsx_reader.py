"""Streaming, read-only XLSX extraction using the Python standard library.

Identifiers remain text. Formula cells are rejected rather than trusting stale
cached results. These source datasets contain values, not calculated workbooks.
"""

from contextlib import contextmanager
import posixpath
import re
import xml.etree.ElementTree as ET
from zipfile import ZipFile

NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


def column_index(reference):
    value = 0
    for char in re.match(r"[A-Z]+", reference).group():
        value = value * 26 + ord(char) - 64
    return value - 1


def string_text(element):
    # Exclude phonetic annotations from rich text.
    return "".join(t.text or "" for t in element.iter(NS + "t"))


@contextmanager
def open_workbook(path):
    with ZipFile(path) as archive:
        strings = []
        if "xl/sharedStrings.xml" in archive.namelist():
            with archive.open("xl/sharedStrings.xml") as stream:
                for _, element in ET.iterparse(stream, events=("end",)):
                    if element.tag == NS + "si":
                        strings.append(string_text(element))
                        element.clear()
        relationships = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        targets = {r.get("Id"): r.get("Target") for r in relationships}
        book = ET.fromstring(archive.read("xl/workbook.xml"))
        sheets = []
        for sheet in book.find(NS + "sheets"):
            target = targets[sheet.get(REL + "id")]
            target = target.lstrip("/") if target.startswith("/") else posixpath.normpath("xl/" + target)
            sheets.append((sheet.get("name"), target))
        yield archive, strings, sheets


def iter_rows(archive, strings, sheet_path):
    """Yield (original Excel row number, sparse-position-aware cell values)."""
    with archive.open(sheet_path) as stream:
        root = None
        for event, element in ET.iterparse(stream, events=("start", "end")):
            if root is None:
                root = element
            if event != "end" or element.tag != NS + "row":
                continue
            values = []
            for cell in element.findall(NS + "c"):
                index = column_index(cell.get("r"))
                while len(values) <= index:
                    values.append(None)
                if cell.find(NS + "f") is not None:
                    raise ValueError(f"Formula at {sheet_path}!{cell.get('r')}; export source values first")
                if cell.get("t") == "e":
                    raise ValueError(f"Excel error at {sheet_path}!{cell.get('r')}")
                value = cell.find(NS + "v")
                text = value.text if value is not None else None
                if cell.get("t") == "s" and text is not None:
                    text = strings[int(text)]
                elif cell.get("t") == "inlineStr":
                    text = string_text(cell)
                values[index] = text
            yield int(element.get("r")), values
            element.clear()
            # Release completed rows without retaining the entire worksheet.
            data = root.find(NS + "sheetData")
            if data is not None:
                data.clear()
