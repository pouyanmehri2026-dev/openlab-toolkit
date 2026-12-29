"""Page-aware extraction with transparent quality flags and bounded inputs."""
from __future__ import annotations
from dataclasses import dataclass, asdict
from pathlib import Path
from .text import Audit, Options, normalize
import json
import html
import shutil
import subprocess
from .evaluate import compare

class ExtractionError(Exception):
    """The input could not be extracted safely or meaningfully."""

@dataclass(frozen=True)
class Page:
    number: int
    raw_text: str
    text: str
    audit: Audit
    changes: dict[str,int]
    warnings: tuple[str,...]
    secondary: dict | None = None

@dataclass(frozen=True)
class Document:
    pages: tuple[Page, ...]
    page_count: int
    backend: str = "pypdf"
    @property
    def text(self) -> str:
        return "\n\n".join(p.text for p in self.pages)
    def json(self) -> str:
        return json.dumps(asdict(self),ensure_ascii=False,indent=2)
    def html(self) -> str:
        blocks=[]
        for p in self.pages:
            safe=html.escape(p.text)
            note=html.escape(", ".join(p.warnings))
            blocks.append(f'<section class="page"><h2>Page {p.number}</h2><p class="note">{note}</p><pre dir="auto">{safe}</pre></section>')
        return ('<!doctype html><html lang="fa"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
                '<title>FarsiPDF extraction</title><style>body{background:#f5f6fb;color:#17233c;font-family:Tahoma,Arial,sans-serif;max-width:850px;margin:2rem auto;padding:0 1rem}'
                'h1{font-size:1.75rem}.page{background:white;border:1px solid #dfe4ee;border-radius:12px;padding:1.4rem;margin:1rem 0}'
                'pre{white-space:pre-wrap;overflow-wrap:anywhere;line-height:2;font:1rem Tahoma,Arial,sans-serif;unicode-bidi:plaintext}.note{font-size:.85rem;color:#986a11}'
                '@media print{body{background:white}.page{break-inside:avoid;box-shadow:none}}</style>'
                '<h1>متن استخراج‌شده | Extracted text</h1><p>Logical text, not an exact reproduction of the PDF layout. Review extraction warnings.</p>'
                +''.join(blocks)+'</html>')

def extract_pdf(path: str | Path, *, options: Options | None = None,
                pages: list[int] | None = None, max_bytes: int = 100*1024*1024,
                max_pages: int = 500, password: str | None = None,
                backend: str = 'pypdf', cross_check: bool = False) -> Document:
    """Extract selected 1-indexed pages without network access or OCR guesses."""
    from pypdf import PdfReader
    if backend not in ("pypdf","poppler"): raise ValueError("Invalid backend")
    if password is not None and (backend=="poppler" or cross_check):
        raise ExtractionError("Password-protected PDF extraction supports pypdf only")
    poppler=shutil.which("pdftotext") if backend=="poppler" or cross_check else None
    if (backend=="poppler" or cross_check) and not poppler:
        raise ExtractionError("Poppler pdftotext is required for this option")
    file=Path(path)
    if max_bytes<1 or max_pages<1: raise ValueError("limits must be positive")
    try:
        if not file.is_file(): raise ExtractionError("PDF file not found")
        if file.stat().st_size>max_bytes: raise ExtractionError("PDF exceeds configured size limit")
        with file.open("rb") as f:
            reader=PdfReader(f,strict=False)
            if reader.is_encrypted:
                if password is None or not reader.decrypt(password):
                    raise ExtractionError("Encrypted PDF: supply the correct password via the API")
            total=len(reader.pages)
            selected=list(range(1,total+1)) if pages is None else list(dict.fromkeys(pages))
            if len(selected)>max_pages: raise ExtractionError("Page selection exceeds configured page limit")
            if not selected or any(not isinstance(n,int) or isinstance(n,bool) or n<1 or n>total for n in selected):
                raise ExtractionError("Page numbers must be within the PDF (1-indexed)")
            def get_text(which, n):
                if which=="pypdf": return reader.pages[n-1].extract_text() or ""
                proc=subprocess.run([poppler,"-f",str(n),"-l",str(n),"-enc","UTF-8","-nopgbrk",str(file.resolve()),"-"],
                                    capture_output=True, timeout=30, check=False)
                if proc.returncode: raise ExtractionError(f"Poppler extraction failed on page {n}")
                return proc.stdout.decode("utf-8",errors="replace")
            result=[]
            for n in selected:
                raw=get_text(backend,n)
                norm=normalize(raw,options)
                warnings=list(dict.fromkeys(norm.before.warnings+norm.after.warnings))
                secondary=None
                if cross_check:
                    other="poppler" if backend=="pypdf" else "pypdf"
                    alternate=normalize(get_text(other,n),options)
                    # Compare candidates without counting line wrapping or directional metadata as content errors.
                    from .text import DIRECTION_CONTROLS
                    def canonical(value):
                        return " ".join("".join(c for c in value if c not in DIRECTION_CONTROLS).split())
                    a,b=canonical(norm.text),canonical(alternate.text)
                    secondary={"backend":other,"text":alternate.text,"agreement":a==b}
                    if a!=b:
                        warnings.append("extraction_backends_disagree")
                        try: secondary["comparison"]=compare(a,b)
                        except ValueError: secondary["comparison"]=None
                if len(raw.strip())<10:
                    warnings.append("little_or_no_text_check_for_scan")
                result.append(Page(n,raw,norm.text,norm.after,norm.changes,tuple(warnings),secondary))
            return Document(tuple(result),total,backend)
    except ExtractionError: raise
    except Exception as e:
        raise ExtractionError(f"Unable to extract PDF: {type(e).__name__}") from e
