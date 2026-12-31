"""Regression tests for environment comparison, history, Docker, DRF and dashboards."""
from __future__ import annotations

from contextlib import redirect_stdout, redirect_stderr
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from django_deploylint.cli import main
from django_deploylint.comparison import compare
from django_deploylint.history import read_history, track, scope_id, delta, finding_record
from django_deploylint.report import render_html, render_comparison
from django_deploylint.rules import RULES
from django_deploylint.scanner import Finding, Report, RULE_IDS, ScanError, scan


class V030Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
    def write(self, name, content):
        p = self.root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf8")
        return name
    def scan(self, settings=None, project=True, defaults=False):
        return scan(self.root, settings, project=project, defaults=defaults, git=False)
    def cli(self, command, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = main([command, "--root", str(self.root), *args])
        return rc, out.getvalue(), err.getvalue()
    def tracked(self, *extra):
        code,out,err=self.cli("scan","--track","--no-git","--no-defaults","--settings-only","--format","json",*extra)
        return code,json.loads(out),err

    def test_all_rules_have_explanations(self):
        self.assertEqual(set(RULES),set(RULE_IDS))
        self.assertEqual(len(RULE_IDS),38)

    def test_compare_independently_and_redacts_values(self):
        self.write("settings/dev.py", 'DEBUG=True\nSECRET_KEY="DEVELOPMENT_TOKEN_123"\nALLOWED_HOSTS=["private-internal.dev"]')
        self.write("settings/prod.py", 'DEBUG=False\nSECRET_KEY=os.environ["SECRET_KEY"]\nALLOWED_HOSTS=["private-internal.prod"]')
        result, prod = compare(self.root,["settings/dev.py"],["settings/prod.py"],defaults=False)
        rows={r["setting"]:r for r in result["settings"]}
        self.assertEqual(rows["DEBUG"]["status"],"different")
        self.assertEqual(rows["SECRET_KEY"]["status"],"unresolved")
        self.assertEqual(rows["ALLOWED_HOSTS"]["status"],"same-summary")
        self.assertFalse(prod.findings)
        raw=json.dumps(result)
        self.assertNotIn("DEVELOPMENT_TOKEN_123",raw)
        self.assertNotIn("private-internal",raw)
        debug=next(r for r in result["rule_counts"] if r["rule"]=="DDL001")
        self.assertEqual((debug["development"],debug["production"],debug["delta"]),(1,0,-1))

    def test_comparison_resolves_local_layers_and_no_app_findings(self):
        self.write("config/base.py","DEBUG=True")
        self.write("config/prod.py","from .base import *\nDEBUG=False")
        self.write("app/views.py","from django.utils.safestring import mark_safe\nmark_safe(data)")
        result, prod = compare(self.root,["config/base.py"],["config/prod.py"],defaults=False)
        self.assertEqual(prod.files,["config/base.py","config/prod.py"])
        self.assertEqual(prod.scanned_source_files,0)
        self.assertFalse(prod.findings)
        self.assertIn("Environment comparison",render_comparison(result))

    def test_compare_cli_fails_only_for_production_threshold(self):
        self.write("dev.py","DEBUG=True")
        self.write("prod.py","DEBUG=False")
        rc,out,err=self.cli("compare","--dev","dev.py","--prod","prod.py","--no-defaults","--format","json")
        self.assertEqual((rc,err),(0,""))
        self.assertEqual(json.loads(out)["kind"],"environment-comparison")

    def test_compare_html_created_no_secret_values(self):
        self.write("dev.py",'SECRET_KEY="SECRET-VALUE-REDACT"\nDEBUG=True')
        self.write("prod.py","DEBUG=False")
        file=self.root/"compare.html"
        rc,out,err=self.cli("compare","--dev","dev.py","--prod","prod.py","--no-defaults","--html","--output",str(file))
        self.assertEqual(rc,0)
        self.assertIn(file.as_uri(),out)
        html=file.read_text(encoding="utf8")
        self.assertIn('id="compare-filter"',html)
        self.assertNotIn("SECRET-VALUE-REDACT",html)

    def test_no_history_without_track(self):
        self.write("settings.py","DEBUG=True")
        self.scan()
        self.assertFalse((self.root/".deploylint").exists())

    def test_tracking_baseline_then_persistent_after_line_movement(self):
        self.write("settings.py","DEBUG=True")
        _,first,_=self.tracked()
        self.assertEqual(first["history"]["statuses"],["baseline"])
        self.write("settings.py","\n\nDEBUG=True")
        _,second,_=self.tracked()
        self.assertEqual(second["history"]["persistent"],1)
        self.assertEqual(second["findings"][0]["status"],"persistent")
        self.assertEqual(second["history"]["new"],0)
        self.assertEqual(len(read_history(self.root)),2)

    def test_track_new_and_no_longer_detected_and_redaction(self):
        self.write("settings.py",'DEBUG=True\nSECRET_KEY="FAKE-PRIVATE-STRING"')
        self.tracked()
        self.write("settings.py",'DEBUG=False\nALLOWED_HOSTS=["*"]')
        _,report,_=self.tracked()
        h=report["history"]
        self.assertEqual((h["new"],h["persistent"],h["no_longer_detected"]),(1,0,2))
        self.assertEqual(len(h["trend"]),2)
        self.assertNotIn("FAKE-PRIVATE-STRING",(self.root/".deploylint/history.json").read_text())
        self.assertNotIn("FAKE-PRIVATE-STRING",json.dumps(report))

    def test_scope_change_creates_new_baseline(self):
        self.write("settings.py","DEBUG=True")
        self.tracked()
        _,report,_=self.tracked("--ignore","DDL001")
        self.assertFalse(report["history"]["has_baseline"])
        self.assertEqual(report["history"]["no_longer_detected"],0)

    def test_history_limit_and_text(self):
        self.write("settings.py","DEBUG=True")
        self.tracked()
        rc,out,_=self.cli("history","--format","json")
        self.assertEqual(rc,0)
        self.assertEqual(len(json.loads(out)["scans"]),1)
        rc,out,_=self.cli("history")
        self.assertIn("UTC timestamp",out)
        self.assertEqual(rc,0)

    def test_partial_scan_is_not_saved(self):
        self.write("settings.py","DEBUG=True")
        self.write("app/bad.py","broken syntax ?!")
        rc,out,_=self.cli("scan","--track","--no-git","--no-defaults","--format","json")
        self.assertEqual(rc,2)
        self.assertFalse(json.loads(out)["complete"])
        self.assertFalse((self.root/".deploylint/history.json").exists())

    def test_duplicate_findings_are_counted_as_multiset(self):
        a=Finding("DDL020","medium","app.py",1,"Review","Fix")
        b=Finding("DDL020","medium","app.py",2,"Review","Fix")
        d=delta([finding_record(a),finding_record(b)],[finding_record(a)])
        self.assertEqual((d["persistent"],d["no_longer_detected"]),(1,1))

    def test_history_corrupt_file_preserved(self):
        self.write("settings.py","DEBUG=True")
        self.write(".deploylint/history.json","not JSON")
        code,report,_=self.tracked()
        self.assertEqual(code,2)
        self.assertIsNone(report["history"])
        self.assertEqual((self.root/".deploylint/history.json").read_text(),"not JSON")

    def test_history_lock_preserved(self):
        self.write("settings.py","DEBUG=True")
        self.write(".deploylint/.history.lock","other process")
        code,report,_=self.tracked()
        self.assertEqual(code,2)
        self.assertEqual((self.root/".deploylint/.history.lock").read_text(),"other process")

    def test_dockerfile_patterns_without_exposing_values(self):
        self.write("settings.py","DEBUG=False")
        self.write("Dockerfile",'''
FROM python:latest AS builder
ARG BUILD_API_KEY=NOT-A-REAL-KEY
FROM python:3.12-slim
COPY . .
USER root
''')
        report=self.scan()
        self.assertEqual({f.rule for f in report.findings},{"DDL026","DDL027","DDL028","DDL029"})
        self.assertNotIn("NOT-A-REAL-KEY",json.dumps(report.as_dict()))
        self.assertTrue(all(f.origin=="docker" for f in report.findings))

    def test_safe_dockerfile_and_multistage(self):
        self.write("settings.py","DEBUG=False")
        self.write("Dockerfile",'''
FROM python:3.12-slim AS builder
FROM builder AS final
COPY . .
USER 1000:1000
''')
        self.write(".dockerignore",".env\n.venv\n")
        self.assertFalse(self.scan().findings)

    def test_compose_review_patterns_and_secret_interpolation(self):
        self.write("settings.py","DEBUG=False")
        self.write("compose.yaml",'''
services:
  web:
    privileged: true
    network_mode: "host"
    volumes:
      - /var/run/docker.sock:/var/run/docker.sock
    environment:
      DB_PASSWORD: example-not-a-real-password
      API_TOKEN: ${API_TOKEN}
''')
        report=self.scan()
        self.assertEqual({f.rule for f in report.findings},{"DDL030","DDL031","DDL032","DDL033"})
        self.assertNotIn("example-not-a-real-password",json.dumps(report.as_dict()))

    def test_container_files_skip_in_settings_only(self):
        self.write("settings.py","DEBUG=False")
        self.write("Dockerfile","FROM python:latest")
        self.assertFalse(self.scan(project=False).findings)

    def test_drf_global_explicit_and_default(self):
        self.write("settings.py",'REST_FRAMEWORK={"DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"], "DEFAULT_AUTHENTICATION_CLASSES": [], "DEFAULT_THROTTLE_CLASSES": []}')
        self.assertEqual({f.rule for f in self.scan().findings},{"DDL034","DDL037","DDL038"})
        self.write("settings.py",'INSTALLED_APPS=["rest_framework"]\nDEBUG=False')
        with_defaults=self.scan(defaults=True)
        self.assertTrue(any(f.rule=="DDL034" and f.origin=="default" for f in with_defaults.findings))
        self.assertNotIn("DDL034",{f.rule for f in self.scan(defaults=False).findings})

    def test_drf_dynamic_not_assumed(self):
        self.write("settings.py",'INSTALLED_APPS=["rest_framework"]\nREST_FRAMEWORK=load_config()')
        self.assertNotIn("DDL034",{f.rule for f in self.scan(defaults=True).findings})
        self.assertIn("REST_FRAMEWORK",self.scan().unresolved)

    def test_drf_views_serializers_and_decorators(self):
        self.write("settings.py","DEBUG=False")
        self.write("api/views.py",'''
from rest_framework.views import APIView
from rest_framework.permissions import AllowAny as Public
from rest_framework.decorators import permission_classes
from rest_framework import serializers
class PublicView(APIView):
    permission_classes = [Public]
    authentication_classes = []
    throttle_classes = []
class ArticleSerializer(serializers.ModelSerializer):
    class Meta:
        fields = "__all__"
@permission_classes([Public])
def foo(request): ...
''')
        f=self.scan().findings
        self.assertEqual({x.rule for x in f},{"DDL035","DDL036","DDL037","DDL038"})
        self.assertEqual(sum(x.rule=="DDL035" for x in f),2)

    def test_drf_explicit_permissions_and_allowlist_not_flagged(self):
        self.write("settings.py",'REST_FRAMEWORK={"DEFAULT_PERMISSION_CLASSES":["rest_framework.permissions.IsAuthenticated"]}')
        self.write("api/views.py",'''
from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated
from rest_framework import serializers
class AuthView(APIView):
    permission_classes = [IsAuthenticated]
class ArticleSerializer(serializers.ModelSerializer):
    class Meta:
        fields = ["title"]
''')
        self.assertFalse(self.scan().findings)

    def test_dashboard_features_and_html_escaping(self):
        self.write("settings.py","DEBUG=True")
        _,d,_=self.tracked()
        report=self.scan()
        scope=scope_id(report,defaults=False,project=True,git=False,ignored=[])
        report.history=track(self.root,report,scope)
        html=render_html(report)
        for token in ['id="category"','id="finding-status"','id="sort"','id="clear"','Findings by category','Scan history','Debug error pages']:
            self.assertIn(token,html)
        unsafe=Report(["<img onerror=bad()>"],[Finding("DDL001","high","<script>x</script>",1,"<svg onload=bad()>","fix")],[],[])
        escaped=render_html(unsafe)
        self.assertIn("&lt;svg onload=bad()&gt;",escaped)
        self.assertNotIn("<svg onload=bad()>",escaped)

    def test_generated_reports_skipped(self):
        self.write("settings.py","DEBUG=False")
        self.write("deploylint-report-2.html","{{ x|safe }}")
        self.write("deploylint-compare.html","{{ x|safe }}")
        self.assertFalse(self.scan().findings)


if __name__=="__main__":
    unittest.main()
