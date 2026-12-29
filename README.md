# CU BEAM website

Source of <https://cu-beam.github.io>, the website of CU BEAM (Boulder Earth AI and Modeling) at the
University of Colorado Boulder. Built with [Hugo](https://gohugo.io/), with no external theme.

## Editing content

| To change | Edit |
|---|---|
| People | `data/people.yaml` (only people who have agreed to be listed; this repository is public) |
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

## Homepage terrain banner

`scripts/make_transect.py` samples USGS 3D Elevation Program data (public domain) along 40° N and
averages it to grid spacings of 16, 8, 4, 2 and 1 km. The result is stored in `data/transect.json`, so
the script (which needs NumPy) is only re-run to change the transect.

## Font

[Archivo](https://github.com/Omnibus-Type/Archivo), SIL Open Font License 1.1
(`static/fonts/Archivo-LICENSE.txt`).
