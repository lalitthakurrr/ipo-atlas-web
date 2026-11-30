# Market feed format

Set `IPO_SOURCE` to the final HTTPS URL of a full JSON snapshot. Alternatively, set `IPO_SOURCE=feed` and supply `IPO_FEED_URL`. Put an optional bearer token in `IPO_FEED_TOKEN` on the server. The collector sends the token to that endpoint and rejects redirects. The public interface displays the publisher link supplied in the JSON.

The example uses illustrative values and the reserved example.com domain.

```json
{
  "asOf": "2026-11-30T09:30:00+05:30",
  "source": "https://example.com/ipo-coverage",
  "issues": [
    {
      "id": "example-issuer",
      "name": "Example Issuer",
      "board": "Mainboard",
      "status": "Open",
      "provider": "Your data publisher",
      "source": "https://example.com/ipo-coverage/example-issuer",
      "low": 190,
      "price": 200,
      "lot": 75,
      "minLots": 1,
      "size": 300,
      "gmp": 20,
      "updated": "30 Nov 09:15 IST",
      "gmpSource": "https://example.com/grey-market/example-issuer",
      "history": [{"date": "2026-11-30", "value": 20}],
      "open": "2026-11-30",
      "close": "2026-12-02",
      "allot": "2026-12-03",
      "listing": "2026-12-07"
    }
  ]
}
```

## Required fields

A snapshot supplies a timezone-qualified `asOf`, a public HTTPS `source`, and a nonempty `issues` array. Every issue supplies a stable unique `id`, `name`, `board`, `provider`, and `status`. Supported statuses are `Upcoming`, `Open`, `Closed`, and `Listed`. Issue IDs can contain letters, numbers, underscores, and hyphens.

Send the full directory you want displayed, including historical listings. Each accepted snapshot replaces the previous feed directory. Preserve IDs across status changes so saved research stays linked to the same issuer. The website calendar follows feed updates. Each downloaded calendar file contains the dates available at export time.

## Optional research fields

| Fields | Representation |
| --- | --- |
| `low`, `price`, `gmp`, `listingPrice` | Rupees per share. `price` is the upper or final issue price. |
| `size`, `fresh`, `ofs` | INR crore. |
| `lot`, `minLots`, `subscription`, `gain` | Shares per lot, minimum number of lots, demand multiple, and listing gain in percentage points. |
| `open`, `close`, `allot`, `listing` | ISO calendar dates. |
| `history`, `subscriptions` | Dated GMP observations and category-to-demand-multiple mapping. |
| `about`, `sector`, `registrar`, `symbol` | Business description, sector, registrar, and NSE short symbol. |
| `financials`, `valuation`, `peers` | Row arrays with column headings in row one. Annual metrics use labels such as `31 Mar 2026`, `Total Income`, and `Profit After Tax`. |
| `objects`, `risks`, `strengths` | Proceeds rows of description and amount in crore, and lists of sourced observations. |
| `docs` | Objects containing `label` and a public HTTPS `url`. Eligible filing publishers support direct import. Other filings can be uploaded. |
| `researchAt`, `quoteFetchedAt`, `subUpdated` | Timezone-qualified source timestamps. `updated` accepts the publisher's display label. |

Use JSON numbers or null for numeric fields. Unknown premiums should use null. A delayed, invalid, or regressive feed leaves the last accepted snapshot available. The feed endpoint and its credentials belong in hosting settings. The public source and document links belong in the data.

