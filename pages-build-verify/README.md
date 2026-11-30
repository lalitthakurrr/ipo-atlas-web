# IPO Atlas

A free research desk for Indian IPOs. Check which offers are open, read issuer financials against the original prospectus, follow GMP indications and look up past listings. [Open IPO Atlas](https://lalitthakurrr.github.io/ipo-atlas-web/) · [IPO calendar](https://lalitthakurrr.github.io/ipo-atlas-web/#calendar) · [GMP tracker](https://lalitthakurrr.github.io/ipo-atlas-web/#gmp) · [IPO archive](https://lalitthakurrr.github.io/ipo-atlas-web/#archive)

![IPO Atlas research desk showing open and upcoming offerings](docs/overview.png)

## Research coverage

| Area | How it works |
| --- | --- |
| Open and upcoming IPOs | SEBI red herring prospectuses, selected direct SME filings and NSE offer schedules. The website calculates bidding status by Indian calendar date. Opening and closing times within a day depend on the broker and issue. |
| Company research | Compare issuers and open their filings. Where the collector can identify units and annual reporting periods, it extracts revenue and profit in ₹ crore and links to the exact PDF page. |
| GMP | The attributed GMP IPO Watch widget displays its own update time. The tracker also shows individually timestamped observations, dated figures reported in headlines and a link to InvestorGain. An empty quote means unavailable. GMP is unofficial. |
| Past listings | Recent filed offers are matched by company name to a subsequent NSE admission. Selected older entries link to their Wikidata exchange-admission records. Archive coverage varies by exchange and year. |
| Press and technicals | Open and upcoming issues have issuer-matched press reports. Recent confirmed listings also have debut coverage. Listed NSE issuers link to exchange history and TradingView charts. Import daily closing prices to calculate 20- and 50-session moving averages and annualized volatility in your browser. |
| Personal workspace | Read searchable PDF or TXT filings in Document Lab, follow excerpts back to pages, save issuers, compare offers and export a monthly calendar. Filings, bookmarks and notes stay in the visitor’s browser. |

## Refresh and publication

GitHub Actions schedules an hourly check at minute 17 UTC (minute 47 IST). Open browser tabs look for a newer publication every minute and when refocused. Each publication retains its underlying source dates. A delayed source can retain its previous verified records with a warning. A failed deployment leaves the previous website available. The quote widget fetches directly from its publisher when opened. Individual dated observations keep their original reporting times. [Refresh history](https://github.com/lalitthakurrr/ipo-atlas-web/actions/workflows/publish.yml)

## Run locally

With Python 3.13 installed, run these from the repository root.

```sh
python -m http.server 8000 --directory site
```

Open the local dashboard at port 8000. To refresh the public snapshot locally, use a virtual environment and run the following commands.

```sh
python -m pip install --require-hashes -r tools/requirements.txt
python tools/refresh_public.py
```

## Deploy

Enable **Settings → Pages → GitHub Actions**, then run **Publish IPO Atlas**. The workflow publishes only the `site/` directory. The manual **use_snapshot** option publishes the saved snapshot with its source timestamps. GitHub may delay scheduled jobs and disables scheduled workflows in public repositories after 60 days of inactivity. [GitHub scheduling](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)

An optional authorized provider can supply its own directory, GMP history, subscriptions and financials. Set the final HTTPS endpoint as the Actions secret `IPO_FEED_URL` and its optional bearer credential as `IPO_FEED_TOKEN`. Data supplied through this option is published to visitors. The default filing-based edition requires no API key.

Source links accompany each record. The app includes notices for PDF.js, Lucide and DM Sans under `site/static/assets/`. [Wikidata structured data terms](https://www.wikidata.org/wiki/Wikidata:Licensing) · [GMP widget documentation](https://github.com/gmpipowatch/indian-ipo-gmp-tracker) · [Dashboard photo](https://images.unsplash.com/photo-1486406146926-c627a92ad1ab)
