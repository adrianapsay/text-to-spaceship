# Fonts embedded in the run record

The run record (`t2s_v4/buildlog.py`) is one self-contained page that loads nothing from the network, so its
display face is embedded in the page as a `data:` URI.

| File | From | sha256 | License |
|---|---|---|---|
| `archivo-latin-wght-normal.woff2` | npm `@fontsource-variable/archivo@5.3.0`, `files/` (Latin subset, weights 100 to 900) | `8f704806dbedeaaeca334b11ec348bc3ac3a439d6431544b3afb54f534ee4967` | SIL Open Font License 1.1, `LICENSE-Archivo.txt` |

Labels use the same face in capitals. IBM Plex Mono, which `DESIGN.md` names for labels, is left out on purpose:
the advisor criticised a case-study site's Plex Mono at the 2026-11-12 check-in (`docs/agent/04-story-brief.md`,
item 8), and the brief outranks `DESIGN.md`. Values and file names use the system monospace stack.
