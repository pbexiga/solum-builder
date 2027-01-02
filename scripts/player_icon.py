"""solum-player's icon (D-1078), drawn from the brand's outlined favicon, which is the knob as
it is, and the colours of `web/theme.css`. Writes `player/data/icon/`: the drawing, the one for
32 pixels and under, the Mac's `.icns` and the window's picture on Linux.
Usage, in the dev image: python scripts/player_icon.py"""

import io
import math
import re
from pathlib import Path

from PIL import Image
from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
MARK = ROOT / "web" / "assets" / "brand" / "favicon-outlined.svg"
THEME = ROOT / "web" / "theme.css"
OUT = ROOT / "player" / "data" / "icon"
SMALL = 32  # pixels: from here down the mark can't be read, so it's left out
LOW, TURNED, HIGH = -135.0, 45.0, 135.0  # degrees from straight up, as a pot turns
ARC = 35.5  # the arc's radius, in hundredths of the side


def colour(name: str) -> str:
    found = re.search(rf"--{name}:\s*(#[0-9A-Fa-f]{{6}})", THEME.read_text("utf-8"))
    if found is None:
        raise ValueError(f"web/theme.css has no colour called --{name}")
    return found[1]


def at(radius: float, degrees: float) -> str:
    turn = math.radians(degrees)
    return f"{50 + radius * math.sin(turn):.2f} {50 - radius * math.cos(turn):.2f}"


def arc(start: float, end: float, look: str) -> str:
    far = int(end - start > 180)
    return (
        f'<path d="M{at(ARC, start)}A{ARC} {ARC} 0 {far} 1 {at(ARC, end)}" '
        f'fill="none" stroke-linecap="round" {look}/>'
    )


def drawing(small: bool) -> str:
    """The icon as SVG; `small` has a thicker arc and pointer and no mark."""
    width, knob = (8.5, 25.0) if small else (5.0, 30.0)
    inside, outside = (8.0, 23.5) if small else (25.2, 31.2)
    pointer, cap = (8.0, "round") if small else (2.6, "butt")
    mark = re.sub(r"^<svg[^>]*>|</svg>\s*$", "", MARK.read_text("utf-8").strip())
    parts = [
        f'<rect x="8" y="8" width="84" height="84" rx="19" fill="{colour("slate")}"/>',
        '<rect x="8.4" y="8.4" width="83.2" height="83.2" rx="18.6" fill="none" '
        f'stroke="{colour("bone")}" stroke-opacity="0.16" stroke-width="0.8"/>',
        arc(TURNED, HIGH, f'stroke="{colour("ink")}" stroke-opacity="0.5" stroke-width="{width}"'),
        arc(LOW, TURNED, f'stroke="{colour("warning")}" stroke-width="{width}"'),
        f'<circle cx="50" cy="50" r="{knob}" fill="{colour("ink")}"/>',
        ""
        if small
        else '<g transform="translate(23.4375 23.4375) scale(0.53125)">' + mark + "</g>",
        f'<path d="M{at(inside, TURNED)}L{at(outside, TURNED)}" stroke="{colour("bone")}" '
        f'stroke-width="{pointer}" stroke-linecap="{cap}"/>',
    ]
    body = "\n".join(part for part in parts if part)
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">\n{body}\n</svg>\n'


def picture(page: Page, side: int) -> Image.Image:
    page.set_viewport_size({"width": side, "height": side})
    look = f"<style>body{{margin:0}}svg{{display:block;width:{side}px}}</style>"
    page.set_content(look + drawing(side <= SMALL))
    return Image.open(io.BytesIO(page.screenshot(omit_background=True))).convert("RGBA")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "solum-player.svg").write_text(drawing(False), "utf-8")
    (OUT / "solum-player-small.svg").write_text(drawing(True), "utf-8")
    with sync_playwright() as play:
        browser = play.chromium.launch()
        page = browser.new_page()
        sides = {side: picture(page, side) for side in (32, 64, 128, 256, 512, 1024)}
        browser.close()
    sides[128].save(OUT / "solum-player.png", optimize=True)
    others = [image for side, image in sides.items() if side < 1024]
    sides[1024].save(OUT / "solum-player.icns", append_images=others)


if __name__ == "__main__":
    main()
