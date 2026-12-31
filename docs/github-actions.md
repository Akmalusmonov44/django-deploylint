# Run Django DeployLint in GitHub Actions

For an initial rollout, use report-only mode, then choose an appropriate failure
threshold after reviewing results. Replace the settings path with your actual
production settings file. Use a trusted revision of DeployLint for reproducible
scans; the example pins the tested v0.3.0 source commit, not a moving branch.

Create `.github/workflows/deploylint.yml` in **your Django application's repository**:

```yaml
name: Django deployment review
on: [push, pull_request]
permissions:
  contents: read
jobs:
  review:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: python -m pip install "git+https://github.com/Akmalusmonov44/django-deploylint.git@6a88c5ef6ef2da425a5c6e400d527d7a373818d5"
      - run: python -m django_deploylint scan --settings config/settings.py --format json --fail-on never
```

Change `--fail-on never` to `--fail-on high` once the baseline has been reviewed.
A scan error or incomplete source review still exits with status 2. A finding
meeting the configured threshold exits 1. Logs may contain paths but should not
contain actual secret values. Review visibility and retention before uploading
reports from a private application.

This is a workflow example, not a published Marketplace Action.
See the [full user guide](usage.md) for all options.
