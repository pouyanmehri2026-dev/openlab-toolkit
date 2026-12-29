"""Conservative Unicode normalization. Never guess the reading order of text."""
from __future__ import annotations
from dataclasses import dataclass, field
import re
import unicodedata as ud
from collections import Counter

ARABIC_TO_PERSIAN = {"\u064a":"\u06cc", "\u0643":"\u06a9"}
DIGIT_SETS = ("0123456789", "٠١٢٣٤٥٦٧٨٩", "۰۱۲۳۴۵۶۷۸۹")
DIRECTION_CONTROLS = frozenset("\u061c\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069")
FORMAT_MARKS = frozenset("\u200b\u200c\u200d\u2060\ufeff")
ARABIC_DIACRITICS = frozenset(chr(i) for i in range(0x064B,0x0660)) | {"\u0670"}

@dataclass(frozen=True)
class Options:
    persian_letters: bool = True
    digits: str = "keep"
    remove_diacritics: bool = False
    remove_bidi_controls: bool = False
    remove_tatweel: bool = False
    expand_presentation_forms: bool = True
    trim_trailing_spaces: bool = False
    def __post_init__(self):
        if self.digits not in ("keep", "ascii", "persian", "arabic"):
            raise ValueError("digits must be keep, ascii, persian or arabic")

@dataclass(frozen=True)
class Audit:
    characters: int
    persian_arabic_letters: int
    latin_letters: int
    digits_by_script: dict[str, int]
    arabic_variants: dict[str, int]
    presentation_forms: int
    bidi_controls: dict[str, int]
    zero_width_marks: dict[str, int]
    replacement_characters: int
    private_use: int
    warnings: tuple[str, ...] = field(default_factory=tuple)

@dataclass(frozen=True)
class TextResult:
    text: str
    changes: dict[str, int]
    before: Audit
    after: Audit

def _presentation(c: str) -> bool:
    return c != "\ufeff" and (0xFB50 <= ord(c) <= 0xFDFF or 0xFE70 <= ord(c) <= 0xFEFF)

def audit(text: str) -> Audit:
    """Count potential extraction issues without modifying anything."""
    cnt = Counter(text)
    arabic = sum(n for c,n in cnt.items() if ud.category(c).startswith("L") and ud.name(c,"").startswith("ARABIC"))
    latin = sum(n for c,n in cnt.items() if ud.category(c).startswith("L") and ud.name(c,"").startswith("LATIN"))
    digits = {name:sum(cnt[c] for c in alphabet) for name,alphabet in zip(("ascii","arabic","persian"),DIGIT_SETS)}
    variants = {c:cnt[c] for c in ARABIC_TO_PERSIAN if cnt[c]}
    present = sum(n for c,n in cnt.items() if _presentation(c))
    bidi = {f"U+{ord(c):04X}":cnt[c] for c in sorted(DIRECTION_CONTROLS) if cnt[c]}
    marks = {f"U+{ord(c):04X}":cnt[c] for c in sorted(FORMAT_MARKS) if cnt[c]}
    pua = sum(n for c,n in cnt.items() if ud.category(c)=="Co")
    warnings = []
    if not text.strip(): warnings.append("empty_text")
    if variants: warnings.append("arabic_letter_variants")
    if present: warnings.append("arabic_presentation_forms")
    if len([v for v in digits.values() if v])>1: warnings.append("mixed_digit_scripts")
    if bidi: warnings.append("direction_controls_present")
    if cnt["\ufffd"]: warnings.append("replacement_characters")
    if pua: warnings.append("private_use_glyphs")
    return Audit(len(text), arabic, latin, digits, variants, present, bidi, marks, cnt["\ufffd"], pua, tuple(warnings))

def normalize(text: str, options: Options | None = None) -> TextResult:
    """Normalize encoded characters while preserving logical order and ZWNJ."""
    opt = options or Options()
    before = audit(text)
    changes: Counter[str] = Counter()
    chars = []
    digit_target = {"ascii":DIGIT_SETS[0], "arabic":DIGIT_SETS[1], "persian":DIGIT_SETS[2]}.get(opt.digits)
    digit_map = {c:digit_target[i] for s in DIGIT_SETS for i,c in enumerate(s)} if digit_target else {}
    for c in text:
        if opt.remove_bidi_controls and c in DIRECTION_CONTROLS:
            changes["bidi_controls_removed"] += 1
            continue
        if opt.remove_tatweel and c == "\u0640":
            changes["tatweel_removed"] += 1
            continue
        if opt.expand_presentation_forms and _presentation(c):
            v = ud.normalize("NFKC",c)
            if v!=c: changes["presentation_forms_expanded"]+=1
        else: v = c
        for x in v:
            if opt.remove_diacritics and x in ARABIC_DIACRITICS:
                changes["diacritics_removed"]+=1
                continue
            y=ARABIC_TO_PERSIAN.get(x,x) if opt.persian_letters else x
            if y!=x: changes["persian_letters_normalized"]+=1
            z=digit_map.get(y,y)
            if z!=y: changes["digits_normalized"]+=1
            chars.append(z)
    joined="".join(chars)
    nfc=ud.normalize("NFC",joined)
    if nfc!=joined: changes["nfc_pass"]+=1
    if opt.trim_trailing_spaces:
        old=nfc
        nfc=re.sub(r"[ \t]+(?=\r?\n|\Z)", "", nfc)
        if nfc!=old: changes["trailing_spaces_removed"]+=len(old)-len(nfc)
    return TextResult(nfc,dict(changes),before,audit(nfc))
