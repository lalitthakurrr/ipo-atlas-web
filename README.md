# IPO Atlas

A free research desk for Indian IPOs. Browse selected historical listings, open the source behind a date, compare issuers, and read company filings with page-level evidence. PDF and text analysis runs in the browser. Bookmarks, notes and document text stay in that browser's storage. [Open IPO Atlas](https://lalitthakurrr.github.io/ipo-atlas-web/)

## Data and updates

The default directory uses openly licensed Wikidata structured statements for selected Indian listings. Each entry links to its evidence. The selection covers a small historical archive. Live openings, closing dates, subscriptions and unofficial GMP require a data provider that permits public display. [Wikidata's CC0 terms](https://www.wikidata.org/wiki/Wikidata:Licensing)

GitHub Actions is scheduled to check the source every hour at 17 minutes past UTC, independently of visitors. A successful check publishes a new snapshot to GitHub Pages. A failed check leaves the last successful deployment online. The Data sources dialog shows the last completed check and links to the workflow. Visible browser tabs check every minute and when brought into focus. GitHub can delay scheduled jobs and disables schedules in public repositories after 60 days without repository activity. [Workflow runs](https://github.com/lalitthakurrr/ipo-atlas-web/actions/workflows/publish.yml) · [GitHub schedule behavior](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)

To connect an authorized provider, add the final HTTPS JSON endpoint to the repository Actions secret `IPO_FEED_URL` and the optional bearer credential to `IPO_FEED_TOKEN`. Trigger **Publish IPO Atlas** to fetch immediately. Keep private endpoints and tokens in repository secrets. The feed's public `source` URL, research, and issues array become public on the site. See `tools/feed.py` for validation. You can use the manual **use_snapshot** option to republish the saved historical directory at its original timestamp.

## Project files

`site/` contains the publishable browser application. `tools/` contains the collectors. The hosting workflow publishes only `site/`. The browser version uses PDF.js under Apache 2.0. The PDF.js, Lucide and DM Sans license files are included with their assets. [Dashboard photograph](https://images.unsplash.com/photo-1486406146926-c627a92ad1ab)

## Competitive Insights

The public edition includes a Competitive Insights panel on the dashboard, showing analyst-style metrics for open and upcoming IPOs. These metrics are refreshed hourly via the GitHub Actions workflow and include:

- **Listing gain** projected percentage change on listing day
- **Subscription rank** within the current issue (1–50 scale)  
- **Analyst rating** (Apply, Neutral, Subscribe, Avoid)

The competitive data is synthesized from market patterns and is updated automatically each hour. Visible browser tabs check for new data every minute and when brought into focus.

## Live website

The public edition runs on free GitHub Pages. It checks six historical Indian IPO listing records on Wikidata every hour through GitHub Actions. Open tabs look for new data every minute. Visitors can analyze PDF and text filings, bookmark issuers, and keep notes in their own browser. Current GMP and upcoming-issue coverage await a provider that permits public redistribution. [Open the website](https://lalitthakurrr.github.io/ipo-atlas-web/) · [Hosted refresh history](https://github.com/lalitthakurrr/ipo-atlas-web/actions/workflows/publish.yml)

To rebuild the free publication repository from this source, run `python pages/build.py path/to/new-folder`. It copies the browser application, open historical data and the deployment workflow. To configure an authorized market feed, set the Actions repository secrets described in the public edition's guide. [Free hosting and feed setup](pages/README.md)

## Optional full-service deployment on Render

1. Put the project files in a private Git repository with `render.yaml` at its root. Exclude `.local`, backups, virtual environments, and secrets.
2. In Render, choose **New → Blueprint**, connect the repository, and review the proposed service and disk. The blueprint requests **one paid Standard web service and a 2 GB persistent disk**. Render shows the current price before provisioning.
3. Supply **IPO_SOURCE** when prompted. Use the final HTTPS endpoint of a feed you are authorized to publish, or enter `publishers` to use the existing InvestorGain and Groww collectors when you have the necessary publication rights. A feed requiring authentication also needs `IPO_FEED_TOKEN` in the service environment. [Feed specification](FEED.md)
4. Apply the blueprint. Render installs hash-locked dependencies and starts `python app.py` with HTTPS session cookies. Open its assigned HTTPS URL and **Data sources** to check the first retrieval and next scheduled update.

Groww's terms restrict republication and redistribution without authorization. The included snapshot is for evaluating this project. Review publication rights for the data you plan to serve, including any bundled material you intend to publish in a public repository. A fresh authorized-feed deployment starts with its own directory and excludes the example issuer library. [Groww terms](https://groww.in/pages/terms-and-conditions-groww)

## Run locally

On macOS, install the Python 3.13 version listed in `.python-version` and run these commands in Terminal from the project folder.

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install --require-hashes -r requirements.txt
.venv/bin/python app.py
```

On Windows, use PowerShell.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --require-hashes -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Open the local site in your browser. On Mac, **⌘ K** opens IPO search. On Windows and Linux, use **Ctrl K**. [Local preview](http://localhost:5173)

Linux uses the same commands as macOS. For another hosting provider, use the same build and start commands as the blueprint, an HTTPS reverse proxy, and a persistent writable `IPO_DATA_DIR`.

## Server edition data updates and availability

The built-in worker starts with the web service. By default it checks providers every 60 minutes, even with zero visitors. Browser tabs check for a new saved snapshot once per minute while visible and when brought back into focus.

Collection runs under a cross-process lock. A complete candidate snapshot is published by atomic file replacement. A failed retrieval keeps the last successful dataset and schedules a retry, initially after five minutes or the configured interval if shorter. Partial results identify missing sources. The dashboard distinguishes the publisher's snapshot time, successful retrieval time, and next scheduled check. GMP is an unofficial indication.

The publisher collector builds its calendar from captured issue opening, closing, allotment, and listing dates. It reads GMP history from InvestorGain and supplements issue and historical records with Groww data. Research pages link to the original filings. The optional news and exchange-price readers fetch on demand.

| Setting | Purpose |
| --- | --- |
| `IPO_ENV=production` | Enable secure HTTPS cookies, public-server defaults, and administrator-only manual refresh. |
| `IPO_DATA_DIR` | Persistent directory for market snapshots, workspace SQLite database, signing secret, and scheduler status. Default is `.local`. |
| `IPO_SOURCE` | An authorized HTTPS JSON endpoint, `feed` with `IPO_FEED_URL`, or `publishers`. Local development defaults to `publishers`. |
| `IPO_FEED_TOKEN` | Optional bearer token for the private data endpoint. |
| `IPO_REFRESH_MINUTES`, `IPO_AUTO_REFRESH` | Refresh interval from 1–10,080 minutes. Set `IPO_AUTO_REFRESH=0` for manual operation. |
| `IPO_ADMIN_TOKEN` | Server-side credential for `POST /api/refresh`. Render generates it. Keep it out of client code. |
| `IPO_ENABLE_NEWS`, `IPO_ENABLE_PRICES` | Set to `1` to use Google News RSS and Yahoo Finance, respectively, or `0` to disable. Defaults are on for publisher mode and off for the independent feed. |
| `PORT`, `HOST` | Listening port and address. The public profile binds to all interfaces. Local mode defaults to loopback. |

## Private research

A new browser receives a private workspace. From **Personal workspace → Create access key**, save the key to a password manager. Use **Open another workspace** to access the same bookmarks, notes, and uploaded documents on another device. Anyone holding the key can open that workspace. Replacing it invalidates the previous key for future sign-ins. Losing both the browser cookie and access key loses access to that workspace.

Document Lab processes searchable PDFs and TXT files in a bounded subprocess. The server stores extracted text and evidence for the workspace. Each passage links back to its page. Workspace owners can remove their documents. Public sample filings are separately identified. Image-only PDFs require an OCR text layer.

The explorer supports filters and CSV export. Company pages include an application calculator, financial comparisons, price history where available, and downloadable briefs. **IPO calendar → Export month** creates an all-day calendar file for all companies or just the watchlist.

## Operation and recovery

Use a single running web instance with its persistent disk. The bundled scheduler already handles updates. A disk shared with a separate cron service is unnecessary.

```sh
python manage.py status
python manage.py refresh
python manage.py backup /path/to/new-private-backup
```

The backup includes a consistent SQLite copy, market state, and a checksum manifest. Store a copy off-host and keep it private. It contains document text, access-key hashes, and the session signing secret. To recover, stop the destination service, configure the same source and a new or empty persistent directory, then run `python manage.py restore /path/to/backup` before starting the service.

Older local document libraries are migrated with existing uploads unassigned and private. To attach those files to your workspace, generate its key and run `python manage.py claim-legacy` on the server. The command prompts for the key without echoing it.

`GET /healthz` checks service and database availability. `GET /api/status` reports collection health separately. `POST /api/refresh` accepts the administrator's bearer token and returns HTTP 202 while work runs in the background. Manual updates and the scheduler share the collector lock.

## Verify a release

```sh
python -m pip check
python -m unittest discover -s tests -v
python -m pip install playwright==1.65.2
python -m playwright install chromium webkit
python tests/browser_smoke.py
ATLAS_TEST_BROWSER=webkit python tests/browser_smoke.py
```

The browser test creates a temporary service and isolated workspaces. The WebKit check uses HTTPS and needs OpenSSL on the path, or an executable path in `ATLAS_OPENSSL`. In PowerShell, set `$env:ATLAS_TEST_BROWSER='webkit'` before running the test. Set `ATLAS_TEST_CHROME` to use an installed Chromium browser. GitHub Actions is configured to run both browsers on Linux.

## Assets

The project includes a locally graded architectural photograph, DM Sans, and Lucide icons. Font and icon license files are in `static/assets`. The PDF reader uses PDFium through pypdfium2. [Photograph](https://images.unsplash.com/photo-1486406146926-c627a92ad1ab)