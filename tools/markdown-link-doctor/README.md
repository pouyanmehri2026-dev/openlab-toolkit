# Markdown Link Doctor

An offline, dependency-free Markdown link checker for repository documentation.

**Python 3.10+**. From the project folder:

```sh
python link_doctor.py path/to/repository
python link_doctor.py path/to/repository --format json
python link_doctor.py examples
```

The example intentionally returns two issues. Exit codes: 0 clean, 1 issues found, 2 invalid root or CLI arguments. No HTTP requests are made. Markdown files are scanned recursively; common dependency and metadata directories, and symlink source files/directories, are skipped. Destination symlinks are resolved before checking containment, so paths escaping the root are reported rather than read. A slash-prefixed link is interpreted relative to the repository root. Anchor checks apply only to Markdown destinations.

Checks Markdown inline links and images, reference definitions and full/collapsed reference uses, percent-encoded paths, approximate GitHub-style ATX/Setext heading slugs including duplicates, and explicit HTML heading/anchor IDs. Ignores fenced, indented, and inline code, external schemes, protocol-relative URLs, and fragments on non-Markdown files. JSON includes file count and individual issue records (file, line, target, kind). Exit 1 is useful as a CI gate.

Limitations: this is a lightweight Markdown recognizer, not a CommonMark renderer. Multiline links, shortcut references, raw HTML hrefs, arbitrary Markdown extensions, and exact renderer-specific heading normalization are not supported. Reference destinations are checked at their definition line, including unused definitions. Assumes the checked tree is not being concurrently modified. It does not repair files.

Tests:

```sh
python -m unittest discover -s tests -v
```

MIT license.
