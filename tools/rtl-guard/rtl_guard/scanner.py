"""Pure text scanner. No file reads, output, or rewriting in this module."""
from dataclasses import dataclass
import re
import unicodedata
from typing import List, Optional

# The Unicode Bidi_Control property (12 scalar values).
BIDI_CONTROLS = frozenset(chr(n) for n in (
    0x061C, 0x200E, 0x200F,
    0x202A, 0x202B, 0x202C, 0x202D, 0x202E,
    0x2066, 0x2067, 0x2068, 0x2069,
))

# Deliberately small, auditable lookalike table, not a UTS #39 skeleton table.
# All keys are non-ASCII; entries are escaped for readable source review.
LOOKALIKES = {
    "\u0391":"A", "\u0392":"B", "\u0395":"E", "\u0396":"Z",
    "\u0397":"H", "\u0399":"I", "\u039A":"K", "\u039C":"M",
    "\u039D":"N", "\u039F":"O", "\u03A1":"P", "\u03A4":"T",
    "\u03A5":"Y", "\u03A7":"X", "\u03B9":"i", "\u03BF":"o",
    "\u03C1":"p", "\u03BD":"v",
    "\u0410":"A", "\u0412":"B", "\u0421":"C", "\u0415":"E",
    "\u041D":"H", "\u0406":"I", "\u0408":"J", "\u041A":"K",
    "\u041C":"M", "\u041E":"O", "\u0420":"P", "\u0405":"S",
    "\u0422":"T", "\u0425":"X", "\u0423":"Y",
    "\u0430":"a", "\u0441":"c", "\u0435":"e", "\u0456":"i",
    "\u0458":"j", "\u043E":"o", "\u0440":"p", "\u0455":"s",
    "\u0445":"x", "\u0443":"y",
}

WORD = re.compile(r"[^\W\d]\w*", re.UNICODE)
ASCII_LETTER = re.compile(r"[A-Za-z]")
LINES = re.compile(r"\r\n|\r|\n")


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    column: int
    rule: str
    codepoint: str
    name: str
    resembles: Optional[str] = None


def _finding(path: str, line: int, column: int, rule: str, ch: str,
             resembles: Optional[str] = None) -> Finding:
    return Finding(path, line, column, rule, f"U+{ord(ch):04X}",
                   unicodedata.name(ch, "UNNAMED"), resembles)


def scan_text(text: str, path: str = "<text>",
              mixed_script: bool = True) -> List[Finding]:
    """Return one-based code-point locations; CRLF, LF and CR are newlines."""
    findings = []
    for line_no, line in enumerate(LINES.split(text), 1):
        for index, ch in enumerate(line):
            if ch in BIDI_CONTROLS:
                findings.append(_finding(path, line_no, index + 1, "RG001", ch))
        if mixed_script:
            for word in WORD.finditer(line):
                token = word.group()
                if not ASCII_LETTER.search(token):
                    continue
                for index, ch in enumerate(token, word.start() + 1):
                    if ch in LOOKALIKES:
                        findings.append(_finding(path, line_no, index, "RG002",
                                                 ch, LOOKALIKES[ch]))
    return sorted(findings, key=lambda item: (item.line, item.column, item.rule))
