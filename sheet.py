"""Builds the profile sheet: sheet-{wide,narrow}-{dark,light}.svg

    pip install fonttools
    python3 sheet.py [folder containing the B612 .ttf files]

Text is drawn as outlines because GitHub will not load fonts for an SVG.
Without a folder argument the fonts (B612, SIL OFL) are downloaded to ~/.cache.
"""
import sys
import urllib.request
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont

NAME = "B"
ROLE = "Systems and AI engineer"
ABOUT = ("I build voice pipelines, agent runtimes and backends, "
         "and run the models locally when I can.")
WORK = [
    ("Kural", "Voice pipeline from microphone to reply. Every model runs on local CPU.", "Node.js"),
    ("Mako", "Moves Claude Code sessions between machines and teammates, encrypted at rest.", "Go"),
    ("Roadmap agent", "ReAct loop with validated tool calls and a fixed token budget.", "TypeScript"),
    ("Suvadi", "Browser extension that saves chat history to your own disk.", "JavaScript"),
]
CAPTION = ("How Kural decides a speaker has finished. It opens after 100 ms at or above 0.5 "
           "and closes after 300 ms at or below 0.3. Illustrative input, real thresholds.")
FOOT = ("Founder, Tokenly", "Why before how.")

THEMES = {
    "dark": dict(ink="#dcdfd3", muted="#959b8b", rule="#3a4038", accent="#b3bb82"),
    "light": dict(ink="#1e221a", muted="#5d6456", rule="#c9cec1", accent="#59632f"),
}

FONT_URLS = {
    "regular": "b612/B612-Regular.ttf",
    "bold": "b612/B612-Bold.ttf",
}


def load_fonts():
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else Path.home() / ".cache/b612"
    folder.mkdir(parents=True, exist_ok=True)
    fonts = {}
    for key, rel in FONT_URLS.items():
        path = folder / Path(rel).name
        if not path.exists():
            urllib.request.urlretrieve(
                "https://raw.githubusercontent.com/google/fonts/main/ofl/" + rel, path)
        f = TTFont(path)
        fonts[key] = (f.getGlyphSet(), f.getBestCmap(), f["hmtx"], f["head"].unitsPerEm)
    return fonts


FONTS = load_fonts()


def width(s, size, font="regular"):
    _, cmap, hmtx, upm = FONTS[font]
    return sum(hmtx[cmap[ord(c)]][0] for c in s) * size / upm


def wrap(s, size, limit):
    lines, cur = [], ""
    for word in s.split():
        trial = f"{cur} {word}".strip()
        if cur and width(trial, size) > limit:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    return lines + [cur]


# --- the figure -----------------------------------------------------------

FRAME_MS = 32  # 512 samples at 16 kHz
TRACE = (
    [.04, .05, .03, .06, .05, .08, .41, .66, .58, .22, .07, .05, .04, .06, .05, .04, .07]
    + [.19, .52, .74, .88, .93, .95, .91, .94, .96, .90, .86, .92, .95, .93, .84, .61]
    + [.27, .14, .10, .12, .21]
    + [.55, .79, .90, .94, .92, .96, .95, .89, .93, .91, .94, .87, .80, .58, .36]
    + [.18, .09, .06, .05, .07, .04, .05, .06, .04, .05, .04, .06, .05, .04, .05, .04]
)


def endpoint(trace, start=.5, end=.3, min_speech=100, min_silence=300):
    """Same state machine as Kural's Endpointer. Returns (open, close) frames."""
    speaking, run, events = False, 0, []
    for i, p in enumerate(trace):
        if not speaking:
            run = run + FRAME_MS if p >= start else 0
            if run >= min_speech:
                speaking, run = True, 0
                events.append(i)
        else:
            run = run + FRAME_MS if p <= end else 0
            if run >= min_silence:
                speaking, run = False, 0
                events.append(i)
    assert len(events) == 2, events
    return events


class Sheet:
    def __init__(self, w, theme):
        self.w, self.c, self.out, self.defs = w, THEMES[theme], [], {}

    def text(self, x, y, s, size, color="ink", font="regular", anchor="start"):
        glyphs, cmap, hmtx, upm = FONTS[font]
        k = size / upm
        x -= {"start": 0, "middle": .5, "end": 1}[anchor] * width(s, size, font)
        uses, pos = [], 0
        for ch in s:
            g = cmap[ord(ch)]
            ref = f"{font[0]}{ord(ch)}"
            if ref not in self.defs:
                pen = SVGPathPen(glyphs)
                glyphs[g].draw(pen)
                self.defs[ref] = pen.getCommands()
            if self.defs[ref]:
                uses.append(f'<use href="#{ref}" x="{pos}"/>')
            pos += hmtx[g][0]
        self.out.append(f'<g fill="{self.c[color]}" transform="translate({x:.2f} {y:.2f}) '
                        f'scale({k:.5f} {-k:.5f})">{"".join(uses)}</g>')

    def para(self, x, y, s, size, limit, lead, color="ink"):
        for line in wrap(s, size, limit):
            self.text(x, y, line, size, color)
            y += lead
        return y - lead

    def line(self, x1, y1, x2, y2, color="rule", w=1, dash=""):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.out.append(f'<path d="M{x1:.1f} {y1:.1f}L{x2:.1f} {y2:.1f}" '
                        f'stroke="{self.c[color]}" stroke-width="{w}"{d}/>')

    def figure(self, top, h, fs):
        left, right, base = 34, self.w - 1, top + h
        step = (right - left) / (len(TRACE) - 1)
        X = lambda i: left + i * step
        Y = lambda p: base - p * h
        opened, closed = endpoint(TRACE)

        # span handed to transcription: 200 ms pre-roll up to close
        pre = opened - 200 / FRAME_MS
        self.out.append(f'<rect x="{X(pre):.1f}" y="{top}" width="{X(closed) - X(pre):.1f}" '
                        f'height="{h}" fill="{self.c["accent"]}" fill-opacity=".10"/>')
        for p in (.5, .3):
            self.line(left, Y(p), right, Y(p), "muted", 1, "2 4")
            self.text(left - 8, Y(p) + fs * .36, f"{p}", fs, "muted", anchor="end")
        self.line(left, base, right, base)
        for s in (0, .5, 1, 1.5, 2):
            x = X(s * 1000 / FRAME_MS)
            self.line(x, base, x, base + 5)
            self.text(x, base + 7 + fs, f"{s:g} s", fs, "muted",
                      anchor="start" if s == 0 else "middle")

        pts = "L".join(f"{X(i):.1f} {Y(p):.1f}" for i, p in enumerate(TRACE))
        self.out.append(f'<path d="M{pts}" fill="none" stroke="{self.c["ink"]}" '
                        'stroke-width="1.75" stroke-linejoin="round"/>')
        for i, label in ((opened, "open"), (closed, "close")):
            self.line(X(i), top - 6, X(i), base, "accent", 1.5)
            self.text(X(i), top - 13, label, fs + 1, "accent", "bold", "middle")
        self.text(X(7.2), Y(.66) - 10, "too short", fs, "muted", anchor="middle")
        self.text(X(35), top - 13, "pause", fs, "muted", anchor="middle")
        return base + 7 + fs

    def save(self, name, h):
        alt = f"{NAME}. {ROLE}. {ABOUT}"
        Path(__file__).with_name(name).write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {h:.0f}" '
            f'width="{self.w}" height="{h:.0f}" role="img"><title>{alt}</title>\n'
            + "<defs>" + "".join(f'<path id="{k}" d="{d}"/>' for k, d in self.defs.items() if d)
            + "</defs>\n" + "\n".join(self.out) + "\n</svg>\n")


def wide(theme):
    s, col = Sheet(840, theme), 170
    s.line(0, 1, 840, 1, "ink", 2)
    s.text(-3, 64, NAME, 56, font="bold")
    s.text(col, 42, ROLE, 22, font="bold")
    y = s.para(col, 70, ABOUT, 15, 670, 23, "muted")
    y = s.figure(y + 62, 170, 12)
    y = s.para(34, y + 28, CAPTION, 13, 760, 20, "muted") + 30
    for name, what, lang in WORK:
        s.line(0, y, 840, y)
        s.text(0, y + 26, name, 15, font="bold")
        s.text(col, y + 26, what, 14)
        s.text(840, y + 26, lang, 12, "muted", anchor="end")
        y += 41
    s.line(0, y, 840, y, "ink", 1)
    s.text(0, y + 26, FOOT[0], 13, "muted")
    s.text(840, y + 26, FOOT[1], 13, "muted", anchor="end")
    s.save(f"sheet-wide-{theme}.svg", y + 36)


def narrow(theme):
    s = Sheet(400, theme)
    s.line(0, 1, 400, 1, "ink", 2)
    s.text(-2, 56, NAME, 48, font="bold")
    s.text(0, 92, ROLE, 21, font="bold")
    y = s.para(0, 120, ABOUT, 16, 400, 24, "muted")
    y = s.figure(y + 56, 140, 13)
    y = s.para(0, y + 30, CAPTION, 14, 400, 21, "muted") + 28
    for name, what, lang in WORK:
        s.line(0, y, 400, y)
        s.text(0, y + 27, name, 16, font="bold")
        s.text(400, y + 27, lang, 13, "muted", anchor="end")
        y = s.para(0, y + 51, what, 15, 400, 22) + 18
    s.line(0, y, 400, y, "ink", 1)
    s.text(0, y + 27, FOOT[0], 14, "muted")
    s.text(400, y + 27, FOOT[1], 14, "muted", anchor="end")
    s.save(f"sheet-narrow-{theme}.svg", y + 38)


for t in THEMES:
    wide(t)
    narrow(t)
