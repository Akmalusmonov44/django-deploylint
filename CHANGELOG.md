# Changelog

## 0.2.1

- Print an absolute path and percent-encoded local file URL for HTML reports.
- Allocate numbered names for repeat default reports without overwriting prior files.
- Add opt-in `--open` to launch the default browser. Browser-launch failure preserves the report and scan exit status.

## 0.2.0

- Automatic settings discovery using manage.py, unique settings files and src layouts.
- Conservative sibling settings import discovery and limited literal expression analysis.
- Optional documented Django 5.2/6.0 deployment defaults, enabled by default.
- Source-level secret findings preserved across overrides; partial database dictionaries,
  common secret fallbacks and boolean environment pitfalls.
- Python and Django template heuristics plus Git private-key/virtualenv filename checks.
- Self-contained HTML reports with severity filter, search, coverage and remediation.
- JSON schema 2, partial-scan status, new output and scope flags.
- Backward-compatible manual settings selection and stable existing rule IDs.

## 0.1.0

- Initial CLI, 15 source/configuration and Git-index checks, JSON output and ordered settings layers.
