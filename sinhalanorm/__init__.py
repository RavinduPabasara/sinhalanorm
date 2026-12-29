"""sinhalanorm — normalize Sinhala text and convert legacy-font Sinhala to Unicode.

Basic usage:

    >>> import sinhalanorm
    >>> sinhalanorm.normalize("අාලය")  # අ + ා typed as two characters
    'ආලය'
    >>> sinhalanorm.legacy_to_unicode("isxy,")
    'සිංහල'
"""

from .check import Issue, check
from .legacy import FONTS, legacy_to_unicode
from .normalize import ALL_RULES, RULE_CODES, Rule, is_normalized, normalize
from .pdf import PdfFont, PdfPage, PdfText, extract_pdf

__version__ = "0.2.0"

__all__ = [
    "normalize",
    "is_normalized",
    "check",
    "legacy_to_unicode",
    "extract_pdf",
    "PdfText",
    "PdfPage",
    "PdfFont",
    "Issue",
    "Rule",
    "ALL_RULES",
    "RULE_CODES",
    "FONTS",
    "__version__",
]
