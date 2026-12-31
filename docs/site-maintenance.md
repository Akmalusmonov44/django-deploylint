# Project website maintenance

The site is a static, dependency-free website in `docs/`. It uses the project's
original logo and the verified screenshot and synthetic report released with
v0.3.0. Neither the site nor the example reports upload application code.
No analytics or scripts from third parties are included.

## Preview locally

Run this command in the repository root:

```sh
python -m http.server 8000 --directory docs
```

Open `http://localhost:8000/` in a browser.

## Publish using GitHub Pages

In repository Settings → Pages, select **Deploy from a branch**, then `main`
and `/docs`, and save. GitHub builds the site using the branch as the
publishing source. The `.nojekyll` file disables Jekyll preprocessing.

The expected project URL is
`https://akmalusmonov44.github.io/django-deploylint/`.
Wait for GitHub to report the actual published address before announcing it.

## Update the site

Update `index.html`, `assets/site.css`, and `assets/site.js` together.
For a new release, review version references and install commands, generate
fresh synthetic reports, update screenshot assets, and verify the download links.
Do not include production project reports or secrets.

Run the Website checks workflow or, after installing Playwright and Chromium,
run `python scripts/check_site.py` for browser interaction tests and previews.
