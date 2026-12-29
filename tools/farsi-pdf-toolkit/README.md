# FarsiPDF Toolkit

**Privacy-first Persian document extraction and Unicode quality diagnostics.**

Persian text in PDFs often contains inconsistent Arabic/Persian Unicode letters, mixed digit systems, presentation-form glyphs, broken text extraction and invisible direction controls. FarsiPDF provides a Python API and CLI to make these issues visible, normalize them conservatively, export page-aware text or readable HTML, and measure results against a human transcription.

**Status:** New alpha release (0.1.0). This project is not yet a widely adopted dependency. Contributions, bug reports and reproducible public samples are welcome.

## What it does

- Extract selected pages from text-based PDFs with pypdf; optionally use the independently implemented Poppler `pdftotext` backend and cross-check them. Disagreement is evidence to inspect, not proof either backend is right.
- Preserve the original extracted text alongside normalized text in JSON.
- Convert Arabic yeh/kaf to Persian equivalents; optionally standardize Persian, Arabic or ASCII digits.
- Expand Arabic presentation forms without applying blanket compatibility normalization to unrelated characters.
- Preserve zero-width non-joiners, punctuation, and logical text order by default.
- Identify directional controls, mixed digits, private-use glyphs, replacement characters and pages with little/no extractable text.
- Export UTF-8 plain text, structured JSON with page numbers and quality warnings, or a standalone RTL-aware HTML report.
- Compare extraction output against a human reference using character and word error rates.
- No AI API, telemetry, upload, or internet dependency during processing.

## Quick start

Python 3.10+.

```bash
python -m pip install .
farsipdf extract document.pdf --pages 1-3 --format json -o extracted.json
farsipdf extract document.pdf --format html -o report.html
# Optional, if Poppler pdftotext is installed:
farsipdf extract document.pdf --backend poppler --cross-check --format json -o crosscheck.json
farsipdf normalize examples/mixed.txt --digits persian -o cleaned.txt
farsipdf audit examples/mixed.txt
farsipdf compare reference.txt candidate.txt --normalize
```

Files are never overwritten unless `--force` is explicitly supplied. Even then, an input file cannot be used as its own output.

### Python API

```python
from farsipdf import normalize, Options, extract_pdf, compare

result = normalize("كتاب و يار 23", Options(digits="persian"))
assert result.text == "کتاب و یار ۲۳"
print(result.changes)
report = extract_pdf("document.pdf", pages=[1, 2])
print(report.pages[0].warnings)
print(compare("کتاب", "كتاب", normalize_first=True))
```

## Limitations and security

PDF visual order and logical text order are distinct; a missing or defective embedded character map may make exact reconstruction impossible. This toolkit **never blindly reverses Persian text**, does not reconstruct missing content or provide guaranteed layout restoration, and flags near-empty pages for potential OCR. OCR itself is not included in 0.1.0. Use a trusted Persian OCR engine separately if needed, and compare it with human-verified reference text. The tool does not guarantee each direction control is malicious; removal is opt-in. Diacritic removal and digit conversion may be inappropriate for quotations or Arabic-language passages. Use `--keep-arabic-letters` for faithful Arabic extraction. Do not treat audits as correctness certificates.

Untrusted PDFs can exhaust resources or exploit parser bugs. File-size/page limits reduce common accidental overload but are not a complete sandbox; process hostile documents in an isolated environment with CPU/memory/time limits. Keep dependencies patched. No private documents belong in public bug reports; use a minimal synthetic example or consented and appropriately licensed sample.

## Test

```bash
python -m unittest discover -s tests -v
```

CI is configured to exercise Python 3.10/3.12 on Linux and Windows. See `CONTRIBUTING.md` for reproducible examples and scope. No claims of external adoption or independent validation are made. Install Poppler separately to run the optional cross-backend integration test.

## فارسی

فارسی‌پی‌دی‌اف ابزاری محلی برای استخراج متن PDF، اصلاح نویسه‌های «ي/ك» به «ی/ک»، یکسان‌سازی اختیاری ارقام، تشخیص مشکلات یونی‌کد و تولید خروجی HTML/JSON است. متن اصلی استخراج‌شده در JSON باقی می‌ماند و اطلاعاتی به اینترنت ارسال نمی‌شود. نسخهٔ اولیه به صورت خودکار ترتیب متن را حدس نمی‌زند و OCR ندارد؛ نتیجه را با متن اصلی بررسی کنید.

## License

MIT for this repository. pypdf is a separate dependency under its own license; no font binaries or third-party PDF samples are distributed here.
