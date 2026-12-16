"""Build deck/dist/data-alchemy.pptx from the same source as the Slidev deck.

slides.md is parsed by Slidev's own parser (scripts/slides_json.mjs), figures are substituted from
figures.json, and every slide becomes real, editable PowerPoint text: titles, bullets, tables, code
and speaker notes. Mermaid diagrams are placed as pictures captured from the built Slidev deck
(dist/diagrams/, made by `npm run screenshots`); without them the diagram source is shown as text.
Audience-screen embeds become their static fallback text plus the live URL.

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
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

DECK = Path(__file__).resolve().parents[1]
OUT = DECK / "dist" / "data-alchemy.pptx"

W, H = 13.333, 7.5
MARGIN = 0.55
FONT = "Inter"
MONO = "Consolas"

C = {
    "bg": RGBColor(0x16, 0x18, 0x1B), "panel": RGBColor(0x0F, 0x11, 0x13), "text": RGBColor(0xEC, 0xEA, 0xE4),
    "muted": RGBColor(0xB7, 0xB3, 0xA8), "gold": RGBColor(0xE8, 0xB9, 0x31), "code": RGBColor(0xFF, 0xE0, 0x8A),
    "line": RGBColor(0x4A, 0x50, 0x59), "red": RGBColor(0xB3, 0x26, 0x1E), "redtext": RGBColor(0xFF, 0x8A, 0x80),
    "pass": RGBColor(0x7B, 0xD3, 0x89), "black": RGBColor(0x0B, 0x0B, 0x0C), "white": RGBColor(0xF4, 0xF1, 0xEA),
    "yellow": RGBColor(0xF2, 0xC2, 0x30), "ink": RGBColor(0x11, 0x11, 0x11),
}
SECTION = {  # class -> (background, text colour)
    "nigredo": (C["black"], C["white"]), "albedo": (C["white"], C["ink"]), "citrinitas": (C["yellow"], C["ink"]),
    "rubedo": (C["red"], RGBColor(0xFF, 0xFF, 0xFF)), "assay": (C["gold"], C["ink"]),
}
STAGES = [("nigredo", RGBColor(0x5A, 0x5F, 0x66)), ("albedo", C["white"]), ("citrinitas", C["yellow"]),
          ("rubedo", C["red"]), ("assay", C["gold"])]


# ---------------------------------------------------------------- markdown -> blocks
@dataclass
class Block:
    kind: str                      # h1 h2 h3 p ul ol table code diagram live screen big cite image qr
    text: str = ""
    items: list = field(default_factory=list)
    rows: list = field(default_factory=list)
    lang: str = ""
    extra: dict = field(default_factory=dict)


def inline(s: str) -> str:
    s = re.sub(r"<br\s*/?>", " ", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = s.replace("**", "").replace("`", "")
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
            for x in inner:
                if x.startswith("<") and re.match(r"<(PollFallback|MatchFallback|AssayFallback)", x):
                    text += fallback_text(x, figures)
                elif x:
                    text.append(inline(x))
            blocks.append(Block("screen", "\n".join(text), extra={"widget": a.get("widget", "")}))
            continue
        if s.startswith("<LiveDemo"):
            a = attrs(s)
            blocks.append(Block("live", a.get("cmd", ""), extra={"note": a.get("note", "")}))
            i += 1
            continue
        if s.startswith("<JoinQR"):
            blocks.append(Block("qr"))
            i += 1
            continue
        if s.startswith("<img"):
            blocks.append(Block("image", attrs(s).get("src", "")))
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
            blocks.append(Block("p", inline(m.group(2)), extra={"small": "small" in m.group(1)}))
            i += 1
            continue
        # paragraph: until blank line or a block start
        para = [s]
        i += 1
        while i < len(lines) and lines[i].strip() and not re.match(r"^(\||```|#|-\s|\d+\.\s|<|::)", lines[i].strip()):
            para.append(lines[i].strip())
            i += 1
        blocks.append(Block("p", inline(" ".join(para))))
    return blocks


# ---------------------------------------------------------------- layout helpers
def est_lines(text: str, width_in: float, pt: float, mono: bool = False) -> int:
    cw = pt * (0.6 if mono else 0.5) / 72
    per = max(8, int(width_in / cw))
    return sum(max(1, -(-len(line) // per)) for line in (text.splitlines() or [""]))


def block_height(b: Block, w: float, f: float) -> float:
    lh = lambda pt: pt * 1.25 / 72  # noqa: E731
    if b.kind == "h2":
        return est_lines(b.text, w, 22 * f) * lh(22 * f) + 0.1
    if b.kind == "h3":
        return est_lines(b.text, w, 16 * f) * lh(16 * f) + 0.08
    if b.kind == "p":
        pt = (12 if b.extra.get("small") else 16) * f
        return est_lines(b.text, w, pt) * lh(pt) + 0.1
    if b.kind in ("ul", "ol"):
        return sum(est_lines(x, w - 0.3, 16 * f) for x in b.items) * lh(16 * f) + 0.1 + 0.04 * len(b.items)
    if b.kind == "table":
        ncol = max(len(r) for r in b.rows)
        return sum(max(est_lines(c, w / ncol - 0.25, 13 * f) for c in r) * lh(12 * f) + 0.12 for r in b.rows) + 0.3
    if b.kind == "code":
        return len(b.text.splitlines()) * lh(11 * f) + 0.25
    if b.kind == "diagram":
        return 3.9
    if b.kind == "screen":
        return max(1.0, est_lines(b.text, w - 0.3, 12 * f) * lh(12 * f) + 0.55)
    if b.kind == "live":
        return 0.5
    if b.kind == "big":
        return 0.75
    if b.kind == "qr":
        return 3.0
    if b.kind == "image":
        return w * 200 / 900 + 0.1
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
        run = para.add_run()
        run.text = txt
        run.font.size = Pt(opts.get("size", size))
        run.font.name = opts.get("font", font)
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


def render_block(slide, b: Block, x: float, y: float, w: float, f: float, ctx: dict) -> float:
    h = block_height(b, w, f)
    fg = ctx["fg"]
    if b.kind == "h2":
        add_text(slide, x, y, w, h, b.text, size=22 * f, color=fg)
    elif b.kind == "h3":
        add_text(slide, x, y, w, h, b.text, size=16 * f, color=C["gold"] if not ctx["section"] else fg, bold=True)
    elif b.kind == "p":
        small = b.extra.get("small")
        add_text(slide, x, y, w, h, b.text, size=(12 if small else 16) * f, color=C["muted"] if small else fg)
    elif b.kind in ("ul", "ol"):
        paras = [(("•  " if b.kind == "ul" else f"{n}. ") + t, {}) for n, t in enumerate(b.items, 1)]
        add_text(slide, x, y, w, h, paras, size=16 * f, color=fg)
    elif b.kind == "table":
        rows, ncol = b.rows, max(len(r) for r in b.rows)
        gt = slide.shapes.add_table(len(rows), ncol, Inches(x), Inches(y), Inches(w), Inches(h)).table
        for r, row in enumerate(rows):
            for c in range(ncol):
                cell = gt.cell(r, c)
                cell.text = row[c] if c < len(row) else ""
                cell.fill.solid()
                cell.fill.fore_color.rgb = C["panel"] if r == 0 else C["bg"]
                cell.margin_left = cell.margin_right = Inches(0.05)
                cell.margin_top = cell.margin_bottom = Inches(0.02)
                for para in cell.text_frame.paragraphs:
                    for run in para.runs:
                        run.font.size = Pt(12 * f)
                        run.font.name = FONT
                        val = cell.text.strip().upper()
                        run.font.color.rgb = (C["gold"] if r == 0 else C["pass"] if val == "PASS"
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
        url = f": {ctx['worker']}/screen/{b.extra['widget']}?room=GOLD" if ctx["worker"] else ""
        add_text(slide, x + 0.1, y + 0.05, w - 0.2, 0.3, f"AUDIENCE SCREEN (live in the talk){url}", size=9,
                 color=C["muted"])
        add_text(slide, x + 0.1, y + 0.35, w - 0.2, h - 0.45, b.text.splitlines(), size=12 * f, color=C["text"])
    elif b.kind == "live":
        rect(slide, x, y, w, 0.44, RGBColor(0x2A, 0x15, 0x14), C["redtext"])
        tag = rect(slide, x + 0.08, y + 0.09, 1.05, 0.26, C["red"])
        tag.text_frame.text = "LIVE DEMO"
        for r in tag.text_frame.paragraphs[0].runs:
            r.font.size, r.font.bold, r.font.color.rgb, r.font.name = Pt(10), True, RGBColor(255, 255, 255), FONT
        note = f"   {b.extra['note']}" if b.extra.get("note") else ""
        add_text(slide, x + 1.2, y + 0.05, w - 1.3, 0.36, [(f"$ {b.text}{note}", {"font": MONO})], size=12,
                 color=RGBColor(255, 255, 255), anchor=MSO_ANCHOR.MIDDLE)
    elif b.kind == "big":
        add_text(slide, x, y, w, h, b.text, size=34, color=C["gold"], bold=True)
    elif b.kind == "qr" and ctx["qr"]:
        slide.shapes.add_picture(ctx["qr"], Inches(x + (w - 2.5) / 2), Inches(y), Inches(2.5))
        add_text(slide, x, y + 2.55, w, 0.4, ctx["join"].split("//", 1)[-1], size=12, color=C["gold"],
                 font=MONO, align=PP_ALIGN.CENTER)
    elif b.kind == "qr":
        rect(slide, x + (w - 2.5) / 2, y, 2.5, 2.5, RGBColor(255, 255, 255), C["line"])
        add_text(slide, x + (w - 2.5) / 2, y + 1.0, 2.5, 0.5, "join link announced on stage", size=12,
                 color=RGBColor(0x11, 0x11, 0x11), align=PP_ALIGN.CENTER)
        add_text(slide, x, y + 2.55, w, 0.4, "room GOLD", size=12, color=C["gold"], font=MONO, align=PP_ALIGN.CENTER)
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
        head, cols, cur = [], [[], []], None
        for b in blocks:
            if b.kind == "slot":
                cur = {"left": 0, "right": 1}.get(b.text, 1)
                continue
            (head if cur is None else cols[cur]).append(b)
        return head, cols, (1, 1), []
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
    worker = (os.environ.get("WORKER_URL") or os.environ.get("VITE_WORKER_URL") or "").rstrip("/")
    host = worker.split("//", 1)[-1].split("/", 1)[0].split(":", 1)[0]
    if not worker or host in ("localhost", "127.0.0.1", "::1", "[::1]") or host.endswith(".localhost"):
        # a localhost join link is useless to an audience: no QR, no URL in a shared file
        print("build_pptx: WARNING no public worker URL (set WORKER_URL or VITE_WORKER_URL=https://<worker-host>): "
              "the join slide shows 'join link announced on stage' instead of a QR code", file=sys.stderr)
        worker, join, qr_path = "", "", None
    else:
        join = f"{worker}/?room=GOLD"
        import segno
        qr_path = Path(tempfile.mkdtemp()) / "join-qr.png"
        segno.make(join, error="m").save(str(qr_path), scale=10, border=2)

    for s in slides:
        fm = s["frontmatter"] or {}
        layout, cls, stage = fm.get("layout", "default"), fm.get("class", ""), fm.get("stage")
        slide = prs.slides.add_slide(blank)
        section = layout == "section"
        bg, fg = SECTION.get(cls, (C["bg"], C["text"])) if section else (C["bg"], C["text"])
        if cls == "cover":
            bg = RGBColor(0x1F, 0x22, 0x26)
        slide.background.fill.solid()
        slide.background.fill.fore_color.rgb = bg
        ctx = {"fg": fg, "section": section, "no": s["no"], "worker": worker, "qr": str(qr_path) if qr_path else None, "join": join}
        blocks = parse_blocks(s["content"], figures)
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
        elif cls == "cover":
            add_text(slide, MARGIN + 0.2, 1.3, W, 1.2, title.text if title else "", size=60, color=C["gold"], bold=True)
            rest = [b for b in blocks if b.kind in ("h2", "p")]
            add_text(slide, MARGIN + 0.25, 2.6, 8, 1.2, [(b.text, {"size": 24 if b.kind == "h2" else 18}) for b in rest])
            img = next((b for b in blocks if b.kind == "image"), None)
            if img:
                slide.shapes.add_picture(str(DECK / "public" / "img" / "opus.png"), Inches(MARGIN + 0.25), Inches(3.9),
                                         Inches(8.5))
        else:
            if title:
                add_text(slide, MARGIN, 0.3, W - 2 * MARGIN, 0.8, title.text, size=30, color=C["gold"], bold=True)
            top = 1.15
            bottom = H - (0.65 if cites else 0.35)
            head, cols, ratio, after = split_columns(blocks)
            if head:
                hh = sum(block_height(b, W - 2 * MARGIN, 1.0) for b in head)
                if not cols:
                    layout_flow(slide, head, MARGIN, top, W - 2 * MARGIN, bottom - top, ctx)
                else:
                    top = layout_flow(slide, head, MARGIN, top, W - 2 * MARGIN, hh, ctx) + 0.05
            if cols:
                if after:
                    bottom -= 0.55
                    for b in after:
                        render_block(slide, b, MARGIN, bottom + 0.05, W - 2 * MARGIN, 1.0, ctx)
                gap = 0.35
                total = W - 2 * MARGIN - gap * (len(cols) - 1)
                xs = MARGIN
                for k, col in enumerate(cols):
                    cw = total * ratio[min(k, 1)] / sum(ratio[: len(cols)])
                    layout_flow(slide, col, xs, top, cw, bottom - top, ctx)
                    xs += cw + gap
        for cb in cites:
            add_text(slide, MARGIN, H - 0.6, W - 2 * MARGIN, 0.4, cb.text, size=9,
                     color=C["muted"] if not section else fg)
        if stage:
            seg = W / len(STAGES)
            for k, (name, col) in enumerate(STAGES):
                r = rect(slide, k * seg, H - 0.08, seg, 0.08, col)
                if name != stage:
                    r.fill.fore_color.brightness = -0.6 if name != "nigredo" else 0
        slide.notes_slide.notes_text_frame.text = (s.get("note") or "").strip()
    return prs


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
    print(f"build_pptx: wrote {OUT.relative_to(DECK.parent)} ({len(slides)} slides)")
    if missing_notes:
        print(f"build_pptx: slides without speaker notes: {missing_notes}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
