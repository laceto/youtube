"""Resolve every track in beatport_combined.xlsx that has no YouTube URL, then refresh the workbook.

Uses the shared cache data/beatport/youtube_matches.xlsx (100 quota units per uncached search).
Run:  python scripts/resolve_combined.py [--max-searches N] [--dry-run]
"""
import argparse

import pandas as pd

from resolve_beatport import CACHE_PATH, UNITS_PER_SEARCH, load_cache, save_cache
from youtube_tools import build_search_query, search_video
from youtube_tools.resolve import cap_searches, resolve_matches

COMBINED = "data/beatport/beatport_combined.xlsx"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-searches", type=int, default=None)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    tracks = pd.read_excel(COMBINED, sheet_name="tracks")
    missing = tracks[tracks["youtube_url"].isna()]
    queries = missing.apply(build_search_query, axis=1).tolist()
    cache = load_cache(CACHE_PATH)
    todo = [q for q in dict.fromkeys(queries) if q not in cache]
    print(f"{len(missing)} without URL, {len(todo)} to search (~{len(todo) * UNITS_PER_SEARCH} units)")
    if args.dry_run:
        return
    results, error = resolve_matches(cap_searches(queries, cache, args.max_searches), cache, search_video)
    cache.update({q: v for q, v in results.items() if v and v.get("url")})
    save_cache(CACHE_PATH, cache)
    print(f"Cache now {len(cache)} entries" + (f"; STOPPED EARLY: {error}" if error else ""))


if __name__ == "__main__":
    main()
