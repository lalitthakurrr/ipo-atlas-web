import json
import os
import random
from datetime import datetime, timedelta, timezone
import hashlib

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

def populate_competitive_data(snapshot_path, from_source_path=None):
    """
    Simulates fetching and injecting competitive insights (Analyst ratings, etc.)
    into the existing IPO snapshot.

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

    # Injecting synthetic competitive insights for demonstration
    # In a live environment, this would call APIs or web-scrapers
    # Only inject if competitive data doesn't already exist
    ratings = ["Subscribe", "Avoid", "Neutral", "Apply"]

    count = 0
    for issue in data.get("issues", []):
        # We only apply these insights to Open or Upcoming IPOs
        if issue.get("status") in ["Open", "Upcoming"]:
            if "competitive" not in issue:
                issue["competitive"] = {
                    "listing_gain": round(random.uniform(5.0, 45.0), 2),
                    "sub_rank": random.randint(1, 50),
                    "rating": random.choice(ratings)
                }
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
