# User guide

[← Project home](../README.md)

Offline deployment and source-code review for Django. Source files are read-only.
**Version 0.3.0 (alpha)** · Python 3.10+ · MIT · No third-party runtime dependencies.

Django DeployLint helps identify configuration risks and application patterns
before deployment. It does not import Django or execute inspected project source.
It complements Django's own deployment checks; a clean report is not a
security certification.

## Start here

Install the current version directly from GitHub (requires Git):

```sh
python -m pip install --upgrade git+https://github.com/Akmalusmonov44/django-deploylint.git
```

The package is not published on PyPI. You can also download a wheel from
[GitHub Releases](https://github.com/Akmalusmonov44/django-deploylint/releases)
and install that local file with `python -m pip install path/to/file.whl`.

To develop locally, clone or extract the source archive and open the project
folder in a terminal. Install or update the package:

```powershell
py -m pip install --upgrade .
py -m django_deploylint --version
```

On macOS/Linux, use `python3 -m pip install --upgrade .` and
`python3 -m django_deploylint`. An installed command, `django-deploylint`,
works on every supported platform when its scripts directory is on PATH.

Open the **root of the Django project you want to review**, e.g. the folder
containing `manage.py`, and run:

```powershell
py -m django_deploylint scan
```

DeployLint first looks for a literal settings-module declaration in manage.py,
then falls back to a unique settings file. It skips common virtual environments
(including custom environments with pyvenv.cfg), generated directories, and
third-party dependencies. If it finds multiple plausible settings modules, it
asks you to select one rather than silently choose an environment.

Always confirm the file is the one actually deployed. Discovery does not prove
which settings module your hosting platform uses.

## Interactive HTML report

From the Django project root:

```powershell
py -m django_deploylint scan --html
```

The standalone dashboard includes severity and category counts, source locations,
plain-language explanations, remediation, search, severity/category/history filters,
sorting, scan history when requested, assumed defaults, and coverage notes. It works offline without a server, web requests or CDN.
The report contains paths but not setting values or source snippets.
The terminal prints an absolute path and a local `file:///...` URL. Ctrl+click
the URL in compatible terminals, or paste it into your browser. To open the
report automatically in your default browser, run:

```powershell
py -m django_deploylint scan --html --open
```

Repeated scans automatically create `deploylint-report-2.html`,
`deploylint-report-3.html`, etc., rather than overwrite previous reports.
Use `--output my-report.html` to choose a custom name; explicit filenames
must not already exist. Browser opening is opt-in so CI remains noninteractive.

## What's new in 0.3.0

### Compare environments

Compare development and production independently, using fixed redacted summaries
rather than exposing actual settings values. Repeat `--dev` or `--prod` for ordered
layers; simple relative sibling wildcard imports are resolved as before.

```powershell
py -m django_deploylint compare --dev config/settings/development.py --prod config/settings/production.py --html --open
```

The comparison highlights different summaries, unresolved values, and per-rule
finding counts. Matching summaries are **not** proof of identical values (e.g.
hostnames, credential values and exact HSTS durations are intentionally withheld).
The exit threshold applies to production findings only. Application, Docker and
Git checks are excluded from an environment comparison; run a normal scan for those.

### Track improvements between scans

```powershell
py -m django_deploylint scan --track --html --open
```

After changing your project, repeat the same command. The dashboard differentiates
new, persistent and no-longer-detected findings and plots the last ten comparable
scan counts. A finding moving to a different line is still matched. An occurrence
count or severity change may be reflected as new/no longer detected.

```powershell
py -m django_deploylint history
```

Tracking is opt-in. Complete scans are written to `.deploylint/history.json` in the
scanned project (up to 30 records or 4 MiB). Ignore `.deploylint/` in your Git
repository; history can include paths, rule IDs and severities, but never setting
values or source snippets. Matching requires the same selected layers, scan flags,
suppressed rules, Git coverage and scanner version. Partial scans do not replace
the baseline. No longer detected does not prove a vulnerability is fixed.

### Security explanations and expanded review

```powershell
py -m django_deploylint explain DDL001
```

Every rule now has a beginner-friendly explanation. Normal scans also review
Dockerfiles and recognizable Compose files, plus common Django REST Framework
permission, authentication, serializer and throttling patterns. These are review
heuristics, not runtime verification. For a settings-only review, pass
`--settings-only`.

### VS Code preview

The source for a companion extension lives in [vscode-extension](../vscode-extension/).
It runs a trusted installed Python scanner from an explicit command, shows
findings in Problems, and opens HTML reports. It supports local trusted workspaces
and does not auto-run on files or install Python. See its README for preview
installation or packaging into a VSIX; it is not a Marketplace release.

## Examples

From the extracted package directory, try our deliberately insecure, synthetic
news project. It is a scanner fixture, not a runnable website:

```powershell
py -m django_deploylint scan --root examples/demo_project --no-git
py -m django_deploylint scan --root examples/demo_project --no-git --html
```

Try the new comparison and container/API fixture from the source checkout.
This fixture is deliberately unsafe and is not a runnable application.

```powershell
py -m django_deploylint scan --root examples/advanced_demo --no-git --track --html
py -m django_deploylint compare --root examples/advanced_demo --dev config/settings/development.py --prod config/settings/production.py --html
```

Scan a specific settings file when discovery is ambiguous:

```sh
django-deploylint scan --settings config/settings.py
```

For split settings, a single relative sibling wildcard import such as
`from .base import *` is resolved from a local file where possible. You can also
explicitly specify base-to-production order:

```sh
django-deploylint scan --settings config/settings/base.py --settings config/settings/production.py
```

Explicit layers are analyzed in the order requested. The scanner does not
resolve arbitrary imports or reproduce all Python runtime semantics.

## CI and automation

```sh
django-deploylint scan --settings config/settings.py --format json --fail-on medium
```

- Exit 0: no findings meet the configured failure threshold.
- Exit 1: one or more findings meet the configured failure threshold.
- Exit 2: scan error, incomplete source traversal, history/output error, or invalid arguments.

High severity is the default failure threshold. Use `--fail-on never` for
report-only findings (actual errors still exit 2). JSON is now **schema 2**:
the original files/findings/unresolved/notes fields are preserved, and findings
add an origin field. Reports preserve defaulted, scanned_source_files and complete. v0.3.0 adds
redacted settings summaries, finding explanations/categories, and optional history.
Comparison and history have separately documented schema version 1.

Other options:

- `--ignore DDL007`: suppress an explicitly reviewed rule; repeat as needed.
- `--no-defaults`: do not assume Django's core defaults for absent settings.
- `--settings-only`: skip application Python/template/container scanning.
- `--track`: save comparable local scan history.
- `--no-git`: skip tracked-file hygiene checks.
- `--root PATH`: choose a different project directory.
- `--output FILE`: save text, JSON or HTML to a new file rather than overwrite.
- `--open`: open an HTML report in the default browser (requires `--html` or `--format html`).

## Rules

| ID | Severity | Review pattern |
|---|---|---|
| DDL001 | High | Truthy DEBUG in statically resolved source |
| DDL002 | High | Literal nonempty SECRET_KEY |
| DDL003 | High | Wildcard ALLOWED_HOSTS |
| DDL004 | Medium | Empty ALLOWED_HOSTS |
| DDL005 | Medium | SESSION_COOKIE_SECURE=False |
| DDL006 | Medium | CSRF_COOKIE_SECURE=False |
| DDL007 | Medium | SECURE_SSL_REDIRECT=False |
| DDL008 | Medium | Nonpositive SECURE_HSTS_SECONDS |
| DDL009 | Medium | Missing SecurityMiddleware |
| DDL010 | Medium | Missing CsrfViewMiddleware |
| DDL011 | Medium/High | All CORS origins allowed (high if credentials explicitly enabled) |
| DDL012 | High | Literal database password, including common environment fallbacks |
| DDL013 | High | Literal fallback signing key |
| DDL014 | High | Git-tracked .env / .env.* outside common template names |
| DDL015 | Low | Git-tracked common local SQLite filenames |
| DDL016 | High | Empty or absent SECRET_KEY (with defaults enabled) |
| DDL017 | High | Literal default for a secret-key environment lookup |
| DDL018 | Medium | Potentially truthy DEBUG environment fallback |
| DDL019 | Medium | DEBUG uses bool() on an environment lookup |
| DDL020 | Medium | Explicit Django csrf_exempt use |
| DDL021 | Medium | Django mark_safe use |
| DDL022 | Medium | Dynamic SQL-like text in execute/raw-style calls |
| DDL023 | Medium | Django template safe filter |
| DDL024 | Medium | Possible private-key or credential filename tracked by Git |
| DDL025 | Low | Virtual environment files tracked by Git |
| DDL026 | Low | Implicit or latest base image tag |
| DDL027 | Medium | Final Dockerfile stage lacks explicit non-root user |
| DDL028 | Medium | Secret-like Docker ARG or ENV variable names |
| DDL029 | Low | Broad build-context copy without nearby .dockerignore |
| DDL030 | High | Compose privileged mode literally enabled |
| DDL031 | High | Docker daemon socket mount declaration |
| DDL032 | Medium | Compose host networking |
| DDL033 | Medium | Literal Compose credential-like value |
| DDL034 | Medium | Global DRF AllowAny or empty permission policy (including documented default) |
| DDL035 | Medium | Explicit public/empty DRF view permissions |
| DDL036 | Medium | ModelSerializer all fields or exclusion-based serialization |
| DDL037 | Medium | Explicitly empty DRF authentication classes |
| DDL038 | Low | Explicitly empty DRF throttle classes |

Findings labeled **default** are deployment review prompts based on documented
core Django 5.2/6.0 defaults, not observed values: DEBUG, SECRET_KEY,
SECRET_KEY_FALLBACKS, ALLOWED_HOSTS, SESSION_COOKIE_SECURE, CSRF_COOKIE_SECURE,
SECURE_SSL_REDIRECT, SECURE_HSTS_SECONDS and MIDDLEWARE. Settings imported
or assigned dynamically remain unresolved rather than being replaced with these
defaults. When DRF is explicitly present, omitted global permission classes
may be flagged using DRF's documented AllowAny default. No defaults are assumed
for third-party CORS or database configuration.

A proxy may provide equivalent HTTP redirection or HSTS protections; some
endpoints deliberately bypass CSRF, and HTML/SQL patterns need human review.
File-name checks are not proof of exposure. Review privately.

## Changes from v0.1.0

Previously only explicit settings values were reviewed. v0.2.0 enables discovery,
default checks and application checks by default. The previous manual command
still works, but reports may contain more findings. In particular, a secret
literal in a base settings file now remains a source finding even when overridden
by production settings. The old layered example therefore produces a DDL002
finding in v0.2.0. This is intentional. The package never reads current
environment variable values.

## Limitations and safety

- Static analysis cannot know the effective values chosen at runtime. It
  supports a small set of literal expressions and common environment-fallback
  syntax, not arbitrary evaluation, data flow, import behavior or runtime configuration.
- Deployment defaults are assumptions for review, not a detected Django version.
  Use `--no-defaults` for a differently configured deployment. External imports and
  settings injection may not be identifiable statically.
- Application patterns are heuristic, not SQL-injection or XSS proofs. The
  scanner recognizes common imported Django APIs, SQL-like method calls with
  interpolation, and single-line Django template variable tags with `|safe`.
  It does not trace user-controlled input or comprehensively analyze templates.
- Discovery/source traversal skips hidden directories, common dependency,
  virtualenv, migration and build directories and symlinks. Traversal is budgeted
  to 5,000 directories and 5,000 relevant files; individual source files are
  limited to 1 MiB and application review to 32 MiB. Skips due to parsing,
  reading or resource limits are reported as partial coverage. A missing Git
  index skips optional Git checks with a note.
- Docker/Compose checks recognize Dockerfile stages and a limited set of direct
  Compose declarations. They do not parse YAML anchors, merges, variable interpolation,
  build context settings, image inheritance, or runtime container state.
- DRF checks identify common direct imports, decorators, class attributes and literal
  global settings. They do not prove an authorization gap, resolve inherited/custom
  permission logic, or detect all exposed fields.
- Comparisons intentionally reduce settings to coarse redacted summaries, and
  history matches detections rather than proving that a security issue was fixed.
- Git hygiene only lists names from the current index. It does not read tracked
  credential contents, investigate Git history, or scan dependencies/CVEs.
- No source is executed or changed. The scanner invokes the local git executable
  for optional Git checks and creates reports/history only when requested. It has no
  network functionality. Never upload reports containing sensitive paths or
  project context without reviewing them.

Use the official [Django deployment checklist](https://docs.djangoproject.com/en/6.0/howto/deployment/checklist/)
and [settings reference](https://docs.djangoproject.com/en/6.0/ref/settings/).
For optional reviews, consult [DRF permissions](https://www.django-rest-framework.org/api-guide/permissions/),
[DRF settings](https://www.django-rest-framework.org/api-guide/settings/),
[DRF serializers](https://www.django-rest-framework.org/api-guide/serializers/) and
[Docker build secrets](https://docs.docker.com/build/building/secrets/).
In a trusted production-like environment also run
`python manage.py check --deploy` using the actual deployed settings; unlike
DeployLint, that command imports the project. Include dependency review,
secret scanning, configuration review and security testing.

## Development

```sh
python -m pip install -e .
python -m unittest discover -s tests -v
```

See [CONTRIBUTING.md](../CONTRIBUTING.md), [SECURITY.md](../SECURITY.md) and [CHANGELOG.md](../CHANGELOG.md). MIT license.
