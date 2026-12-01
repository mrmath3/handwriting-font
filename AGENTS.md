# Agent notes: handwriting-font

See README.md for status and procedure.

- Sheet layout lives in `hwfont/inventory.py` (what to write) and `hwfont/sheets.py` (drawing + manifest).
- Manifest coordinates are PDF points from the top-left. Never hand-edit manifests; regenerate.
- Do not commit handwriting data (`filled/`, `build/`, `fonts/`) unless the owner says to.
- Student-facing output: no multiplication sign, no em dash.
- Verify changes with `python3 -m unittest discover -s tests` and by rendering pages to PNG.
