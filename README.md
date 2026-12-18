# Ontario public jobs

One page listing job postings from Ontario municipalities, regions, aggregator job boards and the Ontario Public Service, refreshed every morning, filtered by default to **IT** and **HR** roles.

## How it works

1. **Daily scrape** (`.github/workflows/scrape.yml`, 5:17 am Toronto time): `scraper/run.py` visits every enabled source in `sources.yaml`, tags each posting by field (`scraper/classify.py`) and merges the results into `docs/data/jobs.json`. It records when each posting was first seen and marks postings removed when they disappear.
2. **Web page** (`docs/index.html`, served by GitHub Pages): search, filter by field or employer, "New since your last visit" badges, closing-soon flags, starred postings, and a source-health table.
3. **Notifications**: when new IT/HR postings appear, the workflow opens a GitHub issue listing them. GitHub emails you about new issues in repositories you watch.

A source that fails never breaks the run. Its previous postings stay listed, and the failure shows in the source-health table and the Actions log.

## One-time setup on GitHub

1. Push this folder to a new repository (e.g. `ontario-public-jobs`).
2. **Settings → Pages**: Source = *Deploy from a branch*, Branch = `main`, folder = `/docs`. (Pages on a free account needs a public repo.)
3. **Settings → Actions → General → Workflow permissions**: *Read and write permissions*.
4. **Actions → Daily job scrape → Run workflow** to do the first run now. The first run sends no notification, since every posting would count as new.
5. Watch the repo (**Watch → All activity**, or **Custom → Issues**) to get the daily emails.

## Sources

| Source | Platform | Status |
|---|---|---|
| Ontario Public Service (gojobs.gov.on.ca) | HTML links | enabled, unverified |
| AMO job bank (many small municipalities) | HTML links / PDFs | enabled, unverified |
| AMCTO job board (many small municipalities) | HTML links | enabled, unverified |
| City of Toronto | SuccessFactors | enabled, unverified |
| City of Ottawa | SuccessFactors | enabled, unverified |
| City of Mississauga | SuccessFactors | enabled, unverified |
| Region of Peel | iCIMS | enabled, unverified |
| Durham Region, Hamilton, York Region | unknown | disabled until probed |
| ~28 more cities/regions/counties | unknown | listed under `candidates:` |

"Unverified" means the scraper was written from knowledge of each platform without being able to load the live site, so the first run may show some sources as *Failed* or *No postings found*.

## Adding a source

1. Run **Actions → Probe a careers page** with the employer's careers URL (or leave blank to probe every `candidates:` entry). It reports which hiring platform the site uses (Workday, iCIMS, SuccessFactors, Taleo, ADP, Dayforce…) and the job links it found.
2. Add an entry to `sources.yaml` using the matching `type`:
   - `successfactors`: `base`, `path`
   - `icims`: `base`
   - `workday`: `url` (the public `myworkdayjobs.com` careers URL)
   - `rss`: `url`
   - `links`: `url` (or `urls`), `link_pattern` regex, optional `columns`, `exclude_pattern`, `employer_from_text`
3. Test it: **Actions → Daily job scrape → Run workflow** with `only` set to the new id, or locally:

```bash
pip install -r requirements.txt
python -m scraper.run --dry-run --only my-new-source
```

## Changing the fields

Edit `CATEGORIES` in `scraper/classify.py` (keyword regexes per field), the `WATCHED` list in `scraper/run.py` (which fields trigger the notification issue), and `CATS` / the default `cats` in `docs/index.html`.

## Development

```bash
pip install -r requirements.txt pytest
pytest -q
```
