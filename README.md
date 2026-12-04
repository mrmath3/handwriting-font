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
| 1. Capture sheets (PDF) and box manifest | done |
| 2. Read pen strokes as vectors (Apple Files / Markup exports) | done |
| 3. Normalize, and size letters from your whole lines | done |
| 4. PDF writer with random variation, math layout, circles and check marks | done |
| 5. Font file (`.ttf`) with rotating samples | done, not yet tried in Word |
| 6. Blind test: your lines beside generated ones | done |
| Part 4: more symbols (geometry, sets, logic, arrows, Greek, scripts) | sheet made, waiting to be filled in |
| Raster path for apps that flatten exports | ink can be extracted, not yet turned into glyphs |

## Procedure

1. Install: `pip install -r requirements.txt`
2. Use the PDFs in `sheets/`. To rebuild one that nobody has filled in yet:
   `python3 -m hwfont.sheets sheets part4-more-symbols`. A filled export only matches the sheet it was made from.
3. Open each PDF in the app you grade with, write one sample per box, and export as PDF without adding
   pages. Save the exports in `filled/`.
4. Build the library:
   ```
   python3 -m hwfont.library build/library.json \
     filled/part1.pdf:sheets/part1-letters-and-numbers.manifest.json \
     filled/part2.pdf:sheets/part2-math.manifest.json \
     filled/part3.pdf:sheets/part3-marks-and-lines.manifest.json \
     filled/part4.pdf:sheets/part4-more-symbols.manifest.json
   ```
   An export may hold other pages too: each sheet's pages are found by their printed headers.
   Part 4 symbols are resized to the shaded strip in their boxes; `tuning.json` overrides that.
5. Judge it: `python3 -m hwfont.compare build/library.json filled/part3.pdf sheets/part3-marks-and-lines.manifest.json build/blind-test.pdf`
6. Correct any sizes by eye in `filled/tuning.json`, for example `{"scale": {"g_theta": 1.5, "p_period": 0.8}}`,
   then rebuild.
7. Write feedback: `python3 -m hwfont.write build/library.json 'Careful: $(x+h)^2 \ne x^2+h^2$' build/out.pdf`
8. Font: `python3 -m hwfont.font build/library.json build/MyHand.ttf --name "My Hand"`.
   In Word, turn on Font > Advanced > contextual alternates.
9. Tests: `python3 -m unittest discover -s tests`

## Writing math

Put math between dollar signs: `x^2`, `x_1`, `\frac{a}{b}`, `\sqrt{x+1}`, `\sqrt[3]{8}`, `|x-3|`,
`\int_0^1`, `\lim_{x \to 2}`, `\sin t`, `\theta`, `\pi`, `\ne`, `\le`. Multiplication is a dot (`*`).
From Python, `Hand.circle`, `Hand.underline` and `Hand.mark` add circles, underlines and check marks.

## Why these choices

- Isolated boxes on a fixed grid, not scans of free writing: every sample's position relative to the
  baseline is known, so segmentation never guesses.
- Ink is the difference from the blank template, so pen color does not matter and the grid never counts.
- Counts follow letter frequency (8 samples of e, 4 of z). Rare glyphs need fewer variants to avoid repeats.
- Exponents and subscripts are captured beside a printed gray `x`, so their real size and height are kept.
- Python PDF libraries (reportlab, PyMuPDF) do not apply OpenType features, so the library also ships
  alternates at fixed code points for renderers that choose variants themselves.

Handwriting data (`filled/`, `build/`, `fonts/`) is git-ignored by default.
