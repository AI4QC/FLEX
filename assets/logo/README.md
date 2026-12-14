# FLEX logo

**FLEX** uses large language models and experimental feedback to discover
fluorinated additives for liquid electrolytes.

## The idea

`F` is both the project's initial and fluorine's element symbol, so the mark is
built as an element tile: atomic number `9` in the corner, `F` in the field. The
`F` is formed from 105 white dots the same size as the dim dots behind it, so the
letter reads from density rather than from bigger marks. Those dim dots are the
project's own molecular space - every one is a row of the stage-10 SMILES
Transformer projection.

## Files

| File | Size | Use |
|---|---|---|
| `flex-mark.svg` | 256x256 | primary mark; 128px and up |
| `flex-icon.svg` | 256x256 | anything under 128px; GitHub avatar, favicon |
| `flex-lockup.svg` | 296x64 | icon plus wordmark, on light backgrounds |
| `flex-lockup-dark.svg` | 296x64 | icon plus wordmark, on dark backgrounds |
| `build_logo.py` | - | regenerates `flex-mark.svg` from the projection CSV |

Use the icon, not the mark, below about 128px. The mark's dots are ~2px in a
256px canvas, so they fall below a single device pixel once the mark is drawn
smaller than that and the `F` washes out into a pale smudge. The icon's solid `F`
stays legible down to 16px. Both share the same tile, corner radius, and palette,
so swapping between them is invisible.

## Palette

| Role | Hex |
|---|---|
| Tile | `#0D6E63` |
| Letter dots, solid F | `#FFFFFF` |
| Molecular-space dots | `#2E8C81` |
| Atomic number | `#7FD8CD` |

## Dark and light backgrounds

GitHub renders README SVGs through `<img>`, where `currentColor` does not follow
the theme. Ship both lockups and let the browser choose:

```html
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/logo/flex-lockup-dark.svg">
  <img src="assets/logo/flex-lockup.svg" alt="FLEX" width="296">
</picture>
```

The mark and icon need no variant: the teal tile carries its own background.

## Regenerating the mark

```bash
python assets/logo/build_logo.py
```

Deterministic - the dot jitter is seeded, so the output is byte-stable. Reads
`Molecular_Space_Definition/outputs/space_analysis/stage_10_expanded_24327/data/st/smiles_transformer_projection.csv`.

## Two things to know

**The background dots are a thinned sample.** 263 of 24,327 molecules are drawn,
and points falling inside the letter stencil are dropped. The mark is not a density map;
do not reuse it as a figure. `Molecular_Space_Definition/outputs/` has the real
projection plots.

**The numeral `9` is live text**, not outlines - the one place the logo depends on
a font (`Helvetica Neue, Helvetica, Arial, sans-serif`). It renders correctly in
browsers and on GitHub. Before sending the mark to a printer or a third party,
convert that glyph to outlines; every vector editor does it in one step. Nothing
else in any of these files depends on a font.
