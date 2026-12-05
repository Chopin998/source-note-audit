from datetime import date
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from source_note_audit import audit


CUTOFF = date(2026, 12, 5)
REPO = Path(__file__).resolve().parents[1]


class AuditTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.notes = self.root / "notes"
        self.notes.mkdir()
        self.manifest = self.root / "sources.json"

    def source(self, key="paper", **overrides):
        return {
            "key": key, "title": "Fictional article",
            "url": "https://example.org/paper", "published": "2026-12-05",
        } | overrides

    def records(self, *records):
        self.manifest.write_text(json.dumps(records), encoding="utf-8")

    def report(self):
        return audit(self.manifest, self.notes, CUTOFF)

    def cli(self, *flags, notes=None, as_of="2026-12-05"):
        return subprocess.run(
            [sys.executable, str(REPO / "source_note_audit.py"), "--manifest", str(self.manifest),
             "--notes", str(notes or self.notes), "--as-of", as_of, *flags],
            text=True, capture_output=True, check=False,
        )

    def test_valid_nested_notes_with_unicode_and_bom(self):
        self.records(self.source())
        (self.notes / "sub").mkdir()
        (self.notes / "sub" / "资料.MD").write_text("参阅 [@paper].", encoding="utf-8-sig")
        self.assertEqual(self.report(), {
            "as_of": "2026-12-05", "files_checked": 1, "sources_defined": 1, "issues": [],
        })

    def test_missing_has_relative_file_and_physical_line(self):
        self.records(self.source())
        (self.notes / "z.md").write_text("# Note\n[@Paper] [@paper]\n", encoding="utf-8")
        (self.notes / "a.md").write_text("[@unknown]", encoding="utf-8")
        results = self.report()["issues"]
        self.assertEqual([(i["file"], i["line"], i["key"]) for i in results],
                         [("a.md", 1, "unknown"), ("z.md", 2, "Paper")])

    def test_duplicate_and_future_date_are_reported(self):
        self.records(self.source(), self.source(), self.source("later", published="2026-12-06"))
        self.assertEqual({i["code"] for i in self.report()["issues"]}, {"duplicate_key", "future_date"})

    def test_invalid_fields_and_non_ascii_key(self):
        self.records(self.source(title=" ", url="https://x:y@example.org/a", published="2026-02-29"),
                     self.source("键"), "not a record")
        self.assertEqual({i["code"] for i in self.report()["issues"]},
                         {"invalid_source", "invalid_key", "invalid_title", "invalid_url", "invalid_date"})

    def test_fenced_literals_do_not_count_and_short_close_is_ignored(self):
        self.records(self.source())
        (self.notes / "a.md").write_text(
            "~~~~example\n[@ignored-1]\n~~~\n[@ignored-2]\n~~~~\n"
            "   ```text\n[@ignored-3]\n```\n[@seen] [@paper]\n", encoding="utf-8",
        )
        self.assertEqual([(i["line"], i["key"]) for i in self.report()["issues"]], [(9, "seen")])

    def test_skips_symlinked_files_and_directories(self):
        self.records()
        elsewhere = self.root / "elsewhere"
        elsewhere.mkdir()
        secret = elsewhere / "not-scanned.md"
        secret.write_text("[@outside]", encoding="utf-8")
        try:
            (self.notes / "file.md").symlink_to(secret)
            (self.notes / "directory").symlink_to(elsewhere, target_is_directory=True)
        except OSError:
            self.skipTest("symlinks not available on this system")
        self.assertEqual(self.report()["files_checked"], 0)
        self.assertEqual(self.report()["issues"], [])

    def test_unreadable_note_does_not_abort_other_notes(self):
        self.records()
        (self.notes / "bad.md").write_bytes(b"\xff")
        (self.notes / "good.md").write_text("[@absent]", encoding="utf-8")
        self.assertEqual([i["code"] for i in self.report()["issues"]], ["unreadable_note", "missing_reference"])

    def test_cli_codes_and_stable_json(self):
        self.records(self.source())
        self.assertEqual(self.cli().returncode, 0)
        (self.notes / "note.md").write_text("[@absent]", encoding="utf-8")
        first, second = self.cli(), self.cli()
        self.assertEqual(first.returncode, 1)
        self.assertEqual(first.stdout, second.stdout)
        self.assertEqual(json.loads(first.stdout)["issues"][0]["code"], "missing_reference")
        self.manifest.write_text("{}", encoding="utf-8")
        error = self.cli()
        self.assertEqual(error.returncode, 2)
        self.assertIn("JSON array", error.stderr)

    def test_unused_is_opt_in_and_reports_fenced_only_references(self):
        self.records(self.source("used"), self.source("fenced"), self.source("unused"))
        (self.notes / "note.md").write_text(
            "[@used] [@used]\n```\n[@fenced]\n```\n", encoding="utf-8",
        )
        self.assertEqual(self.cli().returncode, 0)
        flagged = self.cli("--report-unused")
        self.assertEqual(flagged.returncode, 1)
        self.assertEqual(
            [(i["file"], i["line"], i["code"], i["key"])
             for i in json.loads(flagged.stdout)["issues"]],
            [("@manifest", 0, "unused_source", "fenced"),
             ("@manifest", 0, "unused_source", "unused")],
        )

    def test_unreadable_note_suppresses_unproven_unused_findings(self):
        self.records(self.source())
        (self.notes / "note.md").write_bytes(b"\xff")
        result = self.cli("--report-unused")
        self.assertEqual(result.returncode, 1)
        self.assertEqual([i["code"] for i in json.loads(result.stdout)["issues"]], ["unreadable_note"])

    def test_cli_rejects_invalid_cutoff_and_missing_notes(self):
        self.records()
        self.assertEqual(self.cli(as_of="2026-02-30").returncode, 2)
        self.assertEqual(self.cli(notes=self.root / "missing").returncode, 2)


if __name__ == "__main__":
    unittest.main()
