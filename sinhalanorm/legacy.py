"""Convert text typed in legacy (non-Unicode) Sinhala fonts to Unicode.

Before Unicode Sinhala was widely supported, Sinhala was typed as Latin
characters and *displayed* with a font whose glyphs are Sinhala letters. Copy
the text out of a PDF or old web page and you get strings like ``Y%S ,xld``
instead of ශ්\u200dරී ලංකා.

Conversion is: map each glyph (longest match first) to its Unicode fragment,
move every kombuva from its visual position to after its consonant, then run
:func:`sinhalanorm.normalize`, which composes the two-part vowels.
"""

import re
from typing import Dict, List

from ._chars import AL_LAKUNA, ZWJ
from .normalize import _move_all_prebase, fix_subjoined, normalize

_J = AL_LAKUNA + ZWJ  # joins the next consonant: ක + _J + ෂ = ක්\u200dෂ
_YANSAYA = _J + "ය"
_RAKARANSAYA = _J + "ර"

# Wijesekara typewriter layout: the ASCII keys shared by FM-Abhaya, Damindu
# and other legacy fonts of the same era.
_WIJESEKARA: Dict[str, str] = {
    # Multi-character glyph sequences (matched before single characters)
    "ff": "ෛ",
    "ft": "ඓ",
    "re": "රු",  # ර takes a special u-sign shape
    "rE": "රූ",
    "CO": "ඣ",
    "a?": _RAKARANSAYA + "ෑ",  # al-lakuna + the රෑ glyph (*a?kala = Frank)
    "A?": _RAKARANSAYA + "ෑ",
    # Consonants
    "l": "ක",
    "L": "ඛ",
    ".": "ග",
    ">": "ඝ",
    "X": "ඞ",
    "p": "ච",
    "P": "ඡ",
    "c": "ජ",
    "[": "ඤ",
    "{": "ඥ",
    "g": "ට",
    "G": "ඨ",
    "v": "ඩ",
    "V": "ඪ",
    "K": "ණ",
    ";": "ත",
    ":": "ථ",
    "o": "ද",
    "O": "ධ",
    "k": "න",
    "m": "ප",
    "M": "ඵ",
    "n": "බ",
    "N": "භ",
    "u": "ම",
    "h": "ය",
    "r": "ර",
    ",": "ල",
    "j": "ව",
    "Y": "ශ",
    "I": "ෂ",
    "i": "ස",
    "y": "හ",
    "<": "ළ",
    "*": "ෆ",
    "U": "ඹ",
    "|": "ඳ",
    "~": "ඬ",
    # Independent vowels (අා, එ් etc. are composed later by normalize())
    "w": "අ",
    "b": "ඉ",
    "B": "ඊ",
    "W": "උ",
    "R": "ඍ",
    "t": "එ",
    "T": "ඔ",
    # Vowel signs and other signs
    "d": "ා",
    "e": "ැ",
    "E": "ෑ",
    "s": "ි",
    "S": "ී",
    "q": "ු",
    "=": "ු",
    "Q": "ූ",
    "+": "ූ",
    "D": "ෘ",
    "!": "ෟ",
    "f": "ෙ",
    "a": AL_LAKUNA,
    "A": AL_LAKUNA,
    "x": "ං",
    "#": "ඃ",
    # Joining forms
    "H": _YANSAYA,
    "%": _RAKARANSAYA,
    "C": "ක" + _J,
    "F": "ත" + _J,
    "J": "න" + _J,
    # Precomposed glyphs
    "?": "රෑ",
    "/": "රැ",
    # Punctuation (the ASCII punctuation keys are taken by letters)
    "'": ".",
    '"': ",",
    "(": ":",
    "^": "(",
    "&": ")",
    "]": "%",
    "$": "/",
    "@": "?",
    "}": "=",
}

# FM-Abhaya, checked against the glyphs of the FMAbhaya x font and against
# usage in real FM-Abhaya documents (see study/README.md).
FM_ABHAYA: Dict[str, str] = {
    **_WIJESEKARA,
    # Keys that differ from Damindu
    "\\": "ඳ",
    "Z": "’",
    "z": "‘",
    ")": "*",
    # Precomposed glyphs and punctuation
    "Õ": "ඟ",
    "×": "ඥ",
    "Ø": "ඤ",
    "®": "ඣ",
    "Ë": "ක" + _J + "ෂ",
    "Ù": "ඕ",
    "´": "ඕ",
    "Ì": "ඏ",
    "Ï": "ඐ",
    "½": "ඃ",
    "›": "ශ" + _RAKARANSAYA + "ී",
    "ø": "ද" + _RAKARANSAYA,
    "…": "ත" + _J + "ව",
    "‡": "න" + _J + "ද",
    "ˆ": "න" + _J + "දා",
    "†": "ත" + _J + "ථ",
    "“": "ර්" + ZWJ + "ණ",
    "œ": "ර්" + ZWJ + "ය",
    "Þ": "දා",
    "±": "දැ",
    "ƒ": "ඳැ",
    "È": "දි",
    "§": "දී",
    "ÿ": "දු",
    "¥": "දූ",
    "µ": "ද" + _YANSAYA,
    "÷": "ඳු",
    "¢": "ඳි",
    "£": "ඳී",
    "ª": "ඳූ",
    "û": "ඤු",
    "ü": "ඤූ",
    "¨": "ලු",
    "Æ": "ලූ",
    "¿": "ළු",
    "¯": "ඣි",
    "ˉ": "ඣි",
    "°": "ඣී",
    "À": "ඨි",
    "Á": "ඨී",
    "Å": "ඛි",
    "Ç": "ඛී",
    "Â": "ඡී",
    "ß": "රි",
    "Í": "රී",
    "Î": "ඪි",
    "Ð": "ඪී",
    "Ñ": "චි",
    "Ö": "චී",
    "Ó": "ථි",
    "Ò": "ථී",
    "ð": "ජි",
    "Ô": "ජී",
    "Ú": "ඵී",
    "Ý": "ඵි",
    "á": "ටි",
    "à": "ටී",
    "ä": "ඩි",
    "ã": "ඩී",
    "ç": "ඬි",
    "é": "ඬී",
    "ê": "ධි",
    "ë": "ධී",
    "ì": "බි",
    "î": "බී",
    "ñ": "මි",
    "ó": "මී",
    "ô": "ඹි",
    "ö": "ඹී",
    "ú": "වි",
    "ù": "වී",
    "‚": "ණි",
    "Œ": "ණී",
    "Ä": "ඛ්",
    "É": "ච්",
    "Ê": "ජ්",
    "þ": "ඡ්",
    "Ü": "ට්",
    "â": "ඩ්",
    "å": "ඬ්",
    "è": "ධ්",
    "í": "බ්",
    "ï": "ම්",
    "ò": "ඹ්",
    "õ": "ව්",
    "¾": "ර්",
    "æ": "!",
    "¦": ";",
    "¤": "–",
    "¡": ".",
    "—": "“",
    "˜": "”",
    "²": "●",
    "ý": "ඡි",
    "¬": "+",
    "«": "×",
    "™": "{",
    "š": "}",
    "³": "★",
    "Ã": "▲",
    # ¸ ¹ º (and » ¼) are roman numerals i v x, but capital in some versions of
    # the font and small in others, whatever its name. Left unmapped, because
    # (I) and (i) are different paragraphs.
}

# Damindu (Wijayananda Jayaweera; used in Sri Lankan government documents
# in the 1990s and around 2000). Same ASCII layout as FM except the keys
# below, but entirely different precomposed glyphs. Each entry was read from
# the glyphs of an embedded Damindu font and confirmed by usage in real
# documents; glyphs without enough evidence are deliberately left unmapped.
DAMINDU: Dict[str, str] = {
    **_WIJESEKARA,
    ")": "—",  # form fields: ku() = නම:—
    "\\": '"',
    "`": "!",
    # Precomposed glyphs
    "Ñ": "රි",
    "¯": "රී",
    "à": "ම්",
    "â": "මි",
    "ë": "වි",
    "è": "වී",
    "ï": "ව්",
    "ò": "ධි",
    "†": "දි",
    "°": "දී",
    "¥": "දු",
    "±": "දැ",
    "á": "ඳු",
    "µ": "ද" + _YANSAYA,
    "Ä": "ච්",
    "æ": "බ්",
    "å": "ටි",
    "Æ": "ඩි",
    "ü": "ඹී",
    "‚": "ජි",
    "Õ": "ඟ",
    # Word's smart quotes land on these code points; the font draws them as
    # the full stop and comma that the ' and " keys produce.
    "‘": ".",
    "’": ".",
    "“": ",",
    "”": ",",
    # Symbols
    "‡": "]",
    "ˆ": "'",
    "‹": "×",
    "›": "÷",
    "¸": "÷",
    "Ž": "¾",
    "¤": "+",
    "Â": "+",
    "·": ";",
    "¿": "¼",
    "À": "½",
    "Á": "¾",
    "Ó": "¼",
    "Ô": "½",
    "È": "™",
    "Ê": "©",
    "Ë": "®",
    "Í": "£",
    "Î": "$",
    "Ï": "#",
    "Ò": "!",
    "Ý": "{",
    "Þ": "}",
}

# The font of many Acts printed by the Department of Government Printing between
# 1999 and 2008. Its real name is unknown (it is embedded under generated names
# such as MSTT31c33d), so "govprint" is our name for it. Unlike FM and Damindu,
# ASCII is ordinary Latin text and all the Sinhala glyphs are above it. Vowel
# signs have several codes each, for consonants of different widths. See
# study/README.md, part 4, for the evidence.
GOVPRINT: Dict[str, str] = {
    # ර takes a special u-sign shape, drawn with the ැ / ෑ glyphs. A real රැ has
    # its own glyph, Û.
    "Çæ": "රු",
    "Çç": "රූ",
    # Precomposed glyphs
    "\x81": "ඕ",
    "ƒ": "ච්",
    "…": "ට්",
    "†": "ඩ්",
    "‰": "බ්",
    "Š": "ම්",
    "Œ": "ව්",
    "\x8d": "ඛි",
    "Ž": "චි",
    "\x90": "ටි",
    "‘": "ඩි",
    "“": "ධි",
    "”": "බි",
    "•": "මි",
    "–": "ඹි",
    "—": "වි",
    "™": "චී",
    "›": "ටී",
    "œ": "ඩී",
    "ž": "ධී",
    "Ÿ": "බී",
    # Independent vowels and consonants
    "¡": "අ",
    "¢": "ඉ",
    "£": "ඊ",
    "¤": "උ",
    "¥": "ඍ",
    "¦": "එ",
    "§": "ඔ",
    "¨": "ක",
    "©": "ඛ",
    "ª": "ග",
    "«": "ඝ",
    "\xad": "ඟ",
    "®": "ච",
    "¯": "ඡ",
    "°": "ජ",
    "³": "ඥ",
    "´": "ට",
    "µ": "ඨ",
    "¶": "ඩ",
    "¸": "ණ",
    "¹": "ඬ",
    "º": "ත",
    "»": "ථ",
    "¼": "ද",
    "½": "ධ",
    "¾": "න",
    "¿": "ඳ",
    "À": "ප",
    "Á": "ඵ",
    "Â": "බ",
    "Ã": "භ",
    "Ä": "ම",
    "Å": "ඹ",
    "Æ": "ය",
    "Ç": "ර",
    "È": "ල",
    "É": "ව",
    "Ê": "ශ",
    "Ë": "ෂ",
    "Ì": "ස",
    "Í": "හ",
    "Î": "ළ",
    "Ï": "ෆ",
    # Precomposed glyphs
    "Ð": "ඹී",
    "Ñ": "වී",
    "Ò": "ඡි",
    "Ô": "ජි",
    "Õ": "ජී",
    "Ö": "රි",
    "×": "රී",
    "Ø": "ඡ්",
    "Ù": "ජ්",
    "Ú": "ර්",
    "Û": "රැ",
    "Ü": "රෑ",
    "Ý": "ළු",
    "ß": "ඳු",
    # Signs and more precomposed glyphs
    "à": AL_LAKUNA,
    "â": "ං",
    "ã": "ඃ",
    "ä": "මී",
    "å": "ා",
    "æ": "ැ",
    "ç": "ෑ",
    "è": "ි",
    "é": "ී",
    "ê": "ු",
    "ë": "ු",
    "ì": "ූ",
    "í": "ූ",
    "î": "ෘ",
    "ï": "ෙ",
    "ð": "ෟ",
    "ñ": _YANSAYA,
    "ò": _RAKARANSAYA,
    "ó": "දු",
    "ô": "දූ",
    "õ": "ලු",
    "ö": "ලූ",
    "÷": "ද" + _RAKARANSAYA,
    "ø": "ි",
    "ù": "ී",
    "ú": "ි",
    "û": "ී",
    "ü": "ි",
    "ý": "ී",
}

FONTS: Dict[str, Dict[str, str]] = {
    "fm-abhaya": FM_ABHAYA,
    "damindu": DAMINDU,
    "govprint": GOVPRINT,
}

# In FM-Abhaya "`" is a sannaka (nasal) mark typed BEFORE a consonant:
# `o = ඳ, `. = ඟ. (In Damindu the same key is "!".)
_SANNAKA_FONTS = {"fm-abhaya"}
_SANNAKA = {"ද": "ඳ", "ග": "ඟ", "ඩ": "ඬ", "ජ": "ඦ", "ඳ": "ඳ", "ඟ": "ඟ", "ඬ": "ඬ"}


# µ ¶ · standing alone are the numerals i v x: ^µ¶& = (iv). Inside a word µ is
# ද්\u200dය. They are carried through the glyph table as the Unicode roman numerals.
_ROMAN = re.compile("(?<![^\\s^])[µ¶·]+(?![^\\s&'\"])")
_ROMAN_IN = str.maketrans("µ¶·", "ⅰⅴⅹ")
_ROMAN_OUT = str.maketrans("ⅰⅴⅹ", "ivx")

# Characters that are drawn as themselves, or not at all, in legacy text.
_NOT_GLYPHS = frozenset("•◦−\u00ad\u200b\u200c\u200d\ufeff")

# Some textbooks type a hyphen under a letter's ු to adjust its position (ත-ුළ).
_HYPHEN_IN_LETTER = re.compile("(?<=[\u0d9a-\u0dc6])-(?=[\u0dd4\u0dd6])")


def _prepare(text: str, font: str) -> str:
    text = _decode_c1(text)
    if font == "fm-abhaya":
        text = _ROMAN.sub(lambda m: m.group().translate(_ROMAN_IN), text)
    return text


def _decode_c1(text: str) -> str:
    # Text extracted as Latin-1 carries C1 controls (U+0080-U+009F) where the
    # font's cp1252 glyphs (ƒ, …, †, ‡, ˆ, Œ, “, ›) were meant.
    out = []
    for ch in text:
        if "\x80" <= ch <= "\x9f":
            try:
                ch = bytes([ord(ch)]).decode("cp1252")
            except UnicodeDecodeError:
                pass
        out.append(ch)
    return "".join(out)


def unmapped_glyphs(text: str, font: str = "fm-abhaya") -> List[str]:
    """The characters of legacy ``text`` that ``font``'s table has no entry for.

    :func:`legacy_to_unicode` leaves these unchanged. ASCII characters without
    an entry (digits, ``-``) are drawn as themselves, so they are not listed.
    """
    table = FONTS[font]
    return [
        ch
        for ch in _prepare(text, font)
        if ch not in table
        and not ch.isspace()
        and ch not in _NOT_GLYPHS
        and ch not in "ⅰⅴⅹ"
        and (ch < " " or ch > "~")
        and not "\u0d80" <= ch <= "\u0dff"  # already Sinhala
    ]


def legacy_to_unicode(text: str, font: str = "fm-abhaya") -> str:
    """Convert legacy-font Sinhala text to normalized Unicode.

    Pass only the runs that were set in the legacy font: in FM-Abhaya and Damindu
    every Latin letter is a Sinhala glyph, so English words would be converted too.

    Args:
        text: Text as extracted from a document set in the legacy font.
        font: Legacy font encoding: ``"fm-abhaya"`` (FMAbhaya, FMAbhaya x,
            FMAbabld), ``"damindu"``, or ``"govprint"`` (Acts of 1999-2008).
            FM-Abhaya and Damindu share the ASCII layout but not their
            precomposed glyphs, so the right choice matters.

    Returns:
        Normalized Unicode Sinhala.

    Raises:
        ValueError: If ``font`` is not supported.

    Example:
        >>> legacy_to_unicode("Y%S ,xld")
        'ශ්\\u200dරී ලංකා'
    """
    font = font.lower()
    try:
        table = FONTS[font]
    except KeyError:
        supported = ", ".join(sorted(FONTS))
        raise ValueError(f"unknown font {font!r}; supported: {supported}") from None

    text = _prepare(text, font)
    if font != "govprint":  # where ASCII is Latin text
        # Al-lakuna is often typed before the rakaransaya glyph; move it after so
        # it lands on the joined cluster (ක්\u200dර + ් ...).
        text = text.replace("a%", "%a").replace("A%", "%A")

    max_len = max(len(k) for k in table)
    out = []
    sannaka = False
    i = 0
    while i < len(text):
        if text[i] == "`" and font in _SANNAKA_FONTS:
            sannaka = True
            i += 1
            continue
        for n in range(max_len, 0, -1):
            chunk = text[i : i + n]
            if chunk in table:
                piece = table[chunk]
                i += n
                break
        else:
            piece = text[i]
            i += 1
        if sannaka and piece[:1] in _SANNAKA:
            piece = _SANNAKA[piece[0]] + piece[1:]
        sannaka = False
        out.append(piece)

    converted = _HYPHEN_IN_LETTER.sub("", "".join(out))
    result = normalize(_move_all_prebase(fix_subjoined(converted)))
    return result.translate(_ROMAN_OUT)
