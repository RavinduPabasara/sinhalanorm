# How accurate is the legacy-font converter?

*An evaluation of `sinhalanorm.legacy_to_unicode()` on real documents, October 2026.*

Part 1 covers FM-Abhaya and Part 2 covers Damindu. Added in December 2026: Part 3
covers whole PDFs with `extract_pdf()`, and Part 4 the font of the 1999-2008 Acts.

# Part 1: FM-Abhaya

## Data

Six public Sri Lankan PDFs typeset in FM-Abhaya, together about 680 pages:
a Ministry of Justice gazette, two National Institute of Education
publications (a biography and a 415-page art history), a Ministry of Education
article, a Grade 9 mathematics textbook, and a job vacancy notice. The URLs are
in [`legacy_eval.py`](legacy_eval.py). Only text set in FM fonts is
evaluated: FMAbhaya, FMAbhaya x, FMAbabld (bold), and small amounts of
FMSamantha and FMEmanee.

There is no Unicode "answer key" for these documents, so the evaluation uses
two proxies:

1. **Vocabulary coverage**: the share of converted words that appear in
   Sinhala Wikipedia (247k word types, each seen at least twice; ZWJ ignored).
2. **Well-formedness**: the share of converted tokens that
   `sinhalanorm.check()` flags as malformed Unicode.

## Results

| Document | Words | In Wikipedia vocabulary |
|---|---:|---:|
| Ministry of Justice gazette | 24,148 | 98.82% |
| NIE: Kannangara biography | 13,057 | 98.61% |
| NIE: art history, part 2 | 93,459 | 98.23% |
| MoE: C.W.W. Kannangara article | 1,672 | 98.62% |
| Grade 9 maths textbook | 17,163 | 97.16% |
| Vacancy notice | 1,081 | 97.50% |
| **Total** | **150,580** | **98.23%** |

The remaining 1.8% are mostly *correct* words that Wikipedia lacks. In a
manual review of 100 randomly sampled unknown word types, 99 were correct
conversions: compounds (අණපනත්වලට), names (කන්නන්ගරයන්ගේ), technical terms
(හාකෝණ), Pali (චක්ඛුමා), or typos and missing spaces in the source
document. The one real error (`ª`, now fixed) led to a mapping fix.

### Compared with an existing converter

The same tokens were run through the FM-Abaya converter in
[Open-SL/sinhala-unicode-converter](https://github.com/Open-SL/sinhala-unicode-converter)
(UCSC LTRL code):

| Converter | In vocabulary | Malformed output tokens |
|---|---:|---:|
| **sinhalanorm** | **98.23%** | **0.02%** (24 of 158,972) |
| Open-SL / UCSC | 97.78% | 4.97% (7,902) |

Most of the reference converter's malformed output is stray ZWJs
(`ශ‍්‍රී` instead of `ශ්‍රී`). These render correctly but are different bytes,
so search, deduplication and tokenization treat the word as something
else. sinhalanorm's 24 flagged tokens are all problems in the source text,
such as footnote numbers inside words or words split across lines.

## What the evaluation fixed

The first version of the glyph table came from an existing converter and was
wrong in several places. Each fix below was confirmed both by rendering the
glyph from the FMAbhaya x font file and by usage in these documents:

| Glyph | Was | Is | Evidence |
|---|---|---|---|
| `µ` | (unmapped) | ද්‍ය | `úµd,h` = විද්‍යාලය |
| `` ` `` | (unmapped) | sannaka prefix | `fjf<`om<` = වෙළෙඳපළ |
| `¨` | ලූ | ලු | `nyd¨ï` = බහාලුම් |
| `¥` | (unmapped) | දූ | `¥IKh` = දූෂණය |
| `\` | (unmapped) | ඳ | `y\qkajd` = හඳුන්වා |
| `?` | (unmapped) | රෑ | `*a?kala` = ෆ්‍රෑන්ක් |
| `ã` | ඞී | ඩී | `ã'iS'` = ඩී.සී. |

It also exposed an ordering problem: a vowel sign typed before the
rakaransaya glyph (`;s%` gave ති්‍ර, but should be ත්‍රි). That is now the
`subjoined_order` rule in `normalize()`, so it also fixes Unicode text with the
same mistake.

# Part 2: Damindu

## Finding Damindu text

Damindu (© Wijayananda Jayaweera) turned up while looking for FM-Abhaya
documents. Sinhala circulars on pubad.gov.lk from around 2000 looked like FM
text, but only about 75% of their words converted correctly with the FM
table. Rendering the font embedded in one of them showed a copyright glyph:
*"Damindu © Wijayananda Jayaweera, Regd. No. 2758"*. Damindu uses the same
Wijesekara ASCII layout as FM, but its precomposed glyphs are entirely
different.

Embedded fonts usually have generated names such as `MSTT31c40b`, so
Damindu text was identified in two ways:

1. **Glyph widths**: a font's per-glyph advance widths survive subsetting.
   Compared up to a scale factor, these singled out Damindu fonts among 203
   archived circulars from 1970 to 2012.
2. **Content**: a draft table using only the confirmed glyphs had to convert
   a font's text far better than the FM table, and the font had to almost
   never use code points that are symbols or empty in Damindu.

Together they identified six Damindu fonts with real text, in five
circulars from 2000-2001: about 1,900 tokens. (The width method also flagged
two circulars with almost no Damindu text, and the content method caught a
font embedded under the name `Damindu*A`.) That is small. Many other circulars from the same era use
further encodings (`Mi_Damidu2000` and others) that are *not* Damindu despite
the similar name. These aren't supported.

## Building the table

Each extended glyph was mapped only when two independent sources agreed:

- **The glyph**: rendered from the font embedded in the PDFs, which in the
  first document includes all 226 glyphs.
- **Usage**: what the word must be in context. For example, `f,alà` =
  ලේකම් ("secretary") gives `à` = ම්, `isåk` = සිටින gives `å` = ටි, and
  `bx‚fkare` = ඉංජිනේරු ("engineer") gives `‚` = ජි. For the last one the
  glyph alone was ambiguous between ජි and ජී.

Seven rare glyphs (10 occurrences in total) had too little evidence and are
left unmapped. A brute-force search, which tried every syllable for each glyph
and kept the one producing the most dictionary words, was useful only as a
hint. Unconstrained, it "found" mappings that delete the glyph so that the
fragments match short words. Every mapping in the table was checked by hand.

Word's smart quotes deserve a note. Typing `'` or `"` in Word produced the
code points of ‘ ’ “ ”, and Damindu draws those as the full stop and comma,
so they are mapped to punctuation.

## Results

| Circular | Words | In Wikipedia vocabulary |
|---|---:|---:|
| 07/2000 | 488 | 98.36% |
| 12/2000 | 495 | 94.55% |
| 18/2000 | 120 | 95.83% |
| 04/2001 | 240 | 96.25% |
| 20/2001 | 431 | 92.81% |
| **Total** | **1,774** | **95.49%** |

The FM table on the same text gives 75.3%. No output token is malformed
Unicode.

All 41 unknown word types were reviewed by hand:

- 34 are correct words missing from Wikipedia, such as අභ්‍යාසලාභීන් and
  හැත්තෑපහ.
- 5 faithfully reproduce typos in the source. For example, the circular
  prints සියඍම: the author typed `R`, which Damindu draws as ඍ.
- 2 contain the unmapped glyph `ö`.
- 1 is uncertain.

**Caveat:** the same documents were used to build the table and to measure
it, so 95.5% is not an independent test. More Damindu text would make it one.

# Part 3: whole PDFs

## Data

The [Sri Lanka Document Datasets](https://github.com/nuuuwan/lk_datasets)
([Senaratna 2025](https://arxiv.org/abs/2510.04124), CC BY 4.0) publish
government documents as PDFs, together with the text PyMuPDF extracts from
them. The evaluation takes a seeded random sample of the Sinhala documents: 40 each
from Acts, Bills, and Extraordinary Gazettes of the 2010s and 2020s, and 30
textbooks. Five of the 190 PDFs were over 8 MB and were skipped.

A document is *readable* if more than 50% of its characters are Sinhala,
*partly readable* from 5% to 50%, *gibberish* below that, and has *no text* with
under 200 characters.

## Results

| Collection | Documents | Gibberish before | Gibberish after |
|---|---:|---:|---:|
| Acts | 40 | 22 | 0 |
| Bills | 40 | 37 | 0 |
| Extraordinary Gazettes, 2010s | 40 | 22 | 0 |
| Extraordinary Gazettes, 2020s | 40 | 7 | 0 |
| Textbooks | 25 | 25 | 1 |
| **Total** | **185** | **113** | **1** |

Of the 112 recovered documents, 108 became readable and 4, all textbooks, partly
readable. They contain 707,485 Sinhala words, 96.28% of them in the Wikipedia
vocabulary. The most frequent unknown words are place names in a land gazette
and textbook terms, not conversion errors. Another 18 documents, all Acts, have
no text and are probably scans.

The one not recovered is a textbook for Tamil as a second language, set mostly in a
Tamil legacy font. It is reported with a confidence of 12%. Before the govprint
table of Part 4 was added, 11 of the Acts were not recovered either.

These shares describe the sample, not all Sri Lankan documents.

## Identifying fonts by content

The text is converted with each table, and the share of words among the 3,000
most common in Wikipedia is counted. It was checked on an
earlier random sample (233 PDFs, 1,127 fonts, Tamil documents included), which
shares only 5 documents with the one above. For fonts with at least
100 characters:

| Fonts | Share of common words |
|---|---:|
| 242 with an FM name | 17% or more, median 65% |
| Tamil, other encodings, English | 4% or less |

The threshold is 15% with at least 3 common words, or 7% with at least 30: a 2009
Act has a long list of species names in FM-Abhaya that reaches only 10%. In the
calibration sample, no font that isn't Sinhala had more than 8 with the FM-Abhaya
or Damindu table. All 242 FM fonts are
identified from their content alone, without the name, and no font in another
encoding is mistaken for one.

## Glyphs added

These were found in the evaluation sample itself. Before Part 4,
they raised vocabulary coverage from 96.15% to 96.20% and changed none of the document counts.

Each was confirmed by rendering it from the PDFs and by its usage: `ý` = ඡි
(`wúÉýkak` = අවිච්ඡින්න), `¬` = +, `«` = ×, `™ š` = { }, `³` = ★, `Ã` = ▲, and
`µ ¶ ·` = i v x when they stand alone. `¸ ¹ º` are also numerals, but drawn as
i v x in some versions of the font and I V X in others, and the font name doesn't
say which. They are left unconverted.

# Part 4: the font of the 1999-2008 Acts

## One encoding

The 11 Acts that Part 3 could not read at first (`¡ºøïÚ¨Æ¨à` = අතිරේකයක්) turned out
to share one encoding. It was found in 55 Acts from 1999 to 2008, about 1.4 million
characters. Its fonts have only generated names (`MSTT31c33d`) and no copyright
text, so the real name is unknown. The table is called `govprint` after the
Department of Government Printing, which printed the Acts.

It is unlike FM-Abhaya and Damindu: ASCII is ordinary Latin text, and the Sinhala
glyphs are all above it, roughly in alphabetical order from `¡` = අ to `Ï` = ෆ.
Vowel signs are zero-width glyphs with several codes each, for consonants of
different widths: `è`, `ø`, `ú` and `ü` are all ි.

## Building the table

- **Glyphs with a width** (95) were read from the PDFs, each rendered in up to
  seven different words.
- **Zero-width signs** (14) were identified by trying every vowel sign and
  keeping the one that produced the most Wikipedia words, using only the 16
  documents in the Part 3 samples. Each was then checked by rendering. The rarest,
  `ý` = ී, occurs in only two documents.
- `ර` followed by the ැ glyph is රු, as in FM-Abhaya. A real රැ has its own glyph.

## Results

Measured on 83 other Acts, 39 of which contain this font:

| | |
|---|---:|
| Characters | 941,359 |
| Characters without a mapping | 0 |
| Words | 178,675 |
| In Wikipedia vocabulary | 97.51% |
| Malformed output tokens | 13 of 189,724 |

The 90 most frequent unknown words were reviewed: they are legal and financial
terms (අනුප්‍රමාණය, උපවගන්තියට) or names (කැල්වරි), not conversion errors. These Acts
were not used to identify the zero-width signs or to tune anything, but some of
the pictures used to read the other glyphs came from them.

The Tamil versions of the Acts use a similar but different encoding, which is not
supported. None of them is mistaken for govprint.

# Other findings

- **Unicode extracted from PDFs is often in visual order.** Text extracted
  from Iskoola Pota PDFs (Parliament Hansards) puts the kombuva after the
  *previous* consonant (වශෙයන් for වශයෙන්) and drops ZWJs. Fixing this
  safely is a separate problem.

## Reproduce

```bash
pip install pymupdf
curl -LO https://dumps.wikimedia.org/siwiki/latest/siwiki-latest-pages-articles.xml.bz2
python study/legacy_eval.py --wiki-dump siwiki-latest-pages-articles.xml.bz2
python study/dataset_eval.py --wiki-dump siwiki-latest-pages-articles.xml.bz2
python study/govprint_eval.py --wiki-dump siwiki-latest-pages-articles.xml.bz2
```

### PyMuPDF versions

The figures in Parts 3 and 4 were measured with PyMuPDF 1.26.7. PyMuPDF 2 reports
codes that have no Unicode value as code page 437 characters, which `extract_pdf()`
undoes. With version 2.3 it identified every font in the 268 PDFs the same way.
`govprint_eval.py` reads the raw codes itself, so run it with PyMuPDF 1.
