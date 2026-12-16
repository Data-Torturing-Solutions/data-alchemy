"""Build deck/dist/data-alchemy.pptx from the same source as the Slidev deck.

slides.md is parsed by Slidev's own parser (scripts/slides_json.mjs), figures are substituted from
figures.json, and every slide becomes real, editable PowerPoint text: titles, bullets, tables, code
and speaker notes. Mermaid diagrams are placed as pictures captured from the built Slidev deck
(dist/diagrams/, made by `npm run screenshots`); without them the diagram source is shown as text.
Audience-screen embeds become their static fallback text plus the live URL. <EventPhoto> pictures (cropped as on the
slide) come from deck/public/img/events/: if a photo is missing, a text panel with the component's `label` takes
its place, as on the web deck.

Branding (Assize Data, https://assizedata.co.uk): navy/gold palette, the tangram logo as PNG (rendered from
public/assize-logo-*.svg by scripts/brand_assets.mjs into dist/brand/), and the font "Jost". The font is only
named, not embedded: PowerPoint and LibreOffice fall back to a default sans font if Jost is not installed. To
see the intended look, install the TTFs in deck/public/fonts/ (double-click each, or copy them to
~/Library/Fonts on macOS, Settings > Fonts on Windows, ~/.local/share/fonts on Linux) before opening the file.

The join QR and links use the public worker (deck/worker.config.json: https://devdottalk.assizedata.co.uk, room
GOLD). WORKER_URL / VITE_WORKER_URL and VITE_WORKER_ROOM override it; an explicit localhost URL gets a warning
and a placeholder instead of a QR.

Run from the repo root (or `make deck-pptx`):
    uv run --with python-pptx==1.0.2 --with segno==1.6.6 python deck/scripts/build_pptx.py
"""
from __future__ import annotations

import html
import json
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.dml import MSO_LINE
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

DECK = Path(__file__).resolve().parents[1]
OUT = DECK / "dist" / "data-alchemy.pptx"
DEMOS = DECK / "dist" / "demos"  # recorded demo runs (scripts/record_demos.py, scripts/render_demos.mjs)

W, H = 13.333, 7.5
MARGIN = 0.55
FONT = "Jost"       # Assize brand font (SIL OFL); named only, PowerPoint falls back if it is not installed
MONO = "Consolas"
BRAND = DECK / "dist" / "brand"   # assize-logo-dark.png / -light.png from scripts/brand_assets.mjs
WORKER_CFG = json.loads((DECK / "worker.config.json").read_text())
TAGLINE = "Data analysis for the UK legal sector, built on primary sources."
# Characters used in slides.md that Jost has no glyph for. PowerPoint/LibreOffice would substitute a font chosen
# by the machine (U+2194 even comes out as a colour emoji), so text set in Jost gets plain ASCII instead.
# (Section-slide planet glyphs are set in Segoe UI Symbol on purpose and are not touched.)
JOST_MISSING = {"\u2194": "<->", "\u2192": "->", "\u2265": ">=", "\u2264": "<="}


def jost_safe(s: str) -> str:
    for ch, rep in JOST_MISSING.items():
        s = s.replace(ch, rep)
    return s

# Assize palette (same values as styles/index.css; text/background pairs >= 4.5:1)
C = {
    "bg": RGBColor(0x12, 0x20, 0x3C), "panel": RGBColor(0x0A, 0x13, 0x26), "text": RGBColor(0xEC, 0xEB, 0xE7),
    "muted": RGBColor(0xB9, 0xBF, 0xCC), "gold": RGBColor(0xC9, 0x99, 0x2C), "goldlight": RGBColor(0xE0, 0xB5, 0x4A),
    "code": RGBColor(0xF2, 0xD5, 0x8A), "line": RGBColor(0x4B, 0x58, 0x74), "raised": RGBColor(0x1B, 0x2D, 0x50),
    "red": RGBColor(0x8E, 0x28, 0x27), "redtext": RGBColor(0xF4, 0x97, 0x8E), "pass": RGBColor(0x6F, 0xD3, 0xA4),
    "black": RGBColor(0x07, 0x0D, 0x19), "white": RGBColor(0xEC, 0xEB, 0xE7), "ink": RGBColor(0x12, 0x20, 0x3C),
    "green": RGBColor(0x18, 0x74, 0x53), "slate": RGBColor(0x7D, 0x89, 0xA3), "redbar": RGBColor(0xB8, 0x40, 0x3E),
}
SECTION = {  # class -> (background, text colour)
    "nigredo": (C["black"], C["white"]), "albedo": (C["white"], C["ink"]), "citrinitas": (C["gold"], C["ink"]),
    "rubedo": (C["red"], RGBColor(0xFF, 0xFF, 0xFF)), "assay": (C["black"], C["goldlight"]),
}
STAGES = [("nigredo", C["slate"]), ("albedo", C["white"]), ("citrinitas", C["gold"]),
          ("rubedo", C["redbar"]), ("assay", C["green"])]


# ---------------------------------------------------------------- markdown -> blocks
@dataclass
class Block:
    kind: str                      # h1 h2 h3 p ul ol table code diagram live screen big cite image qr photo
    text: str = ""
    items: list = field(default_factory=list)
    rows: list = field(default_factory=list)
    lang: str = ""
    extra: dict = field(default_factory=dict)


def inline(s: str) -> str:
    s = re.sub(r"<br\s*/?>", " ", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = s.replace("**", "").replace("`", "")
    s = re.sub(r"(?<![\w*])\*(\S[^*]*?\S|\S)\*(?![\w*])", r"\1", s)  # *italic*
    s = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1 (\2)", s)
    return html.unescape(s).strip()


def attrs(tag: str) -> dict:
    out = {k: v for k, v in re.findall(r'(\w+)="([^"]*)"', tag)}
    out.update({k: v for k, v in re.findall(r"(\w+)='([^']*)'", tag)})
    for k, v in re.findall(r":(\w+)=\"([^\"]*)\"", tag):
        out[k] = v
    if re.search(r"\bcompact\b", tag):
        out["compact"] = True
    return out


def fallback_text(tag: str, figures: dict) -> list[str]:
    """Static content of the Vue fallback components, from figures.json (same data as the deck)."""
    name = re.match(r"<(\w+)", tag).group(1)
    a = attrs(tag)
    d = figures["data"]
    if name == "PollFallback":
        p = next((x for x in d["polls"] if x["id"] == a.get("id")), None)
        return [p["question"]] + [f"{i}. {o}" for i, o in enumerate(p["options"], 1)] if p else []
    if name == "MatchFallback":
        ids = re.findall(r"'(\w+)'", a.get("ids", "")) or ["m1", "m5", "m3"]
        lines = []
        for m in d["match"]:
            if m["id"] in ids:
                lines.append(f"{m['left']['text']}  |  {m['right']['text']}  ->  truth: {m['truth']}, "
                             f"matcher p = {m['matcher_probability']:.3f}")
        return lines
    if name == "AssayFallback":
        x = next((x for x in d["assay_items"] if x["id"] == a.get("id", "a1")), None)
        if not x:
            return []
        return [x["question"], f"official: {x['official']['value']:,} {x['unit']} ({x['official']['source']})",
                f"our pipeline: {x['pipeline']['value']:,} ({x['pipeline']['note']})"]
    return []


def parse_blocks(md: str, figures: dict) -> list[Block]:
    lines = md.splitlines()
    blocks: list[Block] = []
    i = 0
    while i < len(lines):
        ln = lines[i]
        s = ln.strip()
        if not s:
            i += 1
            continue
        if s.startswith("```"):
            lang = s[3:].split()[0] if len(s) > 3 else ""
            body = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                body.append(lines[i])
                i += 1
            i += 1
            blocks.append(Block("diagram" if lang == "mermaid" else "code", "\n".join(body), lang=lang))
            continue
        if s.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [inline(c) for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-+:?", c.replace(" ", "")) for c in lines[i].strip().strip("|").split("|")):
                    rows.append(cells)
                i += 1
            blocks.append(Block("table", rows=rows))
            continue
        if re.match(r"^(-|\d+\.)\s", s):
            ordered = bool(re.match(r"^\d+\.", s))
            items = []
            while i < len(lines) and re.match(r"^\s*(-|\d+\.)\s", lines[i]):
                items.append(inline(re.sub(r"^\s*(-|\d+\.)\s", "", lines[i])))
                i += 1
            blocks.append(Block("ol" if ordered else "ul", items=items))
            continue
        m = re.match(r"^(#{1,3})\s+(.*)", s)
        if m:
            blocks.append(Block(f"h{len(m.group(1))}", inline(m.group(2))))
            i += 1
            continue
        if s in ("::left::", "::right::", "::bottom::"):
            blocks.append(Block("slot", s.strip(":")))
            i += 1
            continue
        if s.startswith("<WorkerScreen"):
            a = attrs(s)
            inner = []
            i += 1
            while i < len(lines) and "</WorkerScreen>" not in lines[i]:
                inner.append(lines[i].strip())
                i += 1
            i += 1
            text = []
            has_qr = False
            for x in inner:
                if x.startswith("<") and re.match(r"<(PollFallback|MatchFallback|AssayFallback)", x):
                    text += fallback_text(x, figures)
                elif x.startswith("<JoinQR"):
                    has_qr = True  # the join screen's offline fallback: draw the real QR below the screen box
                elif re.fullmatch(r"</?div[^>]*>", x):
                    continue
                elif x:
                    text.append(inline(x))
            blocks.append(Block("screen", "\n".join(text), extra={"widget": a.get("widget", "")}))
            if has_qr:
                blocks.append(Block("qr"))
            continue
        if s.startswith("<LiveDemo"):
            a = attrs(s)
            blocks.append(Block("live", a.get("cmd", ""), extra={"note": a.get("note", ""), "rec": a.get("rec", "")}))
            i += 1
            continue
        if s.startswith("<JoinQR"):
            blocks.append(Block("qr"))
            i += 1
            continue
        if s.startswith("<EventPhoto"):
            blocks.append(Block("photo", extra=attrs(s)))
            i += 1
            continue
        if s.startswith("<img"):
            blocks.append(Block("image", attrs(s).get("src", "")))
            i += 1
            continue
        if re.match(r'^<div class="[^"]*\bassize-lockup\b', s):
            blocks.append(Block("brand", extra={"tagline": "tagline" in s}))
            i += 1
            continue
        m = re.match(r'^<div class="(da-cols|da-wideleft|da-wideright)">', s)
        if m:
            blocks.append(Block("cols", m.group(1)))
            i += 1
            continue
        if s == "<div>":
            blocks.append(Block("col"))
            i += 1
            continue
        if s == "</div>":
            i += 1
            continue
        m = re.match(r'^<div class="(cite|big|glyph)">(.*)</div>$', s)
        if m:
            blocks.append(Block(m.group(1), inline(m.group(2))))
            i += 1
            continue
        m = re.match(r'^<p class="([^"]*)">(.*)</p>$', s)
        if m:
            blocks.append(Block("p", inline(m.group(2)), extra={"small": "small" in m.group(1),
                                                                "punch": "punchline" in m.group(1)}))
            i += 1
            continue
        # paragraph: until blank line or a block start
        para = [s]
        i += 1
        while i < len(lines) and lines[i].strip() and not re.match(r"^(\||```|#|-\s|\d+\.\s|<|::)", lines[i].strip()):
            para.append(lines[i].strip())
            i += 1
        text = inline(" ".join(para))
        if text:  # wrapper-only HTML lines (<div class="...">) carry no text
            blocks.append(Block("p", text))
    return blocks


# ---------------------------------------------------------------- layout helpers
def est_lines(text: str, width_in: float, pt: float, mono: bool = False) -> int:
    cw = pt * (0.6 if mono else 0.5) / 72
    per = max(8, int(width_in / cw))
    return sum(max(1, -(-len(line) // per)) for line in (text.splitlines() or [""]))


def col_widths(rows: list, w: float) -> list[float]:
    """Column widths (inches) proportional to the longest cell in each column, capped.

    The cap keeps one very long column from squeezing the others to nothing; at 60 characters a prose column
    (e.g. "what it means here" on the opus slide) still gets more room than a short path column beside it."""
    ncol = max(len(r) for r in rows)
    need = [min(60, max(4, max(len(r[c]) if c < len(r) else 0 for r in rows))) for c in range(ncol)]
    return [w * n / sum(need) for n in need]


def row_heights(rows: list, w: float, f: float) -> list[float]:
    """Row heights (inches) from the wrapped line count of the tallest cell, so a wrapped row grows instead of
    spilling into the next one (LibreOffice keeps the height python-pptx sets)."""
    cw = col_widths(rows, w)
    lh = 12 * f * 1.25 / 72
    return [max(est_lines(c, cw[k] - 0.15, 13 * f) for k, c in enumerate(r)) * lh + 0.12 for r in rows]


LIVE_TAG_W = 1.2   # width of the red LIVE DEMO tag + gap; the command text starts after it
LIVE_MONO_PT = 12


PHOTO_MAX_H = 3.7  # inches; a 4:3 photo at full column width would push the caption off the slide
PHOTO_CAPTION_H = 0.28


def photo_crop(b: Block) -> tuple[float, float, float, float]:
    l, t, r, bt = (float(v) for v in b.extra.get("crop", "0,0,1,1").split(","))
    return l, t, r, bt


def photo_size(b: Block, w: float) -> tuple[float, float]:
    """(width, height) of the cropped photo box in inches: the crop's aspect ratio, at most PHOTO_MAX_H tall."""
    l, t, r, bt = photo_crop(b)
    aspect = (r - l) * float(b.extra.get("ratio", 4 / 3)) / (bt - t)
    ph = min(w / aspect, PHOTO_MAX_H)
    return ph * aspect, ph


def live_height(b: Block, w: float) -> float:
    """LIVE DEMO box: the command (monospace, may wrap) and the caption on its own line under it, with padding."""
    lines = est_lines(f"$ {b.text}", w - LIVE_TAG_W - 0.15, LIVE_MONO_PT, mono=True)
    return max(0.44, 0.16 + lines * 0.22 + (0.24 if b.extra.get("note") else 0.0))


def block_height(b: Block, w: float, f: float) -> float:
    lh = lambda pt: pt * 1.25 / 72  # noqa: E731
    if b.kind == "h2":
        return est_lines(b.text, w, 22 * f) * lh(22 * f) + 0.1
    if b.kind == "h3":
        return est_lines(b.text, w, 16 * f) * lh(16 * f) + 0.08
    if b.kind == "p":
        pt = (12 if b.extra.get("small") else 19 if b.extra.get("punch") else 16) * f
        return est_lines(b.text, w, pt) * lh(pt) + (0.2 if b.extra.get("punch") else 0.1)
    if b.kind == "photo":
        return photo_size(b, w)[1] + PHOTO_CAPTION_H + 0.05
    if b.kind in ("ul", "ol"):
        return sum(est_lines(x, w - 0.3, 16 * f) for x in b.items) * lh(16 * f) + 0.1 + 0.04 * len(b.items)
    if b.kind == "table":
        return sum(row_heights(b.rows, w, f)) + 0.3
    if b.kind == "code":
        return len(b.text.splitlines()) * lh(11 * f) + 0.25
    if b.kind == "diagram":
        return 3.9
    if b.kind == "screen":
        return max(1.0, est_lines(b.text, w - 0.3, 12 * f) * lh(12 * f) + 0.75)
    if b.kind == "live":
        return live_height(b, w) + 0.08
    if b.kind == "big":
        return 0.75
    if b.kind == "qr":
        return 3.0
    if b.kind == "image":
        return w * 200 / 900 + 0.1
    if b.kind == "brand":
        return 0.95 if b.extra.get("tagline") else 0.75
    return 0.0


def add_text(slide, x, y, w, h, paras, *, size=16, color=None, font=FONT, bold=False, align=None, anchor=None):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(0.04)
    tf.margin_top = tf.margin_bottom = Inches(0.02)
    if anchor:
        tf.vertical_anchor = anchor
    if isinstance(paras, str):
        paras = [paras]
    for k, p in enumerate(paras):
        para = tf.paragraphs[0] if k == 0 else tf.add_paragraph()
        if isinstance(p, tuple):
            txt, opts = p
        else:
            txt, opts = p, {}
        if opts.get("marker"):
            # list marker in brand gold with a hanging indent, so wrapped lines align with the text
            pt = opts.get("size", size)
            hang = Emu(Inches(0.3 if len(opts["marker"]) < 3 else 0.4))
            ppr = para._p.get_or_add_pPr()
            ppr.set("marL", str(hang))
            ppr.set("indent", str(-hang))
            mrun = para.add_run()
            square = opts["marker"] == "•"  # drawn as a small square, like the deck's list markers
            mrun.text = ("\u25a0" if square else opts["marker"]) + "\t"
            mrun.font.size = Pt(pt * (0.6 if square else 1.0))
            mrun.font.name = "Arial" if square else opts.get("font", font)  # Jost has no U+25A0
            mrun.font.bold = not square
            mrun.font.color.rgb = C["gold"]
        run = para.add_run()
        run.font.name = opts.get("font", font)
        run.text = jost_safe(txt) if run.font.name == FONT else txt
        run.font.size = Pt(opts.get("size", size))
        run.font.bold = opts.get("bold", bold)
        run.font.color.rgb = opts.get("color", color or C["text"])
        if align or opts.get("align"):
            para.alignment = opts.get("align", align)
        para.space_after = Pt(opts.get("space", 3))
    return tb


def rect(slide, x, y, w, h, fill, line=None):
    shp = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    shp.fill.solid()
    shp.fill.fore_color.rgb = fill
    if line is None:
        shp.line.fill.background()
    else:
        shp.line.color.rgb = line
        shp.line.width = Pt(1.5)
    shp.shadow.inherit = False
    return shp


def logo(slide, x, y, size, *, light_bg=False):
    """The Assize tangram (PNG rendered from the SVG; the navy piece is drawn light on dark backgrounds)."""
    png = BRAND / ("assize-logo-light.png" if light_bg else "assize-logo-dark.png")
    if png.exists():
        slide.shapes.add_picture(str(png), Inches(x), Inches(y), Inches(size), Inches(size))
    else:
        print(f"build_pptx: {png.name} missing (run `node scripts/brand_assets.mjs`)", file=sys.stderr)


def lockup(slide, x, y, size, *, tagline=False, word_pt=None):
    """Logo + "Assize Data" wordmark in Jost (+ optional tagline)."""
    logo(slide, x, y, size)
    word_pt = word_pt or size * 34
    paras = [("Assize Data", {"size": word_pt, "color": C["text"]})]
    if tagline:
        paras.append((TAGLINE, {"size": max(10, word_pt * 0.5), "color": C["muted"]}))
    add_text(slide, x + size + 0.15, y + (0.0 if tagline else size * 0.12), 5.2, size + 0.4, paras,
             anchor=MSO_ANCHOR.TOP)


def corner_mark(slide):
    """Small, unobtrusive logo + name in the bottom-right corner of content slides."""
    logo(slide, W - 1.62, H - 0.42, 0.24)
    add_text(slide, W - 1.34, H - 0.45, 1.25, 0.3, "Assize Data", size=10, color=C["muted"])


def speaker_slide(slide, s: dict, blocks: list[Block]):
    """Speaker introduction: monogram circle + lock-up on the left, name, role and bio on the right."""
    raw = s["content"]
    mono = re.search(r'class="monogram"[^>]*>([^<]+)<', raw)
    role = re.search(r'<p class="speaker-role">(.*?)<span class="pronouns">(.*?)</span>', raw, re.S)
    links = re.search(r'<p class="speaker-links">(.*?)</p>', raw, re.S)
    title = next((b.text for b in blocks if b.kind == "h1"), "")
    bullets = next((b.items for b in blocks if b.kind == "ul"), [])
    d = 2.9
    circ = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(1.0), Inches(1.55), Inches(d), Inches(d))
    circ.fill.solid()
    circ.fill.fore_color.rgb = C["raised"]
    circ.line.color.rgb = C["gold"]
    circ.line.width = Pt(4)
    circ.shadow.inherit = False
    tf = circ.text_frame
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.paragraphs[0].alignment = PP_ALIGN.CENTER
    run = tf.paragraphs[0].add_run()
    run.text = mono.group(1).strip() if mono else ""
    run.font.size, run.font.name, run.font.color.rgb = Pt(66), FONT, C["goldlight"]
    lockup(slide, 1.15, 4.85, 0.55, word_pt=19)
    x, w = 4.75, W - 4.75 - MARGIN
    add_text(slide, x, 1.05, w, 0.8, title, size=40, color=C["gold"], bold=True)
    if role:
        tb = add_text(slide, x, 1.85, w, 0.5, inline(role.group(1)), size=20, color=C["text"])
        r = tb.text_frame.paragraphs[0].add_run()
        r.text = "   " + inline(role.group(2))
        r.font.size, r.font.name, r.font.color.rgb = Pt(13), FONT, C["muted"]
    add_text(slide, x, 2.55, w, 3.4, [(t, {"space": 8, "marker": "•"}) for t in bullets], size=17, color=C["text"])
    if links:
        add_text(slide, x, 6.0, w, 0.4, inline(links.group(1)), size=14, color=C["goldlight"])


def render_block(slide, b: Block, x: float, y: float, w: float, f: float, ctx: dict) -> float:
    h = block_height(b, w, f)
    fg = ctx["fg"]
    if b.kind == "h2":
        add_text(slide, x, y, w, h, b.text, size=22 * f, color=fg)
    elif b.kind == "h3":
        add_text(slide, x, y, w, h, b.text, size=16 * f, color=C["goldlight"] if not ctx["section"] else fg, bold=True)
    elif b.kind == "p" and b.extra.get("punch"):
        # the slide's one-line takeaway: gold bar on the left, light gold bold text (.punchline in index.css)
        rect(slide, x, y + 0.06, 0.06, h - 0.2, C["gold"])
        add_text(slide, x + 0.18, y + 0.02, w - 0.18, h - 0.1, b.text, size=19 * f, color=C["goldlight"], bold=True)
    elif b.kind == "p":
        small = b.extra.get("small")
        add_text(slide, x, y, w, h, b.text, size=(12 if small else 16) * f, color=C["muted"] if small else fg)
    elif b.kind == "photo":
        pw, ph = photo_size(b, w)
        src = DECK / "public" / b.extra.get("src", "").lstrip("/")
        if src.is_file():
            pic = slide.shapes.add_picture(str(src), Inches(x), Inches(y), Inches(pw), Inches(ph))
            pic.crop_left, pic.crop_top, pic.crop_right, pic.crop_bottom = (
                lambda l, t, r, bt: (l, t, 1 - r, 1 - bt))(*photo_crop(b))
            pic.line.color.rgb = C["line"]
            pic.line.width = Pt(1)
            if b.extra.get("alt"):
                pic._element.nvPicPr.cNvPr.set("descr", b.extra["alt"])
            if b.extra.get("caption"):
                add_text(slide, x, y + ph + 0.02, pw, PHOTO_CAPTION_H, b.extra["caption"], size=10,
                         color=C["muted"], align=PP_ALIGN.RIGHT)
        else:
            # photo not in this checkout: a text panel, like EventPhoto.vue
            panel = rect(slide, x, y, pw, ph, C["raised"], C["gold"])
            panel.line.dash_style = MSO_LINE.DASH
            add_text(slide, x, y + ph / 2 - 0.45, pw, 0.9,
                     [(b.extra.get("label", ""), {"size": 22, "bold": True, "color": C["goldlight"]}),
                      ("photo not included in this copy of the deck", {"size": 11, "color": C["muted"]})],
                     align=PP_ALIGN.CENTER)
            print(f"  slide {ctx['no']}: {src.relative_to(DECK)} missing; using a text panel")
    elif b.kind == "brand":
        lockup(slide, x, y, 0.62, tagline=b.extra.get("tagline"))
    elif b.kind in ("ul", "ol"):
        paras = [(t, {"marker": "•" if b.kind == "ul" else f"{n}."}) for n, t in enumerate(b.items, 1)]
        add_text(slide, x, y, w, h, paras, size=16 * f, color=fg)
    elif b.kind == "table":
        rows, ncol = b.rows, max(len(r) for r in b.rows)
        gshape = slide.shapes.add_table(len(rows), ncol, Inches(x), Inches(y), Inches(w), Inches(h - 0.3))
        gshape._element.graphic.graphicData.tbl.tblPr.find(  # "No Style, No Grid": no white default borders
            "{http://schemas.openxmlformats.org/drawingml/2006/main}tableStyleId").text = \
            "{2D5ABB26-0587-4C30-8999-92F81FD0307C}"
        gt = gshape.table
        # column widths follow the longest cell (capped), so a long label column does not wrap into the next row
        for c, cw in enumerate(col_widths(rows, w)):
            gt.columns[c].width = Inches(cw)
        for r, rh in enumerate(row_heights(rows, w, f)):
            gt.rows[r].height = Inches(rh)
        for r, row in enumerate(rows):
            for c in range(ncol):
                cell = gt.cell(r, c)
                cell.text = jost_safe(row[c]) if c < len(row) else ""
                cell.fill.solid()
                cell.fill.fore_color.rgb = C["panel"] if r == 0 else C["bg"]
                cell.margin_left = cell.margin_right = Inches(0.05)
                cell.margin_top = cell.margin_bottom = Inches(0.02)
                for para in cell.text_frame.paragraphs:
                    for run in para.runs:
                        run.font.size = Pt(12 * f)
                        run.font.name = FONT
                        val = cell.text.strip().upper()
                        run.font.color.rgb = (C["goldlight"] if r == 0 else C["pass"] if val == "PASS"
                                              else C["redtext"] if val == "FAIL" else C["text"])
                        run.font.bold = r == 0
    elif b.kind == "code":
        rect(slide, x, y, w, h - 0.05, C["panel"])
        add_text(slide, x + 0.08, y + 0.06, w - 0.16, h - 0.15, b.text, size=11 * f, color=C["code"], font=MONO)
    elif b.kind == "diagram":
        pics = sorted((DECK / "dist" / "diagrams").glob(f"slide-{ctx['no']:02d}-*.png"))
        if pics:
            from PIL import Image  # python-pptx depends on Pillow
            iw, ih = Image.open(pics[0]).size
            dw = min(w, 3.8 * iw / ih)
            slide.shapes.add_picture(str(pics[0]), Inches(x + (w - dw) / 2), Inches(y), Inches(dw))
        else:
            add_text(slide, x, y, w, h, b.text, size=9, color=C["muted"], font=MONO)
            print(f"  slide {ctx['no']}: no captured diagram (run `npm run screenshots`); using source text")
    elif b.kind == "screen":
        rect(slide, x, y, w, h - 0.05, C["panel"], C["line"])
        url = f": {ctx['worker']}/screen/{b.extra['widget']}?room={ctx['room']}" if ctx["worker"] else ""
        add_text(slide, x + 0.1, y + 0.05, w - 0.2, 0.3, f"AUDIENCE SCREEN (live in the talk){url}", size=9,
                 color=C["muted"])
        add_text(slide, x + 0.1, y + 0.35, w - 0.2, h - 0.45, b.text.splitlines(), size=12 * f, color=C["text"])
    elif b.kind == "live":
        # command in monospace (wraps if long), caption on its own line below; the box height follows both
        bh = live_height(b, w)
        rect(slide, x, y, w, bh, RGBColor(0x2A, 0x1A, 0x2C), C["redtext"])
        tag = rect(slide, x + 0.08, y + 0.09, 1.05, 0.26, C["red"])
        tag.text_frame.text = "LIVE DEMO"
        for r in tag.text_frame.paragraphs[0].runs:
            r.font.size, r.font.bold, r.font.color.rgb, r.font.name = Pt(10), True, RGBColor(255, 255, 255), FONT
        paras = [(f"$ {b.text}", {"font": MONO, "space": 2})]
        if b.extra.get("note"):
            paras.append((b.extra["note"], {"size": 11, "color": C["muted"]}))
        add_text(slide, x + LIVE_TAG_W, y + 0.06, w - LIVE_TAG_W - 0.1, bh - 0.12, paras, size=LIVE_MONO_PT,
                 color=RGBColor(255, 255, 255), anchor=MSO_ANCHOR.TOP)
    elif b.kind == "big":
        add_text(slide, x, y, w, h, b.text, size=34, color=C["gold"], bold=True)
    elif b.kind == "qr" and ctx["qr"]:
        slide.shapes.add_picture(ctx["qr"], Inches(x + (w - 2.5) / 2), Inches(y), Inches(2.5))
        add_text(slide, x, y + 2.55, w, 0.4, [(ctx["join"].split("//", 1)[-1], {"color": C["goldlight"], "font": MONO}),
                                             (f"room {ctx['room']}", {"color": C["text"]})],
                 size=12, align=PP_ALIGN.CENTER)
    elif b.kind == "qr":
        rect(slide, x + (w - 2.5) / 2, y, 2.5, 2.5, RGBColor(255, 255, 255), C["line"])
        add_text(slide, x + (w - 2.5) / 2, y + 1.0, 2.5, 0.5, "local rehearsal build: no public join link", size=12,
                 color=C["ink"], align=PP_ALIGN.CENTER)
        add_text(slide, x, y + 2.55, w, 0.4, f"room {ctx['room']}", size=12, color=C["goldlight"], font=MONO,
                 align=PP_ALIGN.CENTER)
    elif b.kind == "image":
        p = DECK / "public" / b.text.lstrip("/")
        png = p.with_suffix(".png")
        if png.exists():
            iw = min(w, 9.0)
            slide.shapes.add_picture(str(png), Inches(x + (w - iw) / 2), Inches(y), Inches(iw))
    return h


def layout_flow(slide, blocks, x, y, w, hmax, ctx):
    """Place blocks top-down, shrinking the font factor until the estimate fits."""
    f = 1.0
    while f > 0.55 and sum(block_height(b, w, f) for b in blocks) > hmax:
        f -= 0.05
    for b in blocks:
        y += render_block(slide, b, x, y, w, f, ctx)
    return y


def split_columns(blocks):
    """Return (header, [col blocks...], ratio, after) for '::left::/::right::' or <div class=da-*>."""
    kinds = [b.kind for b in blocks]
    if "slot" in kinds:
        head, cols, after, cur = [], [[], []], [], None
        for b in blocks:
            if b.kind == "slot":
                cur = {"left": 0, "right": 1, "bottom": 2}.get(b.text, 1)
                continue
            (head if cur is None else after if cur == 2 else cols[cur]).append(b)
        return head, cols, (1, 1), after  # ::bottom:: spans both columns under them
    if "cols" in kinds:
        k = kinds.index("cols")
        ratio = {"da-cols": (1, 1), "da-wideleft": (1.5, 1), "da-wideright": (1, 1.3)}[blocks[k].text]
        head, cols, after = blocks[:k], [], []
        for b in blocks[k + 1:]:
            if b.kind == "col":
                cols.append([])
            elif b.kind == "live" and len(cols) == 2 and cols[1] and blocks.index(b) == len(blocks) - 1:
                after.append(b)
            else:
                (cols[-1] if cols else head).append(b)
        return head, cols, ratio, after
    return blocks, [], (1, 1), []


# ---------------------------------------------------------------- slides
def build(slides: list[dict], figures: dict) -> Presentation:
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(W), Inches(H)
    blank = prs.slide_layouts[6]
    # same precedence as scripts/worker_values.mjs: VITE_WORKER_URL, WORKER_URL, then worker.config.json
    worker = (os.environ.get("VITE_WORKER_URL") or os.environ.get("WORKER_URL") or WORKER_CFG["url"]).rstrip("/")
    room = (os.environ.get("VITE_WORKER_ROOM") or WORKER_CFG["room"]).upper()
    host = worker.split("//", 1)[-1].split("/", 1)[0].rsplit(":", 1)[0] if "[" not in worker else "[::1]"
    if host in ("localhost", "127.0.0.1", "::1", "[::1]") or host.endswith(".localhost"):
        # only when a localhost worker was set explicitly: a localhost join link is useless to an audience
        print(f"build_pptx: WARNING worker URL {worker} is localhost: the join slide shows a placeholder instead "
              "of a QR code. Unset VITE_WORKER_URL / WORKER_URL to use the public worker", file=sys.stderr)
        worker, join, qr_path = "", "", None
    else:
        join = f"{worker}/?room={room}"
        import segno
        qr_path = Path(tempfile.mkdtemp()) / "join-qr.png"
        segno.make(join, error="m").save(str(qr_path), scale=10, border=2, dark="#12203c", light="#ffffff")

    recordings = []  # (slide object, slide no, recording name, command): appended as video slides at the end
    for s in slides:
        fm = s["frontmatter"] or {}
        layout, cls, stage = fm.get("layout", "default"), fm.get("class", ""), fm.get("stage")
        slide = prs.slides.add_slide(blank)
        section = layout == "section"
        bg, fg = SECTION.get(cls, (C["bg"], C["text"])) if section else (C["bg"], C["text"])
        slide.background.fill.solid()
        slide.background.fill.fore_color.rgb = bg
        ctx = {"fg": fg, "section": section, "no": s["no"], "worker": worker, "room": room,
               "qr": str(qr_path) if qr_path else None, "join": join}
        blocks = parse_blocks(s["content"], figures)
        recordings += [(slide, s["no"], b.extra["rec"], b.text) for b in blocks
                       if b.kind == "live" and b.extra.get("rec") and (DEMOS / f"{b.extra['rec']}.mp4").exists()]
        cites = [b for b in blocks if b.kind == "cite"]
        blocks = [b for b in blocks if b.kind != "cite"]
        title = next((b for b in blocks if b.kind == "h1"), None)
        blocks = [b for b in blocks if b is not title]

        if section:
            glyph = next((b.text for b in blocks if b.kind == "glyph"), "")
            body = [b for b in blocks if b.kind == "p"]
            add_text(slide, 0, 1.6, W, 1.0, glyph + "\ufe0e", size=48, color=fg, align=PP_ALIGN.CENTER, font="Segoe UI Symbol")
            add_text(slide, 0, 2.7, W, 1.2, title.text if title else "", size=60, color=fg, bold=True,
                     align=PP_ALIGN.CENTER)
            add_text(slide, 1, 4.0, W - 2, 1.0, [b.text for b in body], size=22, color=fg, align=PP_ALIGN.CENTER)
        elif cls == "speaker":
            speaker_slide(slide, s, [title] + blocks if title else blocks)
        elif cls == "cover":
            add_text(slide, MARGIN + 0.2, 1.3, 8.4, 1.2, title.text if title else "", size=60, color=C["gold"], bold=True)
            rest = [b for b in blocks if b.kind in ("h2", "p")]
            add_text(slide, MARGIN + 0.25, 2.6, 8, 1.2, [(b.text, {"size": 24 if b.kind == "h2" else 18}) for b in rest])
            img = next((b for b in blocks if b.kind == "image"), None)
            if img:
                slide.shapes.add_picture(str(DECK / "public" / "img" / "opus.png"), Inches(MARGIN + 0.25), Inches(3.9),
                                         Inches(8.0))
            if any(b.kind == "brand" for b in blocks):  # large lock-up on the right
                logo(slide, W - 3.35, 1.25, 2.1)
                add_text(slide, W - 4.15, 3.45, 3.7, 1.3, [("Assize Data", {"size": 26, "color": C["text"]}),
                                                          (TAGLINE, {"size": 12, "color": C["muted"]})],
                         align=PP_ALIGN.CENTER)
        else:
            if title:
                add_text(slide, MARGIN, 0.3, W - 2 * MARGIN, 0.8, title.text, size=30, color=C["gold"], bold=True)
            top = 1.15
            # leave room for the citation line and the corner mark
            mark = fm.get("brand") not in ("large", False)
            bottom = H - (0.65 if cites else 0.5 if mark else 0.35)
            head, cols, ratio, after = split_columns(blocks)
            if head:
                hh = sum(block_height(b, W - 2 * MARGIN, 1.0) for b in head)
                if not cols:
                    layout_flow(slide, head, MARGIN, top, W - 2 * MARGIN, bottom - top, ctx)
                else:
                    top = layout_flow(slide, head, MARGIN, top, W - 2 * MARGIN, hh, ctx) + 0.05
            if cols:
                if after:
                    bottom -= sum(block_height(b, W - 2 * MARGIN, 1.0) for b in after) + 0.05
                    yy = bottom + 0.05
                    for b in after:
                        yy += render_block(slide, b, MARGIN, yy, W - 2 * MARGIN, 1.0, ctx)
                gap = 0.35
                total = W - 2 * MARGIN - gap * (len(cols) - 1)
                xs = MARGIN
                for k, col in enumerate(cols):
                    cw = total * ratio[min(k, 1)] / sum(ratio[: len(cols)])
                    layout_flow(slide, col, xs, top, cw, bottom - top, ctx)
                    xs += cw + gap
        mark = not section and fm.get("brand") not in ("large", False)
        for cb in cites:
            add_text(slide, MARGIN, H - 0.6, W - 2 * MARGIN - (1.3 if mark else 0), 0.4, cb.text, size=9,
                     color=C["muted"] if not section else fg)
        if mark:
            corner_mark(slide)
        if stage:
            seg = W / len(STAGES)
            for k, (name, col) in enumerate(STAGES):
                r = rect(slide, k * seg, H - 0.08, seg, 0.08, col)
                if name != stage:
                    r.fill.fore_color.brightness = -0.6
        slide.notes_slide.notes_text_frame.text = (s.get("note") or "").strip()
    add_recordings(prs, blank, recordings, len(slides))
    return prs


def add_recordings(prs, blank, recordings, n_slides: int) -> None:
    """One slide per recorded demo run (dist/demos/*.mp4 from scripts/render_demos.mjs) after the last slide,
    so the PPTX alone can show every demo if the laptop or the pipeline fails. The demo slide's notes point at it."""
    for k, (demo_slide, no, rec, cmd) in enumerate(recordings):
        at = n_slides + k + 1
        tf = demo_slide.notes_slide.notes_text_frame
        tf.text = tf.text + f"\n\nIf the demo fails: type {at} then Enter for the recorded run of `{cmd}`; {no} then Enter to come back."
        slide = prs.slides.add_slide(blank)
        slide.background.fill.solid()
        slide.background.fill.fore_color.rgb = C["bg"]
        add_text(slide, MARGIN, 0.25, W - 2 * MARGIN, 0.5, f"Recorded run: $ {cmd}", size=22, color=C["gold"],
                 font=MONO, bold=True)
        add_text(slide, MARGIN, 0.72, W - 2 * MARGIN, 0.3,
                 f"A real run from the committed snapshot, for slide {no}. Click the video to play.", size=11,
                 color=C["muted"])
        vh = H - 1.25 - 0.25
        vw = vh * 16 / 9
        poster = DEMOS / f"{rec}.png"
        slide.shapes.add_movie(str(DEMOS / f"{rec}.mp4"), Inches((W - vw) / 2), Inches(1.15), Inches(vw), Inches(vh),
                               poster_frame_image=str(poster) if poster.exists() else None, mime_type="video/mp4")
        slide.notes_slide.notes_text_frame.text = (
            f"Fallback for slide {no}: the recorded run of `{cmd}`. Click the video to play; type {no} then Enter to go back.")


def main() -> int:
    if not (DECK / "node_modules" / "@slidev" / "parser").exists():
        sys.exit("build_pptx: run `npm install` in deck/ first")
    raw = subprocess.run(["node", "scripts/slides_json.mjs"], cwd=DECK, capture_output=True, text=True)
    if raw.returncode:
        sys.exit("build_pptx: " + raw.stderr)
    slides = json.loads(raw.stdout)
    figures = json.loads((DECK / "figures.json").read_text())
    prs = build(slides, figures)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    prs.save(OUT)
    missing_notes = [s["no"] for s in slides if not (s.get("note") or "").strip()]
    print(f"build_pptx: wrote {OUT.relative_to(DECK.parent)} ({len(slides)} slides + {len(prs.slides) - len(slides)} recorded demo runs)")
    if missing_notes:
        print(f"build_pptx: slides without speaker notes: {missing_notes}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
