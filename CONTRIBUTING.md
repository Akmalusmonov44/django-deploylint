# Contributing

Please open an issue describing the deployment problem first. Keep changes small,
with a test, a rule rationale and documentation for false positives. Do not include
real secrets, private code, credentials, or live customer data in test fixtures.

Install the package locally and run:

```sh
python -m pip install -e .
python -m unittest discover -s tests -v
```

Use the existing stable rule IDs for existing rules. Add new IDs without recycling
old ones. Prefer explicit uncertainty to guessing what dynamic settings evaluate to.
Never execute inspected code or expose secret values in a finding.
