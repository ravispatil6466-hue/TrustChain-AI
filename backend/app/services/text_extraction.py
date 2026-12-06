"""Turns an uploaded file into per-page text plus label/value "units" with provenance refs."""
import csv
import io
import json
import re
from dataclasses import dataclass, field


class UnreadableDocument(Exception):
    pass


class UnsupportedDocument(Exception):
    pass


@dataclass
class Unit:
    ref: str  # provenance, e.g. "page 2, line 5"
    label: str
    value: str
    structured: bool = False  # True for CSV/JSON (explicit field names)


@dataclass
class ParsedDocument:
    pages: list[str]
    units: list[Unit]
    metadata: dict = field(default_factory=dict)

    @property
    def page_count(self) -> int:
        return len(self.pages)


LINE_RE = re.compile(r"^\s*([^:：\n]{1,60}?)\s*[:：]\s*(\S.*?)\s*$")
MAX_UNITS = 5000


def _decode(content: bytes) -> str:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as e:
        raise UnreadableDocument("File is not valid UTF-8 text") from e
    if not text.strip():
        raise UnreadableDocument("File is empty")
    return text


def _line_units(text: str, prefix: str) -> list[Unit]:
    out = []
    for n, line in enumerate(text.splitlines(), start=1):
        m = LINE_RE.match(line)
        if m:
            out.append(Unit(ref=f"{prefix}line {n}", label=m.group(1), value=m.group(2)))
    return out


def _parse_txt(content: bytes) -> ParsedDocument:
    text = _decode(content)
    return ParsedDocument([text], _line_units(text, ""), {"lines": len(text.splitlines())})


def _parse_pdf(content: bytes) -> ParsedDocument:
    from pypdf import PdfReader

    try:
        reader = PdfReader(io.BytesIO(content))
        if reader.is_encrypted:
            raise UnreadableDocument("PDF is encrypted")
        pages = [(p.extract_text() or "") for p in reader.pages]
        wanted = {"title", "author", "creator", "producer", "creationdate"}
        meta = {k.lstrip("/").lower(): str(v) for k, v in (reader.metadata or {}).items()
                if k.lstrip("/").lower() in wanted}
    except UnreadableDocument:
        raise
    except Exception as e:  # pypdf raises many error types for corrupt files
        raise UnreadableDocument(f"PDF could not be read: {type(e).__name__}") from e
    if not pages:
        raise UnreadableDocument("PDF has no pages")
    if sum(len(p.strip()) for p in pages) < 20:
        raise UnsupportedDocument("PDF has no extractable text (scanned/image-only). OCR is not supported.")
    units: list[Unit] = []
    for i, p in enumerate(pages, start=1):
        units += _line_units(p, f"page {i}, ")
    return ParsedDocument(pages, units, meta)


def _parse_docx(content: bytes) -> ParsedDocument:
    from docx import Document as Docx

    try:
        d = Docx(io.BytesIO(content))
    except Exception as e:
        raise UnreadableDocument(f"DOCX could not be read: {type(e).__name__}") from e
    lines, units = [], []
    for n, p in enumerate(d.paragraphs, start=1):
        lines.append(p.text)
        m = LINE_RE.match(p.text)
        if m:
            units.append(Unit(f"paragraph {n}", m.group(1), m.group(2)))
    for t, table in enumerate(d.tables, start=1):
        for r, row in enumerate(table.rows, start=1):
            cells = [c.text.strip() for c in row.cells]
            lines.append(" | ".join(cells))
            if len(cells) >= 2 and cells[0] and cells[1]:
                units.append(Unit(f"table {t}, row {r}", cells[0].rstrip(":"), cells[1]))
    text = "\n".join(lines)
    if not text.strip():
        raise UnreadableDocument("DOCX contains no text")
    cp = d.core_properties
    meta = {k: str(v) for k, v in {"author": cp.author, "title": cp.title, "created": cp.created}.items() if v}
    return ParsedDocument([text], units, meta)


def _parse_csv(content: bytes) -> ParsedDocument:
    text = _decode(content)
    try:
        reader = csv.DictReader(io.StringIO(text))
        if not reader.fieldnames:
            raise UnreadableDocument("CSV has no header row")
        units, rows = [], 0
        for i, row in enumerate(reader, start=1):
            rows = i
            for k, v in row.items():
                if k and isinstance(v, str) and v.strip() and len(units) < MAX_UNITS:
                    units.append(Unit(f"record {i}", k, v.strip(), structured=True))
    except csv.Error as e:
        raise UnreadableDocument(f"CSV could not be parsed: {e}") from e
    return ParsedDocument([text], units, {"columns": reader.fieldnames, "rows": rows})


def _flatten(node, path: str, keys: list[str], out: list[Unit]) -> None:
    if len(out) >= MAX_UNITS:
        return
    if isinstance(node, dict):
        for k, v in node.items():
            _flatten(v, f"{path}.{k}", keys + [str(k)], out)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            _flatten(v, f"{path}[{i}]", keys, out)
    elif node is not None:
        label = " ".join(keys[-2:]).replace("_", " ").replace("-", " ")
        out.append(Unit(f"json:{path}", label, str(node), structured=True))


def _parse_json(content: bytes) -> ParsedDocument:
    text = _decode(content)
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise UnreadableDocument(f"Invalid JSON: {e.msg} (line {e.lineno})") from e
    units: list[Unit] = []
    _flatten(data, "$", [], units)
    top = list(data.keys())[:20] if isinstance(data, dict) else []
    return ParsedDocument([json.dumps(data, indent=2, ensure_ascii=False)], units, {"top_level_keys": top})


PARSERS = {".txt": _parse_txt, ".pdf": _parse_pdf, ".docx": _parse_docx, ".csv": _parse_csv, ".json": _parse_json}


def parse_document(content: bytes, ext: str) -> ParsedDocument:
    return PARSERS[ext](content)
