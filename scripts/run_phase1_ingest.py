"""CLI entrypoint for Phase 1: Load, clean, and save all dataset sheets."""

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.data_loader import load_and_clean_workbook


def main() -> None:
    result = load_and_clean_workbook()
    print("=== Phase 1 Row Counts ===")
    for name, count in result["counts"].items():
        print(f"  {name}: {count}")

    print("\n=== Sample Cleaned & Joined Titles (first 3) ===")
    for item in result["titles_joined"][:3]:
        summary = {
            "title_id": item["title_id"],
            "type": item["type"],
            "title": item["title"],
            "language": item["language"],
            "release_year": item["release_year"],
            "certification_in": item["certification_in"],
            "free_to_watch": item["free_to_watch"],
            "platform_groups": item["platform_groups"],
            "where_to_watch": item["where_to_watch"][:2],
        }
        print(json.dumps(summary, ensure_ascii=False))

    print("\n=== Sample Cleaned Where to watch (first 3) ===")
    for row in result["where_to_watch_clean"][:3]:
        print(json.dumps(row, ensure_ascii=False))


if __name__ == "__main__":
    main()
