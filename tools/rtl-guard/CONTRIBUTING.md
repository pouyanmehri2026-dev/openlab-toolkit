# Contributing

Run the standard-library tests:

    python -m unittest discover -s tests -v

Please describe a reproducible case and expected behavior. Escape special Unicode
characters in source and test fixtures rather than inserting invisible controls.
Do not add network requests or automatic source rewriting. Keep changes small,
document known limitations, and add tests for legitimate RTL text.
