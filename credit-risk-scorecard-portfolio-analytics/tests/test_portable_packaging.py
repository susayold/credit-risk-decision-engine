"""Defensive packaging checks using only disposable text fixtures."""

import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/07_package_portable_zip.py"
SPEC = importlib.util.spec_from_file_location("portable_packaging", SCRIPT)
package = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(package)


class PortablePackage(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name).resolve()
        self.stage = self.root / "staging"
        self.stage.mkdir()
        self.output = self.root / "portable.zip"
        with zipfile.ZipFile(self.output, "w") as z:
            z.writestr("previous.txt", "previous known-good package")
        self.previous = self.output.read_bytes()

    def test_cli_creates_reviewed_portable_package(self):
        (self.stage / "notes").mkdir()
        (self.stage / "notes/checklist.txt").write_text("release reviewed", encoding="utf-8")
        (self.stage / ".git").mkdir()
        (self.stage / ".git/ordinary-metadata.txt").write_text("fixture", encoding="utf-8")
        (self.stage / "__pycache__").mkdir()
        (self.stage / "__pycache__/fixture.pyc").write_bytes(b"not for release")
        result = subprocess.run(
            [sys.executable, "-B", str(SCRIPT), str(self.stage), str(self.output)],
            check=True, capture_output=True, text=True,
        )
        self.assertIn("1 files", result.stdout)
        with zipfile.ZipFile(self.output) as z:
            self.assertEqual(z.namelist(), ["notes/checklist.txt"])
            self.assertEqual(z.read("notes/checklist.txt"), b"release reviewed")
            self.assertIsNone(z.testzip())

    def test_refuses_empty_stage_and_inside_destination(self):
        with self.assertRaisesRegex(ValueError, "no regular"):
            package.package_directory(self.stage, self.output)
        self.assertEqual(self.output.read_bytes(), self.previous)
        inside = self.stage / "nested/output.zip"
        with self.assertRaisesRegex(ValueError, "outside"):
            package.package_directory(self.stage, inside)
        self.assertFalse(inside.parent.exists())

    def test_case_colliding_zip_paths_are_ambiguous(self):
        (self.stage / "Review").mkdir()
        if (self.stage / "review").exists():
            self.skipTest("Case-insensitive staging filesystem")
        (self.stage / "review").write_text("ordinary text", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Case-colliding"):
            package.package_directory(self.stage, self.output)
        self.assertEqual(self.output.read_bytes(), self.previous)

    def test_current_output_survives_archive_validation_failure(self):
        (self.stage / "note.txt").write_text("ordinary text", encoding="utf-8")
        with patch.object(zipfile.ZipFile, "testzip", return_value="note.txt"):
            with self.assertRaisesRegex(ValueError, "content check"):
                package.package_directory(self.stage, self.output)
        self.assertEqual(self.output.read_bytes(), self.previous)
        self.assertEqual(list(self.root.glob(".portable-*.zip")), [])

    def test_linked_destination_and_stage_entry_are_rejected(self):
        document = self.stage / "note.txt"
        document.write_text("ordinary text", encoding="utf-8")
        link = self.root / "other.zip"
        try:
            link.symlink_to(self.output)
        except (OSError, NotImplementedError):
            self.skipTest("Symlinks unavailable on this machine")
        with self.assertRaisesRegex(ValueError, "Links"):
            package.package_directory(self.stage, link)
        self.assertTrue(link.is_symlink())
        (self.stage / "alias.txt").symlink_to(document)
        with self.assertRaisesRegex(ValueError, "Links"):
            package.package_directory(self.stage, self.output)
        self.assertEqual(self.output.read_bytes(), self.previous)
