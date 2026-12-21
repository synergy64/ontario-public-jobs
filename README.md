# Ontario public jobs

One page listing job postings from Ontario municipalities, regions, aggregator job boards and the Ontario Public Service, refreshed twice a day, filtered by default to **IT** and **HR** roles.

## How it works

1. **Twice-daily scrape** (`.github/workflows/scrape.yml`, 3:07 am and 3:07 pm Toronto time): `scraper/run.py` visits every enabled source in `sources.yaml`, tags each posting by field (`scraper/classify.py`) and merges the results into `docs/data/jobs.json`. It records when each posting was first seen and marks postings removed when they disappear.
2. **Web page** (`docs/index.html`, served by GitHub Pages): search, filter by field or employer, "New since your last visit" badges, closing-soon flags, starred postings, and a source-health table.
3. **Notifications**: when new IT/HR postings appear, the workflow opens a GitHub issue listing them. GitHub emails you about new issues in repositories you watch.

A source that fails never breaks the run. Its previous postings stay listed, and the failure shows in the source-health table and the Actions log.

## One-time setup on GitHub

1. Push this folder to a new repository (e.g. `ontario-public-jobs`).
2. **Settings → Pages**: Source = *Deploy from a branch*, Branch = `main`, folder = `/docs`. (Pages on a free account needs a public repo.)
3. **Settings → Actions → General → Workflow permissions**: *Read and write permissions*.
4. **Actions → Daily job scrape → Run workflow** to do the first run now. The first run sends no notification, since every posting would count as new.
5. Watch the repo (**Watch → All activity**, or **Custom → Issues**) to get the emails.

## Sources

Every one of Ontario's 444 municipalities was checked (list from data.ontario.ca). `sources.yaml` holds each one's entry; the page's **Source health** table shows how each did in the last run.

| How it's read | Examples |
|---|---|
| `careers_page`: ordinary web page or PDFs (about 320, mostly small towns) | Goderich, Kapuskasing, West Nipissing |
| SuccessFactors | Toronto, Ottawa, Mississauga, Brampton, Halton, Richmond Hill |
| UKG, Dayforce, ADP, Workday | Windsor area, Muskoka, Markham, Milton, Whitby |
| JazzHR, HRSmart, VidCruiter, BambooHR, Avanti, Njoyn, Taleo, Workable, others | Windsor, York, Orillia, Hamilton, Welland, Oshawa, Oakville, Norfolk |
| Job boards covering many employers | Municipal World, AMCTO |

`gaps:` at the end of `sources.yaml` lists the employers that can't be covered, with the reason. They appear on the page under **Not covered** so they can be checked by hand. Most block automated visits; the tracker doesn't work around that.

`careers_page` reads job titles from pages with no fixed structure, so expect the odd miss or stray entry. Use `skip:` to silence a repeat offender. About 20 tiny townships have no careers page; their notices or home page is watched instead.

The same posting on a job board and on the employer's own site is shown once (`scraper/dedupe.py`).

## Adding a source

1. Run **Actions → Probe a careers page** with the employer's careers URL. It reports which hiring platform the site uses (Workday, iCIMS, SuccessFactors, Taleo, ADP, Dayforce…) and the job links it found.
2. Add an entry to `sources.yaml` using the matching `type`:
   - `successfactors`: `base`, `path`
   - `icims`: `base`
   - `workday`: `url` (the public `myworkdayjobs.com` careers URL)
   - `careers_page`: `url` (or `urls`), optional `skip`; try this first for a small town
   - `rss`: `url`
   - `ukg`, `dayforce`, `adp`, `avanti`, `talentpool`, `successfactors_api`, `njoyn`, `taleo`, `workable`: see the top of `scraper/adapters/feeds.py`
   - `links`: `url` (or `urls`), `link_pattern` regex, optional `columns`, `exclude_pattern`, `employer_from_text`
3. Test it: **Actions → Daily job scrape → Run workflow** with `only` set to the new id, or locally:

```bash
pip install -r requirements.txt
python -m scraper.run --dry-run --only my-new-source
```

## Pay and descriptions

`scraper/details.py` opens each new posting once (web page, PDF or the hiring system's own data). The description goes to `docs/data/text.json`, which the page's search box looks through, and `scraper/pay.py` picks out the advertised pay. `read` in `jobs.json` marks postings already opened. When a posting lists several rates, the page shows only one of them. Scanned PDFs have no text, so they can't be searched.

In the search box, every word must match, quotes keep a phrase together, and a minus sign leaves out postings that mention a word (`-senior`).

## Student jobs

Student, summer, co-op, intern and camp counsellor jobs are never shown or reported. They are recognised by title, or by a description that says the job is for students (`is_student` in `scraper/classify.py`). They stay in `jobs.json`, marked `student`, only so they aren't treated as new on every run.

## Covering blocked sites from a Mac

Some sites refuse GitHub's servers but answer a home connection. `scripts/mac_scrape.sh` scrapes just those (`--blocked`) and pushes the results; `.github/workflows/alert.yml` then opens the notification issue. macOS runs it at 3:30 am and 3:30 pm (or on waking, if asleep then) through `~/Library/LaunchAgents/com.synergy64.ontario-public-jobs.plist`, using a separate copy of this repo in `~/Library/Application Support/ontario-public-jobs`. The log is `scrape.log` in that folder.

The job signs in to GitHub with a key that only works on this repo: a fine-grained personal access token with **Contents** and **Actions** set to *Read and write*. To add or replace it, run this and paste the token when asked (nothing shows as you paste):

```bash
security add-generic-password -U -a "$USER" -s ontario-public-jobs-key -w
```

Without a key, the job uses the Mac's normal `gh` sign-in and says so in the log. If the key expires, the log shows "Could not push".

To stop it:

```bash
launchctl bootout gui/$(id -u)/com.synergy64.ontario-public-jobs; rm ~/Library/LaunchAgents/com.synergy64.ontario-public-jobs.plist
```

## Changing the fields

Edit `CATEGORIES` in `scraper/classify.py` (keyword regexes per field), the `WATCHED` list in `scraper/run.py` (which fields trigger the notification issue), and `CATS` / the default `cats` in `docs/index.html`.

## Development

```bash
pip install -r requirements.txt pytest
pytest -q
```
