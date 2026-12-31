<div align="center">
  <img src="docs/assets/logo.svg" width="104" alt="Django DeployLint logo">
  <h1>Django DeployLint</h1>
  <p><strong>Catch Django deployment risks before they reach production.</strong></p>
  <p>Offline static review for Django settings, application patterns, Django REST Framework and Docker.</p>

[![CI](https://github.com/Akmalusmonov44/django-deploylint/actions/workflows/ci.yml/badge.svg)](https://github.com/Akmalusmonov44/django-deploylint/actions/workflows/ci.yml)
[![Version](https://img.shields.io/badge/version-0.3.0%20alpha-176548)](CHANGELOG.md)
[![Python](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

[Quick start](#quick-start) · [Features](#features) · [User guide](docs/usage.md) · [Releases](https://github.com/Akmalusmonov44/django-deploylint/releases) · [Contribute](CONTRIBUTING.md)
</div>

DeployLint is a lightweight, open-source deployment review tool. It helps developers spot risky configurations **without importing Django, executing inspected project code, or sending it to an external service**. The scanner has no third-party Python runtime dependencies.

## Quick start

**Requirements:** Python 3.10+ and Git (for installation directly from GitHub).

```sh
python -m pip install --upgrade git+https://github.com/Akmalusmonov44/django-deploylint.git
```

Using Windows PowerShell? Replace `python` with `py` if needed. Alternatively, download the [v0.3.0 wheel](https://github.com/Akmalusmonov44/django-deploylint/releases/download/v0.3.0/django_deploylint-0.3.0-py3-none-any.whl) and install the local file with pip. DeployLint is not published on PyPI.

From the **root of your Django project** (usually the directory containing `manage.py`):

```sh
python -m django_deploylint scan --html --open
```

That's it. DeployLint discovers settings where possible and opens an interactive report in your browser. If discovery is ambiguous, provide `--settings config/settings.py` or the actual path to your deployed settings.

![A replay of a real DeployLint scan of the synthetic Docker and DRF example](docs/assets/scan-demo.gif)

*Terminal demonstration recorded from the bundled, intentionally insecure synthetic fixture. Not a scan of a user's live project.*

## Features

| Capability | What it helps you do |
| --- | --- |
| **38 review rules** | Inspect Django deployment settings, application patterns, Git file hygiene, DRF, and Docker/Compose. |
| **Environment comparison** | Compare redacted development and production summaries side by side. |
| **Local scan history** | Track new, persistent and no-longer-detected findings across comparable scans. |
| **Interactive HTML** | Filter findings by severity, category and status; search, sort and read explanations and remediation. |
| **Privacy-conscious scanning** | Review source locally without reading environment variable values or printing secret values. |
| **CI-friendly output** | Choose JSON output and configurable failure thresholds. |
| **VS Code preview** | Open reports and see diagnostics in the editor through a trusted-workspace extension. |

Unlike a runtime configuration check, DeployLint can review a checkout even if the Django dependencies or environment secrets are unavailable. It **complements**, not replaces, Django's own deployment checks.

## See the dashboard

The offline HTML report includes an overview, severity and category breakdowns, search, filters, and actionable guidance.

[![Real offline dashboard generated from the bundled synthetic project](https://github.com/Akmalusmonov44/django-deploylint/releases/download/v0.3.0/dashboard.png)](https://github.com/Akmalusmonov44/django-deploylint/releases/tag/v0.3.0)

*Actual v0.3.0 report generated from the intentionally insecure Docker/DRF example, rendered by Chromium in the release workflow.*

[Download the interactive sample HTML report](https://github.com/Akmalusmonov44/django-deploylint/releases/download/v0.3.0/sample-report.html) (open locally in your browser) · [Release and installation files](https://github.com/Akmalusmonov44/django-deploylint/releases/tag/v0.3.0).

## More workflows

**Track findings over time** (opt-in; add `.deploylint/` to your project's Git ignore file):

```sh
python -m django_deploylint scan --track --html --open
python -m django_deploylint history
```

**Compare deployment environments** (replace these paths with your own):

```sh
python -m django_deploylint compare --dev config/settings/development.py --prod config/settings/production.py --html --open
```

**Learn why a rule matters:**

```sh
python -m django_deploylint explain DDL001
```

**Run in CI:**

```sh
python -m django_deploylint scan --settings config/settings.py --format json --fail-on high
```

See the [CI example](docs/github-actions.md) and [full user guide](docs/usage.md) for settings layers, all 38 rule IDs, output formats, limits and exit codes.

## Try it without your own project

Clone or download the repository and run from its root after installing the package:

```sh
python -m django_deploylint scan --root examples/advanced_demo --no-git --html --open --fail-on never
```

This intentionally insecure fixture demonstrates the settings, API and container checks. It is **not** a runnable or production-ready Django application.

## Help improve DeployLint

DeployLint is in alpha and welcomes practical feedback from Django developers.

- [Find a good first issue](https://github.com/Akmalusmonov44/django-deploylint/labels/good%20first%20issue).
- [Report a false positive, bug or feature request](https://github.com/Akmalusmonov44/django-deploylint/issues/new/choose).
- [Read the contributor guide](CONTRIBUTING.md) for local testing and design principles.
- Review the [roadmap](docs/roadmap.md) for areas where help is particularly useful.

If you're trying the scanner, even a short report about discovery, installation, or unclear findings is valuable. Use **synthetic reproducible examples**; never share actual credentials or private source.

## Project status & safety

**v0.3.0 alpha.** Static review prompts are not proof of vulnerabilities, and zero findings does not mean a deployment is secure. Dynamic settings, custom authorization, effective runtime values, infrastructure and dependencies may not be covered. Optional history and reports can contain local filenames and should be reviewed before sharing.

Always review the official [Django deployment checklist](https://docs.djangoproject.com/en/6.0/howto/deployment/checklist/) and run Django's own `manage.py check --deploy` in a trusted production-like environment.

[Changelog](CHANGELOG.md) · [Security policy](SECURITY.md) · [MIT license](LICENSE)
