# Patchscope

Summarize a local unified Git diff into a review-ready Markdown report or machine-readable JSON. Standard library only, Python 3.10+.

```sh
git diff --no-color --no-ext-diff | python patchscope.py
python patchscope.py examples/sample.diff --format json
git diff --cached --no-color --no-ext-diff | python patchscope.py --max-files 20 --max-lines 1000 --max-file-lines 400 --fail-on-warning
```

No repository changes, network requests, or code execution. No external diff commands are invoked by the tool. A changed line is an addition or deletion in a validated hunk; totals exclude header lines and context. Each `diff --git` section is counted once (including renames, copies, binary-only changes, or mode-only changes). Reports paths, statuses, hunk counts, additions, deletions, binary flags, and threshold warnings. Thresholds are optional; equality does not exceed a threshold.

Exit codes: 0 normal result; 1 threshold exceeded with `--fail-on-warning`; 2 malformed/unsupported input or CLI arguments. Reports are written to stdout even when the threshold exit code is 1.

Only standard UTF-8 Git unified diffs (normal a/b path prefixes) are supported. Combined merge diffs, colorized output, custom patch formats and plain unified diffs lacking Git headers are unsupported. Binary content is not analyzed. The tool does not evaluate code correctness, security, or review risk, and cannot replace human review. Rename statuses are taken from the diff, not inferred.

Test the example and test suite:

```sh
python patchscope.py examples/sample.diff
python -m unittest discover -s tests -v
```

MIT license.
