"""Check local mp3 files against data/beatport/beatport_combined.xlsx by fuzzy token matching.

For each folder: every file -> best combined track + score + status (found / review / missing).
Also lists combined tracks that match no file in any folder.

Run:  python scripts/check_files_vs_beatport.py [folder ...]
Output: data/beatport/files_vs_beatport.xlsx
"""
from __future__ import annotations

import os
import re
import sys
import unicodedata

import pandas as pd

COMBINED = os.path.join("data", "beatport", "beatport_combined.xlsx")
OUTPUT = os.environ.get("FVB_OUT", os.path.join("data", "beatport", "files_vs_beatport.xlsx"))
DEFAULT_FOLDERS = [r"C:\Users\l_ace\Desktop\projects\djia\data\new_tracks",
                   r"C:\Users\l_ace\Desktop\projects\djia\data\tracks"]
FOUND, REVIEW = 0.85, 0.65
STOP = {"original", "mix", "feat", "ft", "the", "a", "and", "e", "vs", "remix", "extended", "version", "edit"}


def toks(s: object, drop_stop: bool = True) -> set[str]:
    s = "" if pd.isna(s) else str(s)
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().casefold()
    s = re.sub(r"\[[^\]]*\]", " ", s)          # [CATALOG123]
    out = set(re.findall(r"[a-z0-9]+", s))
    return out - STOP if drop_stop else out


def file_tokens(name: str) -> set[str]:
    return toks(os.path.splitext(name)[0])


def score(file_t: set[str], tr: dict) -> tuple[float, float, float, set[str]]:
    title_c = len(tr["title"] & file_t) / len(tr["title"]) if tr["title"] else 0.0
    artist_c = max((len(a & file_t) / len(a) for a in tr["artists"] if a), default=0.0)
    mix_c = len(tr["mix"] & file_t) / len(tr["mix"]) if tr["mix"] else 1.0
    # Words that distinguish this track from its same-artist variants (remixer names, "2 beats",
    # "a cappella"...) and that the file has but this track does not -> the file is another version.
    own = tr["title"] | tr["mix"] | set().union(*tr["artists"])
    extra = {w for w in (file_t & tr["variant_words"]) - own if not w.isdigit()}
    s = 0.55 * title_c + 0.30 * artist_c + 0.15 * mix_c - 0.15 * min(1.0, len(extra) / 2)
    return s, title_c, artist_c, extra


def prepare(c: pd.DataFrame) -> list[dict]:
    rows = []
    for a, t, m in zip(c["artists"], c["title"], c["mix_type"]):
        arts = [toks(x) for x in re.split(r",|&| vs ", re.sub(r"\([^)]*\)", " ", "" if pd.isna(a) else str(a)))]
        rows.append({"title": toks(t), "artists": arts, "mix": toks(m)})
    by_artist: dict[frozenset, list[int]] = {}
    for i, r in enumerate(rows):
        r["variant_words"] = set()
        by_artist.setdefault(frozenset().union(*r["artists"]), []).append(i)
    for idx in by_artist.values():
        for i in idx:
            ti = rows[i]["title"]
            for j in idx:
                tj = rows[j]["title"]
                if j != i and ti and (ti <= tj or tj <= ti):  # same song, different version
                    rows[i]["variant_words"] |= tj | rows[j]["mix"]
    return rows


def match_folder(folder: str, c: pd.DataFrame, prep: list[dict]) -> tuple[pd.DataFrame, set[int]]:
    files = sorted(f for f in os.listdir(folder) if f.lower().endswith((".mp3", ".wav")))
    out, used = [], set()
    for f in files:
        ft = file_tokens(f)
        res = [score(ft, p) for p in prep]
        i = max(range(len(res)), key=lambda k: res[k][0])
        s, title_c, artist_c, extra = res[i]
        full = title_c >= 0.99 and artist_c >= 0.99
        if full and not extra and s >= FOUND:
            status = "found"
        elif full and extra:
            status = "found_other_mix"  # same title/artist, but the file is a remix the combined list lacks
        else:
            status = "review" if s >= REVIEW else "missing"
        if status in ("found", "review"):
            used.add(i)
        r = c.iloc[i]
        out.append({"file": f, "status": status, "score": round(s, 3),
                    "beatport_match": f"{r.artists} - {r.title} {'' if pd.isna(r.mix_type) else r.mix_type}".strip(),
                    "unmatched_words": ", ".join(sorted(extra)),
                    "youtube_url": r.youtube_url, "source_files": r.source_files})
    df = pd.DataFrame(out)
    df.loc[df.status == "missing", ["beatport_match", "youtube_url", "source_files"]] = None
    return df.sort_values(["status", "file"], key=lambda s: s.str.casefold()).reset_index(drop=True), used


def main() -> None:
    folders = sys.argv[1:] or DEFAULT_FOLDERS
    c = pd.read_excel(COMBINED)
    prep = prepare(c)
    used_all: set[int] = set()
    with pd.ExcelWriter(OUTPUT, engine="openpyxl") as xw:
        for folder in folders:
            df, used = match_folder(folder, c, prep)
            used_all |= used
            print(os.path.basename(folder), len(df), df.status.value_counts().to_dict())
            df.to_excel(xw, sheet_name=os.path.basename(folder)[:31], index=False)
        no_file = c.drop(index=sorted(used_all))[["artists", "title", "mix_type", "label", "youtube_url", "source_files"]]
        no_file.to_excel(xw, sheet_name="beatport_without_file", index=False)
        print("combined tracks with no file:", len(no_file), "of", len(c))


if __name__ == "__main__":
    main()


