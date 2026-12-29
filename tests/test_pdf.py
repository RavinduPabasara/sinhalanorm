from pathlib import Path

import pytest

from sinhalanorm.cli import main
from sinhalanorm.legacy import unmapped_glyphs
from sinhalanorm.pdf import (
    LATIN,
    UNICODE,
    UNKNOWN,
    PdfText,
    convert_pages,
    extract_pdf,
    identify_font,
)

# "Democratic Socialist Republic of Sri Lanka" and other gazette phrases,
# as they come out of real PDFs.
FM = "YS% ,xld m%cd;dka;s%l iudcjd§ ckrcfha wdKavqfõ kshuh mßÈ uqøKh lrk ,§'"
FM_UNICODE = (
    "ශ්‍රී ලංකා ප්‍රජාතාන්ත්‍රික සමාජවාදී ජනරජයේ ආණ්ඩුවේ නියමය පරිදි මුද්‍රණය කරන ලදී."  # noqa: E501
)
DAMINDU = "rdcH mÑmd,k pl%f,aL wxlh uf.a wxlh rdcH mÑmd,k lghq;=  mÑmd,k f,alà"
TAMIL_LEGACY = ",yq;if murhq;f mr;Rj; jpizf;fsj;jpy; gjpg;gpf;fg;ngw;wJ"
GOVPRINT = "¡ºøïÚ¨Æ¨à ÉÊïÆ¾à ÀÎ ¨Ç¾ È¼û. Êòé Èâ¨å Ç°ïÆà Äê÷¸ ï¼ÀåÚºï\x8a¾àºëÉ"
# A Tamil encoding from the same press, from a 2005 Act.
OTHER_LEGACY = "¤ºÆ ¤®Õ Ì¹¹ÆÚÝÁ¼È ºÇ¶ºÆ 7 ¤ºÆ ¶È¯¶È £¶Æ¶Ç´Æ± £¼±È¸¼Æ ¤Îµ¹Æ¹"
ENGLISH = "PRINTED AT THE DEPARTMENT OF GOVERNMENT PRINTING, Sri Lanka (2024/08)"


def convert(*spans: tuple, **kwargs: dict) -> PdfText:
    return convert_pages([(1, [list(spans)])], **kwargs)


@pytest.mark.parametrize(
    "name,text,expected",
    [
        ("FMAbhayax", FM, ("fm-abhaya", "name")),
        ("ABCDEF+FMAbabld,Bold", "wxl", ("fm-abhaya", "name")),
        ("Damindu*A", DAMINDU, ("damindu", "name")),
        # Generated names say nothing, so the content decides.
        ("MSTT31c33d", FM, ("fm-abhaya", "content")),
        ("MSTT31c40b", DAMINDU, ("damindu", "content")),
        ("MSTT31c309", GOVPRINT, ("govprint", "content")),
        # A list of names has few common words, but enough of them in total.
        (
            "MSTT31c426",
            "rcfha " * 30 + "f,msfvdflA,sia " * 270,
            ("fm-abhaya", "content"),
        ),
        ("MSTT31c426", "rcfha " + "f,msfvdflA,sia " * 9, (UNKNOWN, "content")),
        ("MSTT31c314", TAMIL_LEGACY, (UNKNOWN, "content")),
        ("MSTT31c44d", OTHER_LEGACY, (UNKNOWN, "content")),
        ("SHREE-TAM7-0803", "C»Á\\¨ £õh¡À C»Á\\¨ £õh¡À", (UNKNOWN, "content")),
        # Not Damindu, despite the name.
        ("Mi_Damidu2000", OTHER_LEGACY, (UNKNOWN, "content")),
        ("TimesNewRomanPSMT", ENGLISH, (LATIN, "content")),
        ("TimesNewRomanPSMT", "www.documents.gov.lk", (LATIN, "content")),
        ("TimesNewRomanPSMT", "2,851,950 (2019 / 02) -", (LATIN, "content")),
        ("IskoolaPota", "ශ්‍රී ලංකා", (UNICODE, "content")),
        ("Latha", "இலங்கை", (UNICODE, "content")),
        # Unicode wins over a misleading name.
        ("FMAbhaya", "ශ්‍රී ලංකා", (UNICODE, "content")),
        # A Unicode font with a broken character map is not a legacy font.
        (
            "IskoolaPota,Bold",
            "\x01\x02\x03\x04 \x05\x06\x07 ලංකා\x0b\x0c \x0e\x0f\x10",
            (UNICODE, "content"),
        ),
    ],
)
def test_identify_font(name: str, text: str, expected: tuple) -> None:
    assert identify_font(name, text) == expected


def test_only_legacy_text_is_converted() -> None:
    result = convert(("FMAbhaya", FM), ("Times", " " + ENGLISH), ("Iskoola", " ලංකා"))
    assert result.pages[0].text == f"{FM_UNICODE} {ENGLISH} ලංකා\n"
    assert result.confidence == 1


def test_word_split_between_fonts_of_one_encoding() -> None:
    # The kombuva is in the bold font, its consonant in the regular one.
    result = convert(("FMAbabld,Bold", "f"), ("FMAbhaya", "md;"))
    assert result.text == "පොත\n"


def test_unknown_font_is_kept_and_reported() -> None:
    result = convert(("FMAbhaya", FM), ("GPRasanji", TAMIL_LEGACY))
    page = result.pages[0]
    assert page.text.endswith(TAMIL_LEGACY + "\n")
    assert page.unresolved == len(TAMIL_LEGACY.replace(" ", ""))
    assert {f.name: f.encoding for f in result.fonts} == {
        "FMAbhaya": "fm-abhaya",
        "GPRasanji": UNKNOWN,
    }


def test_unmapped_glyphs_lower_confidence() -> None:
    assert unmapped_glyphs("lrk 12-3 ¸", font="fm-abhaya") == ["¸"]
    page = convert(("FMAbhaya", "lrk¸")).pages[0]
    assert (page.chars, page.unresolved, page.confidence) == (4, 1, 0.75)


def test_unusable_codes_are_not_converted() -> None:
    # A second subset of the same font, extracted as glyph numbers.
    raw = "I\x0fGDOIKD\x03 ZG\x05\x03"
    page = convert(("AAAAAA+FMAbhaya", FM), ("BBBBBB+FMAbhaya", raw)).pages[0]
    assert page.text == FM_UNICODE + raw + "\n"
    assert page.unresolved == len(raw.replace(" ", ""))


def test_glyphs_without_a_code_lower_confidence() -> None:
    assert convert(("Iskoola", "ලංකා\ufffd\x01")).pages[0].unresolved == 2


def test_page_without_text_has_no_confidence() -> None:
    result = convert_pages([(1, []), (2, [[("Times", "  ")]])])
    assert [p.confidence for p in result.pages] == [None, None]
    assert result.confidence is None
    assert result.fonts == []


def test_codes_decoded_as_cp437() -> None:
    # What PyMuPDF 2 returns for a font without a Unicode mapping.
    raw = GOVPRINT.encode("latin-1")
    result = convert(("MSTT31c309", raw.decode("cp437")))
    assert result == convert(("MSTT31c309", raw.decode("latin-1")))
    assert result.fonts[0].encoding == "govprint"


def test_cp437_in_a_mostly_ascii_font() -> None:
    text = FM.encode("latin-1").decode("cp437")
    assert convert(("MSTT31c530", text)).text == FM_UNICODE + "\n"


def test_symbol_that_is_also_in_cp437() -> None:
    assert convert(("FMAbhaya", FM + " ∙ Õ")).text.startswith(FM_UNICODE + " ∙ ")


def test_box_drawing_is_kept_in_other_fonts() -> None:
    table = "┌──┐ Total é │ 12 │ └──┘"
    assert convert(("Courier", table)).text == table + "\n"


def test_runs_of_blank_lines_become_one() -> None:
    lines = [[("Times", t)] for t in [" ", "a", " ", "", "\t", "b", "c", " ", " "]]
    assert convert_pages([(1, lines)]).text == "a\n\nb\nc\n"


def test_font_override() -> None:
    result = convert(("X+Y", "à"), fonts={"X+Y": "Damindu"})
    assert result.text == "ම්\n"
    assert result.fonts[0].source == "given"
    with pytest.raises(ValueError, match="unknown encoding"):
        convert(("X", "à"), fonts={"X": "wingdings"})


@pytest.fixture
def pdf(tmp_path: Path) -> Path:
    pymupdf = pytest.importorskip("pymupdf")
    doc = pymupdf.open()
    page = doc.new_page(width=900)
    # The font is really Helvetica, so only the content gives it away.
    page.insert_text((50, 100), FM, fontname="helv")
    page.insert_text((50, 130), ENGLISH, fontname="tiro")
    doc.new_page()
    page = doc.new_page(width=900)
    page.insert_text((50, 100), TAMIL_LEGACY, fontname="cour")
    path = tmp_path / "gazette.pdf"
    doc.save(path)
    return path


def test_extract_pdf(pdf: Path) -> None:
    result = extract_pdf(pdf)
    assert result.pages[0].text == f"{FM_UNICODE}\n{ENGLISH}\n"
    assert [p.confidence for p in result.pages] == [1, None, 0]
    assert [f.encoding for f in result.fonts] == ["fm-abhaya", "latin", "unknown"]
    assert [p.number for p in extract_pdf(pdf, pages=[3, 1]).pages] == [3, 1]
    with pytest.raises(ValueError, match="no page 9"):
        extract_pdf(pdf, pages=[9])


def test_password_protected(pdf: Path, tmp_path: Path) -> None:
    import pymupdf

    locked = tmp_path / "locked.pdf"
    with pymupdf.open(pdf) as doc:
        doc.save(locked, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="x")
    with pytest.raises(ValueError, match="password-protected"):
        extract_pdf(locked)


def test_cli(pdf: Path, tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    assert main(["pdf", str(pdf), "--pages", "1"]) == 0
    captured = capsys.readouterr()
    assert captured.out == f"{FM_UNICODE}\n{ENGLISH}\n"
    assert captured.err == ""

    out = tmp_path / "out.txt"
    assert main(["pdf", str(pdf), "-o", str(out)]) == 0
    assert out.read_text(encoding="utf-8").startswith(FM_UNICODE)
    err = capsys.readouterr().err
    assert "unidentified fonts, left unconverted: Courier" in err
    assert "OCR): page 2" in err
    assert "read reliably: page 3" in err

    assert main(["pdf", str(pdf), "--report"]) == 0
    assert "fm-abhaya" in capsys.readouterr().out


def test_cli_font_override(pdf: Path, capsys: pytest.CaptureFixture) -> None:
    assert main(["pdf", str(pdf), "--pages", "1", "--font", "Helvetica=latin"]) == 0
    assert capsys.readouterr().out.startswith("YS% ,xld")


@pytest.mark.parametrize(
    "args",
    [
        ["missing.pdf"],
        ["{pdf}", "--pages", "3-1"],
        ["{pdf}", "--pages", "x"],
        ["{pdf}", "--pages", "9"],
        ["{pdf}", "--font", "Helvetica"],
        ["{pdf}", "--font", "Helvetica=nope"],
    ],
)
def test_cli_errors(pdf: Path, args: list) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["pdf", *(a.replace("{pdf}", str(pdf)) for a in args)])
    assert exc.value.code == 2
