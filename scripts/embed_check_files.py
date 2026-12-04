"""Second opinion for check_files_vs_beatport.py using OpenAI embeddings (via kitai).

Embeds every combined track ("artists - title mix") and every mp3 filename (cleaned), takes the
cosine-nearest track per file, and compares with the token-based result in files_vs_beatport.xlsx.

Run with the kitai venv (needs langchain_openai, python-dotenv, pandas, openpyxl):
  C:/Users/l_ace/Desktop/projects/kitai/venv/Scripts/python.exe scripts/embed_check_files.py
Output: data/beatport/files_vs_beatport_embeddings.xlsx
"""
from __future__ import annotations

import os
import re
import sys

import numpy as np
import pandas as pd
from dotenv import load_dotenv
from langchain_core.documents import Document
from langchain_openai import OpenAIEmbeddings

sys.path.insert(0, r"C:\Users\l_ace\Desktop\projects\kitai")
from kitai.index import embed_documents  # noqa: E402

load_dotenv(r"C:\Users\l_ace\Desktop\projects\kitai\.env")
COMBINED = os.path.join("data", "beatport", "beatport_combined.xlsx")
TOKEN_RESULT = os.path.join("data", "beatport", "files_vs_beatport.xlsx")
OUTPUT = os.path.join("data", "beatport", "files_vs_beatport_embeddings.xlsx")
MODEL = "text-embedding-3-small"
BATCH = 256


def clean_name(f: str) -> str:
    s = os.path.splitext(f)[0]
    s = re.sub(r"\[[^\]]*\]", " ", s).replace("_", " ")
    return re.sub(r"\s+", " ", s).strip()


def embed(texts: list[str], fn: OpenAIEmbeddings) -> np.ndarray:
    parts = [embed_documents([Document(page_content=t) for t in texts[i:i + BATCH]], fn)
             for i in range(0, len(texts), BATCH)]
    m = np.vstack(parts)
    return m / np.linalg.norm(m, axis=1, keepdims=True)


def main() -> None:
    c = pd.read_excel(COMBINED)
    track_txt = (c.artists.fillna("") + " - " + c.title.fillna("") + " " + c.mix_type.fillna("")).str.strip().tolist()
    sheets = {k: v for k, v in pd.read_excel(TOKEN_RESULT, sheet_name=None).items() if k != "beatport_without_file"}
    fn = OpenAIEmbeddings(model=MODEL)
    T = embed(track_txt, fn)
    with pd.ExcelWriter(OUTPUT, engine="openpyxl") as xw:
        for name, d in sheets.items():
            F = embed([clean_name(f) for f in d.file], fn)
            sim = F @ T.T
            i = sim.argmax(1)
            top = np.sort(sim, axis=1)
            d = d.rename(columns={"status": "token_status", "score": "token_score", "beatport_match": "token_match"})
            d["emb_match"] = [track_txt[k] for k in i]
            d["emb_cos"] = sim[np.arange(len(i)), i].round(3)
            d["emb_margin"] = (top[:, -1] - top[:, -2]).round(3)
            d["same_match"] = [(tm == em) if isinstance(tm, str) else False for tm, em in zip(d.token_match, d.emb_match)]
            d = d[["file", "token_status", "token_score", "token_match", "emb_match", "emb_cos", "emb_margin", "same_match"]]
            d.to_excel(xw, sheet_name=name, index=False)
            print(name, len(d))
    print("written", OUTPUT)


if __name__ == "__main__":
    main()
