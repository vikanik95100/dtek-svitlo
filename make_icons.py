"""Render the app icon (yellow tile with a lightning bolt) to PNGs using Playwright."""
from pathlib import Path

from playwright.sync_api import sync_playwright

SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="{s}" height="{s}">
<rect width="512" height="512" fill="#ffd21f"/>
<path d="M286 64 L126 292 H244 L214 448 L386 204 H268 Z" fill="#16130a"/>
</svg>"""

out = Path(__file__).parent / "docs"
with sync_playwright() as p:
    b = p.chromium.launch()
    for s in (180, 192, 512):
        pg = b.new_page(viewport={"width": s, "height": s})
        pg.set_content(f"<body style='margin:0'>{SVG.format(s=s)}</body>")
        pg.screenshot(path=str(out / f"icon-{s}.png"))
    b.close()
