"""Check Markdown source references offline, without opening their links."""

import argparse
from dataclasses import asdict, dataclass
from datetime import date, datetime, timezone
import json
import os
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

KEY = r"[A-Za-z0-9][A-Za-z0-9_.-]*"
CITATION = re.compile(r"\[@(" + KEY + r")\]")
FENCE = re.compile(r"^ {0,3}(?P<fence>`{3,}|~{3,})(?P<tail>.*)$")
ISO_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


@dataclass(frozen=True, order=True)
class Issue:
    file: str
    line: int
    code: str
    key: str
    detail: str


def day(value):
    if not isinstance(value, str) or not ISO_DAY.fullmatch(value):
        raise ValueError("expected YYYY-MM-DD")
    return date.fromisoformat(value)


def valid_link(value):
    if not isinstance(value, str) or any(c.isspace() or ord(c) < 32 for c in value):
        return False
    try:
        url = urlsplit(value)
        return (
            url.scheme in {"http", "https"}
            and bool(url.hostname)
            and url.username is None
            and url.password is None
            and not any(c in value for c in "\\<>")
            and (url.port is None or 0 < url.port <= 65535)
        )
    except ValueError:
        return False


def manifest_records(path, cutoff):
    with path.open(encoding="utf-8-sig") as handle:
        records = json.load(handle)
    if not isinstance(records, list):
        raise ValueError("manifest must be a JSON array of source records")

    keys = set()
    issues = []
    for number, record in enumerate(records, 1):
        # Manifest issues have line 0: record numbers are not physical JSON lines.
        def issue(code, detail, key=""):
            issues.append(Issue("@manifest", 0, code, key, f"Record {number}: {detail}"))

        if not isinstance(record, dict):
            issue("invalid_source", "expected a JSON object")
            continue
        key = record.get("key")
        if not isinstance(key, str) or re.fullmatch(KEY, key) is None:
            issue("invalid_key", "expected a source key made of letters, digits, _, . or -")
            continue
        if key in keys:
            issue("duplicate_key", "key is already defined", key)
        keys.add(key)
        if not isinstance(record.get("title"), str) or not record["title"].strip():
            issue("invalid_title", "expected a non-empty source title", key)
        if not valid_link(record.get("url")):
            issue("invalid_url", "expected a complete HTTP(S) URL without credentials", key)
        try:
            if day(record.get("published")) > cutoff:
                issue("future_date", "publication date is later than the audit date", key)
        except ValueError:
            issue("invalid_date", "expected a real YYYY-MM-DD publication date", key)
    return keys, issues


def note_citations(path):
    closed_fence = None
    with path.open(encoding="utf-8-sig") as handle:
        for number, line in enumerate(handle, 1):
            match = FENCE.match(line)
            if closed_fence:
                if match and match["fence"].startswith(closed_fence) and not match["tail"].strip():
                    closed_fence = None
                continue
            if match and (match["fence"][0] != "`" or "`" not in match["tail"]):
                closed_fence = match["fence"]
                continue
            for match in CITATION.finditer(line):
                yield number, match[1]


def note_files(root):
    def fail(error):
        raise error

    for directory, dirs, files in os.walk(root, followlinks=False, onerror=fail):
        base = Path(directory)
        dirs[:] = sorted(name for name in dirs if not (base / name).is_symlink())
        for name in sorted(files):
            target = base / name
            if target.suffix.lower() == ".md" and not target.is_symlink() and target.is_file():
                yield target


def audit(manifest, root, cutoff, *, report_unused=False):
    if not root.is_dir() or root.is_symlink():
        raise ValueError("notes directory must be an existing, non-symlink directory")
    root = root.resolve()
    keys, issues = manifest_records(manifest, cutoff)
    checked = 0
    scan_complete = True
    referenced = set()
    for note in note_files(root):
        checked += 1
        label = note.relative_to(root).as_posix()
        try:
            for line, key in note_citations(note):
                if key not in keys:
                    issues.append(Issue(label, line, "missing_reference", key, "key is not in the manifest"))
                elif report_unused:
                    referenced.add(key)
        except (OSError, UnicodeError):
            scan_complete = False
            issues.append(Issue(label, 0, "unreadable_note", "", "could not read this note as UTF-8"))
    if report_unused and scan_complete:
        issues.extend(
            Issue("@manifest", 0, "unused_source", key, "key is not cited in the scanned notes")
            for key in sorted(keys - referenced)
        )
    return {
        "as_of": cutoff.isoformat(),
        "files_checked": checked,
        "sources_defined": len(keys),
        "issues": [asdict(issue) for issue in sorted(issues)],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True, help="JSON array of source records")
    parser.add_argument("--notes", type=Path, required=True, help="root directory of Markdown notes")
    parser.add_argument("--as-of", type=day, default=datetime.now(timezone.utc).date(), help="audit date (YYYY-MM-DD); defaults to UTC today")
    parser.add_argument(
        "--report-unused", action="store_true",
        help="report sources not cited in the scanned notes if all notes could be read",
    )
    args = parser.parse_args(argv)
    try:
        report = audit(args.manifest, args.notes, args.as_of, report_unused=args.report_unused)
    except (OSError, ValueError) as exc:
        print(f"source-note-audit: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=True, indent=2))
    return int(bool(report["issues"]))


if __name__ == "__main__":
    raise SystemExit(main())
