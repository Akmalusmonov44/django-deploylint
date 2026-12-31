# Django DeployLint 0.3.0 (alpha)

A local-first deployment review toolkit for Django. This is an alpha GitHub
prerelease; it is not a security certification or a PyPI publication.

## Highlights

- 38 rules across Django settings, source patterns, Git hygiene, Docker/Compose and DRF.
- Compare redacted development and production configuration summaries.
- Optional local scan history and interactive offline HTML dashboard.
- Beginner-friendly rule explanations and remediation hints.
- VS Code preview extension with trusted-workspace scanning and Problems integration.
- No third-party Python runtime dependencies; Python 3.10+.

## Install

Download the `.whl` file below, then run:

```sh
python -m pip install django_deploylint-0.3.0-py3-none-any.whl
python -m django_deploylint --version
```

On Windows, use `py` instead of `python` if necessary. From a Django project
root, run `python -m django_deploylint scan --html --open`.

The HTML report and screenshot attached here use the intentionally insecure
bundled synthetic example, not a live project's data. See the user guide and
security policy for rule limitations, privacy guidance and reporting bugs.

The VS Code extension is a preview and is not published on the Marketplace.
