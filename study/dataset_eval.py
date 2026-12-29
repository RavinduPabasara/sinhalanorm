"""Evaluate extract_pdf() on a random sample of the Sri Lanka Document Datasets.

The datasets (https://github.com/nuuuwan/lk_datasets) publish each document as
the PDF and the text PyMuPDF extracts from it. For a seeded random sample of
the Sinhala documents, this compares that published text ("before") with
extract_pdf() on the same PDF ("after").

Usage:
    python study/dataset_eval.py --wiki-dump siwiki-latest-pages-articles.xml.bz2

About 200 MB of documents are cached in study/.cache/datasets/ (git-ignored).
"""

import argparse
import csv
import json
import random
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path
from typing import Dict, List, NamedTuple, Optional

from legacy_eval import CACHE, WORD, ZWJ, load_vocab

import sinhalanorm

RAW = "https://raw.githubusercontent.com/nuuuwan"
COLLECTIONS = {  # name: (repository/branch, documents to sample)
    "lk_acts": ("lk_legal_docs/data_lk_acts", 40),
    "lk_bills": ("lk_legal_docs/data_lk_bills", 40),
    "lk_extraordinary_gazettes_2010s": (
        "lk_legal_docs/data_lk_extraordinary_gazettes_2010s",
        40,
    ),
    "lk_extraordinary_gazettes_2020s": (
        "lk_legal_docs/data_lk_extraordinary_gazettes_2020s",
        40,
    ),
    "lk_edupub": ("lk_edupub/data", 30),
}
MAX_PDF = 8_000_000
SEED = 20261225


class Result(NamedTuple):
    collection: str
    doc_id: str
    before: str  # readable / mixed / unreadable / no text
    after: str
    confidence: Optional[float]
    words: Dict[str, int]
    unknown_fonts: List[str]


def get(url: str, path: Path, limit: Optional[int] = None) -> bool:
    if not path.exists():
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                if limit and int(r.headers.get("Content-Length") or 0) > limit:
                    return False
                path.write_bytes(r.read())
        except urllib.error.HTTPError:
            return False  # listed in the index but not downloaded by the dataset
    return True


def fetch_one(collection: str, row: Dict[str, str], cache: Path) -> Optional[Path]:
    year, doc_id = row["date_str"][:4], row["doc_id"]
    base = (
        f"{RAW}/{COLLECTIONS[collection][0]}/data/{collection}/{year[:3]}0s/{year}/"
        f"{urllib.parse.quote(doc_id)}"
    )
    folder = cache / f"{collection}__si__{doc_id}"
    folder.mkdir(parents=True, exist_ok=True)
    if get(f"{base}/doc.txt", folder / "doc.txt"):
        get(f"{base}/doc.pdf", folder / "doc.pdf", MAX_PDF)
        return folder
    return None


def fetch_sample(collection: str, cache: Path) -> List[Path]:
    repo, size = COLLECTIONS[collection]
    cache.mkdir(parents=True, exist_ok=True)
    index = cache / f"{collection}.tsv"
    get(f"{RAW}/{repo}/data/{collection}/docs_all.tsv", index)
    with open(index, encoding="utf-8") as f:
        rows = [
            r
            for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE)
            if r.get("lang") == "si" and r["date_str"][:4].isdigit()
        ]
    random.Random(f"{SEED}{collection}").shuffle(rows)
    found: List[Path] = []
    with ThreadPoolExecutor(8) as pool:
        while rows and len(found) < size:
            n = size - len(found)
            batch, rows = rows[:n], rows[n:]
            paths = pool.map(lambda r: fetch_one(collection, r, cache), batch)
            found += [p for p in paths if p]
    return found


def readability(text: str) -> str:
    chars = [ch for ch in text if not ch.isspace()]
    if len(chars) < 200:
        return "no text"
    share = sum("\u0d80" <= ch <= "\u0dff" for ch in chars) / len(chars)
    return "readable" if share > 0.5 else "mixed" if share > 0.05 else "unreadable"


def evaluate(folder: Path) -> Result:
    import pymupdf

    pymupdf.TOOLS.mupdf_display_errors(False)
    collection, _, doc_id = folder.name.split("__", 2)
    result = sinhalanorm.extract_pdf(folder / "doc.pdf")
    return Result(
        collection,
        doc_id,
        readability((folder / "doc.txt").read_text("utf-8", "replace")),
        readability(result.text),
        result.confidence,
        Counter(w.replace(ZWJ, "") for w in WORD.findall(result.text)),
        [f.name for f in result.fonts if f.encoding == "unknown" and f.chars >= 200],
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--wiki-dump", type=Path, required=True)
    parser.add_argument("--cache", type=Path, default=CACHE / "datasets")
    parser.add_argument("--json", type=Path, help="write per-document results here")
    args = parser.parse_args()

    folders = [p for c in COLLECTIONS for p in fetch_sample(c, args.cache)]
    with_pdf = [p for p in folders if (p / "doc.pdf").exists()]
    print(f"{len(folders)} documents, {len(with_pdf)} with a PDF under 8 MB")
    with ProcessPoolExecutor(4) as pool:
        vocab_job = pool.submit(load_vocab, args.wiki_dump)
        results = list(pool.map(evaluate, with_pdf))
        vocab = vocab_job.result()

    changes: Dict[str, Counter[str]] = defaultdict(Counter)
    for r in results:
        changes[r.collection][f"{r.before} -> {r.after}"] += 1
        changes["ALL"][f"{r.before} -> {r.after}"] += 1
    for name, counts in changes.items():
        print(f"\n{name}")
        for change, n in counts.most_common():
            print(f"  {n:4d}  {change}")

    fixed = [r for r in results if r.before == "unreadable" != r.after]
    words = sum(sum(r.words.values()) for r in fixed)
    known = sum(n for r in fixed for w, n in r.words.items() if w in vocab)
    print(f"\nrecovered documents: {len(fixed)}, {words} Sinhala words, ", end="")
    print(f"{known / max(words, 1):.2%} in Wikipedia vocabulary")
    print("not recovered:")
    for r in results:
        if r.after == "unreadable":
            print(f"  {r.collection} {r.doc_id[:50]}: {r.confidence:.0%}", end=" ")
            print(", ".join(r.unknown_fonts[:4]))
    if args.json:
        args.json.write_text(json.dumps([r._asdict() for r in results]), "utf-8")


if __name__ == "__main__":
    main()
