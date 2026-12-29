# Contributing

1. Reproduce the problem with a short, synthetic or appropriately licensed PDF/text example. Include expected logical text, actual extraction, OS, Python and toolkit versions.
2. Run `python -m pip install .` and `python -m unittest discover -s tests -v`.
3. Add a regression test for behavior changes. Keep raw text and normalized output distinct; do not silently guess reading order or remove zero-width non-joiners.
4. Explain the tradeoff. New normalization operations should be opt-in when they could alter meaning.
5. Check documentation and ensure no personal files, secrets or copyrighted document samples are committed.

Roadmap: better page-layout diagnostics and annotated benchmarks; optional licensed Persian OCR integration; improved handling of complex footnotes and multi-column documents. These are plans, not shipped features.
