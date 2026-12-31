from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from django_deploylint.cli import main
from django_deploylint.scanner import ScanError, scan


class ScanTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return name

    def scan(self, *files, git=False):
        return scan(self.root, list(files), git=git, defaults=False, project=False)

    def cli(self, *args):
        output, errors = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
            status = main(["scan", "--root", str(self.root), "--no-git", "--no-defaults", "--settings-only", *args])
        return status, output.getvalue(), errors.getvalue()

    def test_all_settings_rules(self):
        path = self.write("settings.py", """
DEBUG = True
SECRET_KEY = "DO-NOT-PRINT-SECRET-123"
ALLOWED_HOSTS = ["*"]
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
SECURE_SSL_REDIRECT = False
SECURE_HSTS_SECONDS = 0
MIDDLEWARE = []
DATABASES = {"default": {"PASSWORD": "DO-NOT-PRINT-PASS-456"}}
SECRET_KEY_FALLBACKS = ["DO-NOT-PRINT-FALLBACK-789"]
CORS_ALLOW_ALL_ORIGINS = True
CORS_ALLOW_CREDENTIALS = True
""")
        report = self.scan(path)
        self.assertEqual({f.rule for f in report.findings},
                         {f"DDL{i:03d}" for i in range(1, 14)} - {"DDL004"})
        serialized = json.dumps(report.as_dict())
        self.assertNotIn("DO-NOT-PRINT", serialized)
        self.assertEqual(next(f for f in report.findings if f.rule == "DDL011").severity, "high")
        self.assertEqual(report.findings[0].path, "settings.py")

    def test_empty_hosts(self):
        report = self.scan(self.write("settings.py", "ALLOWED_HOSTS = []"))
        self.assertEqual([f.rule for f in report.findings], ["DDL004"])

    def test_secure_value_overrides(self):
        base = self.write("base.py", 'DEBUG = True\nSECRET_KEY = "demo"')
        prod = self.write("prod.py", 'DEBUG = False\nSECRET_KEY = os.getenv("KEY")')
        report = self.scan(base, prod)
        self.assertEqual([f.rule for f in report.findings], ["DDL002"])
        self.assertIn("SECRET_KEY", report.unresolved)
        self.assertNotIn("DEBUG", report.unresolved)

    def test_layer_order(self):
        base = self.write("base.py", "DEBUG = True")
        prod = self.write("prod.py", "DEBUG = False")
        self.assertEqual(self.scan(prod, base).findings[0].path, "base.py")

    def test_explicit_relative_layer_import(self):
        base = self.write("settings/base.py", "DEBUG = True\nALLOWED_HOSTS = ['*']")
        prod = self.write("settings/prod.py", "from .base import *\nDEBUG = False")
        report = self.scan(base, prod)
        self.assertEqual([f.rule for f in report.findings], ["DDL003"])
        self.assertNotIn("ALLOWED_HOSTS", report.unresolved)

    def test_unknown_wildcard_import(self):
        base = self.write("base.py", "DEBUG = False")
        prod = self.write("prod.py", "from somewhere import *")
        self.assertIn("DEBUG", self.scan(base, prod).unresolved)

    def test_conditional_override_unknown(self):
        path = self.write("settings.py", "DEBUG = True\nif condition:\n    DEBUG = False")
        report = self.scan(path)
        self.assertFalse(report.findings)
        self.assertIn("DEBUG", report.unresolved)

    def test_mutation_unknown(self):
        path = self.write("settings.py", 'ALLOWED_HOSTS = ["*"]\nALLOWED_HOSTS.clear()')
        report = self.scan(path)
        self.assertFalse(report.findings)
        self.assertIn("ALLOWED_HOSTS", report.unresolved)

    def test_augmented_assignment(self):
        path = self.write("settings.py", 'ALLOWED_HOSTS = []\nALLOWED_HOSTS += ["*"]')
        self.assertIn("ALLOWED_HOSTS", self.scan(path).unresolved)

    def test_annotated_assignment(self):
        path = self.write("settings.py", "DEBUG: bool = True")
        self.assertEqual(self.scan(path).findings[0].rule, "DDL001")

    def test_never_executes_project(self):
        path = self.write("settings.py", 'raise RuntimeError("would execute")\nDEBUG = True')
        self.assertEqual(self.scan(path).findings[0].rule, "DDL001")

    def test_nested_subscript_mutation(self):
        path = self.write("settings.py", 'DATABASES = {"default": {"PASSWORD": "demo"}}\nDATABASES["default"]["PASSWORD"] = os.getenv("PW")')
        self.assertIn("DATABASES", self.scan(path).unresolved)

    def test_partial_dynamic_dictionary_unresolved(self):
        path = self.write("settings.py", 'DATABASES = {"default": {"PASSWORD": "demo", "HOST": os.getenv("HOST")}}')
        self.assertIn("DATABASES", self.scan(path).unresolved)

    def test_invalid_syntax_does_not_print_secret(self):
        path = self.write("settings.py", 'SECRET_KEY = "SENSITIVE" invalid')
        status, out, err = self.cli("--settings", path)
        self.assertEqual(status, 2)
        self.assertNotIn("SENSITIVE", out + err)

    def test_missing_file(self):
        with self.assertRaises(ScanError):
            self.scan("no.py")

    def test_outside_root(self):
        with tempfile.TemporaryDirectory() as outside:
            path = Path(outside) / "settings.py"
            path.write_text("DEBUG = True")
            with self.assertRaises(ScanError):
                self.scan(str(path))

    def test_file_size_bound(self):
        path = self.write("settings.py", "#" * (1024 * 1024 + 1))
        with self.assertRaises(ScanError):
            self.scan(path)

    def test_cli_json(self):
        path = self.write("settings.py", 'SECRET_KEY = "DO-NOT-SHOW"')
        status, out, err = self.cli("--settings", path, "--format", "json")
        self.assertEqual((status, err), (1, ""))
        data = json.loads(out)
        self.assertEqual(data["schema_version"], 2)
        self.assertEqual(data["findings"][0]["rule"], "DDL002")
        self.assertNotIn("DO-NOT-SHOW", out)

    def test_cli_threshold_and_ignore(self):
        path = self.write("settings.py", "SESSION_COOKIE_SECURE = False")
        self.assertEqual(self.cli("--settings", path)[0], 0)
        self.assertEqual(self.cli("--settings", path, "--fail-on", "medium")[0], 1)
        self.assertEqual(self.cli("--settings", path, "--fail-on", "medium", "--ignore", "DDL005")[0], 0)
        self.assertEqual(self.cli("--settings", path, "--fail-on", "never")[0], 0)

    @unittest.skipUnless(shutil.which("git"), "git unavailable")
    def test_git_tracked_hygiene(self):
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        names = [self.write(".env", "DONT-PRINT-ENV"),
                 self.write(".env.example", "DEMO"),
                 self.write("db.sqlite3", "DONT-PRINT-DB")]
        self.write(".env.local", "untracked")
        path = self.write("settings.py", "DEBUG = False")
        subprocess.run(["git", "-C", str(self.root), "add", "--", *names], check=True)
        report = self.scan(path, git=True)
        self.assertEqual({f.rule for f in report.findings}, {"DDL014", "DDL015"})
        self.assertNotIn("DONT-PRINT", json.dumps(report.as_dict()))

    def test_cors_legacy_setting(self):
        path = self.write("settings.py", "CORS_ORIGIN_ALLOW_ALL = True")
        self.assertEqual(self.scan(path).findings[0].rule, "DDL011")
        self.assertEqual(self.scan(path).findings[0].severity, "medium")


if __name__ == "__main__":
    unittest.main()
