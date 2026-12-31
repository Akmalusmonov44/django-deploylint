from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from django_deploylint.cli import main
from django_deploylint.report import render_html
from django_deploylint.scanner import Finding, Report, ScanError, scan


class UpgradeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def write(self, filename, source):
        path = self.root / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source, encoding="utf-8")
        return filename

    def scan(self, *settings, defaults=True, project=True):
        return scan(self.root, list(settings), git=False, defaults=defaults, project=project)

    def cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            status = main(["scan", "--root", str(self.root), "--no-git", *args])
        return status, out.getvalue(), err.getvalue()

    def test_single_discovery_skips_venv(self):
        self.write("config/settings.py", "DEBUG = True")
        self.write(".venv/Lib/site-packages/foo/settings.py", "DEBUG = False")
        self.write("env/other/settings.py", "DEBUG = False")
        self.assertEqual(self.scan().files, ["config/settings.py"])

    def test_custom_venv_skipped(self):
        self.write("settings.py", "DEBUG = False")
        self.write("custom-env/pyvenv.cfg", "home = somewhere")
        self.write("custom-env/lib/settings.py", "DEBUG = True")
        self.assertEqual(self.scan().files, ["settings.py"])

    def test_manage_py_takes_priority(self):
        self.write("manage.py", 'import os\nos.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.prod")')
        self.write("config/settings/dev.py", "DEBUG = True")
        self.write("config/settings/prod.py", "DEBUG = False")
        self.assertEqual(self.scan().files, ["config/settings/prod.py"])

    def test_manage_py_src_layout(self):
        self.write("manage.py", 'os.environ.setdefault("DJANGO_SETTINGS_MODULE", "project.settings")')
        self.write("src/project/settings.py", "DEBUG = True")
        self.assertEqual(self.scan().files, ["src/project/settings.py"])

    def test_ambiguous_discovery(self):
        self.write("a/settings.py", "DEBUG = True")
        self.write("b/settings.py", "DEBUG = False")
        with self.assertRaisesRegex(ScanError, "Multiple settings candidates"):
            self.scan()

    def test_no_settings(self):
        with self.assertRaisesRegex(ScanError, "No Django settings"):
            self.scan()

    def test_discover_package_settings(self):
        self.write("manage.py", 'os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")')
        self.write("config/settings/__init__.py", "DEBUG = False")
        self.assertEqual(self.scan().files, ["config/settings/__init__.py"])

    def test_auto_relative_layer(self):
        self.write("manage.py", 'os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.prod")')
        self.write("config/settings/base.py", 'ALLOWED_HOSTS = ["*"]\nDEBUG = True')
        self.write("config/settings/prod.py", 'from .base import *\nDEBUG = False')
        report = self.scan(defaults=False)
        self.assertEqual(report.files, ["config/settings/base.py", "config/settings/prod.py"])
        self.assertEqual([f.rule for f in report.findings], ["DDL003"])

    def test_circular_layer(self):
        self.write("a.py", "from .b import *")
        self.write("b.py", "from .a import *")
        with self.assertRaisesRegex(ScanError, "Circular"):
            self.scan("a.py")

    def test_missing_defaults(self):
        self.write("settings.py", 'DEBUG = False\nSECRET_KEY = os.environ["KEY"]')
        report = self.scan()
        rules = {f.rule: f for f in report.findings}
        self.assertEqual(set(rules), {"DDL004", "DDL005", "DDL006", "DDL007", "DDL008", "DDL009", "DDL010"})
        self.assertTrue(all(f.origin == "default" and f.line is None for f in report.findings))
        self.assertIn("SECRET_KEY", report.unresolved)
        self.assertNotIn("SECRET_KEY", report.defaulted)
        self.assertIn("MIDDLEWARE", report.defaulted)

    def test_missing_secret_default(self):
        self.write("settings.py", "DEBUG = False")
        self.assertIn("DDL016", {f.rule for f in self.scan().findings})

    def test_explicit_empty_secret(self):
        self.write("settings.py", 'SECRET_KEY = ""')
        report = self.scan(defaults=False)
        self.assertEqual([f.rule for f in report.findings], ["DDL016"])

    def test_unknown_import_not_defaulted(self):
        self.write("settings.py", 'from wherever import *\nDEBUG = False')
        self.assertEqual(self.scan().defaulted, [])
        self.assertIn("SESSION_COOKIE_SECURE", self.scan().unresolved)

    def test_unknown_conditional_import_not_defaulted(self):
        self.write("settings.py", 'if condition:\n    from wherever import SESSION_COOKIE_SECURE')
        self.assertIn("SESSION_COOKIE_SECURE", self.scan().unresolved)
        self.assertNotIn("SESSION_COOKIE_SECURE", self.scan().defaulted)

    def test_simple_constant_expressions(self):
        self.write("settings.py", 'DEBUG = not False\nHOSTS = ["example.org"]\nALLOWED_HOSTS = HOSTS + ["*"]')
        self.assertEqual({f.rule for f in self.scan(defaults=False).findings}, {"DDL001", "DDL003"})

    def test_mutable_alias_invalidation(self):
        self.write("settings.py", 'HOSTS = ["*"]\nALLOWED_HOSTS = HOSTS\nHOSTS.clear()')
        self.assertIn("ALLOWED_HOSTS", self.scan(defaults=False).unresolved)

    def test_mixed_db_and_fallbacks(self):
        self.write("settings.py", '''
SECRET_KEY = os.getenv("KEY", "FAKE-SECRET-ONE")
SECRET_KEY_FALLBACKS = [os.environ["PREVIOUS"], "FAKE-SECRET-TWO"]
DATABASES = {"default": {"HOST": os.getenv("HOST"), "PASSWORD": "FAKE-SECRET-THREE"}}
DEBUG = os.getenv("DEBUG", "False")
''')
        report = self.scan(defaults=False)
        self.assertEqual({f.rule for f in report.findings}, {"DDL012", "DDL013", "DDL017", "DDL018"})
        self.assertNotIn("FAKE-SECRET", json.dumps(report.as_dict()))

    def test_bool_env_and_secret_or(self):
        self.write("settings.py", 'DEBUG = bool(os.getenv("DEBUG"))\nSECRET_KEY = os.environ.get("KEY") or "FAKE-KEY"')
        self.assertEqual({f.rule for f in self.scan(defaults=False).findings}, {"DDL017", "DDL019"})

    def test_safe_env_defaults_not_reported(self):
        self.write("settings.py", 'DEBUG = env.bool("DEBUG", default=False)\nSECRET_KEY = os.environ["KEY"]')
        self.assertFalse(self.scan(defaults=False).findings)

    def test_database_subscript(self):
        self.write("settings.py", 'DATABASES["default"]["PASSWORD"] = "NOT-A-REAL-KEY"')
        self.assertEqual([f.rule for f in self.scan(defaults=False).findings], ["DDL012"])

    def test_application_patterns_and_safe_sql(self):
        self.write("settings.py", "DEBUG = False")
        self.write("app/views.py", '''
from django.views.decorators.csrf import csrf_exempt as exempt
from django.utils.safestring import mark_safe as safe
@exempt
def view(request):
    safe(request.POST["value"])
    cursor.execute(f"SELECT {value}")
    cursor.execute("SELECT * FROM example WHERE id = %s", [value])
''')
        self.write("app/templates/example.html", "{{ article.body|safe }}")
        self.write(".venv/lib/views.py", "from django.utils.safestring import mark_safe\nmark_safe(data)")
        report = self.scan(defaults=False)
        self.assertEqual({f.rule for f in report.findings}, {"DDL020", "DDL021", "DDL022", "DDL023"})
        self.assertEqual(len(report.findings), 4)
        self.assertEqual(report.scanned_source_files, 2)
        self.assertTrue(all(f.origin == "application" for f in report.findings))

    def test_settings_only(self):
        self.write("settings.py", "DEBUG = False")
        self.write("app/views.py", "from django.utils.safestring import mark_safe\nmark_safe(data)")
        self.assertFalse(self.scan(defaults=False, project=False).findings)

    def test_partial_scan_exit(self):
        self.write("settings.py", "DEBUG = False")
        self.write("app/broken.py", "not valid python !!")
        status, out, _ = self.cli("--format", "json", "--no-defaults")
        self.assertEqual(status, 2)
        self.assertFalse(json.loads(out)["complete"])

    def test_source_scan_bounds(self):
        self.write("settings.py", "DEBUG = False")
        self.write("app/views.py", "DEBUG = True")
        with patch("django_deploylint.project.MAX_PROJECT_BYTES", 1):
            report = self.scan(defaults=False)
        self.assertFalse(report.complete)

    def test_html_output_and_no_overwrite(self):
        self.write("settings.py", 'SECRET_KEY = "NEVER-PRINT-ME"\nDEBUG = True')
        path = self.root / "report.html"
        code, out, err = self.cli("--html", "--output", str(path), "--no-defaults")
        self.assertEqual((code, err), (1, ""))
        self.assertIn("Report saved", out)
        html = path.read_text(encoding="utf-8")
        self.assertIn("DDL001", html)
        self.assertIn("DDL002", html)
        self.assertNotIn("NEVER-PRINT-ME", html)
        self.assertIn('id="severity"', html)
        self.assertIn('id="search"', html)
        self.assertEqual(self.cli("--html", "--output", str(path))[0], 2)
        self.assertEqual(path.read_text(encoding="utf-8"), html)

    def test_html_escapes_untrusted_fields(self):
        report = Report(["<script>bad()</script>"], [Finding("DDL001", "high", "<img src=x>",
                        None, "<svg onload=bad()>", "fix & verify")], [], ["<script>bad()</script>"])
        html = render_html(report)
        self.assertIn("&lt;script&gt;bad()", html)
        self.assertNotIn("<script>bad()", html)
        self.assertIn("&lt;svg onload=bad()&gt;", html)
        self.assertIn("fix &amp; verify", html)

    @unittest.skipUnless(shutil.which("git"), "git unavailable")
    def test_new_git_hygiene(self):
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        names = [self.write("keys/deploy.key", "FAKE-KEY-CONTENT"),
                 self.write(".venv/lib/pkg.py", "ignored"),
                 self.write(".venv/lib/other.py", "ignored")]
        self.write("settings.py", "DEBUG = False")
        subprocess.run(["git", "-C", str(self.root), "add", "--", *names], check=True)
        report = scan(self.root, ["settings.py"], defaults=False, project=False)
        self.assertEqual({f.rule for f in report.findings}, {"DDL024", "DDL025"})
        self.assertEqual(len(report.findings), 2)
        self.assertNotIn("FAKE-KEY-CONTENT", json.dumps(report.as_dict()))

    def test_symlink_outside_is_not_discovered(self):
        with tempfile.TemporaryDirectory() as outside:
            target = Path(outside) / "settings.py"
            target.write_text("DEBUG = True")
            try:
                (self.root / "settings.py").symlink_to(target)
            except OSError:
                self.skipTest("Symlinks unsupported")
            with self.assertRaises(ScanError):
                self.scan()


if __name__ == "__main__":
    unittest.main()
