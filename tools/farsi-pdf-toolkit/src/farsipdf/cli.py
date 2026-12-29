"""Command line interface. All processing is local."""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path
from dataclasses import asdict
from .text import Options, audit, normalize
from .document import extract_pdf, ExtractionError
from .evaluate import compare

def _range(value: str) -> list[int]:
    out=[]
    try:
        for part in value.split(","):
            start,sep,end=part.partition("-")
            a=int(start); b=int(end) if sep else a
            if a<1 or b<a or b-a>500: raise ValueError
            out.extend(range(a,b+1))
        if len(out)>500: raise ValueError
    except ValueError as e: raise argparse.ArgumentTypeError("Use 1,3-5; up to 500 positive pages") from e
    return out

def _opts(parser):
    parser.add_argument("--digits", choices=["keep","ascii","persian","arabic"],default="keep")
    parser.add_argument("--keep-arabic-letters",action="store_true")
    parser.add_argument("--remove-diacritics",action="store_true")
    parser.add_argument("--remove-bidi-controls",action="store_true")
    parser.add_argument("--remove-tatweel",action="store_true")
    parser.add_argument("--trim-trailing-spaces",action="store_true")
def _options(a):
    return Options(persian_letters=not a.keep_arabic_letters,digits=a.digits,remove_diacritics=a.remove_diacritics,
                   remove_bidi_controls=a.remove_bidi_controls, remove_tatweel=a.remove_tatweel,
                   trim_trailing_spaces=a.trim_trailing_spaces)
def _read(path):
    if path=="-": return sys.stdin.read()
    return Path(path).read_text(encoding="utf-8")
def _write(text,path,force=False):
    if path=="-":
        sys.stdout.write(text + ("" if text.endswith("\n") else "\n"))
    else:
        with Path(path).open("w" if force else "x",encoding="utf-8",newline="\n") as f: f.write(text)
def main(argv=None):
    parser=argparse.ArgumentParser(prog="farsipdf",description="Offline Persian PDF and Unicode text toolkit")
    parser.add_argument("--version",action="version",version="farsipdf 0.1.0")
    sub=parser.add_subparsers(dest="command",required=True)
    for name in ("normalize","audit","extract","compare"):
        p=sub.add_parser(name)
        p.add_argument("input",help="PDF or UTF-8 input; - for stdin in text commands")
        p.add_argument("-o","--output",default="-")
        p.add_argument("--force",action="store_true",help="Allow overwriting an existing output file")
        if name in ("normalize","extract"): _opts(p)
        if name=="normalize": p.add_argument("--report",action="store_true",help="JSON text, audit and changes")
        if name=="extract":
            p.add_argument("--pages",type=_range)
            p.add_argument("--format",choices=["text","json","html"],default="text")
            p.add_argument("--backend",choices=["pypdf","poppler"],default="pypdf")
            p.add_argument("--cross-check",action="store_true",help="Compare extraction against the other backend")
        if name=="compare":
            p.add_argument("candidate")
            p.add_argument("--normalize",action="store_true")
    a=parser.parse_args(argv)
    try:
        if a.output!="-" and any(x!="-" and Path(x).resolve()==Path(a.output).resolve() for x in [a.input,getattr(a,"candidate","-")]):
            raise ValueError("Output must not overwrite an input file")
        if a.command=="extract":
            d=extract_pdf(a.input,options=_options(a),pages=a.pages,backend=a.backend,cross_check=a.cross_check)
            output={"text":lambda:d.text,"html":d.html,"json":d.json}[a.format]()
            for page in d.pages:
                if page.warnings: print(f"Page {page.number}: "+", ".join(page.warnings),file=sys.stderr)
        elif a.command=="audit": output=json.dumps(asdict(audit(_read(a.input))),ensure_ascii=False,indent=2)
        elif a.command=="normalize":
            r=normalize(_read(a.input),_options(a))
            output=json.dumps(asdict(r),ensure_ascii=False,indent=2) if a.report else r.text
        else: output=json.dumps(compare(_read(a.input),_read(a.candidate),normalize_first=a.normalize),indent=2)
        _write(output,a.output,a.force)
        return 0
    except (OSError,ValueError,ExtractionError) as e:
        print(f"farsipdf: {e}",file=sys.stderr)
        return 2
if __name__=="__main__":
    raise SystemExit(main())
