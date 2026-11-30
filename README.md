# IPO Atlas

A free research desk for Indian IPOs. Browse selected historical listings, open the source behind a date, compare issuers, and read company filings with page-level evidence. PDF and text analysis runs in the browser. Bookmarks, notes and document text stay in that browser’s storage. [Open IPO Atlas](https://lalitthakurrr.github.io/ipo-atlas-web/)

## Data and updates

The default directory uses openly licensed Wikidata structured statements for selected Indian listings. Each entry links to its evidence. The selection covers a small historical archive. Live openings, closing dates, subscriptions and unofficial GMP require a data provider that permits public display. [Wikidata’s CC0 terms](https://www.wikidata.org/wiki/Wikidata:Licensing)

GitHub Actions is scheduled to check the source every hour at 17 minutes past UTC, independently of visitors. A successful check publishes a new snapshot to GitHub Pages. A failed check leaves the last successful deployment online. The Data sources dialog shows the last completed check and links to the workflow. Visible browser tabs check every minute and when brought into focus. GitHub can delay scheduled jobs and disables schedules in public repositories after 60 days without repository activity. [Workflow runs](https://github.com/lalitthakurrr/ipo-atlas-web/actions/workflows/publish.yml) · [GitHub schedule behavior](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)

To connect an authorized provider, add the final HTTPS JSON endpoint to the repository Actions secret `IPO_FEED_URL` and the optional bearer credential to `IPO_FEED_TOKEN`. Trigger **Publish IPO Atlas** to fetch immediately. Keep private endpoints and tokens in repository secrets. The feed’s public `source` URL, research, and issues array become public on the site. See `tools/feed.py` for validation. You can use the manual **use_snapshot** option to republish the saved historical directory at its original timestamp.

## Project files

`site/` contains the publishable browser application. `tools/` contains the collectors. The hosting workflow publishes only `site/`. The browser version uses PDF.js under Apache 2.0. The PDF.js, Lucide and DM Sans license files are included with their assets. [Dashboard photograph](https://images.unsplash.com/photo-1486406146926-c627a92ad1ab)
