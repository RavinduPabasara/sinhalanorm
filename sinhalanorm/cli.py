"""Command-line interface: ``sinhalanorm {normalize,check,legacy,pdf} [FILE]``."""

import argparse
import sys
from typing import Dict, List, Optional

from . import __version__
from .check import check
from .legacy import FONTS, legacy_to_unicode
from .normalize import normalize
from .pdf import UNKNOWN, PdfText, extract_pdf

# Pages below this confidence are listed as needing a look.
_REVIEW_BELOW = 0.95


def _read(path: Optional[str]) -> str:
    if path is None or path == "-":
        return sys.stdin.read()
    with open(path, encoding="utf-8") as f:
        return f.read()


def _page_numbers(spec: str) -> List[int]:
    """Parse ``"1-3,7"`` into ``[1, 2, 3, 7]``."""
    numbers: List[int] = []
    for part in spec.split(","):
        first, dash, last = part.partition("-")
        try:
            pages = range(int(first), int(last if dash else first) + 1)
        except ValueError:
            pages = range(0)
        if not pages:
            raise argparse.ArgumentTypeError(f"invalid page range: {part!r}")
        numbers.extend(pages)
    return numbers


def _font_encoding(spec: str) -> List[str]:
    name, eq, encoding = spec.rpartition("=")
    if not eq or not name:
        raise argparse.ArgumentTypeError(f"expected NAME=ENCODING, got {spec!r}")
    return [name, encoding]


def _ranges(numbers: List[int]) -> str:
    """Format ``[1, 2, 3, 7]`` as ``"1-3, 7"``."""
    runs: List[List[int]] = []
    for n in numbers:
        if runs and n == runs[-1][1] + 1:
            runs[-1][1] = n
        else:
            runs.append([n, n])
    return ", ".join(f"{a}" if a == b else f"{a}-{b}" for a, b in runs)


def _warnings(result: PdfText) -> List[str]:
    """What the reader of the extracted text should know about."""
    out = []
    unknown = [f for f in result.fonts if f.encoding == UNKNOWN]
    if unknown:
        names = ", ".join(f"{f.name} ({f.chars} chars)" for f in unknown)
        out.append(f"unidentified fonts, left unconverted: {names}")
    empty = [p.number for p in result.pages if p.confidence is None]
    if empty:
        out.append(
            f"no text (blank, or scanned and in need of OCR): page {_ranges(empty)}"
        )
    low = [
        p.number
        for p in result.pages
        if p.confidence is not None and p.confidence < _REVIEW_BELOW
    ]
    if low:
        out.append(f"less than {_REVIEW_BELOW:.0%} read reliably: page {_ranges(low)}")
    return out


def _print_report(result: PdfText) -> None:
    width = max([len(f.name) for f in result.fonts] + [4])
    print(f"{'font':{width}}  {'encoding':10}  {'from':7}  {'chars':>7}  sample")
    for f in result.fonts:
        print(
            f"{f.name:{width}}  {f.encoding:10}  {f.source:7}  {f.chars:7d}  "
            f"{f.sample[:40]!r}"
        )
    print(f"\n{'page':>4}  {'chars':>7}  {'converted':>9}  {'confidence':>10}")
    for p in result.pages:
        confidence = "no text" if p.confidence is None else f"{p.confidence:.1%}"
        print(f"{p.number:4d}  {p.chars:7d}  {p.converted:9d}  {confidence:>10}")


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="sinhalanorm",
        description="Normalize Sinhala text and convert legacy-font Sinhala.",
    )
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_norm = sub.add_parser("normalize", help="print the normalized text")
    p_norm.add_argument("file", nargs="?", help="input file (default: stdin)")
    p_norm.add_argument(
        "--skip", action="append", default=[], metavar="RULE", help="rule code to skip"
    )

    p_check = sub.add_parser(
        "check", help="list problems; exit status 1 if any are found"
    )
    p_check.add_argument("file", nargs="?", help="input file (default: stdin)")

    p_legacy = sub.add_parser("legacy", help="convert legacy-font text to Unicode")
    p_legacy.add_argument("file", nargs="?", help="input file (default: stdin)")
    p_legacy.add_argument(
        "--font", default="fm-abhaya", choices=sorted(FONTS), help="legacy font"
    )

    p_pdf = sub.add_parser("pdf", help="extract a PDF as Unicode text")
    p_pdf.add_argument("file", help="PDF file")
    p_pdf.add_argument("-o", "--output", help="write the text here (default: stdout)")
    p_pdf.add_argument("--pages", type=_page_numbers, help='pages, e.g. "1-3,7"')
    p_pdf.add_argument(
        "--font",
        action="append",
        default=[],
        type=_font_encoding,
        metavar="NAME=ENCODING",
        help="set a font's encoding instead of detecting it",
    )
    p_pdf.add_argument(
        "--report",
        action="store_true",
        help="print how each font and page was read instead of the text",
    )

    args = parser.parse_args(argv)

    if args.command == "pdf":
        fonts: Dict[str, str] = dict(args.font)
        try:
            result = extract_pdf(args.file, pages=args.pages, fonts=fonts)
        except (ImportError, OSError, RuntimeError, ValueError) as e:
            parser.error(str(e))
        if args.report:
            _print_report(result)
        elif args.output:
            with open(args.output, "w", encoding="utf-8") as f:
                f.write(result.text)
        else:
            sys.stdout.write(result.text)
        for warning in _warnings(result):
            print(f"warning: {warning}", file=sys.stderr)
        return 0

    text = _read(args.file)

    if args.command == "normalize":
        try:
            sys.stdout.write(normalize(text, skip=args.skip))
        except ValueError as e:
            parser.error(str(e))
        return 0

    if args.command == "legacy":
        sys.stdout.write(legacy_to_unicode(text, font=args.font))
        return 0

    issues = check(text)
    for issue in issues:
        line = text.count("\n", 0, issue.start) + 1
        col = issue.start - (text.rfind("\n", 0, issue.start) + 1) + 1
        fix = "" if issue.fixable else " (not auto-fixable)"
        print(f"{line}:{col}: {issue.code}: {issue.text!r}: {issue.message}{fix}")
    return 1 if issues else 0
