
import json
import os
import random

def populate_competitive_data(snapshot_path):
    """
    Simulates fetching and injecting competitive insights (Analyst ratings, etc.)
    into the existing IPO snapshot.
    """
    if not os.path.exists(snapshot_path):
        print(f"Snapshot not found at {snapshot_path}")
        return

    with open(snapshot_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    # Injecting synthetic competitive insights for demonstration
    # In a live environment, this would call APIs or web-scrapers
    ratings = ["Subscribe", "Avoid", "Apply for Listing", "Neutral"]

    for issue in data.get("issues", []):
        # We only apply these insights to Open or Upcoming IPOs
        if issue.get("status") in ["Open", "Upcoming"]:
            issue["competitive"] = {
                "listing_gain": round(random.uniform(5.0, 45.0), 2),
                "sub_rank": random.randint(1, 50),
                "rating": random.choice(ratings)
            }

    with open(snapshot_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    print(f"Successfully injected competitive insights into {len(data.get('issues', []))} IPOs.")

if __name__ == "__main__":
    # Pointing to the market data file
    target = os.path.join("data", "market.json")
    populate_competitive_data(target)
