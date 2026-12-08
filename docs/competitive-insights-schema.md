# Competitive Insights Schema

This document describes the competitive insights data structure injected into IPO issues by the `tools/inject_insights.py` module.

## Overview

Competitive insights provide real-time analyst sentiment and listing performance metrics to help users compare IPOs. The data is generated synthetically based on issue characteristics (size, sector, pricing, status) rather than purely random values.

## Data Structure

Add the `competitive` object to any IPO issue to include competitive insights:

```json
{
  "id": "issue-id",
  "name": "Company Name Limited",
  "status": "Open",
  "sector": "technology",
  "...": "...",
  "competitive": {
    "listing_gain": 25.5,
    "sub_rank": 12,
    "rating": "Subscribe"
  }
}
```

## Field Descriptions

### `listing_gain` (number, optional)

Projected listing gain percentage for Open/Upcoming issues. A positive value indicates expected appreciation between the issue price and the first listed trading price.

- **Type**: `number` (float, 0-80)
- **Default**: `0` for Listed issues
- **Generated for**: Open and Upcoming status issues
- **Calculation**: Based on competitive score, with variance for realism

### `sub_rank` (number, optional)

Subscription rank (1-50 scale). Lower numbers indicate better subscription prospects. Rank 1 is the most subscribed.

- **Type**: `number` (integer, 1-50)
- **Generation**: Inverse relationship with competitive score
  - Higher score → Lower rank number (better position)

### `rating` (string, optional)

Analyst rating based on the competitive score:

| Score Range | Rating   | CSS Class    | Description                                  |
|-------------|----------|--------------|----------------------------------------------|
| 80+         | Subscribe| positive     | High confidence, recommended for subscription |
| 65-79       | Apply    | positive     | Moderate confidence, worth applying         |
| 40-64       | Neutral  | neutral      | Mixed signals, evaluate carefully           |
| < 40        | Avoid    | negative     | Low confidence, not recommended               |

- **Type**: `string` (one of: "Subscribe", "Apply", "Neutral", "AVOID")

## Score Calculation Factors

The underlying competitive score (0-100) is calculated based on:

| Factor           | Impact | Notes                                    |
|------------------|--------|------------------------------------------|
| Issue Size       | +0-20  | Larger issues get boost (up to 500+ crore) |
| Price Band       | ±5     | Price < 100 or > 1000 gets adjustment     |
| Historical Gain  | +gain  | Listed issues carry forward their gain   |
| Sector Bonus     | ±8     | Technology/Medical sectors get bonuses   |
| Status           | +3     | Open issues have slight premium          |

## API Usage

### Python

```python
from tools.inject_insights import populate_competitive_data

# Inject competitive insights into a snapshot
count = populate_competitive_data("site/data/market.json")

# Or merge from a source feed
count = populate_competitive_data(
    "site/data/market.json",
    from_source_path="data/market.json"
)
```

### JavaScript (Frontend)

```javascript
// Access competitive data from issue object
const comp = issue.competitive || {};
if (comp.rating) {
  console.log(`Rating: ${comp.rating}`);
  console.log(`Projected gain: ${comp.listing_gain}%`);
  console.log(`Subscription rank: #${comp.sub_rank}`);
}
```

## CSS Classes

The following CSS classes apply to competitive insights:

| Class          | Purpose                           |
|----------------|-----------------------------------|
| `.public-insight-card` | Card container                |
| `.insight-header`      | Header with rating badge        |
| `.insight-rating`      | Rating badge (positive/neutral/negative) |
| `.insight-metrics`     | Metrics grid                    |
| `.metric-label`        | Metric label (e.g., "Projected Gain") |
| `.metric-value`        | Numeric value                   |
| `.positive`            | Positive/negative gain class    |

## Notes

1. **Synthetic Data**: Insights are generated algorithmically. In production, these would come from real analyst ratings, grey market premiums, and subscription data.

2. **Persistence**: Competitive insights are only added to Open/Upcoming issues. Listed issues do not receive projected gain values.

3. **Merge Behavior**: When merging from a source feed, open issues are only added if they don't already exist in the snapshot (no duplicates).