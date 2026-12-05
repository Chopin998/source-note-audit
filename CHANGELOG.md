# Changelog

## Unreleased

- Added opt-in `--report-unused` to report manifest sources never cited in the scanned notes.
- Suppressed unused-source findings when a note is unreadable, with CLI regression tests for both cases.

## 0.1.0

- Added an offline CLI for validating Markdown references, source records, duplicate keys, and publication dates.
- Added reproducible date cutoffs and sorted JSON reports with relative note paths and physical line numbers.
- Added synthetic examples, nine automated tests, and a read-only CI workflow.
