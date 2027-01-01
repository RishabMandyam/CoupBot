"""Draws every picture in the game, pixel by pixel.

    pip install pillow
    python tools/draw_art.py

The portraits are original characters. They share the role colours of the printed
game, so a card can be matched to the real deck at a glance, but none of its art.
"""

from pathlib import Path

from PIL import Image, ImageDraw

ART = Path(__file__).parents[1] / "coupbot" / "server" / "static" / "art"
OUT = "#0b0f1e"


def rgb(c):
    return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) + (255,)


class Pic:
    """A small canvas with shapes that can be mirrored left to right."""

    def __init__(self, w=40, h=56, fill=None):
        self.w, self.h = w, h
        self.im = Image.new("RGBA", (w, h), rgb(fill) if fill else (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)

    def backdrop(self, sky, dark, glow):
        """A halo behind the head and a dithered fade towards the bottom."""
        self.d.rectangle((0, 0, self.w, self.h), fill=sky)
        for y in range(self.h):
            for x in range(self.w):
                if (y > 30 and (x + y) % 2 == 0) or y > 42 or (22 < y <= 30 and x % 2 == 0 and y % 2 == 0):
                    self.px(dark, (x, y))
                r = ((x - 19.5) / 17) ** 2 + ((y - 19) / 17) ** 2
                if r < 1 and (r < 0.72 or (x + y) % 2):
                    self.px(glow, (x, y))
        return self

    def poly(self, c, *p, both=True):
        self.d.polygon(p, fill=c)
        if both:
            self.d.polygon([(self.w - 1 - x, y) for x, y in p], fill=c)

    def box(self, c, x0, y0, x1, y1, both=False):
        self.d.rectangle((x0, y0, x1, y1), fill=c)
        if both:
            self.d.rectangle((self.w - 1 - x1, y0, self.w - 1 - x0, y1), fill=c)

    def px(self, c, *p, both=False):
        for x, y in p:
            for q in (x, self.w - 1 - x) if both else (x,):
                if 0 <= q < self.w and 0 <= y < self.h:
                    self.im.putpixel((q, y), rgb(c))

    def rows(self, y, art, key, x=0, mirror=False):
        """Paint rows of letters. With `mirror`, each row is the left half."""
        for j, line in enumerate(art.strip("\n").split("\n")):
            for i, ch in enumerate(line):
                if ch in key:
                    self.px(key[ch], (x + i, y + j), both=mirror)


def strip(frames, down=False):
    """Frames side by side (or stacked) in one picture."""
    w, h = frames[0].size
    out = Image.new("RGBA", (w, h * len(frames)) if down else (w * len(frames), h))
    for k, f in enumerate(frames):
        out.paste(f, (0, k * h) if down else (k * w, 0))
    return out


# --- The five roles ---------------------------------------------------------------
# Half a face, mirrored: o outline, s skin, d shaded skin, h hair, w white, e eye, b brow, m mouth
FACE = """
...ooooooo
..osssssss
.ossssssss
.ossssssss
.ossssssss
.osbbbbsss
osssssssss
osdwwesssd
osdwwesssd
.ossssssss
.osssssssd
.ossssssdd
.ossssssss
..osssmmmm
..osssssss
...ossssss
....oossss
......oooo
"""

def duke():
    p = Pic().backdrop("#8d1c62", "#4c0d3a", "#c9468f")
    p.poly(OUT, (0, 56), (0, 42), (5, 37), (13, 33), (19, 33), (19, 56))
    p.poly("#b0186f", (1, 56), (1, 43), (6, 38), (13, 34), (19, 34), (19, 56))
    p.poly("#7c0f50", (1, 56), (1, 47), (6, 44), (9, 56))
    p.poly("#e0559e", (6, 39), (11, 36), (11, 38), (6, 41))
    p.box("#d8b08c", 16, 29, 23, 36)
    p.rows(11, FACE, dict(o=OUT, s="#eec39a", d="#c98f68", w="#ffffff", e="#4a2a5c", b="#c9c9d6", m="#a4553f"), x=10, mirror=True)
    # silver hair and a pointed beard
    p.rows(12, "..hhh\n.hhhh\nohhh\nohh\nohh\nohh\nohh\nohh\noh\noh\nohh\nohh\nohh\n.hhh\n.ohhh", dict(h="#d9dbe6", o=OUT), x=9, mirror=True)
    p.rows(23, "...hhhhh\n.hhhhhhh\nhhhh....\nhhhhh..h\nhhhhhhhh\n.hhhhhhh\n..hhhhhh\n...hhhhh\n....ohhh\n.....ohh\n......oh", dict(h="#d9dbe6", o="#9a9db3"), x=12, mirror=True)
    p.px("#9a9db3", (13, 27), (15, 29), (17, 30), (18, 32), both=True)
    # crown
    p.rows(3, "o.......oo\noo.....ogg\nogo...oggr\noggo.oggrr\noggggggggr\nogggpggggg\nogggggggpp\noggggggggg\noyyyyyyyyy\noooooooooo", dict(o=OUT, g="#ffcf3f", y="#c98a1c", r="#e8265f", p="#fff3b0"), x=10, mirror=True)
    # high collar with gold edge, chain and medallion
    p.poly(OUT, (7, 40), (9, 30), (14, 34), (18, 42), (18, 46))
    p.poly("#e0559e", (8, 39), (10, 32), (14, 36), (17, 42), (17, 44))
    p.poly("#ffcf3f", (9, 32), (10, 31), (18, 42), (18, 44))
    p.px("#ffcf3f", (18, 45), (17, 46), both=True)
    p.box(OUT, 16, 42, 23, 49); p.box("#ffcf3f", 17, 43, 22, 48); p.box("#e8265f", 18, 44, 21, 47); p.px("#ffd9e8", (18, 44), (19, 44), (18, 45))
    p.box("#ffcf3f", 5, 50, 12, 51, both=True)
    return p.im

def assassin():
    p = Pic().backdrop("#3b3a47", "#17161d", "#6d6c7c")
    p.box("#c9cad8", 28, 3, 34, 9); p.box("#c9cad8", 27, 4, 35, 8); p.box("#e9eaf2", 29, 4, 32, 6); p.px("#a5a6b8", (31, 7), (33, 6), (29, 8))
    p.poly(OUT, (0, 56), (1, 42), (7, 35), (14, 32), (19, 32), (19, 56))
    p.poly("#2c2b36", (1, 56), (2, 43), (8, 36), (14, 33), (19, 33), (19, 56))
    p.poly("#403f4d", (3, 43), (8, 37), (13, 35), (9, 40), (4, 47))
    # hood
    p.poly(OUT, (8, 34), (7, 24), (9, 13), (14, 6), (19, 3), (19, 38), (13, 38))
    p.poly("#403f4d", (9, 33), (8, 24), (10, 14), (14, 8), (19, 5), (19, 37), (13, 36))
    p.poly("#5d5c6e", (10, 20), (11, 14), (15, 9), (19, 6), (19, 8), (14, 12), (12, 17), (11, 24))
    p.poly("#121118", (12, 30), (12, 19), (15, 13), (19, 11), (19, 36), (15, 34))
    # the strip of face the mask leaves free
    p.box("#8d6a5c", 13, 19, 26, 24); p.box("#b98a74", 14, 20, 25, 23); p.box("#8d6a5c", 19, 21, 20, 24)
    p.box(OUT, 14, 19, 18, 20, both=True); p.box("#f4f6ff", 14, 21, 17, 22, both=True); p.box("#c4122f", 16, 21, 17, 22, both=True)
    p.poly("#3a3947", (12, 25), (19, 24), (19, 35), (15, 33), (12, 29)); p.poly("#55546a", (13, 26), (19, 25), (19, 26), (14, 28))
    p.box("#24232d", 13, 30, 26, 30); p.box("#24232d", 15, 33, 24, 33)
    # dagger, held up
    p.rows(17, "...o...\n..owo..\n..owo..\n.owwgo.\n.owwgo.\n.owwgo.\n.owwgo.\n.owwgo.\n.owwgo.\n.owwgo.\n.owwgo.\n.owwgo.\n.owwgo.\n.owwgo.\n.owwgo.\nooooooo\noyyyyyo\nooyyyoo", dict(o=OUT, w="#f4f6ff", g="#a9adc4", y="#c98a1c"), x=30)
    p.rows(35, "..obo...\n.ookoo..\nokkkkkko\nokdkdkdo\nokkkkkko\nokdkdkdo\nokkkkkko\n.oobboo.\n..obbo..\n..oyyo..\n...oo...", dict(o=OUT, b="#6b3b23", k="#55546a", d="#24232d", y="#c98a1c"), x=29)
    p.poly("#8f1230", (12, 39), (16, 42), (19, 43), (19, 46), (13, 43), both=True); p.box("#c4122f", 17, 42, 22, 45); p.box(OUT, 19, 43, 20, 44)
    return p.im

def captain():
    p = Pic().backdrop("#3b9ccb", "#1c5f8f", "#8fd3ee")
    p.poly(OUT, (0, 56), (0, 41), (6, 36), (13, 33), (19, 33), (19, 56))
    p.poly("#1d4d8a", (1, 56), (1, 43), (6, 38), (13, 34), (19, 34), (19, 56))
    p.poly("#12325f", (6, 56), (6, 47), (9, 44), (10, 56))
    # epaulettes, white shirt, lapels, buttons
    p.box(OUT, 1, 37, 9, 42, both=True); p.box("#ffcf3f", 2, 38, 8, 40, both=True); p.px("#c98a1c", (2, 41), (4, 41), (6, 41), (8, 41), both=True); p.box("#fff3b0", 3, 38, 6, 38, both=True)
    p.poly("#eef4fa", (15, 33), (19, 33), (19, 50)); p.poly("#ffcf3f", (12, 34), (14, 34), (19, 49), (19, 52), (17, 49)); p.poly("#2d6bb8", (10, 36), (13, 35), (17, 49), (13, 43))
    p.px("#ffcf3f", (14, 49), (14, 53), (12, 45), both=True)
    p.box("#c08058", 16, 29, 23, 35)
    p.rows(11, FACE, dict(o=OUT, s="#dc9c6c", d="#b0703f", w="#ffffff", e="#12325f", b="#3a2015", m="#7a2f22"), x=10, mirror=True)
    # full beard
    p.rows(18, "oh\nohh\nohh\nohhh\nohhhh...hh\nohhhh.hhhh\nohhhhhhhhh\nohhhhh....\nohhhhhh..h\n.ohhhhhhhh\n.ohhhhhhhh\n..ohhhhhhh\n...ohhhhhh\n....oohhhh\n......oooo", dict(h="#4b2a1a", o=OUT), x=10, mirror=True)
    p.px("#6f4329", (13, 24), (14, 27), (16, 29), (18, 30), (13, 26), both=True)
    # eye patch
    p.box(OUT, 21, 17, 26, 20); p.box(OUT, 22, 21, 25, 21); p.px(OUT, (20, 16), (19, 15), (18, 14), (27, 17), (28, 18)); p.px("#4a4a5c", (23, 18), (24, 18))
    # bicorne hat
    p.rows(2, "..........ooooo\n.......oooohhhh\n......oohhhhhhh\n....oohhhhhhhhh\n...oohhhhhhhhhh\n..oohhhhhhhhhhh\n.oohhhhhhhhhhhh\nooghhhhhhhhhhhh\nogggghhhhhhhhhh\noogggggghhhhhhh\n.oooggggggggggg\n...oooogggggggg\n......ooooooooo", dict(o=OUT, h="#1b3a6b", g="#ffcf3f"), x=5, mirror=True)
    p.poly("#2d6bb8", (13, 6), (18, 4), (18, 5), (12, 8), both=False)
    p.box("#eef4fa", 18, 5, 21, 10); p.box("#eef4fa", 17, 6, 22, 8); p.box(OUT, 18, 7, 18, 7); p.box(OUT, 21, 7, 21, 7); p.px(OUT, (19, 10), (20, 9))
    return p.im

def ambassador():
    p = Pic().backdrop("#d8c81f", "#8a7a0c", "#f4ea7a")
    p.poly(OUT, (0, 56), (1, 42), (7, 37), (14, 34), (19, 34), (19, 56))
    p.poly("#c9a80f", (1, 56), (2, 43), (7, 38), (14, 35), (19, 35), (19, 56))
    p.poly("#8f7408", (2, 56), (2, 47), (6, 43), (8, 56)); p.poly("#f1dc4a", (5, 41), (10, 38), (12, 38), (6, 43))
    # hair, close and curly
    p.poly(OUT, (10, 24), (9, 14), (12, 7), (16, 4), (19, 3), (19, 24)); p.poly("#33202b", (11, 23), (10, 14), (13, 8), (16, 5), (19, 4), (19, 20))
    p.px("#5a3b48", (13, 9), (15, 7), (17, 6), (12, 12), (14, 11), (18, 8), (16, 9), (11, 15), both=True)
    p.box("#6b3f2a", 16, 29, 23, 36)
    p.rows(11, FACE, dict(o=OUT, s="#9a5f3f", d="#6b3f2a", w="#ffffff", e="#2a1610", b="#24121a", m="#c4455a"), x=10, mirror=True)
    p.rows(11, "...ohhhhhh\n..ohhhhhhh\n.ohhhhhh..\n.ohhhh....\n.ohh......\n.oh", dict(h="#33202b", o=OUT), x=10, mirror=True)
    p.box("#ffcf3f", 9, 21, 9, 24, both=True); p.box("#fff3b0", 9, 22, 9, 22, both=True); p.px("#c98060", (13, 21), (14, 22), both=True)
    # round spectacles
    for x in (12, 21): p.d.rectangle((x, 16, x + 6, 20), outline="#fff3b0")
    p.px("#fff3b0", (19, 17), (20, 17))
    # standing collar, sash with a star
    p.poly(OUT, (11, 38), (12, 32), (16, 35), (19, 40), (19, 43)); p.poly("#f1dc4a", (12, 37), (13, 34), (16, 37), (18, 40), (18, 41)); 
    p.poly("#2f6b4f", (27, 37), (31, 39), (17, 55), (11, 55), both=False); p.poly("#4d9a74", (27, 37), (28, 37), (12, 55), (11, 55), both=False)
    # a sealed letter
    p.box(OUT, 2, 37, 17, 47); p.box("#fbf3dc", 3, 38, 16, 46)
    for i in range(6): p.px("#c4b48c", (3 + i, 38 + i), (16 - i, 38 + i))
    p.box("#c4122f", 8, 42, 11, 45); p.px("#ff7a8a", (8, 42), (9, 42)); p.px(OUT, (8, 45), (11, 45))
    p.box(OUT, 1, 43, 5, 48); p.box("#9a5f3f", 1, 44, 4, 47); p.px("#6b3f2a", (3, 45), (3, 46))
    return p.im

def contessa():
    p = Pic().backdrop("#a81f22", "#560d18", "#e2604f")
    # long dark hair behind
    p.poly(OUT, (8, 40), (7, 26), (8, 14), (12, 7), (19, 4), (19, 40)); p.poly("#4a1c2c", (9, 39), (8, 26), (9, 14), (13, 8), (19, 5), (19, 39))
    p.poly("#74304a", (10, 24), (10, 15), (13, 10), (12, 16), (11, 30))
    # bare shoulders and gown
    p.poly(OUT, (1, 56), (2, 43), (8, 38), (15, 35), (19, 35), (19, 56)); p.poly("#f6cfb4", (3, 47), (3, 43), (8, 39), (15, 36), (19, 36), (19, 47))
    p.poly(OUT, (1, 56), (2, 45), (9, 44), (15, 48), (19, 47), (19, 56)); p.poly("#d3222a", (2, 56), (3, 46), (9, 45), (15, 49), (19, 48), (19, 56)); p.poly("#ff6a5c", (4, 47), (9, 46), (12, 48), (5, 49))
    p.box("#dba98c", 16, 29, 23, 36); p.box("#f6cfb4", 17, 32, 22, 36)
    p.rows(11, FACE, dict(o=OUT, s="#fbdcc4", d="#e0a78c", w="#ffffff", e="#23603a", b="#4a1c2c", m="#d3222a"), x=10, mirror=True)
    p.px(OUT, (12, 17), (13, 17), (14, 17), (15, 17), (11, 16), both=True); p.px("#f2a08e", (13, 21), (14, 21), (13, 22), both=True)
    # centre parting
    p.rows(10, "..oohhhhhh\n.ohhhhhhhh\n.ohhhhhhh.\nohhhhhh...\nohhhhh....\nohhhh\nohhh\nohh\nohh\nohh\nohh\n.oh\n.oh", dict(h="#4a1c2c", o=OUT), x=10, mirror=True)
    p.px("#74304a", (14, 12), (13, 13), (15, 11), (12, 15), (17, 11), both=True)
    # tiara, earrings and pearls
    p.rows(5, ".........w\n....w...ww\n.w.www.wwr\nwwwwwwwwrr\n.yyyyyyyyy", dict(w="#fff3b0", y="#ffcf3f", r="#ff4a5c"), x=10, mirror=True)
    p.px("#ffcf3f", (11, 23), both=True); p.box("#ff4a5c", 11, 24, 11, 26, both=True)
    p.px("#ffffff", (14, 37), (16, 38), (18, 39), both=True); p.px("#e6d9e6", (15, 38), (17, 39), both=True); p.box("#ff4a5c", 19, 40, 20, 42)
    # an open fan
    p.rows(33, "...........oooo\n........ooorrro\n......oorrwrrro\n....oorwrrwrro.\n...orrrwrrwrro.\n..orwrrrwrwro..\n.orrrwrrwrwro..\norwrrrwrrwro...\norrwrrwrrwro...\n.orrwrrwrwo....\n..oorrwrwro....\n....oorwro.....\n......oyyo.....\n.......oyo", dict(o=OUT, r="#ff6a5c", w="#ffd9cf", y="#ffcf3f"), x=24)
    return p.im


# --- The expansion's characters ------------------------------------------------------
def inquisitor():
    p = Pic().backdrop("#7c7a2c", "#37380f", "#b5ae4c")
    p.poly(OUT, (0, 56), (1, 43), (7, 37), (14, 34), (19, 34), (19, 56))
    p.poly("#2b2a22", (1, 56), (2, 44), (8, 38), (14, 35), (19, 35), (19, 56)); p.poly("#45432f", (4, 43), (9, 39), (12, 38), (8, 43), (5, 49))
    # cape edge, white bands at the throat
    p.poly("#d9a520", (11, 37), (13, 36), (18, 48), (18, 53)); p.poly(OUT, (13, 35), (19, 34), (19, 46), (15, 45)); p.poly("#f4f1e4", (14, 36), (19, 35), (19, 44), (16, 44)); p.box("#bdb8a0", 19, 36, 20, 44)
    p.box("#b98a6c", 16, 29, 23, 34)
    p.rows(11, FACE, dict(o=OUT, s="#e6bb98", d="#b27f5c", w="#ffffff", e="#5a4a10", b="#3b3a34", m="#8a4a3a"), x=10, mirror=True)
    # hard lines: hollow cheeks, frown, grey stubble
    p.px("#b27f5c", (13, 22), (13, 23), (14, 24), (18, 15), (12, 21), (15, 27), (16, 27), both=True); p.px("#3b3a34", (17, 15), (18, 16), both=True)
    p.px("#a09a8c", (13, 27), (15, 28), (17, 27), (14, 26), (18, 28), (16, 26), both=True)
    p.rows(11, "..hh\n.ohh\n.ohh\n.ohh\n.ohh\n.oh\n.oh\n.oh\n.oh", dict(h="#8d8a80", o=OUT), x=9, mirror=True)
    # tall hat with a buckle
    p.box(OUT, 11, 0, 28, 10); p.box("#2b2a22", 12, 0, 27, 9); p.box("#45432f", 13, 0, 15, 6); p.box("#d9a520", 12, 7, 27, 9); p.box("#fff3b0", 17, 6, 22, 10); p.box("#2b2a22", 18, 7, 21, 9)
    p.box(OUT, 3, 10, 36, 14); p.box("#2b2a22", 4, 11, 35, 13); p.box("#45432f", 5, 11, 20, 11); p.box("#8c5f3e", 12, 15, 27, 15)
    # a lantern, held up to your face
    p.rows(31, "....oooo....\n...o....o...\n...o....o...\n..oooooooo..\n.oyyyyyyyyo.\n.oooooooooo.\n.ogwwwwwwgo.\n.ogwffffwgo.\n.ogwffffwgo.\n.ogwfrrfwgo.\n.ogwfrrfwgo.\n.ogwwrrwwgo.\n.oooooooooo.\n.oyyyyyyyyo.\n.oooooooooo.", dict(o=OUT, y="#d9a520", g="#ffc93c", w="#fff3b0", f="#ffffff", r="#f0702a"), x=27)
    p.box(OUT, 29, 28, 36, 33); p.box("#e6bb98", 30, 29, 35, 32); p.px("#b27f5c", (31, 32), (33, 32), (35, 31), (32, 31), (34, 31))
    return p.im


def jester():
    p = Pic().backdrop("#9ccf3a", "#3f6a16", "#dcf28a")
    p.poly(OUT, (0, 56), (1, 44), (7, 38), (14, 35), (19, 35), (19, 56))
    p.poly("#5b2f91", (1, 56), (2, 45), (8, 39), (14, 36), (19, 36), (19, 56), both=False); p.poly("#e8862a", (38, 56), (37, 45), (31, 39), (25, 36), (20, 36), (20, 56), both=False)
    for y, x in ((46, 8), (52, 13), (52, 4)): p.poly("#e8862a", (x, y - 3), (x + 3, y), (x, y + 3), (x - 3, y), both=False); p.poly("#5b2f91", (39 - x, y - 3), (42 - x, y), (39 - x, y + 3), (36 - x, y), both=False)
    p.box("#d9c8c8", 16, 29, 23, 35)
    p.rows(11, FACE, dict(o=OUT, s="#fff6ec", d="#d8c3c6", w="#ffffff", e="#1d6b3a", b="#5b2f91", m="#c4122f"), x=10, mirror=True)
    # paint: diamonds through the eyes, red cheeks, a grin too wide
    p.px("#5b2f91", (14, 14), (13, 15), (14, 15), (15, 15), (14, 20), (14, 21), (13, 20), (15, 20)); p.px("#e8862a", (25, 14), (24, 15), (25, 15), (26, 15), (25, 20), (25, 21), (24, 20), (26, 20))
    p.px("#ff8a8a", (12, 22), (13, 22), (12, 23), both=True); p.px("#e0393e", (19, 21), (20, 21), (19, 20), (20, 20), (19, 22), (20, 22))
    p.box(OUT, 14, 24, 25, 24); p.px(OUT, (13, 23), (12, 22), both=True); p.box("#c4122f", 15, 25, 24, 26); p.box("#ffffff", 15, 25, 24, 25); p.px(OUT, (17, 25), (22, 25))
    # cap: two horns with bells
    p.poly(OUT, (9, 17), (9, 11), (12, 6), (20, 3), (20, 13), (13, 13)); p.poly("#5b2f91", (10, 16), (10, 11), (13, 7), (19, 4), (19, 12), (12, 12), both=False); p.poly("#e8862a", (29, 16), (29, 11), (26, 7), (20, 4), (20, 12), (27, 12), both=False)
    p.poly(OUT, (12, 6), (7, 3), (2, 6), (0, 14), (4, 16), (6, 11), (10, 13)); p.poly("#8a58c9", (12, 7), (7, 4), (3, 7), (2, 13), (4, 14), (5, 9), (10, 11), both=False); p.poly("#ffae5c", (27, 7), (32, 4), (36, 7), (37, 13), (35, 14), (34, 9), (29, 11), both=False)
    for x in (0, 35): p.box(OUT, x, 14, x + 4, 19); p.box(OUT, x - 1, 15, x + 5, 18); p.box("#ffcf3f", x, 15, x + 4, 18); p.px("#fff3b0", (x + 1, 15)); p.px(OUT, (x + 2, 17), (x + 2, 18))
    p.box("#ffcf3f", 10, 12, 29, 13); p.px("#c98a1c", *[(x, 13) for x in range(11, 30, 3)])
    # ruff
    p.rows(31, ".......ooooooo\n....ooowwwwwww\n..oowwwgwwwgww\n.owwgwwwwgwwww\n.owwwwgwwwwgww\n..oogwwwooowww\n....oooo...ooo", dict(o=OUT, w="#fffdf4", g="#b9c7a0"), x=6, mirror=True)
    # a hand of cards
    for dx, dy, c in ((0, 4, "#fff4d9"), (5, 1, "#ffffff"), (10, 3, "#fff4d9")):
        p.box(OUT, 22 + dx, 38 + dy, 29 + dx, 50 + dy); p.box(c, 23 + dx, 39 + dy, 28 + dx, 49 + dy)
    p.box("#c4122f", 24, 44, 25, 46); p.box("#5b2f91", 29, 41, 30, 43); p.box("#1d6b3a", 34, 43, 35, 45)
    p.box(OUT, 24, 50, 35, 55); p.box("#fff6ec", 25, 51, 34, 55); p.px("#d8c3c6", (27, 53), (27, 54), (30, 53), (30, 54), (33, 53), (33, 54))
    return p.im


def socialist():
    p = Pic().backdrop("#d9702a", "#7a2e10", "#f7ab62")
    p.poly(OUT, (0, 56), (1, 44), (7, 38), (14, 35), (19, 35), (19, 56))
    p.poly("#efe3c6", (1, 56), (2, 45), (8, 39), (14, 36), (19, 36), (19, 56)); p.poly("#cbb98e", (2, 56), (3, 49), (7, 45), (8, 56)); p.poly("#5a7a4a", (10, 38), (13, 37), (15, 56), (9, 56)); p.poly("#476339", (11, 46), (19, 48), (19, 56), (10, 56))
    p.box("#c98f68", 16, 29, 23, 36)
    p.rows(11, FACE, dict(o=OUT, s="#e5aa7c", d="#b87848", w="#ffffff", e="#3a5a2a", b="#5a2a16", m="#b8443a"), x=10, mirror=True)
    p.px("#b87848", (13, 21), (15, 22), (12, 22), (14, 23), both=True); p.px("#5a2a16", (17, 15), (18, 15), both=True)
    # dark curls escaping from a red headscarf
    p.rows(12, "..hh\n.ohh\n.ohh\nohhh\nohh\nohhh\nohh\nohh\nohhh\n.ohh\n.ohh\n.oh\n..o", dict(h="#5a2a16", o=OUT), x=8, mirror=True)
    p.px("#8a4a28", (10, 15), (9, 18), (10, 21), both=True)
    p.poly(OUT, (8, 15), (9, 9), (13, 4), (19, 2), (19, 13), (13, 13)); p.poly("#c8242c", (9, 14), (10, 9), (14, 5), (19, 3), (19, 12), (13, 12)); p.poly("#f0574c", (11, 10), (14, 6), (18, 4), (17, 6), (13, 9), (12, 12))
    p.px("#ffe2b0", (14, 10), (17, 7), (11, 12), (18, 10), both=True)
    p.poly(OUT, (29, 11), (36, 7), (37, 12), (32, 14), (37, 18), (33, 21), (29, 15), both=False); p.poly("#c8242c", (29, 12), (35, 8), (36, 11), (31, 13), (35, 18), (33, 19), (29, 14), both=False)
    # neckerchief
    p.poly(OUT, (11, 36), (15, 33), (19, 34), (19, 44), (16, 42)); p.poly("#c8242c", (12, 36), (15, 34), (19, 35), (19, 42), (17, 41)); p.px("#ffe2b0", (15, 36), (17, 38), (18, 36), (19, 40), both=True)
    # raised fist
    p.box(OUT, 0, 32, 10, 56); p.box("#efe3c6", 1, 44, 9, 56); p.box("#cbb98e", 1, 44, 3, 56); p.box(OUT, 0, 42, 10, 44); p.box("#fbf3dc", 1, 43, 9, 44)
    p.box("#e5aa7c", 2, 34, 9, 42); p.box("#b87848", 2, 40, 3, 42)
    p.rows(24, "..ooooooo..\n.ossossoss.\nossossossoo\nossossossoo\nossossossoo\nodsodsodsoo\noooooooosso\nosssssssdso\nosssssssdoo\nodssssssso.\n.odsssssso.", dict(o=OUT, s="#f2c094", d="#b87848"), x=0)
    return p.im


def bureaucrat():
    p = Pic().backdrop("#8f95a8", "#454a5e", "#c6cbd8")
    p.poly(OUT, (0, 56), (0, 43), (6, 37), (13, 34), (19, 34), (19, 56))
    p.poly("#3a3550", (1, 56), (1, 44), (7, 38), (13, 35), (19, 35), (19, 56)); p.poly("#57507a", (3, 44), (8, 39), (12, 37), (7, 43), (4, 49)); p.poly("#9a3fb5", (13, 36), (16, 35), (17, 56), (12, 56))
    p.box("#c99a80", 16, 29, 23, 35)
    p.rows(11, FACE, dict(o=OUT, s="#f3cdb0", d="#cf9a7c", w="#ffffff", e="#3a3550", b="#6a5a4a", m="#a4553f"), x=10, mirror=True)
    # plump cheeks, double chin and a small moustache
    p.box("#f3cdb0", 11, 22, 28, 26); p.px(OUT, (10, 22), (10, 23), (10, 24), (10, 25), (11, 26), (12, 27), both=True); p.px("#f2a08e", (12, 23), (13, 23), (12, 24), (13, 24), both=True); p.box("#cf9a7c", 15, 28, 24, 28)
    p.px("#6a5a4a", (16, 23), (17, 22), (18, 22), (17, 23), (18, 23), (15, 24), both=True); p.box("#cf9a7c", 19, 21, 20, 22)
    # half-moon spectacles on the end of the nose
    for x in (12, 21): p.d.rectangle((x, 18, x + 6, 21), outline="#ffcf3f"); p.px("#e9f2ff", (x + 1, 20), (x + 2, 20))
    p.px("#ffcf3f", (19, 19), (20, 19))
    p.rows(11, "..hh\n.ohh\n.ohh\n.ohh\n.oh\n.oh\n.oh", dict(h="#6a5a4a", o=OUT), x=9, mirror=True)
    # soft velvet cap with a tassel
    p.poly(OUT, (5, 12), (4, 7), (9, 2), (19, 1), (19, 13), (8, 13)); p.poly("#9a3fb5", (6, 11), (5, 7), (10, 3), (19, 2), (19, 12), (9, 12)); p.poly("#c47adb", (8, 8), (11, 4), (18, 3), (17, 5), (12, 6), (9, 10)); p.box("#6f2a86", 9, 11, 30, 12)
    p.box("#ffcf3f", 32, 9, 32, 16); p.box("#ffcf3f", 31, 16, 33, 20); p.px("#c98a1c", (31, 20), (33, 20), (32, 18))
    # ruff
    p.rows(32, "......oooooooo\n...ooowwwwwwww\n.oowwwgwwwgwww\n.owgwwwwgwwwww\n..oowwwoowwwww\n....ooo..ooooo", dict(o=OUT, w="#fffdf4", g="#a9aec4"), x=6, mirror=True)
    # papers with a wax stamp, and a quill behind them
    p.rows(28, "......ow\n.....oww\n....oww.\n....oww.\n...owwo.\n...owwo.\n..owwo..\n..owo...\n..oo....\n..y.....\n.yo.....\n.y......", dict(o=OUT, w="#ffffff", y="#ffcf3f"), x=31)
    p.box(OUT, 18, 41, 37, 55); p.box("#d8d2bf", 19, 42, 36, 55); p.box(OUT, 16, 43, 34, 56); p.box("#fbf3dc", 17, 44, 33, 56)
    for y in (46, 48, 50, 52): p.box("#9a9486", 19, y, 31 - (y * 7) % 5, y)
    p.box("#9a3fb5", 27, 50, 32, 55); p.px("#c47adb", (28, 51), (29, 51), (28, 52)); p.px("#fbf3dc", (27, 50), (32, 50), (27, 55), (32, 55))
    p.box(OUT, 12, 47, 19, 53); p.box("#f3cdb0", 12, 48, 18, 52); p.px("#cf9a7c", (17, 49), (18, 50), (16, 51), (15, 49))
    return p.im


def speculator():
    p = Pic().backdrop("#23988f", "#0c4550", "#6fd6c6")
    p.poly(OUT, (0, 56), (1, 43), (7, 37), (14, 34), (19, 34), (19, 56))
    p.poly("#d6478a", (1, 56), (2, 44), (8, 38), (14, 35), (19, 35), (19, 56)); p.poly("#f58ab8", (4, 43), (9, 39), (12, 38), (8, 42), (5, 48)); p.poly("#a12a64", (2, 56), (3, 49), (7, 46), (8, 56))
    p.poly("#fdf3e0", (14, 35), (19, 35), (19, 56), (16, 50)); p.poly("#26313f", (12, 36), (14, 35), (17, 50), (17, 56), (12, 56))
    p.px("#ffcf3f", (14, 46), (15, 51), both=True)
    p.box("#b98058", 16, 29, 23, 35)
    p.rows(11, FACE, dict(o=OUT, s="#dfa67a", d="#a8703f", w="#ffffff", e="#0c4550", b="#1f1a24", m="#8a3a30"), x=10, mirror=True)
    # one raised eyebrow, a thin curled moustache, a crooked smile
    p.box("#dfa67a", 23, 15, 26, 15); p.box("#1f1a24", 22, 14, 26, 14); p.px("#1f1a24", (27, 15))
    p.px("#1f1a24", (18, 23), (17, 23), (16, 23), (15, 23), (14, 22), (13, 21), (13, 20), both=True); p.px(OUT, (24, 25), (25, 24)); p.px("#1f1a24", (19, 28), (20, 28), (19, 29), (20, 29), (19, 27), (20, 27))
    p.px("#ffcf3f", (10, 22), (10, 23))
    p.rows(11, "..hhh\n.ohhh\n.ohh\n.ohh\n.ohh\n.ohh\n.oh\n.oh\n..o", dict(h="#1f1a24", o=OUT), x=9, mirror=True)
    # wide hat with a feather
    p.poly(OUT, (10, 11), (11, 4), (15, 2), (19, 3), (19, 11)); p.poly("#26313f", (11, 10), (12, 5), (15, 3), (19, 4), (19, 10)); p.box("#d6478a", 11, 8, 28, 9)
    p.rows(9, ".ooooooooooooooo\noobbbbbbbbbbbbbb\nobbbbbbbbbbbbbbb\n.ooobbbbbbbbbbbb\n....oooooooooooo", dict(o=OUT, b="#26313f"), x=4, mirror=True); p.box("#45566b", 7, 10, 18, 10)
    p.rows(0, "....ooooo.\n..oopppppo\n.oppwppppo\noppwpppoo.\noppwppo...\n.opwpo....\n.opwo.....\n..ow......", dict(o=OUT, p="#f58ab8", w="#ffffff"), x=27)
    # a coin spinning over an open hand, and a pair of dice
    p.rows(26, "..oooooo..\n.oyyyyyyo.\noywwyyyyco\noywyyccyco\noyyyccyyco\noyyyccyyco\noyyyccyyco\noyyyyyyyco\n.occcccco.\n..oooooo..", dict(o=OUT, y="#ffcf3f", w="#fff3b0", c="#c98a1c"), x=29)
    p.rows(40, "..o......o..\n.oso.oo.oso.\n.osoossooso.\n.osssssssso.\n..osssssso..\n..odssssdo..\n...oddddo...\n..offffffo..\n..offffffo..", dict(o=OUT, s="#dfa67a", d="#a8703f", f="#fdf3e0"), x=27)
    for x, y, dots in ((2, 45, ((1, 1), (5, 5), (3, 3), (1, 5), (5, 1))), (10, 48, ((1, 1), (5, 5)))):
        p.box(OUT, x - 1, y - 1, x + 7, y + 7); p.box("#ffffff", x, y, x + 6, y + 6); p.box("#c9d3ee", x, y + 6, x + 6, y + 6); p.px("#c4122f", *[(x + a, y + b) for a, b in dots])
    return p.im


def back():
    """The reverse side: a mask between two crowns on a diamond field."""
    p = Pic(fill="#1d2f66")
    for y in range(56):
        for x in range(40):
            if (x + y) % 8 == 0 or (x - y) % 8 == 0:
                p.px("#2c4590", (x, y))
            if (x + y) % 8 == 0 and (x - y) % 8 == 0:
                p.px("#4f6fc4", (x, y))
    p.d.rectangle((1, 1, 38, 54), outline="#ffc93c")
    p.d.rectangle((3, 3, 36, 52), outline="#c47f17")
    for x, y in ((1, 1), (2, 2), (3, 3)):
        p.px("#1d2f66", (x, y), (39 - x, y), (x, 55 - y), (39 - x, 55 - y))
    p.poly(OUT, (7, 28), (19, 14), (19, 42))
    p.poly("#ffc93c", (8, 28), (19, 16), (19, 40))
    p.poly("#7c1530", (10, 28), (19, 18), (19, 38))
    p.rows(23, "ooo......\nowwoooooo\nowwwwwwww\nowwwwwwww\nowwoooowww\n.owoooooww\n.owwoooowx\n..owwwwwxx\n...oowwoox\n.....oo..o", dict(o=OUT, w="#fff4d9", x="#e0cfa6"), x=10, mirror=True)
    p.px("#ffc93c", (19, 24), both=True)
    p.rows(8, "g..g\ngg.g\ngggg\ngggg", dict(g="#ffc93c"), x=16, mirror=True)
    p.rows(44, "gggg\ngggg\ngg.g\ng..g", dict(g="#ffc93c"), x=16, mirror=True)
    return p.im


# --- The courtiers around the table ------------------------------------------------
FACES = ("idle", "blink", "talk", "shock")
# skin, shade, hair, hair light, mask, mask trim, coat, coat light, hair style
COURTIERS = [
    ("#eebf95", "#c48a62", "#6b3a1e", "#93552e", "#fff4d9", "#ffc93c", "#1c7f7c", "#35b3a6", "curls"),
    ("#fbdcc4", "#dba48a", "#a8431f", "#d66a35", "#ffc93c", "#fff4d9", "#6b4fb0", "#9a7fe0", "long"),
    ("#d99a6c", "#ab6b42", "#2b1c1a", "#4d3530", "#26233a", "#e0393e", "#c65a1e", "#f08a3c", "hat"),
    ("#fde6d3", "#e0b299", "#e6dfc8", "#ffffff", "#6fc3e8", "#ffffff", "#2f7a4d", "#58b374", "bun"),
    ("#8a5638", "#63391f", "#15131f", "#3a3654", "#c9d3ee", "#7f8fc0", "#33407a", "#5a6cb8", "crop"),
    ("#f3c6a0", "#cc9168", "#c9742a", "#f0a34a", "#57c26b", "#ffc93c", "#8a5a34", "#b98353", "beard"),
]


def courtier(look, face):
    skin, shade, hair, light, mask, trim, coat, coat2, style = look
    p = Pic(32, 32)
    up = 1 if face == "shock" else 0  # startled people sit up straight
    y = lambda v: v - up
    if style == "long":
        p.poly(OUT, (6, 27), (6, y(11)), (9, y(5)), (15, y(3)), (15, 27))
        p.poly(hair, (7, 26), (7, y(11)), (10, y(6)), (15, y(4)), (15, 26))
        p.box(light, 8, y(12), 8, 23, both=True)
    if style == "bun":
        p.box(OUT, 11, y(0), 20, y(5)); p.box(hair, 12, y(1), 19, y(5)); p.box(light, 13, y(1), 16, y(2))
    # shoulders and collar
    p.poly(OUT, (1, 32), (2, 27), (7, 23), (15, 22), (15, 32))
    p.poly(coat, (2, 32), (3, 28), (8, 24), (15, 23), (15, 32))
    p.poly(coat2, (4, 28), (8, 25), (10, 25), (6, 28), (5, 31), (4, 31))
    p.box(shade, 13, y(21), 18, 25)
    p.poly("#fff4d9", (10, 24), (12, 23), (15, 27), (15, 30), (13, 28)); p.box(trim, 15, 28, 16, 29)
    # head
    p.box(OUT, 9, y(6), 22, y(21)); p.box(OUT, 8, y(8), 23, y(18)); p.box(OUT, 11, y(22), 20, y(22))
    p.box(skin, 9, y(8), 22, y(18)); p.box(skin, 10, y(7), 21, y(20)); p.box(skin, 12, y(21), 19, y(21)); p.box(shade, 21, y(16), 22, y(18)); p.box(shade, 19, y(20), 21, y(20))
    if style == "beard":
        p.rows(y(16), "hh.....\nhhhhhhh\nhhhh...\nhhhhhhh\nohhhhhh\n.ohhhhh\n..ooooo", dict(h=hair, o=OUT), x=9, mirror=True); p.px(light, (11, y(19)), (13, y(20)), both=True)
    # hair
    if style in ("curls", "beard"):
        p.rows(y(3), "..oooooooo\n.ohhohhhhh\nohhhhhhhhh\nohhhhhhhhh\nohhhhhhhhh\nohhhhh....\nohhh......\nohh.......", dict(h=hair, o=OUT), x=6, mirror=True)
        p.px(light, (9, y(5)), (12, y(4)), (15, y(6)), (8, y(8)), both=True)
        if style == "curls": p.box(OUT, 6, y(10), 7, y(15), both=True); p.box(hair, 7, y(10), 8, y(14), both=True)
    if style == "crop":
        p.rows(y(4), "...ooooooo\n.oohhhhhhh\nohhhhhhhhh\nohhhhhhhhh\nohhhh.....\nohh.......", dict(h=hair, o=OUT), x=6, mirror=True); p.box(light, 11, y(6), 14, y(6))
    if style in ("long", "bun"):
        p.rows(y(4), "...ooooooo\n..ohhhhhhh\n.ohhhhhhhh\n.ohhhhhhhh\nohhhhh....\nohhhh.....\nohh.......\nohh.......", dict(h=hair, o=OUT), x=6, mirror=True); p.box(light, 11, y(6), 15, y(6))
    if style == "hat":
        p.rows(y(1), ".....ooooo\n....okkkkk\n....okkkkk\n....okkkkk\n....ottttt\nooookkkkkk\nokkkkkkkkk\n.ooooooooo", dict(k="#2f3a5e", t=trim, o=OUT), x=6, mirror=True)
        p.box(hair, 9, y(9), 9, y(14), both=True)
        p.rows(y(0), "...ff\n..fff\n.fff.\nfff..\nff...", dict(f="#f08a3c"), x=20)
    # mask
    p.box(OUT, 8, y(11), 23, y(15)); p.box(mask, 9, y(10), 22, y(14)); p.box(mask, 10, y(15), 13, y(15), both=True)
    p.px(trim, (15, y(10)), (9, y(10)), (8, y(9)), both=True); p.box(OUT, 15, y(15), 16, y(15)); p.px(mask, (7, y(9)), both=True)
    if face == "blink":
        p.box(OUT, 11, y(13), 13, y(13), both=True)
    else:
        top = 11 if face == "shock" else 12
        p.box("#ffffff", 11, y(top), 13, y(13), both=True); p.px("#1a1030", (13, y(12)), (13, y(13)), both=True)
        if face == "shock": p.box("#ffffff", 11, y(11), 13, y(13), both=True); p.px("#1a1030", (12, y(12)), both=True)
    # mouth
    if face == "talk": p.box("#7a1f2a", 14, y(18), 17, y(19)); p.box("#ffffff", 14, y(18), 17, y(18))
    elif face == "shock": p.box("#7a1f2a", 14, y(18), 17, y(20))
    else: p.box("#a4483f", 14, y(18), 17, y(18))
    return p.im


# --- Places ---------------------------------------------------------------------
def bricks(w, h, base, line, light, seed=3):
    p = Pic(w, h, base)
    for y in range(h):
        for x in range(w):
            row = y // 8
            if y % 8 == 7 or (x + (row % 2) * 8) % 16 == 15:
                p.px(line, (x, y))
            elif y % 8 == 0:
                p.px(light, (x, y))
            # a few worn stones, always in the same places
            elif ((x + (row % 2) * 8) // 16 * 7 + row * 13 + seed) % 11 == 0 and (x + y) % 2:
                p.px(light, (x, y))
    return p


def hall():
    """One stretch of palace wall: a tall window, two torches and a banner."""
    p = bricks(160, 96, "#1f2a4c", "#151d38", "#2a3862")
    # window with the night outside
    p.box(OUT, 58, 12, 101, 78); p.box(OUT, 62, 8, 97, 78); p.box(OUT, 68, 5, 91, 10)
    p.box("#46588a", 60, 13, 99, 76); p.box("#46588a", 64, 10, 95, 14); p.box("#46588a", 70, 7, 89, 10)
    p.box("#16224a", 63, 16, 96, 74); p.box("#16224a", 67, 13, 92, 16); p.box("#16224a", 72, 10, 87, 13)
    for x, y in ((66, 22), (70, 40), (74, 18), (76, 52), (84, 60), (92, 48), (68, 62), (94, 22), (82, 30)):
        p.px("#c9d3ee", (x, y))
    p.box("#fff4d9", 84, 20, 91, 29); p.box("#fff4d9", 83, 22, 92, 27); p.box("#e0cfa6", 86, 23, 87, 24); p.px("#e0cfa6", (90, 26), (85, 27))
    p.box("#2a3862", 63, 66, 96, 74); p.poly("#2a3862", (63, 70), (72, 56), (82, 70), both=False); p.poly("#22305a", (76, 72), (90, 60), (96, 68), (96, 74), both=False)
    p.box("#46588a", 79, 7, 80, 76); p.box("#46588a", 62, 42, 97, 43); p.box("#5f73ab", 60, 76, 99, 78)
    # banner, split across the seam so it repeats
    for x0 in (-14, 146):
        p.box(OUT, x0, 6, x0 + 28, 70); p.box("#8f1a2c", x0 + 1, 8, x0 + 27, 66); p.box("#c8313b", x0 + 3, 8, x0 + 5, 66); p.box("#6b1022", x0 + 23, 8, x0 + 27, 66)
        p.poly("#8f1a2c", (x0 + 1, 66), (x0 + 27, 66), (x0 + 14, 80), both=False); p.poly(OUT, (x0 + 9, 71), (x0 + 19, 71), (x0 + 14, 66), both=False)
        p.box("#ffc93c", x0 - 2, 5, x0 + 30, 7); p.box("#c47f17", x0 - 2, 7, x0 + 30, 7)
        p.rows(28, "g....gg....g\ngg..gggg..gg\ngggggggggggg\ngggggggggggg\n.gggggggggg.\n............\n.gggggggggg.", dict(g="#ffc93c"), x=x0 + 8)
    # torch holders; the flames are a separate, animated picture
    for x in (36, 120):
        p.box(OUT, x, 40, x + 5, 56); p.box("#7a4a28", x + 1, 41, x + 4, 55); p.box("#ffc93c", x, 40, x + 5, 41); p.box("#5f73ab", x - 1, 50, x + 6, 51)
        for y in range(18, 62):
            for q in range(x - 20, x + 26):
                r = ((q - x - 2.5) / 20) ** 2 + ((y - 36) / 20) ** 2
                if r < 1 and (r < 0.4 or (q + y) % 2) and p.im.getpixel((q, y))[:3] in ((31, 42, 76), (21, 29, 56), (42, 56, 98)):
                    p.px({31: "#4a3a4e", 21: "#33283f", 42: "#5e4a58"}[p.im.getpixel((q, y))[0]], (q, y))
    return p.im


FLAME = ["....y....\n....y....\n...yy....\n...yyo...\n..oyyo...\n..oywyo..\n.ooywyo..\n.oywwyoo.\n.oywwwyo.\n.ooywwyo.\n..ooyyo..\n...ooo...",
         "...y.....\n...yy....\n....y.o..\n..o.yy...\n..oyyyo..\n..oywyo..\n.ooywyoo.\n.oywwwyo.\n.oywwwyo.\n.ooywyoo.\n..oyyoo..\n...ooo...",
         ".....y...\n....yy...\n....yy...\n...oyy...\n...oyyo..\n..oywyo..\n..oywyoo.\n.oowwwyo.\n.oywwwyo.\n.ooywwoo.\n..ooyyo..\n...ooo...",
         "....y....\n.o..yy...\n...yyy...\n...yyoo..\n..oyyyo..\n.ooywyo..\n.oywwyo..\n.oywwyoo.\n.oywwwyo.\n.oowwyoo.\n..oyyoo..\n...ooo..."]


def flames():
    """Four frames of the torch fire, each as wide as one stretch of wall."""
    frames = []
    for k in range(4):
        p = Pic(160, 14)
        for x, shift in ((34, 0), (118, 2)):
            p.rows(1, FLAME[(k + shift) % 4], dict(y="#ffc93c", o="#f0702a", w="#fff4d9"), x=x)
        frames.append(p.im)
    return strip(frames, down=True)


def night():
    """The sky and hills of the title screen."""
    p = Pic(320, 180)
    bands = ["#0b0f1e", "#10173a", "#17224f", "#223066", "#34407c", "#574a86", "#8a5a86"]
    for y in range(180):
        t = min(y / 150, 0.999) * (len(bands) - 1)
        k, f = int(t), t % 1
        for x in range(320):
            near = f > (0.85, 0.35, 0.6, 0.1)[(x % 2) + 2 * (y % 2)] * 0.9 + 0.05
            p.px(bands[min(k + near, len(bands) - 1)], (x, y))
    x = 7
    for k in range(90):
        x = (x * 73 + 41 * k + 11) % 3203
        p.px(("#fff4d9", "#a9b8dc", "#5f73ab")[k % 3], (x % 320, (x * 7) % 95))
    for y in range(-22, 23):
        for q in range(-22, 23):
            r = q * q + y * y
            if r < 300: p.px("#fff4d9", (186 + q, 34 + y))
            elif r < 420 and (q + y) % 2: p.px("#574a86", (186 + q, 34 + y))
    for a, b, c, d in ((178, 26, 183, 30), (191, 38, 195, 43), (180, 42, 182, 44), (192, 24, 193, 25)):
        p.box("#e0cfa6", a, b, c, d)
    hill = lambda c, base, *peaks: p.poly(c, (0, 180), (0, base), *peaks, (320, base), (320, 180), both=False)
    hill("#2c3566", 140, (30, 126), (70, 138), (110, 122), (160, 140), (210, 128), (260, 140), (300, 124))
    hill("#1f2850", 156, (40, 146), (90, 158), (150, 148), (200, 158), (270, 146))
    return p.im


def castle():
    """The palace on its hill, for the front of the title screen."""
    p = Pic(200, 120)
    wall, lit, edge, roof = "#141b36", "#2a3862", "#0b0f1e", "#7c1530"
    def tower(x, w, top, pointed):
        p.box(edge, x - 1, top, x + w, 120); p.box(wall, x, top + 1, x + w - 1, 120); p.box(lit, x + w - 3, top + 1, x + w - 1, 120)
        if pointed:
            p.poly(edge, (x - 4, top + 1), (x + w // 2, top - w - 6), (x + w + 3, top + 1), both=False)
            p.poly(roof, (x - 2, top), (x + w // 2, top - w - 3), (x + w + 1, top), both=False)
            p.poly("#a82a3f", (x + w // 2 + 1, top), (x + w // 2, top - w - 3), (x + w + 1, top), both=False)
            p.box(edge, x + w // 2, top - w - 14, x + w // 2, top - w - 5); p.box("#ffc93c", x + w // 2 + 1, top - w - 14, x + w // 2 + 6, top - w - 11)
        else:
            for q in range(x - 2, x + w + 2, 5): p.box(edge, q, top - 5, q + 2, top); p.box(wall, q + 1, top - 4, q + 1, top)
    p.box(edge, 10, 76, 190, 120); p.box(wall, 11, 77, 189, 120)
    for q in range(10, 190, 6): p.box(edge, q, 72, q + 3, 77); p.box(wall, q + 1, 73, q + 2, 77)
    tower(22, 18, 58, True); tower(158, 20, 50, True); tower(52, 16, 62, False); tower(130, 16, 60, False); tower(78, 42, 44, False); tower(88, 22, 30, True)
    windows = [(29, 68), (29, 84), (166, 62), (166, 78), (58, 74), (136, 72), (97, 40), (85, 56), (97, 56), (109, 56), (85, 72), (109, 72), (70, 92), (122, 92), (44, 94), (150, 94)]
    for x, y in windows: p.box("#c47f17", x, y, x + 4, y + 7); p.box("#ffc93c", x + 1, y + 1, x + 3, y + 7); p.px("#fff4d9", (x + 2, y + 2))
    p.box(edge, 90, 92, 108, 120); p.box(edge, 92, 89, 106, 92); p.box("#7a4a28", 92, 93, 106, 120); p.box("#53301b", 99, 93, 99, 120); p.px("#ffc93c", (97, 107), (101, 107))
    return p.im


def clouds():
    p = Pic(320, 40)
    for x, y, w in ((10, 22, 60), (120, 10, 44), (200, 26, 76), (286, 8, 26)):
        p.box("#34407c", x, y, x + w, y + 3); p.box("#34407c", x + 6, y - 3, x + w - 10, y); p.box("#46528f", x + 12, y - 5, x + w // 2, y - 3); p.box("#574a86", x + 4, y + 4, x + w - 8, y + 4)
    return p.im


def felt():
    p = Pic(16, 16, "#1c6a49")
    for x, y in ((2, 3), (10, 11)): p.px("#237a55", (x, y), (x + 1, y), (x, y + 1))
    for x, y in ((8, 2), (1, 10), (13, 6)): p.px("#175a3e", (x, y))
    return p.im


def rim():
    """The edge of the table, cut into nine and stretched by the browser."""
    p = Pic(36, 36)
    steps = [(0, 7), (1, 5), (2, 4), (3, 3), (4, 2), (5, 1), (7, 0)]
    def ring(c, k):
        for y in range(36):
            for x in range(36):
                a, b = min(x, 35 - x) - k, min(y, 35 - y) - k
                if a >= 0 and b >= 0 and all(a >= s or b >= t for s, t in steps): p.px(c, (x, y))
    for k, c in enumerate([OUT, "#a8683a", "#8a5230", "#7a4a28", "#6a3d21", "#53301b", "#ffc93c", "#c47f17", OUT]): ring(c, k)
    hole = Image.new("RGBA", (36, 36))
    for y in range(36):
        for x in range(36):
            a, b = min(x, 35 - x) - 9, min(y, 35 - y) - 9
            if a >= 0 and b >= 0: p.im.putpixel((x, y), (0, 0, 0, 0))
    return p.im


def coin():
    """Six frames of a spinning coin."""
    frames = []
    for w in (12, 10, 6, 2, 6, 10):
        p = Pic(12, 12); a = 6 - w // 2; b = a + w - 1
        cut = 2 if w > 6 else 1 if w > 2 else 0
        p.box(OUT, a, 2, b, 9); p.box(OUT, a + cut, 0, b - cut, 11)
        if w > 2:
            p.box("#ffc93c", a + 1, 2, b - 1, 9); p.box("#ffc93c", a + cut, 1, b - cut, 10); p.box("#c47f17", b - 1, 3, b - 1, 9); p.box("#c47f17", a + cut, 10, b - cut, 10); p.box("#fff4d9", a + 1, 2, a + 1, 5)
        else: p.box("#ffc93c", a, 1, b, 10)
        if w > 6: p.box("#c47f17", 5, 3, 6, 8); p.px("#fff4d9", (5, 3))
        frames.append(p.im)
    return strip(frames)


# --- The expansion's palace, at sunset and divided between two sides ---------------------
def recolour(im, colours, left=0, right=None):
    """Swap exact colours, in all of the picture or only between two columns."""
    im, swap = im.copy(), {rgb(a): rgb(b) for a, b in colours.items()}
    for y in range(im.height):
        for x in range(left, right or im.width):
            im.putpixel((x, y), swap.get(im.getpixel((x, y)), im.getpixel((x, y))))
    return im


TO_BLUE = {"#8f1a2c": "#274a9e", "#c8313b": "#4a78d6", "#6b1022": "#18306e", "#7c1530": "#274a9e", "#a82a3f": "#4a78d6"}


def expansion_hall():
    """Two stretches of wall, so that the banners can take turns."""
    wall = recolour(hall(), {
        "#1f2a4c": "#3b2540", "#151d38": "#28172d", "#2a3862": "#50345a", "#22305a": "#3b2148", "#16224a": "#a8405c", "#46588a": "#7d5a86", "#5f73ab": "#a07aa6",
        "#4a3a4e": "#6b3b47", "#33283f": "#4a2836", "#5e4a58": "#824f58", "#c9d3ee": "#ffb877", "#fff4d9": "#ffd98a", "#e0cfa6": "#f5a04c",
    })
    wide = strip([wall, wall])
    return recolour(recolour(wide, TO_BLUE, 0, 30), TO_BLUE, 290)


def expansion_felt():
    return recolour(felt(), {"#1c6a49": "#56306e", "#237a55": "#653b80", "#175a3e": "#48265e"})


def expansion_night():
    bands = dict(zip(("#0b0f1e", "#10173a", "#17224f", "#223066", "#34407c", "#574a86", "#8a5a86"), ("#1b1033", "#341848", "#5c2259", "#8c3059", "#bf4a54", "#e5764a", "#f7ac56")))
    return recolour(night(), {**bands, "#fff4d9": "#ffe3a0", "#e0cfa6": "#f7ac56", "#a9b8dc": "#e5a0a0", "#5f73ab": "#a05a80", "#2c3566": "#5a2450", "#1f2850": "#3a1940"})


def expansion_castle():
    return recolour(recolour(castle(), {"#141b36": "#23132f", "#2a3862": "#55294f"}), TO_BLUE, 0, 100)


def expansion_clouds():
    return recolour(clouds(), {"#34407c": "#8c3059", "#46528f": "#bf4a54", "#574a86": "#e5764a"})


# --- Icons, 12 by 12, in whatever colour the text has ----------------------------------
ICONS = {
    "role-0": "............\n.....##.....\n#....##....#\n##..####..##\n###.####.###\n############\n############\n############\n.##########.\n............\n.##########.\n.##########.",
    "role-1": ".....##.....\n....####....\n....####....\n....####....\n....####....\n....####....\n....####....\n.##########.\n.##########.\n.....##.....\n.....##.....\n....####....",
    "role-2": "....####....\n....#..#....\n....####....\n..########..\n.....##.....\n.....##.....\n#....##....#\n##...##...##\n###..##..###\n.##..##..##.\n..########..\n....####....",
    "role-3": "............\n############\n#.########.#\n##.######.##\n###.####.###\n####.##.####\n#####..#####\n############\n############\n############\n............\n............",
    "role-4": "............\n...######...\n.##.####.##.\n###.####.###\n####.##.####\n.###.##.###.\n..###..###..\n...##..##...\n....####....\n.....##.....\n.....##.....\n............",
    "role-5": "............\n....####....\n..##....##..\n.#...##...#.\n#...####...#\n#..##.###..#\n#..######..#\n#...####...#\n.#...##...#.\n..##....##..\n....####....\n............",
    "role-6": ".##......##.\n####....####\n.##########.\n..########..\n..#..##..#..\n..#..##..#..\n..########..\n..#.####.#..\n..##....##..\n..########..\n...######...\n............",
    "role-7": "..#######...\n.##.#.#.##..\n.##.#.#.###.\n.##.#.#.###.\n.##.#.#.###.\n.#######.##.\n.#.......##.\n.##########.\n..########..\n...######...\n...######...\n...######...",
    "role-8": "....####....\n...######...\n...######...\n....####....\n....####....\n...######...\n.##########.\n.##########.\n.##########.\n............\n############\n############",
    "role-9": ".....######.\n.....#.##.#.\n.....######.\n.....##..##.\n.######..##.\n.#.##.#####.\n.######.##..\n.##..##.....\n.##..##.....\n.######.....\n.#.##.#.....\n.######.....",
    "loyalist": "#.##.##.##.#\n############\n.##########.\n..########..\n..########..\n..###..###..\n..###..###..\n..########..\n..########..\n..###..###..\n.####..####.\n############",
    "reformist": "##..........\n#####.......\n##########..\n###########.\n############\n############\n###########.\n##..########\n##.....####.\n##..........\n##..........\n##..........",
    "chest": "............\n..########..\n.##########.\n.##########.\n############\n............\n#####..#####\n#####..#####\n############\n############\n############\n............",
    "coin": "...######...\n.##########.\n.####..####.\n#####..#####\n#####..#####\n#####..#####\n#####..#####\n#####..#####\n#####..#####\n.####..####.\n.##########.\n...######...",
    "hand": "....##......\n..####.##...\n..######.##.\n..######.##.\n..#########.\n#.#########.\n##.########.\n###########.\n.##########.\n..#########.\n...#######..\n....#####...",
    "shield": "############\n############\n#####..#####\n#####..#####\n##........##\n##........##\n#####..#####\n#####..#####\n.####..####.\n..########..\n...######...\n.....##.....",
    "cards": "..#######...\n..#######...\n..#..........\n..#.########\n..#.########\n..#.########\n....########\n....########\n....########\n....########\n....########\n............",
    "cross": "##........##\n###......###\n.###....###.\n..###..###..\n...######...\n....####....\n....####....\n...######...\n..###..###..\n.###....###.\n###......###\n##........##",
    "bulb": "...######...\n..########..\n.####..####.\n.###....###.\n.####..####.\n.####..####.\n..########..\n...######...\n...######...\n............\n...######...\n....####....",
    "swords": "##........##\n###......###\n.###....###.\n..###..###..\n...######...\n....####....\n#...####...#\n##.######.##\n.####..####.\n..##....##..\n.####..####.\n##........##",
    "skull": "..########..\n.##########.\n############\n##..####..##\n#....##....#\n##..####..##\n#####..#####\n.##########.\n..########..\n..#.#..#.#..\n..#.#..#.#..\n............",
    "sound": "............\n.....#...#..\n....##....#.\n..####..#.#.\n######...#.#\n######...#.#\n######...#.#\n######...#.#\n..####..#.#.\n....##....#.\n.....#...#..\n............",
    "mute": "............\n.....#......\n....##......\n..####.#..#.\n######..##..\n######..##..\n######.#..#.\n######......\n..####......\n....##......\n.....#......\n............",
    "arrow": "............\n............\n############\n############\n.##########.\n..########..\n...######...\n....####....\n.....##.....\n............\n............\n............",
}


def icons():
    """Every icon as squares in one SVG file."""
    out = ['<svg xmlns="http://www.w3.org/2000/svg">']
    for name, art in ICONS.items():
        path = ""
        for y, line in enumerate(art.split("\n")):
            x = 0
            while x < len(line):
                run = len(line[x:]) - len(line[x:].lstrip("#"))
                if run: path += f"M{x} {y}h{run}v1h-{run}z"
                x += run or 1
        out.append(f'<symbol id="{name}" viewBox="0 0 12 12"><path shape-rendering="crispEdges" d="{path}"/></symbol>')
    return "\n".join(out + ["</svg>\n"])


if __name__ == "__main__":
    ART.mkdir(exist_ok=True)
    for draw in (duke, assassin, captain, ambassador, contessa, inquisitor, jester, socialist, bureaucrat, speculator, back, hall, flames, night, castle, clouds, felt, rim, coin,
                 expansion_hall, expansion_felt, expansion_night, expansion_castle, expansion_clouds):
        draw().save(ART / f"{draw.__name__}.png", optimize=True)
    strip([strip([courtier(look, face) for face in FACES]) for look in COURTIERS], down=True).save(ART / "courtiers.png", optimize=True)
    (ART / "icons.svg").write_text(icons())
