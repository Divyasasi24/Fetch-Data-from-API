"""
TrendPulse – Task 1: Fetch Data from HackerNews API
=====================================================
Fetches the top 500 HackerNews stories, assigns each one to a category
based on keyword matching in the title, and saves up to 25 stories per
category (125 total) to a dated JSON file in the data/ folder.

Pipeline position:  Task 1 → Task 2 → Task 3 → Task 4
Output:             data/trends_YYYYMMDD.json
"""

import requests
import json
import os
import time
from datetime import datetime

# ── Configuration ──────────────────────────────────────────────────────────────

BASE_URL = "https://hacker-news.firebaseio.com/v0"
HEADERS  = {"User-Agent": "TrendPulse/1.0"}   # polite identification header

MAX_STORIES_PER_CATEGORY = 25   # cap per bucket → 125 stories maximum
TOP_STORIES_LIMIT        = 500  # how many IDs to pull from /topstories

# Category → keywords (all comparisons are case-insensitive)
CATEGORIES = {
    "technology":    ["ai", "software", "tech", "code", "computer",
                      "data", "cloud", "api", "gpu", "llm"],
    "worldnews":     ["war", "government", "country", "president",
                      "election", "climate", "attack", "global"],
    "sports":        ["nfl", "nba", "fifa", "sport", "game", "team",
                      "player", "league", "championship"],
    "science":       ["research", "study", "space", "physics", "biology",
                      "discovery", "nasa", "genome"],
    "entertainment": ["movie", "film", "music", "netflix", "game",
                      "book", "show", "award", "streaming"],
}

# ── Helpers ────────────────────────────────────────────────────────────────────

def get_top_story_ids(limit: int) -> list[int]:
    """
    Fetch the list of current top-story IDs from HackerNews.
    Returns the first `limit` IDs, or an empty list on failure.
    """
    url = f"{BASE_URL}/topstories.json"
    try:
        response = requests.get(url, headers=HEADERS, timeout=10)
        response.raise_for_status()          # raise on 4xx / 5xx
        ids = response.json()
        return ids[:limit]
    except requests.RequestException as e:
        print(f"[ERROR] Could not fetch top story IDs: {e}")
        return []


def get_story(story_id: int) -> dict | None:
    """
    Fetch a single story object by ID.
    Returns the parsed dict, or None if the request fails.
    """
    url = f"{BASE_URL}/item/{story_id}.json"
    try:
        response = requests.get(url, headers=HEADERS, timeout=10)
        response.raise_for_status()
        return response.json()
    except requests.RequestException as e:
        # Don't crash – just warn and keep going
        print(f"[WARNING] Failed to fetch story {story_id}: {e}")
        return None


def assign_category(title: str) -> str | None:
    """
    Check the story title (case-insensitive) against each category's keywords.
    Returns the first matching category name, or None if no match is found.

    We iterate categories in definition order so 'technology' is checked
    before 'entertainment' – avoiding a 'game' title landing in the wrong bucket.
    """
    title_lower = title.lower()
    for category, keywords in CATEGORIES.items():
        for keyword in keywords:
            # Use word-boundary-style check: look for keyword as a substring
            if keyword in title_lower:
                return category
    return None   # uncategorised – will be skipped


def extract_fields(story: dict, category: str) -> dict:
    """
    Pull only the 7 required fields out of the raw HackerNews story object.
    Missing HN fields default to safe values (0 / empty string).
    """
    return {
        "post_id":       story.get("id"),
        "title":         story.get("title", ""),
        "category":      category,
        "score":         story.get("score", 0),
        "num_comments":  story.get("descendants", 0),   # HN calls it 'descendants'
        "author":        story.get("by", ""),
        "collected_at":  datetime.now().isoformat(),     # ISO-8601 timestamp
    }


def save_to_json(stories: list[dict], folder: str = "data") -> str:
    """
    Create the output folder if needed, then write all stories to a
    date-stamped JSON file.  Returns the file path used.
    """
    os.makedirs(folder, exist_ok=True)   # create data/ if it doesn't exist

    date_str  = datetime.now().strftime("%Y%m%d")
    file_path = os.path.join(folder, f"trends_{date_str}.json")

    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(stories, f, indent=2, ensure_ascii=False)

    return file_path


# ── Main pipeline ──────────────────────────────────────────────────────────────

def main():
    print("=== TrendPulse – Task 1: Data Collection ===\n")

    # Step 1 – Retrieve the top 500 story IDs
    print(f"Fetching top {TOP_STORIES_LIMIT} story IDs from HackerNews…")
    story_ids = get_top_story_ids(TOP_STORIES_LIMIT)
    if not story_ids:
        print("[ERROR] No story IDs retrieved. Exiting.")
        return
    print(f"  ✓ Got {len(story_ids)} story IDs.\n")

    # Step 2 – Iterate stories and sort them into category buckets
    #
    # Design choice: we walk through ALL ids once in order, assigning each
    # story to the first category whose keywords match.  We stop adding to a
    # category once it hits MAX_STORIES_PER_CATEGORY (25).
    # A time.sleep(2) is inserted after we finish filling each category.

    collected: dict[str, list[dict]] = {cat: [] for cat in CATEGORIES}
    full_categories: set[str] = set()   # track which buckets are already full

    for story_id in story_ids:
        # If every category is full we can stop early
        if len(full_categories) == len(CATEGORIES):
            print("All categories full – stopping early.")
            break

        # Fetch the story details
        story = get_story(story_id)
        if not story or not story.get("title"):
            continue   # skip deleted / empty stories

        title    = story["title"]
        category = assign_category(title)

        # Skip if uncategorised or the bucket is already full
        if category is None or category in full_categories:
            continue

        # Extract the 7 required fields and add to the bucket
        record = extract_fields(story, category)
        collected[category].append(record)

        print(f"  [{category:>13}] ({len(collected[category]):>2}/25)  {title[:70]}")

        # When a category bucket just became full, sleep 2 s before moving on
        if len(collected[category]) == MAX_STORIES_PER_CATEGORY:
            full_categories.add(category)
            print(f"\n  ✓ '{category}' bucket full.  Sleeping 2 s…\n")
            time.sleep(2)   # one sleep per completed category, as required

    # Step 3 – Flatten all buckets into a single list and save
    all_stories = [story for bucket in collected.values() for story in bucket]

    file_path = save_to_json(all_stories)

    # Summary
    print(f"\nCollected {len(all_stories)} stories. Saved to {file_path}")

    # Per-category breakdown for quick sanity-check
    print("\nBreakdown by category:")
    for cat, stories in collected.items():
        print(f"  {cat:>13}: {len(stories)} stories")


if __name__ == "__main__":
    main()
