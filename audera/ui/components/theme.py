"""Brand theme adapter for NiceGUI / Quasar apps.

Serves ``brand/tokens.css`` and the self-hosted woff2 font files as NiceGUI
static assets, maps brand tokens to Quasar color slots, and injects page-level
CSS that applies the light palette.

Call ``apply_defaults()`` once from ``run()`` before ``ui.run()``.
Call ``apply_page()`` once per page render (after ``ui.header``).
The streamer also calls ``apply_install()`` once and ``install_page()`` on each page, so that a phone
can add the web app to its home screen. The setup wizard does not.
"""

import importlib.resources
from pathlib import Path

from fastapi.responses import JSONResponse
from nicegui import Client, app, ui

# ---- Brand token values (duplicated from tokens.css for app.colors) ----
# Quasar's color API takes hex strings, not CSS var() references, so these are
# stated once here and must stay in sync with brand/tokens.css. NiceGUI applies
# the Quasar brand as inline CSS variables on the root element at startup, and an
# inline style beats a stylesheet `:root {}` rule — so a page-CSS `--q-primary`
# override never wins. `app.colors()` is the only setter Quasar honors; the hexes
# below feed it, plus the header's inline `style=` and the ECharts canvas.
INK = '#1A1A18'
INK_3 = '#7A7A74'
PAPER = '#FAFAF8'
PAPER_2 = '#F3F2EF'
UP = '#5A7A4A'


def _brand_dir() -> Path:
    """Returns the brand directory.

    Checks the vendored package resource first (``audera/ui/static/brand/``),
    then falls back to ``brand/`` at the repo root for editable installs.
    """
    try:
        pkg_brand = Path(str(importlib.resources.files('audera.ui.static') / 'brand'))
        if pkg_brand.is_dir():
            return pkg_brand
    except ModuleNotFoundError:
        pass
    # Editable install or dev: brand/ lives at the repo root, one level above the audera package.
    return Path(str(importlib.resources.files('audera'))).parent / 'brand'


def _fonts_dir() -> Path:
    """Returns the fonts directory."""
    return _brand_dir() / 'fonts'


def apply_defaults() -> None:
    """Registers brand static files and sets Quasar color slots.

    Must be called once from ``run()`` before ``ui.run()``. Quasar's brand colors
    are set through ``app.colors()`` (not a page-CSS ``:root`` override), because
    NiceGUI applies them as inline root-element variables that a stylesheet rule
    cannot beat.
    """
    app.add_static_files('/brand', str(_brand_dir()))
    app.add_static_files('/brand/fonts', str(_fonts_dir()))
    app.colors(
        primary=INK,
        secondary=INK_3,
        accent=INK,
        positive=UP,
    )


# Page-level CSS that wires up the light brand palette. Injected once per page
# via ui.add_head_html so it lands after Quasar's defaults.
_PAGE_CSS = """
<link rel="stylesheet" href="/brand/tokens.css">
<style>
  /* Font faces (@font-face) are declared once in brand/tokens.css, linked
     above, so both apps and the website share one set. Do not restate them
     here. */

  /* Quasar color slots (--q-primary etc.) are set in Python via app.colors();
     a stylesheet :root override would lose to the inline root-element variables
     NiceGUI writes at startup. See apply_defaults(). */

  /* Light palette */
  body {
    background: var(--paper) !important;
    color: var(--ink) !important;
    font-family: var(--font-sans) !important;
  }
  .q-page {
    background: var(--paper) !important;
  }
  .q-tab-panel {
    background: var(--paper) !important;
  }

  /* Header wordmark: display serif, italic. Matches the website header. */
  .audera-wordmark {
    font-family: var(--font-display) !important;
    font-style: italic;
    font-weight: 400;
    font-size: var(--wordmark-size);
    font-variation-settings: 'opsz' 40, 'SOFT' 100, 'wght' 400;
    letter-spacing: -0.01em;
    line-height: 1;
  }

  /* Card headings: sans. A markdown **strong** word switches to the display
     serif italic, accenting a brand name or key term. */
  .audera-heading {
    font-family: var(--font-sans) !important;
    font-weight: 600;
    letter-spacing: -0.01em;
    line-height: 1.1;
  }
  .audera-heading strong {
    font-family: var(--font-display) !important;
    font-style: italic;
    /* Thin italic (wght 300) against the bold sans heading. Fraunces has a
       smaller x-height than Inter, so bump the size to align on one line. */
    font-size: 1.12em;
    font-weight: 300;
    font-variation-settings: 'opsz' 40, 'SOFT' 100, 'wght' 300;
    letter-spacing: -0.01em;
  }

  /* Markdown links: ink text, dotted underline that goes solid on hover.
     Scoped to markdown so buttons and chips are untouched. */
  .nicegui-markdown a {
    color: var(--ink);
    text-decoration: none;
    border-bottom: 1px dotted var(--ink-3);
    transition: border-bottom-color var(--duration) var(--ease);
  }
  .nicegui-markdown a:hover {
    border-bottom: 1px solid var(--ink);
  }

  /* Quasar button overrides: underline CTA style. Wrapped in @layer quasar so
     these win: Quasar's utility classes (.bg-primary, .text-white) live in that
     layer, and for !important declarations layer order is reversed, so an
     unlayered !important would lose to Quasar's. */
  @layer quasar {
    .q-btn {
      border-radius: var(--radius) !important;
      font-weight: 500;
      letter-spacing: 0.02em;
      text-transform: none !important;
      transition: all var(--duration) var(--ease);
    }
    /* The stream chip is round, the one exception to the square buttons. */
    .q-btn.audera-chip {
      border-radius: 9999px !important;
    }
    .q-btn:not(.q-btn--flat) {
      background: none !important;
      color: var(--ink) !important;
      box-shadow: none !important;
      border: none !important;
      border-bottom: 1px solid var(--ink) !important;
      padding: 4px 0 !important;
      min-height: unset !important;
    }
    /* Quasar paints the elevation shadow on .q-btn::before, not .q-btn, so the
       box-shadow reset above never reaches it. Flatten the pseudo-element too. */
    .q-btn::before {
      box-shadow: none !important;
    }
    /* Flat icon buttons: ink when enabled, --ink-4 when disabled. Quasar's
       default disabled state (opacity 0.7 over --ink-3) leaves enabled and
       disabled nearly the same gray, so set an explicit color and reset opacity. */
    .q-btn--flat {
      color: var(--ink) !important;
    }
    .q-btn--flat:hover {
      color: var(--ink) !important;
    }
    .q-btn--flat.disabled {
      color: var(--ink-4) !important;
      opacity: 1 !important;
    }

    /* Segmented control (q-btn-toggle): single-select group. The reset above
       turns each segment into an underlined link with no selected state, so
       restyle as a bordered control with dividers and an ink-filled active
       segment (Quasar marks it .bg-primary/.text-white). */
    .q-btn-toggle {
      border: 1px solid var(--ink) !important;
      border-radius: 0 !important;
      box-shadow: none !important;
      overflow: hidden;
      /* overflow: hidden drops the min-height to 0, so a scrolling dialog squeezed it to a line. */
      flex-shrink: 0;
    }
    /* A form's segmented control (the automation editor) fills its row. */
    .q-btn-toggle.audera-seg .q-btn {
      padding: 5px 0 !important;
      font-size: 13px;
      line-height: 1.45;
    }
    .q-btn-toggle .q-btn {
      background: none !important;
      color: var(--ink) !important;
      box-shadow: none !important;
      border: none !important;
      border-left: 1px solid var(--ink) !important;
      border-radius: 0 !important;
      padding: 6px 16px !important;
      min-height: unset !important;
    }
    .q-btn-toggle .q-btn:first-child {
      border-left: none !important;
    }
    .q-btn-toggle .q-btn.bg-primary,
    .q-btn-toggle .q-btn.text-white {
      background: var(--ink) !important;
      color: var(--paper) !important;
    }

    /* The toolbar's items: --ink-3 icons, and the active item in --ink with a short rule. */
    .audera-toolbar .q-btn.q-btn--flat {
      color: var(--ink-3) !important;
      border-radius: 0 !important;
      height: 100%;
      width: 100%;
    }
    .audera-toolbar .q-btn.q-btn--flat.audera-active {
      color: var(--ink) !important;
    }
  }

  /* The toolbar at the bottom (pages/_shared.toolbar). On a phone, a bar on paper over the full
     width, above the home indicator. A plain browser tab gives env(safe-area-inset-bottom) = 0. */
  .q-footer.audera-toolbar {
    display: grid !important;
    grid-template-columns: repeat(4, 1fr);
    gap: 0 !important;
    padding: 0 0 env(safe-area-inset-bottom) !important;
    background: var(--paper) !important;
    border-top: 1px solid var(--rule-strong);
  }
  .audera-toolbar .q-btn { height: 58px; }
  .audera-toolbar .q-icon { font-size: 26px; }
  .audera-toolbar .audera-active::after {
    content: ''; position: absolute; top: 0; left: 50%; transform: translateX(-50%);
    width: 28px; height: 2px; background: var(--ink);
  }
  /* A wider screen: the same toolbar floats, centered, with 8 px corners, and the page is one column. */
  @media (min-width: 600px) {
    .q-footer.audera-toolbar {
      left: 50% !important; right: auto !important; bottom: 20px !important;
      transform: translateX(-50%) !important;
      width: 260px; padding: 0 10px !important;
      border: 1px solid var(--rule-strong); border-radius: 8px;
      box-shadow: 0 4px 16px var(--rule-strong);
    }
    .audera-toolbar .q-btn { height: 50px; }
    .audera-toolbar .audera-active::after { top: auto; bottom: 4px; width: 18px; }
    .nicegui-content.audera-with-toolbar { max-width: 520px; margin: 0 auto; padding-bottom: 48px; }
  }

  /* A tab that copy names: the tab's icon, then its name, which do not break apart. */
  .audera-tab-name { white-space: nowrap; }
  .audera-tab-name .q-icon { font-size: 17px; vertical-align: -3px; margin-right: 1px; }

  /* Automation editor: color swatches, day chips and single-choice rows. Plain elements, not
     q-btn, so the underline reset above does not apply. */
  .audera-swatch {
    width: 22px; height: 22px; border-radius: 50%; border: 0; padding: 0; cursor: pointer;
  }
  .audera-swatch[aria-pressed='true'] { outline: 2px solid var(--ink); outline-offset: 2px; }
  .audera-day {
    display: inline-block; border: 1px solid var(--rule-strong); padding: 3px 9px; font-size: 13px;
    margin: 0 4px 4px 0; background: none; color: var(--ink); cursor: pointer;
  }
  .audera-day[aria-pressed='true'] { background: var(--ink); color: var(--paper); border-color: var(--ink); }
  .audera-check { padding: 5px 0; }
  .audera-check .q-checkbox__inner--falsy { color: var(--ink-3); }
  .audera-check .q-checkbox__label { padding-left: 10px; }
  .audera-row {
    display: flex; align-items: center; gap: 10px; padding: 8px 0; border-bottom: 1px solid var(--rule);
    cursor: pointer;
  }
  .audera-picker {
    display: flex; align-items: center; border-bottom: 1px solid var(--rule-strong); padding: 6px 0;
    font-size: 15px; cursor: pointer;
  }
  .audera-radio {
    width: 18px; height: 18px; border: 2px solid var(--ink-3); border-radius: 50%; flex: none; position: relative;
  }
  .audera-row[aria-checked='true'] .audera-radio { border-color: var(--ink); }
  .audera-row[aria-checked='true'] .audera-radio::after {
    content: ''; position: absolute; inset: 3px; border-radius: 50%; background: var(--ink);
  }

  /* Notices (components/callout.py): a square wash with no bar, icon or title. */
  .audera-notice { padding: 10px 12px; font-size: 14px; color: var(--ink-2); }
  .audera-notice .q-btn { margin-top: 6px; }

  /* Household passcode: a centered PIN field, and the error under it. */
  .audera-pin { width: 160px; margin: 18px auto 6px; }
  .audera-pin .q-field__control { height: auto; min-height: 0; }
  .audera-pin input {
    text-align: center; font: 22px var(--font-mono); letter-spacing: .4em; padding: 6px 0;
    border-bottom: 2px solid var(--ink);
  }
  .audera-passcode input { font-family: var(--font-mono); }
  .audera-digits input { -webkit-text-security: disc; }
  .audera-error { color: var(--q-negative); font-size: 13px; text-align: center; min-height: 18px; }
</style>
"""


# The web app manifest. Both colors are ink, so that the phone's status bar runs into the header, and the
# phone's own splash and the loading screen read as one screen.
MANIFEST = {
    'name': 'Audera',
    'short_name': 'Audera',
    'start_url': '/',
    'display': 'standalone',
    'theme_color': INK,
    'background_color': INK,
    'icons': [
        {'src': f'/brand/icon-{size}.png', 'sizes': f'{size}x{size}', 'type': 'image/png', 'purpose': 'any maskable'}
        for size in (192, 512)
    ],
}

_LOADING_GAP = '22px'

_INSTALL_HEAD = f"""
<link rel="manifest" href="/manifest.webmanifest">
<link rel="apple-touch-icon" href="/brand/icon-180.png">
<meta name="theme-color" content="{INK}">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black">
<meta name="apple-mobile-web-app-title" content="Audera">
<style>
  /* The loading screen: "Audera" on ink with a thin loading bar, until the page connects. */
  #audera-loading {{
    position: fixed; inset: 0; z-index: 9999; background: var(--ink); color: var(--paper);
    display: flex; flex-direction: column; align-items: center; justify-content: center; gap: {_LOADING_GAP};
    transition: opacity var(--duration) var(--ease);
  }}
  #audera-loading.audera-loaded {{ opacity: 0; pointer-events: none; }}
  .audera-loading-word {{
    font: 300 italic 44px var(--font-display); font-variation-settings: 'opsz' 40, 'SOFT' 100, 'wght' 300;
  }}
  #audera-loading .audera-loading-bar {{
    width: 72px; height: 2px; overflow: hidden; background: color-mix(in srgb, var(--paper) 18%, transparent);
  }}
  #audera-loading .audera-loading-bar i {{
    display: block; width: 24px; height: 100%; background: var(--paper);
    animation: audera-loading 1.1s ease-in-out infinite alternate;
  }}
  @keyframes audera-loading {{ from {{ transform: translateX(0); }} to {{ transform: translateX(48px); }} }}
  .audera-seen #audera-loading {{ display: none; }}
</style>
<script>
  // The loading screen shows once for each browser tab, not on each navigation or reload.
  if (sessionStorage.getItem('audera-loaded')) document.documentElement.classList.add('audera-seen');
</script>
"""

_LOADING_HTML = (
    '<div id="audera-loading" aria-hidden="true">'
    '<div class="audera-loading-word">Audera</div><div class="audera-loading-bar"><i></i></div></div>'
)

# Idempotent, because NiceGUI calls the connect handler again after a reconnect.
_HIDE_LOADING_JS = """
const screen = document.getElementById('audera-loading');
if (screen) { screen.classList.add('audera-loaded'); setTimeout(() => screen.remove(), 400); }
sessionStorage.setItem('audera-loaded', '1');
"""


# The passcode page (components/passcode.py) continues the loading screen: "Audera" starts where the
# loading screen shows it and moves up to 22% of the height, so that no phone keypad covers the button.
# Added after _PAGE_CSS, whose paper background and ink buttons these rules replace.
_PASSCODE_CSS = f"""
<style>
  body, .q-page {{ background: var(--ink) !important; }}
  .audera-gate {{
    position: fixed; left: 0; right: 0; top: 22%; color: var(--paper);
    display: flex; flex-direction: column; align-items: center; gap: {_LOADING_GAP};
    animation: audera-rise var(--duration) var(--ease);
  }}
  /* 39px is half the height of the loading screen's word, gap and bar. */
  @keyframes audera-rise {{ from {{ top: calc(50% - 39px); }} }}
  /* The page takes the place of the loading screen at once, so that "Audera" does not show twice. */
  body:has(.audera-gate) #audera-loading {{ display: none; }}
  /* The form's red after a wrong passcode reaches the message and the line through currentColor. */
  .audera-gate-form {{ width: 280px; animation: audera-appear var(--duration) var(--ease); }}
  @keyframes audera-appear {{ from {{ opacity: 0; }} }}
  .audera-gate-form [role=status] {{
    font-size: 14px; line-height: 20px; color: color-mix(in srgb, currentColor 72%, transparent);
  }}
  .audera-gate-form.text-red-500 [role=status] {{ color: inherit; font-weight: 500; }}
  .audera-gate-entry {{
    display: flex; align-items: center; height: 46px;
    border-bottom: 2px solid color-mix(in srgb, currentColor 45%, transparent);
  }}
  .audera-gate-entry:focus-within, .text-red-500 .audera-gate-entry {{ border-bottom-color: currentColor; }}
  .audera-gate-entry .audera-digits {{ flex: 1; min-width: 0; }}
  .audera-gate-entry input {{
    font: 22px var(--font-mono); letter-spacing: .35em; color: var(--paper); caret-color: var(--paper);
  }}
  @layer quasar {{
    .audera-gate-entry .q-btn.q-btn--flat {{
      color: var(--paper) !important; font-size: 15px; height: 46px; padding: 0 0 0 16px;
    }}
  }}
  @media (prefers-reduced-motion: reduce) {{ .audera-gate, .audera-gate-form {{ animation: none; }} }}
</style>
"""


def apply_install() -> None:
    """Serves the web app manifest at ``/manifest.webmanifest``. Call once from the streamer's ``run()``."""

    @app.get('/manifest.webmanifest', include_in_schema=False)
    def _manifest() -> JSONResponse:
        return JSONResponse(MANIFEST, media_type='application/manifest+json')


def install_page() -> None:
    """Adds the install tags and the loading screen to the current page, and removes the screen when the page connects."""
    ui.add_head_html(_INSTALL_HEAD)
    ui.add_body_html(_LOADING_HTML)
    ui.context.client.on_connect(hide_loading)


def hide_loading(client: Client) -> None:
    """Fades out the loading screen on `client`'s page, and removes it."""
    client.run_javascript(_HIDE_LOADING_JS)


def apply_page() -> None:
    """Injects brand CSS and font-face declarations into the current page.

    Call once per page render, after the header.
    """
    ui.add_head_html(_PAGE_CSS)


def apply_passcode_page() -> None:
    """Injects the brand CSS and the passcode page's ink styles into the current page, which has no header."""
    apply_page()
    ui.add_head_html(_PASSCODE_CSS)
