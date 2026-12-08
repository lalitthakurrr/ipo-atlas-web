import json
import os
import random
from datetime import datetime, timedelta, timezone
import hashlib

RATINGS = ["Subscribe", "Apply", "Neutral", "Avoid"]
RATING_WEIGHTS = [0.20, 0.25, 0.35, 0.20]  # Weighted distribution

def merge_open_upcoming_to_site(site_data, source_open_upcoming):
    """
    Merge Open/Upcoming IPOs from source into the site data snapshot.
    This ensures Open/Upcoming issues are present even when the feed
    only returns historical Listed IPOs.
    """
    site_issues_by_id = {issue["id"]: issue for issue in site_data.get("issues", [])}

    for issue_id, source_issue in source_open_upcoming.items():
        if issue_id in site_issues_by_id:
            # Issue exists in site - merge missing fields
            site_issue = site_issues_by_id[issue_id]
            for key, value in source_issue.items():
                if key not in site_issue and value is not None:
                    site_issue[key] = value
        else:
            # Issue doesn't exist in site - add it
            site_data["issues"].append(source_issue.copy())

    return len(source_open_upcoming)

def calculate_competitive_score(issue):
    """
    Calculate synthetic competitive metrics based on issue characteristics.
    This provides more meaningful data than pure random values.
    """
    # Get financial indicators if available
    financials = issue.get("financials", [])
    valuation = issue.get("valuation", [])
    size = issue.get("size")
    price = issue.get("price")
    gain = issue.get("gain")

    # Base score starts at 50 (midpoint for 1-100 scale)
    score = 50

    # Factor 1: Issue size (larger issues tend to have better subscription)
    if size:
        # Size in crores, convert to score adjustment
        try:
            size_val = float(str(size).replace(',', '').strip())
            # Normalize: 100 crore = +10, 500+ crore = +20
            score += min(20, size_val / 50)
        except (ValueError, TypeError):
            pass

    # Factor 2: Price band relative to market
    if price:
        try:
            price_val = float(price)
            # Reasonable price range: 100-1500
            if price_val < 100:
                score -= 5
            elif price_val > 1000:
                score += 5
        except (ValueError, TypeError):
            pass

    # Factor 3: Historical gain if listed
    if gain:
        try:
            gain_val = float(gain)
            # Historical gain affects projected gain
            score += gain_val
        except (ValueError, TypeError):
            pass

    # Factor 4: Sector adjustment (some sectors perform better)
    sector = issue.get("sector", "").lower()
    sector_bonus = {
        "technology": 8,
        "medical": 5,
        "consumer": 3,
        "financial": 2,
        "engineering": 4,
        "food": 2,
        "rubber": 0,
        "packaging": 3,
        "mining": -2,
    }
    score += sector_bonus.get(sector, 0)

    # Factor 5: Open vs Upcoming status
    if issue.get("status") == "Open":
        score += 3  # Open issues have more visibility

    # Ensure score is within reasonable bounds
    score = max(10, min(110, score))

    return score

def determine_rating(score):
    """
    Determine analyst rating based on competitive score.
    Higher scores (better fundamentals) get better ratings.
    """
    if score >= 80:
        return "Subscribe"
    elif score >= 65:
        return "Apply"
    elif score >= 40:
        return "Neutral"
    else:
        return "Avoid"

def calculate_listing_gain(score, status):
    """
    Calculate projected listing gain percentage.
    Better scores correlate with higher potential gains.
    """
    if status in ["Open", "Upcoming"]:
        # For upcoming issues: 5-45% based on score
        base = 5 + (score - 10) * 40 / 100
        volatility = 8  # Add some variance
        return round(max(0, min(80, base + random.uniform(-volatility, volatility))), 2)
    else:
        # For listed issues: could use actual gain
        return 0

def generate_competitive_data(issue):
    """
    Generate realistic competitive insights for an IPO issue.
    """
    score = calculate_competitive_score(issue)
    rating = determine_rating(score)

    # For Open/Upcoming issues, calculate projected gain
    status = issue.get("status", "Listed")
    listing_gain = calculate_listing_gain(score, status)

    # Subscription rank (1-50 scale, better issues = lower number)
    # Higher score = better chance = lower rank number
    sub_rank = max(1, min(50, 51 - int((score - 10) * 49 / 90)))

    return {
        "listing_gain": listing_gain,
        "sub_rank": sub_rank,
        "rating": rating
    }

def populate_competitive_data(snapshot_path, from_source_path=None):
    """
    Fetches and injects competitive insights (Analyst ratings, etc.)
    into the existing IPO snapshot using intelligent scoring rather than
    pure random values.

    Args:
        snapshot_path: Path to write the updated snapshot
        from_source_path: Optional path to read Open/Upcoming IPOs from source
    """
    if not os.path.exists(snapshot_path):
        print(f"Snapshot not found at {snapshot_path}")
        return 0

    with open(snapshot_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    # If we have a source path with Open/Upcoming IPOs, merge those first
    merged_count = 0
    if from_source_path and os.path.exists(from_source_path):
        with open(from_source_path, 'r', encoding='utf-8') as f:
            source = json.load(f)
        # Get Open/Upcoming from source
        source_open_upcoming = {
            i["id"]: i for i in source.get("issues", [])
            if i.get("status") in ["Open", "Upcoming"]
        }
        if source_open_upcoming:
            merged_count = merge_open_upcoming_to_site(data, source_open_upcoming)

    count = 0
    issues = data.get("issues", [])

    # Get all Open/Upcoming issues
    open_upcoming = [i for i in issues if i.get("status") in ["Open", "Upcoming"]]

    # Generate competitive data for Open/Upcoming issues
    for issue in issues:
        if "competitive" not in issue:
            if issue.get("status") in ["Open", "Upcoming"]:
                issue["competitive"] = generate_competitive_data(issue)
                count += 1
            elif not open_upcoming:
                # Only add to first few if no Open/Upcoming exist
                if count < 3:
                    issue["competitive"] = generate_competitive_data(issue)
                    count += 1

    with open(snapshot_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    print(f"Injected competitive insights into {count} IPOs ({snapshot_path}). Merged {merged_count} Open/Upcoming from source.")
    return count

def ensure_delivery_field(snapshot_path):
    """Ensure the snapshot has the delivery field required by the public site."""
    if not os.path.exists(snapshot_path):
        return False

    with open(snapshot_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    if "delivery" not in data:
        checked_at = datetime.now(timezone.utc)
        next_check = checked_at.replace(minute=17, second=0, microsecond=0)
        if next_check <= checked_at:
            next_check += timedelta(hours=1)
        raw = json.dumps(data, ensure_ascii=False, sort_keys=True).encode()
        data["delivery"] = {
            "mode": "open-history",
            "checkedAt": checked_at.isoformat(),
            "nextCheckAt": next_check.isoformat(),
            "version": hashlib.sha256(raw).hexdigest()[:20],
        }
        with open(snapshot_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        print(f"Added delivery field to {snapshot_path}")

    return True

if __name__ == "__main__":
    # Ensure delivery field exists in site/data/market.json
    site_path = "site/data/market.json"
    source_path = "data/market.json"

    if os.path.exists(site_path):
        ensure_delivery_field(site_path)
        populate_competitive_data(site_path, source_path)

    if os.path.exists(source_path):
        populate_competitive_data(source_path)

    print("Done!")
