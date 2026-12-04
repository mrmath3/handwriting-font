# Agent notes: handwriting-font

See README.md for status and procedure.

- Sheet layout lives in `hwfont/inventory.py` (what to write) and `hwfont/sheets.py` (drawing + manifest).
- Manifest coordinates are PDF points from the top-left. Never hand-edit manifests; regenerate.
- Never rebuild a sheet that has been filled in; build one slug: `python3 -m hwfont.sheets sheets <slug>`.
- Do not commit handwriting data (`filled/`, `build/`, `fonts/`) unless the owner says to.
- Student-facing output: no multiplication sign, no em dash.
- Writer: `hwfont/write.py` + `hwfont/mathlayout.py`; per-writer size fixes live in git-ignored `filled/tuning.json`.
- Verify changes with `python3 -m unittest discover -s tests` and by rendering pages to PNG.
