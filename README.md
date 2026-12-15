# LiffnerLab website

The website of the Liffner Lab, School of Biological Sciences, Adelaide University.

## Editing the site

Almost everything is in the text files in [`data/`](data/). Edit one on GitHub
(open the file, tap the pencil icon, make your change, then "Commit changes")
and the live site updates itself within a couple of minutes.

| To change… | Edit |
|---|---|
| Lab name, title, contact details, funders, home page images | `data/site.yml` |
| Research themes | `data/research.yml` |
| Expansion microscopy resources and datasets | `data/expansion.yml` |
| Lab members and alumni | `data/people.yml` |
| Which papers are featured on the home page | `data/featured.yml` (list of DOIs) |
| The ExM workshop page, its file groups and the per-format download zips | `data/workshop.yml` (files live in `static/workshop/ExM_Workshop_Resources/`) |

Text between `*asterisks*` is shown in italics, and `[text](https://link)` makes a link.

**Images:** upload them to [`static/images/`](static/images/) ("Add file" → "Upload files"),
then put the file name in the matching line in `data/`.

**Publications** are fetched automatically from ORCID every time the site is built,
and at least once a week. To refresh straight away, open the Actions tab,
choose "Build and publish website", and tap "Run workflow".

**Colours and fonts** are set at the top of `static/style.css`.

## How it works

`build.py` reads the files in `data/`, fetches the publication list from ORCID
(using `data/publications_fallback.json` if ORCID can't be reached) and fills in
the page templates in `templates/`. The GitHub Action in `.github/workflows/`
runs it and publishes the result to GitHub Pages.

To build locally: `pip install -r requirements.txt && python build.py`, then open `_site/index.html`.
