# Roadmap

Our goal is to make deployment review understandable, quick to adopt, and
trustworthy for Django developers. This is a proposed direction, not a promise
of release dates.

## Available in v0.3.0 (alpha)

- Django settings and source review, plus limited DRF and Docker checks.
- Offline HTML dashboard, environment comparison and opt-in local history.
- JSON output and configurable failure thresholds.
- VS Code preview extension.

## Looking for feedback and contributions

- Settings discovery across common real-world project layouts.
- Conservative support for common environment configuration libraries.
- Clear explanations and tests for false positives.
- VS Code manual compatibility testing.
- Translation of quick-start documentation.
- Accessible reports and keyboard navigation tests.

## Future directions

- A reusable GitHub Action and richer CI integration (including SARIF).
- Stable Python package publication and extension distribution, once prepared.
- Expanded safe configuration analysis without executing scanned code.

Have another idea? [Start a feature request](https://github.com/Akmalusmonov44/django-deploylint/issues/new/choose)
with a small synthetic example and the problem it would solve.
