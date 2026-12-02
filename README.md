# handwriting-font

Turn a teacher's own handwriting into a font that varies from letter to letter, so feedback printed
on student exams is hard to tell from real pen. Built for math: variable `x` versus the letter x,
exponents, roots, integrals, fractions, check marks and circles.

A normal font has one shape per letter, which looks fake. This kit captures many samples of every
character, then builds a glyph library that a renderer draws from at random, never repeating the same
shape back to back.

## Status

| Stage | State |
| --- | --- |
| 1. Capture sheets (PDF) and box manifest | done, tested |
| 2. Extract one ink image per box from the filled sheets | done, tested on synthetic ink |
| 3. Read pen strokes as vectors, normalize to a baseline | done (Apple Files / Markup exports) |
| 4. Font (`.ttf`, `calt` rotation) and a PDF text writer with random variation | done for letters, digits, punctuation |
| 5. Layout engine for fractions, roots, exponents, circles | planned |
| 6. Blind comparison against the whole-line test set | planned |

## Procedure

1. Install: `pip install -r requirements.txt`
2. Print the sheets: `python3 -m hwfont.sheets sheets` (ready-made PDFs are already in `sheets/`).
3. Open each PDF in the app you grade with (GoodNotes, Notability, PDF Expert, Markup). Use your normal
   pen color and thickness. Write one sample per box. Export as PDF, not an image, without adding pages.
4. Extract: `python3 -m hwfont.extract filled.pdf sheets/part1-letters-and-numbers.pdf sheets/part1-letters-and-numbers.manifest.json build/part1`
   The report lists empty required boxes and samples that touch a box edge.
5. Build the glyph library (add more `filled.pdf:manifest` pairs as you finish parts):
   `python3 -m hwfont.library build/library.json filled/part1.pdf:sheets/part1-letters-and-numbers.manifest.json`
6. Font: `python3 -m hwfont.font build/library.json build/MyHand.ttf --name "My Hand"`.
   In Word, turn on Font > Advanced > contextual alternates.
7. Write feedback into a PDF: `python3 -m hwfont.write build/library.json "Check your signs." build/out.pdf`
8. Tests: `python3 -m unittest discover -s tests`

Apple's Files / Markup export keeps each pen stroke as a vector shape, so nothing is traced and quality
is lossless. Apps that flatten their exports only work through step 4 for now.

## Why these choices

- Isolated boxes on a fixed grid, not scans of free writing: every sample's position relative to the
  baseline is known, so segmentation never guesses.
- Ink is the difference from the blank template, so pen color does not matter and the grid never counts.
- Counts follow letter frequency (8 samples of e, 4 of z). Rare glyphs need fewer variants to avoid repeats.
- Exponents and subscripts are captured beside a printed gray `x`, so their real size and height are kept.
- Python PDF libraries (reportlab, PyMuPDF) do not apply OpenType features, so the library also ships
  alternates at fixed code points for renderers that choose variants themselves.

Handwriting data (`filled/`, `build/`, `fonts/`) is git-ignored by default.
