"""Cut the book's figures out of your own RTK 6th edition PDF.

LOCAL USE ONLY. Writes private/rtk6-figures.json (git-ignored) with:
- "frames":     frame number -> the stroke-by-stroke rows printed under that frame
- "primitives": [{afterFrame, name, rows}] for the primitive boxes
- "glyphs":     private-use code point (e.g. "e03a") -> image of that primitive shape.
                The ebook draws many primitives with its own font, so these code
                points show up as nothing on a phone.
- "figureGlyphs" / "figureUses": shapes the ebook draws with its stroke-order font
                under ordinary kanji code points (so "horns" reads as 僞). Each use
                records the words before it, so extract_book.py can swap exactly that
                character for an image.
Run scripts/extract_book.py afterwards: it merges this file into rtk6-book.json.

Usage:
    python scripts/extract_figures.py rtkv6.pdf

Needs: `pip install playwright pillow`, Microsoft Edge or `playwright install chromium`,
and `npm install` (for pdfjs-dist). The PDF is read in a local browser with pdf.js, which
draws the book's own fonts.
"""

import base64
import io
import json
import re
import sys
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from PIL import Image, ImageOps
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "private" / "rtk6-figures.json"
PDFJS = ROOT / "node_modules" / "pdfjs-dist" / "build"
TOTAL = 2200

# Type sizes used by the book's layout (PDF points), found by inspecting the PDF.
FRAME_NUMBER, STAR, STROKE_ROW = 16.9, 21.2, 27.5
LEFT_COLUMN = 110  # frame numbers, stars and the big kanji sit left of this x
INK = (236, 235, 242)  # the app's text colour; figures are drawn in it on transparency


def near(a: float, b: float, tol: float = 0.7) -> bool:
    return abs(a - b) <= tol


def is_pua(ch: str) -> bool:
    return 0xE000 <= ord(ch) <= 0xF8FF


def serve(pdf: Path) -> tuple[ThreadingHTTPServer, int]:
    routes = {"/book.pdf": pdf, "/render.html": ROOT / "scripts" / "figures" / "render.html"}

    class Handler(SimpleHTTPRequestHandler):
        def translate_path(self, path):
            path = path.split("?")[0]
            if path in routes:
                return str(routes[path])
            if path.startswith("/pdfjs/"):
                return str(PDFJS / path.removeprefix("/pdfjs/"))
            return str(ROOT / "nonexistent")

        def guess_type(self, path):
            return "text/javascript" if str(path).endswith(".mjs") else super().guess_type(path)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, server.server_address[1]


def is_cjk(ch: str) -> bool:
    return 0x2E80 <= ord(ch) <= 0x9FFF or 0xF900 <= ord(ch) <= 0xFAFF or ord(ch) >= 0x20000


def analyse(pages: dict[int, list]) -> tuple[dict, list, dict, dict, list]:
    """Walk the pages in reading order and attach stroke rows to frames and primitives."""
    frames: dict[int, list] = {}
    primitives: list[dict] = []
    glyphs: dict[str, tuple] = {}  # code point -> (size, page, box)
    figure_glyphs: dict[str, tuple] = {}  # "font:char" -> (size, page, box)
    figure_uses: list[dict] = []
    figure_fonts = {it[5] for items in pages.values() for it in items if near(it[4], STROKE_ROW, 0.8)}
    expected, anchor, prim, last_page = 1, None, None, 0
    for page_no in sorted(pages):
        if expected > TOTAL and page_no > last_page:
            break  # past the last frame: the indexes follow
        items = sorted(pages[page_no], key=lambda it: (-round(it[2], 1), it[1]))
        for s, x, y, w, size, font in items:
            t = s.strip()
            m = re.fullmatch(r"\D?\s*(\d{1,4})", t)
            if m and near(size, FRAME_NUMBER) and x < LEFT_COLUMN and int(m.group(1)) == expected:
                anchor = frames.setdefault(expected, [])
                expected += 1
                prim, last_page = None, page_no
                continue
            if t == "*" and near(size, STAR) and x < LEFT_COLUMN:
                name = " ".join(o[0].strip() for o in items
                                if near(o[2], y, 4) and near(o[4], FRAME_NUMBER) and o[1] > 200)
                primitives.append({"afterFrame": expected - 1, "name": name, "rows": []})
                anchor = primitives[-1]["rows"]
                prim = len(primitives) - 1
                continue
            if (font in figure_fonts and len(t) == 1 and is_cjk(t)
                    and not near(size, STROKE_ROW, 0.8)):
                key = f"{font}:{t}"
                box = [x - 1, y - 0.3 * size, x + w + 1, y + 0.95 * size]
                if size > figure_glyphs.get(key, (0,))[0]:
                    figure_glyphs[key] = (size, page_no, box)
                lead = x < LEFT_COLUMN and prim is not None
                before = "".join(o[0] for o in sorted(items, key=lambda o: o[1])
                                 if near(o[2], y, 2) and o[1] < x)
                figure_uses.append({"key": key, "char": t, "kind": "lead" if lead else "inline",
                                    "primitive": prim if lead else None,
                                    "afterFrame": expected - 1, "before": before[-60:]})
                continue
            if near(size, STROKE_ROW, 0.8) and anchor is not None:
                box = [x, y - 0.3 * size, x + w, y + 0.95 * size]
                last = anchor[-1] if anchor else None
                if last and last["page"] == page_no and near(last["y"], y, 1.5):
                    last["box"] = [min(last["box"][0], box[0]), last["box"][1], max(last["box"][2], box[2]), last["box"][3]]
                else:
                    anchor.append({"page": page_no, "y": y, "box": box})
            core = t.rstrip(".,;:)")  # e.g. "." at the end of a sentence
            if len(core) == 1 and is_pua(core) and not near(size, STROKE_ROW, 0.8) \
                    and size > glyphs.get(f"{ord(core):04x}", (0,))[0]:
                gw = w if core == t else size  # a glyph is about as wide as it is tall
                glyphs[f"{ord(core):04x}"] = (size, page_no, [x - 1, y - 0.3 * size, x + gw + 1, y + 0.95 * size])
    return frames, primitives, glyphs, figure_glyphs, figure_uses


def to_ink(data_url: str, max_height: int) -> str:
    """Trim a black-on-white crop and redraw it as app-coloured ink on transparency."""
    raw = base64.b64decode(data_url.split(",", 1)[1])
    gray = ImageOps.grayscale(Image.open(io.BytesIO(raw)))
    dark = gray.point(lambda v: 255 if v < 200 else 0)
    bbox = dark.getbbox()
    if bbox:
        gray = gray.crop((max(0, bbox[0] - 3), max(0, bbox[1] - 3),
                          min(gray.width, bbox[2] + 3), min(gray.height, bbox[3] + 3)))
    if gray.height > max_height:
        gray = gray.resize((max(1, round(gray.width * max_height / gray.height)), max_height), Image.LANCZOS)
    alpha = ImageOps.invert(gray)
    ink = Image.new("RGBA", gray.size, INK + (0,))
    ink.putalpha(alpha)
    buf = io.BytesIO()
    ink.save(buf, "PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def main() -> None:
    pdf = Path(sys.argv[1]).resolve()
    server, port = serve(pdf)
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(channel="msedge")
        except Exception:
            browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(f"http://127.0.0.1:{port}/render.html")
        page.wait_for_function("window.ready === true")
        pages: dict[int, list] = {}
        for start in range(1, 1000, 100):
            chunk = page.evaluate(f"items({start}, {start + 99})")
            if not chunk:
                break
            pages.update({int(k): v for k, v in chunk.items()})
        frames, primitives, glyphs, figure_glyphs, figure_uses = analyse(pages)
        print(f"pages {len(pages)}  frames found {len(frames)}  primitive boxes {len(primitives)}  "
              f"glyphs {len(glyphs)}  figure-font shapes {len(figure_glyphs)} ({len(figure_uses)} uses)")

        # Crop page by page: each page is rendered once.
        jobs: dict[int, list] = {}
        for frame, rows in frames.items():
            for i, r in enumerate(rows):
                jobs.setdefault(r["page"], []).append((("frame", frame, i), r["box"], 2.5, 72))
        for k, prim in enumerate(primitives):
            for i, r in enumerate(prim["rows"]):
                jobs.setdefault(r["page"], []).append((("prim", k, i), r["box"], 2.5, 72))
        for cp, (size, pg, box) in glyphs.items():
            jobs.setdefault(pg, []).append((("glyph", cp, 0), box, 96 / size, 96))
        for key, (size, pg, box) in figure_glyphs.items():
            jobs.setdefault(pg, []).append((("figure", key, 0), box, 96 / size, 96))
        images = {}
        for pg in sorted(jobs):
            for scale in {j[2] for j in jobs[pg]}:
                batch = [j for j in jobs[pg] if j[2] == scale]
                urls = page.evaluate("([p, b, s]) => crop(p, b, s)", [pg, [j[1] for j in batch], scale])
                for job, url in zip(batch, urls):
                    images[job[0]] = to_ink(url, job[3])
        browser.close()
    server.shutdown()

    out = {
        "frames": {str(f): [images[("frame", f, i)] for i in range(len(rows))] for f, rows in frames.items() if rows},
        "primitives": [{"afterFrame": prim["afterFrame"], "name": prim["name"],
                        "rows": [images[("prim", k, i)] for i in range(len(prim["rows"]))]}
                       for k, prim in enumerate(primitives)],
        "glyphs": {cp: images[("glyph", cp, 0)] for cp in glyphs},
        "figureGlyphs": {key: images[("figure", key, 0)] for key in figure_glyphs},
        "figureUses": figure_uses,
    }
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(out), encoding="utf-8")
    print(f"frames with stroke rows {len(out['frames'])}  primitives with rows "
          f"{sum(1 for p in out['primitives'] if p['rows'])}  glyphs {len(out['glyphs'])}")
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
