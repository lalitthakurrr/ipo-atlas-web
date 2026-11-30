# IPO Atlas release report

**30 November 2026 · India Standard Time**

IPO Atlas is running locally and packaged for an always-on web service. At 09:54 IST the local collector completed an unattended publisher refresh covering **143 IPOs**. It recorded two changes in reported GMP and returned zero source warnings. The directory included 2 open issues, 6 upcoming, 1 closed pending listing, and 134 past listings. These counts describe that retrieval. Individual quotes carry their own publisher update times.

## What updates automatically?

| Data | Source and timing |
| --- | --- |
| GMP and history | In publisher mode the server checks InvestorGain hourly and merges dated observations with the saved history. GMP is an unofficial dealer indication. |
| Website calendar | The site builds opening, closing, allotment and listing events from the market snapshot. Revised dates appear after a successful collection. An exported `.ics` file contains the dates at download time. |
| Company research and past issues | The collector reads offer terms and financials from issue pages and uses Groww for additional company and listing records. Some historical records load their detailed research when opened. Coverage varies by issuer. |
| Exchange technicals | For listed issuers with a linked NSE symbol, the research page requests daily closes from Yahoo Finance and calculates moving averages and volatility where sufficient price history exists. |
| Press and rumours | The research page requests Google News RSS, links to the publisher, and flags headlines with speculative wording. A user can save a claim with its source in their private notes. |
| Uploaded filings | On upload or import, Document Lab searches the document text for evidence about the business, financials, risks, use of proceeds, debt and governance. A reader can inspect each cited page. Image-only scans need an OCR text layer. |

The hourly worker runs while the service is online, even with zero visitors. Visible tabs check for new data every minute and on focus. A failed retrieval keeps the last successful snapshot and triggers a retry. The **Data sources** panel reports the last success, warnings, and next check. For an independent deployment, an authorized HTTPS feed can supply the directory, premiums, dates, and company fundamentals. [Feed format](FEED.md)

## Release checks

| Check | Observed result |
| --- | --- |
| Fresh Linux service | Installed locked dependencies on Python 3.13.18 and collected 143 real issuers without a browser triggering collection. |
| Alternate data source | A local authenticated HTTPS test feed delivered two scheduled snapshots. The second changed the displayed data and history. |
| Backend regressions | All 11 tests passed on Windows and Linux. They cover private filings, workspace key recovery and rotation, scheduler retries, concurrent collection, backup and restore, and production controls. |
| Browser workflows | Chromium and WebKit passed file upload, private workspace isolation, watchlist, comparison, and calendar export checks on Windows. WebKit used HTTPS with production cookies. Custom-feed checks covered year ordering and source attribution. |
| MacBook layout | Chromium and WebKit displayed the dashboard at seven viewport widths from 390 to 1728 CSS pixels. Measured module gaps were 20 px on wide screens, 16 px in compact windows, and 12 px on phones. Command-K search worked with the Mac shortcut hint. A physical Mac running Safari remains untested. |
| macOS installation | All 17 hash-locked Python 3.13 dependencies resolved as binary wheels for macOS 14 on Apple Silicon and Intel. These checks covered package availability. The native macOS service still awaits a runtime test. |
| Full prospectus | The isolated reader extracted 282,604 words from all 505 pages of Foodlink’s red herring prospectus. All 18 selected passages matched the cited page text. This check establishes that readers can trace the excerpts to the filing. |
| On-demand sources | The local service retrieved 125 daily closes for Swiggy and eight press headlines for Foodlink. |
| Deployment configuration | The Render blueprint passed schema validation. The release includes a GitHub Actions workflow for backend and browser checks. |

## Free public deployment

The GitHub Pages edition went live on 30 November 2026. The first hosted workflow retrieved six CC0 historical Indian IPO listing records and successfully published the site. The public URL, source panel, archive, PDF upload and persistence, GMP coverage message, and phone layout passed checks in Chromium and WebKit. The full 505-page prospectus also passed the browser-local reader in both engines. [Public site](https://lalitthakurrr.github.io/ipo-atlas-web/) · [First successful hosted refresh](https://github.com/lalitthakurrr/ipo-atlas-web/actions/runs/46356830512)

The public workflow is scheduled hourly at minute 17 UTC, or minute 47 IST. GitHub may delay a run. Failed checks leave the last successful release online. This edition stores private filings and watchlists locally in each browser. The six historical dates refresh automatically. The directory needs an authorized provider for new live issues, GMP, and future issue dates. [Public implementation and configuration](pages/README.md)

## Optional full-service hosting

The blueprint targets **one paid Render Standard service with a 2 GB persistent disk**. The disk keeps market history, documents and private workspaces across restarts. The release ZIP contains the application, tests, a sample market snapshot and an indexed public filing. Keep the sample material in a private repository for evaluation.

1. Choose a feed or publisher data you have permission to redistribute. Publication rights for the bundled publisher data have yet to be confirmed. [Publisher terms](https://groww.in/pages/terms-and-conditions-groww)
2. Extract the ZIP into a private Git repository. Connect that repository to Render as a Blueprint and set `IPO_SOURCE` to the chosen source. Review the hosting and disk costs before applying.
3. Once Render supplies an HTTPS URL, open `/healthz` and **Data sources**. Confirm the first successful collection and the next scheduled check. Private workspaces depend on keeping the disk and its signing secret when redeploying.

The full Flask application also runs locally with its publisher collectors. A paid host and synchronized server workspaces remain an optional deployment. [Deployment and backup instructions](README.md)
