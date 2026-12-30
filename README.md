# CU BEAM website

Source of <https://cu-beam.github.io>, the website of CU BEAM (Boulder Earth AI and Modeling) at the
University of Colorado Boulder. Built with [Hugo](https://gohugo.io/), with no external theme.

## Editing content

| To change | Edit |
|---|---|
| People | `data/people.yaml` (only people who have agreed to be listed; this repository is public); photos in `assets/people/` |
| Research areas | `data/research.yaml` |
| Activity areas (homepage and About) | `data/activities.yaml` |
| Publications, software, courses, tutorials | `data/resources.yaml` |
| News and events | add `content/news/<slug>.md` with `title`, `date` and `description` front matter |
| Page text | `content/*.md` |
| Site description, contact email, menu | `hugo.toml` |
| PDFs and slides | put files in `static/files/` and link to `/files/<name>.pdf` |

Hugo does not publish a news post dated in the future. For an upcoming event, set `date` to the day of
the announcement and give the event date in the text.

## Previewing

```sh
brew install hugo   # v0.165.0 extended, matching .github/workflows/deploy.yml
hugo server         # http://localhost:1313
```

## Publishing

Open a pull request against `main`. Merging it rebuilds and publishes the site through GitHub Actions.

## Homepage banner

The animated map shows a ten-day forecast from ECMWF's machine-learned AIFS model, then CMIP6 climate
projections by decade (SSP2-4.5), as temperature relative to 1990–2019. The page states the forecast's start date.

GitHub Actions fetches a new forecast every day at 12:23 UTC and republishes the site
(`.github/workflows/deploy.yml`). The new forecast is kept in the Actions cache, not committed, so
`assets/data/region.json` holds the projections and an older forecast used only if the cache is empty.

- If a refresh fails, the site keeps its last forecast and the run is marked as failed. To retry, open
  Actions, choose "Deploy site to GitHub Pages", then "Run workflow".
- GitHub turns off scheduled runs in public repositories after 60 days without repository activity.
  Turn them back on from the same page.

To rebuild the data by hand:

```sh
pip install -r scripts/requirements.txt
python scripts/make_banner_data.py --forecast   # about 6 minutes; omit --forecast to rebuild everything
```

The caption must keep its credits to Open-Meteo, ECMWF and Copernicus ERA5.

## Font

[Archivo](https://github.com/Omnibus-Type/Archivo), SIL Open Font License 1.1
(`static/fonts/Archivo-LICENSE.txt`).
