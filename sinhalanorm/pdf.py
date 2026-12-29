"""Extract Unicode text from PDFs that contain legacy-font Sinhala.

Ordinary PDF extraction returns legacy-font Sinhala as Latin gibberish
(``YS% ,xld``). :func:`extract_pdf` works out the encoding of every font in
the document, converts only the text set in a supported legacy font, and leaves
English and Unicode text as it is. Fonts it cannot identify are reported, never
guessed.

Reading the PDF needs PyMuPDF: ``pip install 'sinhalanorm[pdf]'``.
"""

import os
import re
from dataclasses import dataclass, field
from functools import lru_cache
from importlib import resources
from typing import (
    Dict,
    FrozenSet,
    Iterable,
    Iterator,
    List,
    Mapping,
    NamedTuple,
    Optional,
    Tuple,
    Union,
)

from ._chars import ZWJ
from .check import check
from .legacy import FONTS, legacy_to_unicode, unmapped_glyphs

#: Encodings a font can be assigned besides the legacy ones in ``FONTS``.
UNICODE = "unicode"  # already Unicode Sinhala or Tamil; kept as is
LATIN = "latin"  # English, digits, punctuation; kept as is
UNKNOWN = "unknown"  # not identified; kept as is and counted as unresolved

# Font names that identify the encoding. "Damindu" must match exactly up to a
# suffix like "*A": lookalikes such as Mi_Damidu2000 use other encodings.
_NAME_HINTS = [
    (re.compile(r"^FM[A-Z]"), "fm-abhaya"),
    (re.compile(r"^Damindu(?![A-Za-z0-9])"), "damindu"),
]
_SUBSET_PREFIX = re.compile(r"^[A-Z]{6}\+")

# Content detection: convert a sample of the font's text and count how many of
# the resulting words are among the most common Sinhala words. The thresholds
# are set from real documents; see study/README.md, part 3.
_SAMPLE_CHARS = 20_000
# (minimum hits, minimum share): lists of names have few common words, so a low
# share is accepted when the number of hits rules out chance.
_THRESHOLDS = [(3, 0.15), (30, 0.07)]

# A word after conversion. Unmapped glyphs count as part of the word, so that
# they spoil it: splitting there would leave fragments that match by chance and
# make the wrong encoding look right.
_WORD = re.compile("[^\\s\x00-\x7f‘’“”–—]{3,}")
_INDIC = re.compile("[\u0b80-\u0bff\u0d80-\u0dff]")
# Characters that mean the PDF gave no usable code for a glyph.
_BAD_CHAR = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffd\ue000-\uf8ff]")
# A token shaped like Latin-script writing: letters of one case (or
# Capitalized), with punctuation only at the edges or joining whole words.
# Legacy text breaks this almost at once: "wdKavqfõ", ",yq;if".
_LATIN_PART = r"(?:[A-Z]?[a-z]+|[A-Z]+)"
_LATIN_TOKEN = re.compile(
    rf"^[\W\d_]*{_LATIN_PART}(?:[-'’./&@:]+{_LATIN_PART})*[\W\d_]*$"
)


class Span(NamedTuple):
    """A run of text in one font."""

    font: str
    text: str


Line = List[Span]


@dataclass(frozen=True)
class PdfFont:
    """How one font in the document was read.

    Attributes:
        name: Font name, without the subset prefix.
        encoding: A key of ``sinhalanorm.FONTS``, ``"unicode"``, ``"latin"``
            or ``"unknown"``.
        source: What decided it: ``"given"`` (by the caller), ``"name"`` or
            ``"content"``.
        chars: Number of non-space characters set in the font.
        sample: A short piece of the raw text.
    """

    name: str
    encoding: str
    source: str
    chars: int
    sample: str


@dataclass(frozen=True)
class PdfPage:
    """The text of one page.

    Attributes:
        number: Page number, starting at 1.
        text: The extracted text, legacy-font Sinhala converted to Unicode.
        chars: Number of non-space characters on the page, before conversion.
        converted: How many of them were converted from a legacy font.
        unresolved: How many could not be read reliably: text in unknown
            fonts, glyphs missing from the conversion table, malformed output.
    """

    number: int
    text: str
    chars: int
    converted: int
    unresolved: int

    @property
    def confidence(self) -> Optional[float]:
        """Share of characters read reliably, or None for a page with no text.

        A page with no text is usually a scanned image and needs OCR.
        """
        return None if not self.chars else 1 - self.unresolved / self.chars


@dataclass(frozen=True)
class PdfText:
    """The result of :func:`extract_pdf`."""

    pages: List[PdfPage] = field(default_factory=list)
    fonts: List[PdfFont] = field(default_factory=list)

    @property
    def text(self) -> str:
        """The text of all pages, separated by form feeds."""
        return "\f".join(p.text for p in self.pages)

    @property
    def confidence(self) -> Optional[float]:
        """Share of characters read reliably, or None if there is no text."""
        chars = sum(p.chars for p in self.pages)
        return None if not chars else 1 - sum(p.unresolved for p in self.pages) / chars


@lru_cache(maxsize=None)
def _common_words() -> FrozenSet[str]:
    data = resources.files(__package__).joinpath("common_words.txt")
    return frozenset(data.read_text(encoding="utf-8").split())


def _size(text: str) -> int:
    return sum(not ch.isspace() for ch in text)


def _hit_rate(text: str, encoding: str) -> Tuple[int, float]:
    """Common Sinhala words in ``text`` read as ``encoding``: count and share."""
    words = _WORD.findall(legacy_to_unicode(text, font=encoding))
    hits = sum(w.replace(ZWJ, "") in _common_words() for w in words)
    return hits, hits / len(words) if words else 0.0


def _looks_latin(text: str) -> bool:
    tokens = [t for t in text.split() if any(ch.isalpha() for ch in t)]
    if not tokens:
        return True  # digits and punctuation only
    return sum(bool(_LATIN_TOKEN.match(t)) for t in tokens) >= 0.7 * len(tokens)


def identify_font(name: str, text: str) -> Tuple[str, str]:
    """Work out the encoding of a font from its name and the text set in it.

    Returns:
        ``(encoding, source)`` as in :class:`PdfFont`.
    """
    sample = text[:_SAMPLE_CHARS]
    # A legacy font never yields Sinhala or Tamil code points, so a few are
    # enough, even if most of the font's glyphs have no usable code.
    if len(_INDIC.findall(sample)) > 0.05 * _size(sample):
        return UNICODE, "content"

    name = _SUBSET_PREFIX.sub("", name)
    for pattern, encoding in _NAME_HINTS:
        if pattern.search(name):
            return encoding, "name"

    # max() keeps the first of equals, so FM-Abhaya, by far the more common,
    # wins when the text has no glyph that tells the encodings apart.
    encodings = sorted(FONTS, key=lambda e: e != "fm-abhaya")
    scores = {e: _hit_rate(sample, e) for e in encodings}
    best = max(encodings, key=lambda e: scores[e][1])
    hits, rate = scores[best]
    if any(hits >= h and rate >= r for h, r in _THRESHOLDS):
        return best, "content"
    return (LATIN if _looks_latin(sample) else UNKNOWN), "content"


# PyMuPDF 2 reports a character code that has no Unicode value as the code page
# 437 character for that byte (0xC9 as ╔), where PyMuPDF 1 reports the code.
_CP437 = {ord(bytes([b]).decode("cp437")): b for b in range(0x80, 0x100)}
# Those of the characters that no legacy font's text has: ╔ and Γ, but not é.
_ONLY_CP437 = {chr(c) for c in _CP437 if c > 0xFF} - {"ƒ"}


def _identify(name: str, text: str, given: Optional[str]) -> Tuple[str, str, bool]:
    """Identify a font; also returns whether to undo code page 437 decoding."""

    def identify(text: str) -> Tuple[str, str]:
        return (given, "given") if given else identify_font(name, text)

    encoding, source = identify(text)
    special = {c for c in text if c > "~"}
    if (
        special
        and (encoding == UNKNOWN or special & _ONLY_CP437)
        and all(ord(c) in _CP437 for c in special)
    ):
        raw = identify(text.translate(_CP437))
        if raw[0] in FONTS:
            return (*raw, True)
    return encoding, source, False


def _convert_line(line: Line, encodings: Mapping[str, str]) -> Tuple[str, int, int]:
    """Convert one line; returns (text, converted chars, unresolved chars)."""
    # Join neighbouring spans that share an encoding before converting: a word
    # can be split between a regular and a bold font. Spaces join either side.
    runs: List[Tuple[str, str]] = []
    for font, text in line:
        encoding = encodings[font]
        # Two subsets of one font can share a name while only one of them has
        # usable codes. The other's text is full of control characters.
        if encoding in FONTS and len(_BAD_CHAR.findall(text)) > 0.1 * len(text):
            encoding = UNKNOWN
        if runs and (runs[-1][0] == encoding or not text.strip()):
            runs[-1] = (runs[-1][0], runs[-1][1] + text)
        else:
            runs.append((encoding, text))

    out = []
    converted = unresolved = 0
    for encoding, text in runs:
        if encoding in FONTS:
            result = legacy_to_unicode(text, font=encoding)
            converted += _size(text)
            unresolved += len(unmapped_glyphs(text, font=encoding))
            unresolved += sum(i.end - i.start for i in check(result))
            text = result
        elif encoding == UNKNOWN:
            unresolved += _size(text)
        else:
            unresolved += len(_BAD_CHAR.findall(text))
        out.append(text)
    return "".join(out), converted, unresolved


def _join_lines(lines: Iterable[str]) -> str:
    """Join lines, keeping only one of each run of blank ones."""
    out: List[str] = []
    for line in lines:
        if line.strip():
            out.append(line + "\n")
        elif out and out[-1] != "\n":
            out.append("\n")
    return "".join(out).rstrip("\n") + "\n" if out else ""


def convert_pages(
    pages: Iterable[Tuple[int, List[Line]]],
    fonts: Optional[Mapping[str, str]] = None,
) -> PdfText:
    """Convert pages that were already read from a PDF.

    Use this to plug in a PDF library other than PyMuPDF; most callers want
    :func:`extract_pdf`.

    Args:
        pages: ``(page number, lines)`` pairs, where a line is a list of
            ``(font name, text)`` spans.
        fonts: Encodings to use for particular fonts, overriding detection.
    """
    given = {_SUBSET_PREFIX.sub("", k): v.lower() for k, v in (fonts or {}).items()}
    for value in given.values():
        if value not in FONTS and value not in (UNICODE, LATIN, UNKNOWN):
            supported = ", ".join([*sorted(FONTS), UNICODE, LATIN, UNKNOWN])
            raise ValueError(f"unknown encoding {value!r}; supported: {supported}")

    # Every font is identified from all of its text before any is converted.
    content: List[Tuple[int, List[Line]]] = []
    texts: Dict[str, List[str]] = {}
    for number, lines in pages:
        clean = [[Span(_SUBSET_PREFIX.sub("", f), t) for f, t in ln] for ln in lines]
        content.append((number, clean))
        for line in clean:
            for font, text in line:
                texts.setdefault(font, []).append(text)

    report = []
    cp437 = set()
    for name, parts in texts.items():
        text = " ".join(parts)
        if not text.strip():
            encoding, source = LATIN, "content"
        else:
            encoding, source, undo = _identify(name, text, given.get(name))
            if undo:
                cp437.add(name)
                parts = [p.translate(_CP437) for p in parts]
        sample = max((p.strip() for p in parts[:200]), key=len)[:60]
        report.append(PdfFont(name, encoding, source, _size(text), sample))
    encodings = {f.name: f.encoding for f in report}

    result = []
    for number, lines in content:
        lines = [
            [Span(f, t.translate(_CP437) if f in cp437 else t) for f, t in line]
            for line in lines
        ]
        converted = [_convert_line(line, encodings) for line in lines]
        result.append(
            PdfPage(
                number=number,
                text=_join_lines(text for text, _, _ in converted),
                chars=sum(_size(text) for line in lines for _, text in line),
                converted=sum(n for _, n, _ in converted),
                unresolved=sum(n for _, _, n in converted),
            )
        )
    report = [f for f in report if f.chars]
    report.sort(key=lambda f: -f.chars)
    return PdfText(result, report)


def _read_pages(
    path: Union[str, "os.PathLike[str]"], pages: Optional[Iterable[int]]
) -> Iterator[Tuple[int, List[Line]]]:
    try:
        import pymupdf
    except ImportError:
        raise ImportError(
            "reading PDFs needs PyMuPDF: pip install 'sinhalanorm[pdf]'"
        ) from None

    # Some embedded fonts carry no Unicode mapping. Ask for the raw character
    # codes instead of U+FFFD: for a legacy font they are what we convert.
    flags = (
        pymupdf.TEXT_PRESERVE_WHITESPACE
        | pymupdf.TEXT_PRESERVE_LIGATURES
        | pymupdf.TEXT_MEDIABOX_CLIP
        | pymupdf.TEXT_CID_FOR_UNKNOWN_UNICODE
    )
    with pymupdf.open(path) as doc:
        if doc.needs_pass:
            raise ValueError(f"{os.fspath(path)} is password-protected")
        numbers = range(1, len(doc) + 1) if pages is None else pages
        for number in numbers:
            if not 1 <= number <= len(doc):
                raise ValueError(f"no page {number}; the document has {len(doc)}")
            blocks = doc[number - 1].get_text("dict", flags=flags)["blocks"]
            yield number, [
                [Span(s["font"], s["text"]) for s in line["spans"]]
                for block in blocks
                for line in block.get("lines", [])
            ]


def extract_pdf(
    path: Union[str, "os.PathLike[str]"],
    *,
    pages: Optional[Iterable[int]] = None,
    fonts: Optional[Mapping[str, str]] = None,
) -> PdfText:
    """Extract text from a PDF, converting legacy-font Sinhala to Unicode.

    Args:
        path: The PDF file.
        pages: Page numbers to read, starting at 1 (default: all). Fonts are
            identified from these pages only.
        fonts: Encodings for particular fonts, overriding detection, e.g.
            ``{"MSTT31c40b": "damindu"}``.

    Returns:
        A :class:`PdfText` with the text and confidence of each page and the
        encoding found for each font.

    Raises:
        ImportError: If PyMuPDF is not installed.
        ValueError: For an unknown encoding, a page that does not exist, or a
            password-protected file.
    """
    return convert_pages(_read_pages(path, pages), fonts)
