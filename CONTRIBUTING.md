# Contributing to Django DeployLint

Thank you for helping make Django deployments easier to review. You don't need
to be a security specialist to contribute. Documentation, testing, accessibility
feedback and reproducible false positives are just as welcome as new rules.

## Find a task

- Browse [good first issues](https://github.com/Akmalusmonov44/django-deploylint/labels/good%20first%20issue)
  and [help wanted](https://github.com/Akmalusmonov44/django-deploylint/labels/help%20wanted).
- Comment on an issue before taking on substantial work, so contributors can
  coordinate. For a small typo or documentation fix, a direct PR is fine.
- When proposing a security rule, describe the deployment risk, the detection
  pattern and cases that should not be flagged.

## Set up your development environment

Fork the repository, clone your fork, and run from the checkout:

```sh
python -m venv .venv
```

Activate the environment (PowerShell: `.venv\Scripts\Activate.ps1`;
macOS/Linux: `source .venv/bin/activate`). Then:

```sh
python -m pip install -e .
python -m unittest discover -s tests -v
python -m django_deploylint scan --root examples/advanced_demo --no-git --fail-on never
```

For the extension, run `npm test` in `vscode-extension/` using Node.js 22.
See [the extension guide](vscode-extension/README.md) for manual testing.

## Submit your change

1. Create a branch in your fork; keep the change focused.
2. Add regression tests and update documentation as appropriate.
3. Run relevant tests and include their results in your PR.
4. Describe the expected behavior, limitations and any likely false positives.

### Scanner principles

- Do not execute or import inspected project code.
- Never include credentials, private source, or live customer data in fixtures,
  issue reports or findings.
- Keep stable rule IDs. Don't recycle old IDs.
- Prefer explicit uncertainty to guessing dynamic settings or runtime behavior.
- Preserve local-only scanning and avoid new runtime dependencies unless discussed.

This is an MIT-licensed project. By submitting a contribution you agree that it
can be distributed under the project's [MIT license](LICENSE).

Please be respectful, constructive and patient in reviews. For vulnerabilities
in DeployLint itself, follow the [security policy](SECURITY.md), not a public issue.
