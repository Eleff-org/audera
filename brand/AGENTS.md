# Brand

`brand/` defines palette, typography, shape, and motion for both the Audera website and the NiceGUI apps. `tokens.css` is the single source of truth: every value is a CSS custom property on `:root` with an inline comment on its role. Consumers use `var(--token)`; nothing hard-codes a hex value.

## Principles

1. **Monochrome.** Ink and paper only. The one non-monochrome token is `--accent-wash`, the `::selection` highlight; there is no general-purpose accent. The exceptions are the status colors (green for playing, gray for idle, red for not running, amber for a pending setup), the notice washes (`--info-wash`, `--warning-wash`, `--error-wash`, `--note-wash` and `--important-wash`), and the automation palette (`--auto-*`), which marks each automation's card and chip.
2. **Precision over ornament.** Structure comes from alignment, spacing, and restraint, not decoration.
3. **Zero border radius** (`--radius: 0`). Every element is square, except the round stream and automation chips (`.audera-chip`), the round status dots, and the round automation color swatches.
4. **Underline CTAs and ghost chips.** No filled or colored buttons.
5. **Motion only where it communicates state**, via `--duration` / `--ease`.
6. **Light theme only.** One token set, no dark-mode toggle.

## Typography

Three self-hosted variable fonts, vendored under `fonts/` as woff2 (no CDN, so the setup app serves offline), all SIL OFL from Google Fonts, Latin subset. The `@font-face` rules are declared once in `tokens.css`; no other file restates them.

- **Fraunces** (display) — wordmark, headings, pull quotes; italic weight 300 for brand emphasis.
- **Inter** (sans) — UI text and body copy.
- **JetBrains Mono** (mono) — data, metadata, technical values.

Per-role `font-variation-settings` live where they are used (`website/index.html` and `audera/ui/components/theme.py`).

## Quasar / NiceGUI color slots

| Quasar slot | Brand token |
|---|---|
| `primary` | `--ink` |
| `secondary` | `--ink-3` |
| `accent` | `--ink` |
| `positive` | `--up` |

`audera/ui/components/theme.py`'s `apply_defaults` sets Quasar's slots with `app.colors()`, from the hex constants `INK`, `INK_3` and `UP`. NiceGUI writes the slots as inline styles on the root element, and an inline style beats a stylesheet, so a CSS `--q-primary` override never takes effect. Keep the constants the same as `tokens.css`. The paper background is applied as CSS (`background: var(--paper)` in `theme.py`), not a Quasar color slot. The other hex constants (`PAPER`, `PAPER_2`) are for the consumers that cannot resolve a CSS `var()`: the header's inline `style=` and the ECharts canvas in `response_plot.py`.

## Consuming tokens

- **Apps (NiceGUI):** `theme.py` serves `tokens.css` and fonts via `app.add_static_files()` and sets Quasar's slots with `app.colors()`. See `audera/ui/AGENTS.md`.
- **Website (static):** `website/build.py` copies `tokens.css` and `fonts/` into `website/_site/brand/`, and the hand-written `website/index.html` links `brand/tokens.css` directly. The hero image uses `--radius-media` (12px) for rounded corners; the app default stays square (`--radius: 0`). See `website/AGENTS.md`.
- **Wheel:** Hatch `force-include` in `pyproject.toml` copies `tokens.css`, `fonts/` and the `icon-*.png` files into `audera/ui/static/brand/`; `theme.py` resolves the vendored copy first, repo-root `brand/` as fallback for editable installs.

## Home-screen icon

`icon.svg` is the source of the web app's icon: "Audera" in Fraunces italic, paper on ink, inside the maskable safe zone. It reads `tokens.css`, so render it in a browser, not in an image viewer. After a change, render the three PNGs again from the repo root:

```bash
for size in 512 192 180; do
  google-chrome --headless --hide-scrollbars --window-size=$size,$size --virtual-time-budget=3000 \
    --screenshot=brand/icon-$size.png "file://$PWD/brand/icon.svg"
done
```
