"""Build sinhalanorm/common_words.txt from a Sinhala Wikipedia dump.

The list is used to recognise legacy fonts by content: text converted with the
right table is full of common Sinhala words, text converted with the wrong one
is not.

Usage:
    python study/build_common_words.py siwiki-latest-pages-articles.xml.bz2
"""

import sys
from collections import Counter
from pathlib import Path

from legacy_eval import ZWJ, word_counts

import sinhalanorm

SIZE = 3000
OUT = Path(sinhalanorm.__file__).parent / "common_words.txt"


def main() -> None:
    counts: Counter[str] = Counter()
    for word, n in word_counts(Path(sys.argv[1])).items():
        # ZWJ use varies between writers, so words are stored without it.
        word = sinhalanorm.normalize(word).replace(ZWJ, "")
        # Shorter words turn up by chance in wrongly converted text.
        if len(word) >= 3:
            counts[word] += n
    words = sorted(w for w, _ in counts.most_common(SIZE))
    OUT.write_text("\n".join(words) + "\n", encoding="utf-8")
    total = sum(counts.values())
    print(f"{len(words)} words, {sum(counts[w] for w in words) / total:.1%} of text")


if __name__ == "__main__":
    main()
