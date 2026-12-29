"""Evaluate the "govprint" table on Acts that were not used to build it.

Takes a seeded random sample of the Sinhala Acts of 1997-2009 from the Sri Lanka
Document Datasets, leaves out those in the dataset_eval.py sample (the table was
built from them), and reports on the documents that contain govprint text.

Usage:
    python study/govprint_eval.py --wiki-dump siwiki-latest-pages-articles.xml.bz2
"""

import argparse
import csv
import random
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path
from typing import Dict, List, NamedTuple, Optional

from dataset_eval import CACHE, fetch_one, fetch_sample
from legacy_eval import WORD, ZWJ, load_vocab

import sinhalanorm
from sinhalanorm.legacy import unmapped_glyphs
from sinhalanorm.pdf import _read_pages

SIZE = 90


class Result(NamedTuple):
    name: str
    confidence: Optional[float]
    chars: int
    unmapped: int
    flagged: int
    tokens: int
    words: Dict[str, int]


def fetch(cache: Path) -> List[Path]:
    used = {p.name for p in fetch_sample("lk_acts", cache)}
    with open(cache / "lk_acts.tsv", encoding="utf-8") as f:
        rows = [
            r
            for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE)
            if r.get("lang") == "si"
            and r["date_str"][:4].isdigit()
            and 1997 <= int(r["date_str"][:4]) <= 2009
            and f"lk_acts__si__{r['doc_id']}" not in used
        ]
    random.Random(7).shuffle(rows)
    with ThreadPoolExecutor(8) as pool:
        found = pool.map(lambda r: fetch_one("lk_acts", r, cache), rows[:SIZE])
        return [p for p in found if p and (p / "doc.pdf").exists()]


def evaluate(folder: Path) -> Optional[Result]:
    import pymupdf

    pymupdf.TOOLS.mupdf_display_errors(False)
    path = folder / "doc.pdf"
    result = sinhalanorm.extract_pdf(path)
    fonts = {f.name for f in result.fonts if f.encoding == "govprint"}
    if not fonts:
        return None
    chars = unmapped = flagged = tokens = 0
    words: Counter[str] = Counter()
    for _, lines in _read_pages(path, None):
        for line in lines:
            raw = "".join(s.text for s in line if s.font.split("+")[-1] in fonts)
            chars += len("".join(raw.split()))
            unmapped += len(unmapped_glyphs(raw, font="govprint"))
            for token in sinhalanorm.legacy_to_unicode(raw, font="govprint").split():
                tokens += 1
                flagged += bool(sinhalanorm.check(token))
                words.update(w.replace(ZWJ, "") for w in WORD.findall(token))
    return Result(
        folder.name, result.confidence, chars, unmapped, flagged, tokens, words
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--wiki-dump", type=Path, required=True)
    parser.add_argument("--cache", type=Path, default=CACHE / "datasets")
    parser.add_argument("--unknown", type=int, default=0, help="list unknown words")
    args = parser.parse_args()

    folders = fetch(args.cache)
    with ProcessPoolExecutor(4) as pool:
        vocab_job = pool.submit(load_vocab, args.wiki_dump)
        results = [r for r in pool.map(evaluate, folders) if r]
        vocab = vocab_job.result()

    words: Counter[str] = Counter()
    for r in results:
        words.update(r.words)
    total = sum(words.values())
    known = sum(n for w, n in words.items() if w in vocab)
    print(f"{len(folders)} Acts, {len(results)} with govprint text")
    print(f"characters: {sum(r.chars for r in results)}", end=", ")
    print(f"unmapped: {sum(r.unmapped for r in results)}")
    print(f"words: {total}, in Wikipedia vocabulary: {known / total:.2%}")
    print(f"tokens flagged by check(): {sum(r.flagged for r in results)}", end=" / ")
    print(sum(r.tokens for r in results))
    print(
        "lowest confidence:", sorted(round(r.confidence or 0, 3) for r in results)[:8]
    )
    if args.unknown:
        unknown = Counter({w: n for w, n in words.items() if w not in vocab})
        print(" ".join(f"{w}:{n}" for w, n in unknown.most_common(args.unknown)))


if __name__ == "__main__":
    main()
