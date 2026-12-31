from __future__ import annotations

import contextlib
import io
import os
from pathlib import Path, PureWindowsPath
import tempfile
import unittest
from unittest.mock import patch

from django_deploylint.cli import main


class ReportLinkTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "News project #1"
        self.root.mkdir()
        (self.root / "settings.py").write_text("DEBUG = True\n", encoding="utf-8")
        old = Path.cwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir, old)

    def invoke(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(["scan", "--no-git", "--no-defaults", "--settings-only", *args])
        return code, out.getvalue(), err.getvalue()

    def test_absolute_local_file_url_and_default_name(self):
        code, out, err = self.invoke("--html")
        report = self.root / "deploylint-report.html"
        self.assertEqual((code, err), (1, ""))
        self.assertIn(f"Report saved: {report}", out)
        self.assertIn(f"Open HTML report: {report.as_uri()}", out)
        self.assertIn("%20", out)
        self.assertIn("%23", out)
        self.assertTrue(report.is_file())

    def test_default_reports_are_numbered_without_overwriting(self):
        original = self.root / "deploylint-report.html"
        original.write_text("earlier scan", encoding="utf-8")
        (self.root / "deploylint-report-2.html").write_text("second scan", encoding="utf-8")
        code, out, err = self.invoke("--html")
        third = self.root / "deploylint-report-3.html"
        self.assertEqual((code, err), (1, ""))
        self.assertEqual(original.read_text(encoding="utf-8"), "earlier scan")
        self.assertEqual((self.root / "deploylint-report-2.html").read_text(encoding="utf-8"), "second scan")
        self.assertIn(third.as_uri(), out)
        self.assertTrue(third.is_file())

    def test_open_opt_in_calls_browser_with_uri(self):
        with patch("django_deploylint.cli.webbrowser.open", return_value=True) as browser:
            code, out, err = self.invoke("--html", "--open")
        report = self.root / "deploylint-report.html"
        self.assertEqual((code, err), (1, ""))
        browser.assert_called_once_with(report.as_uri(), new=2)
        self.assertIn(report.as_uri(), out)

    def test_open_not_requested_no_browser_launch(self):
        with patch("django_deploylint.cli.webbrowser.open") as browser:
            self.invoke("--html")
        browser.assert_not_called()

    def test_browser_launch_failure_keeps_report_and_status(self):
        with patch("django_deploylint.cli.webbrowser.open", return_value=False):
            code, out, err = self.invoke("--html", "--open")
        report = self.root / "deploylint-report.html"
        self.assertEqual(code, 1)
        self.assertIn(report.as_uri(), out)
        self.assertIn("Could not launch", err)
        self.assertTrue(report.is_file())

    def test_custom_output_has_link_and_remains_no_overwrite(self):
        custom = self.root / "custom report.html"
        code, out, err = self.invoke("--format", "html", "--output", str(custom))
        self.assertEqual((code, err), (1, ""))
        self.assertIn(custom.as_uri(), out)
        self.assertEqual(self.invoke("--html", "--output", str(custom))[0], 2)

    def test_json_stdout_unchanged(self):
        code, out, err = self.invoke("--format", "json")
        self.assertEqual((code, err), (1, ""))
        self.assertIn('"schema_version": 2', out)
        self.assertNotIn("Open HTML report:", out)

    def test_windows_path_url_encoding(self):
        path = PureWindowsPath("D:/second/News project #1/deploylint-report.html")
        self.assertEqual(path.as_uri(), "file:///D:/second/News%20project%20%231/deploylint-report.html")


if __name__ == "__main__":
    unittest.main()
