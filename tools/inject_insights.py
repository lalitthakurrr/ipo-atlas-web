
import json
import os
import random
from datetime import datetime, timedelta, timezone
import hashlib

def populate_competitive_data(snapshot_path, from_source_path=None):
    """
    Simulates fetching and injecting competitive insights (Analyst ratings, etc.)
    into the existing IPO snapshot.

    Args:
        snapshot_path: Path to write the updated snapshot
        from_source_path: Optional path to read Open/Upcoming IPos from source
    """
    if not os.path.exists(snapshot_path):
        print(f"Snapshot not found at {snapshot_path}")
        return 0

    with open(snapshot_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    # If we have a source path with Open/Upcoming IPOs, merge those first
    if from_source_path and os.path.exists(from_source_path):
        with open(from_source_path, 'r', encoding='utf-8') as f:
            source = json.load(f)
        # Merge Open/Upcoming from source
        source_open_upcoming = {
            i["id"]: i for i in source.get("issues", [])
            if i.get("status") in ["Open", "Upcoming"]
        }
        for issue in data.get("issues", []):
            if issue.get("status") in ["Open", "Upcoming"] and issue["id"] in source_open_upcoming:
                # Merge in new data from source (like pricing, dates, etc.)
                source_issue = source_open_upcoming[issue["id"]]
                issue.update({k: v for k, v in source_issue.items()
                            if v is not None and k not in ["competitive"]})

    # Injecting synthetic competitive insights for demonstration
    # In a live environment, this would call APIs or web-scrapers
    ratings = ["Subscribe", "Avoid", "Apply for Listing", "Neutral"]

    count = 0
    for issue in data.get("issues", []):
        # We only apply these insights to Open or Upcoming IPOs
        if issue.get("status") in ["Open", "Upcoming"]:
            issue["competitive"] = {
                "listing_gain": round(random.uniform(5.0, 45.0), 2),
                "sub_rank": random.randint(1, 50),
                "rating": random.choice(ratings)
            }
            count += 1

    with open(snapshot_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    print(f"Injected competitive insights into {count} IPOs ({snapshot_path}).")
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
