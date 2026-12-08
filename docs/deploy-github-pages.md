# Deploying a tour to GitHub Pages

`codetour build` writes a fully static site (no server needed), so any static host works.

## Preview locally

```sh
codetour build . -o tour
codetour serve tour          # http://127.0.0.1:8000/
```

## GitHub Actions

Add `.github/workflows/tour.yml` to the repository you want to document:

```yaml
name: tour
on:
  push:
    branches: [main]
permissions:
  contents: read
  pages: write
  id-token: write
jobs:
  deploy:
    runs-on: ubuntu-latest
    environment:
      name: github-pages
      url: ${{ steps.deployment.outputs.page_url }}
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0   # git history feeds the churn ranking
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pipx install codetour-gen
      - run: codetour build . -o tour
      - uses: actions/upload-pages-artifact@v3
        with:
          path: tour
      - id: deployment
        uses: actions/deploy-pages@v4
```

In the repository settings, set **Pages → Source** to **GitHub Actions**.

Notes:

- Narration uses deterministic templates unless you set `CODETOUR_MODEL` (and, for a hosted
  endpoint, `CODETOUR_BASE_URL` and `CODETOUR_API_KEY`) as workflow environment variables.
- The site uses hash links (`#/stop/7`), so deep links work under a project sub-path such as
  `https://user.github.io/repo/`.
- The `.tours/overview.tour` file inside the site is the CodeTour export. To play the tour in VS Code,
  run `codetour export .` and commit the resulting `.tours/` directory.
