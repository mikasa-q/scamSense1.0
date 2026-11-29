"""Common painted layers for the campus story CGs. Coordinates are on a 768 × 352 pixel grid."""

from math import ceil, cos, exp, hypot, pi, sin
from random import Random

from PIL import Image, ImageColor, ImageDraw

W, H = 768, 352


def mix(a, b, t):
    return tuple(round(v + (w - v) * t) for v, w in zip(a, b))


def curve(start, *segments):
    pts = [start]
    x, y = start
    for a, b, c, d, u, v in segments:
        n = max(4, ceil((hypot(a - x, b - y) + hypot(c - a, d - b) + hypot(u - c, v - d)) / 3))
        for k in range(1, n + 1):
            t = k / n
            s = 1 - t
            pts.append(
                (
                    round(s**3 * x + 3 * s * s * t * a + 3 * s * t * t * c + t**3 * u),
                    round(s**3 * y + 3 * s * s * t * b + 3 * s * t * t * d + t**3 * v),
                )
            )
        x, y = u, v
    return pts


class Painting:
    def __init__(self):
        self.im = Image.new("RGB", (W, H))
        self.d = ImageDraw.Draw(self.im)
        self.r = Random(1948)

    def shape(self, pts, color):
        self.d.polygon(pts, fill=color)

    def line(self, pts, color, w=1):
        self.d.line(pts, fill=color, width=w)

    def box(self, x, y, w, h, color):
        self.d.rectangle((x, y, x + w - 1, y + h - 1), fill=color)

    def oval(self, x, y, w, h, color):
        self.d.ellipse((x, y, x + w - 1, y + h - 1), fill=color)

    def light_volume(self, pts, colors, field):
        mask = Image.new("1", self.im.size)
        ImageDraw.Draw(mask).polygon(pts, fill=1)
        x0, y0, x1, y1 = mask.getbbox()
        area = mask.load()
        px = self.im.load()
        keys = [ImageColor.getrgb(c) for c in colors]
        palette = [mix(a, b, k / 5) for a, b in zip(keys, keys[1:]) for k in range(5)] + keys[-1:]
        grain = (
            (0, 0.50, 0.12, 0.62),
            (0.75, 0.25, 0.88, 0.38),
            (0.19, 0.69, 0.06, 0.56),
            (0.94, 0.44, 0.81, 0.31),
        )
        for y in range(y0, y1):
            for x in range(x0, x1):
                if area[x, y]:
                    v = field(x, y) * (len(palette) - 1) + (grain[y % 4][x % 4] - 0.5) * 0.70
                    px[x, y] = palette[min(len(palette) - 1, max(0, round(v)))]


def sky(p):
    stops = [
        (0, "#646d9c"),
        (42, "#a785af"),
        (86, "#e79aa1"),
        (123, "#fabb8c"),
        (159, "#ffe2a4"),
        (215, "#c3a6ad"),
    ]
    stops = [(y, ImageColor.getrgb(c)) for y, c in stops]
    gold = (255, 214, 144)
    px = p.im.load()
    for (a, c), (b, e) in zip(stops, stops[1:]):
        for y in range(a, b + 1):
            base = mix(c, e, (y - a) / (b - a))
            for x in range(W):
                glow = 0.86 * exp(-(((x - 306) / 151) ** 2) - ((y - 107) / 68) ** 2)
                px[x, y] = mix(base, gold, glow)
    for rad in range(42, 24, -1):
        p.oval(
            306 - rad,
            110 - rad,
            2 * rad + 1,
            2 * rad + 1,
            mix(gold, (255, 234, 170), ((42 - rad) / 17) ** 1.65),
        )
    p.oval(282, 86, 49, 49, "#fff2c7")

    def cloud(x, y, w, h, colors):
        bumps = [
            (p.r.uniform(0.06, 0.94), p.r.uniform(0.07, 0.22), p.r.uniform(0.2, 0.95))
            for _ in range(max(7, w // 15))
        ]
        top = []
        bottom = []
        for i in range(0, w + 1, 2):
            t = i / w
            edge = max(0, sin(t * pi)) ** 0.6
            v = max(
                (amp * max(0, 1 - ((t - pos) / radius) ** 2) ** 0.65 for pos, radius, amp in bumps), default=0
            )
            top.append((x + i, y - int(h * edge * (0.26 + v * 0.72))))
            bottom.append((x + i, y + int(h * edge * (0.1 + 0.12 * sin(14 * t)))))
        p.shape(top + bottom[::-1], colors[0])
        rim = [
            (a, b - 1 - max(0, round(h * 0.17 * sin(pi * i / (len(bottom) - 1)))))
            for i, (a, b) in enumerate(bottom)
        ]
        p.shape(rim + bottom[::-1], colors[1])
        p.line(bottom[w // 12 : len(bottom) * 4 // 5], colors[2])
        for _ in range(max(2, w // 20)):
            i = p.r.randint(w // 10, w * 9 // 10)
            yy = y + p.r.randint(3, 6)
            p.box(x + i, yy, p.r.randint(4, 18), 1, colors[1])

    cloud(-66, 52, 240, 34, ("#867c9e", "#c18ca6", "#eaa5a6"))
    cloud(82, 61, 120, 14, ("#ae87a5", "#e7a1a1", "#f7b698"))
    cloud(351, 26, 223, 32, ("#797797", "#b887a1", "#d49aa9"))
    cloud(509, 45, 295, 42, ("#847c9e", "#bc8ca7", "#e6a6ac"))
    cloud(142, 83, 107, 12, ("#db9da8", "#f8b49f", "#ffd098"))
    cloud(297, 58, 71, 7, ("#d299a9", "#edad9c", "#f9c1a2"))
    cloud(402, 89, 169, 19, ("#c396ab", "#efada4", "#ffd09c"))
    cloud(246, 120, 82, 7, ("#efb49e", "#ffd294", "#ffe2a2"))
    cloud(27, 91, 134, 17, ("#ce8c9e", "#efa398", "#ffd29e"))
    cloud(34, 96, 83, 6, ("#eaa19e", "#f5b19b", "#ffd3a4"))
    for x, y, w, col in [
        (61, 51, 69, "#dda6ac"),
        (35, 55, 34, "#dba1a8"),
        (125, 57, 29, "#ecacac"),
        (89, 93, 38, "#ffd3a3"),
        (475, 29, 45, "#e3a7b1"),
        (578, 46, 55, "#e5a6ad"),
        (246, 119, 30, "#ffd4a1"),
        (311, 119, 39, "#ffd8a7"),
    ]:
        p.line([(x, y), (x + w // 4, y - 1), (x + w // 2, y - 1), (x + w * 3 // 5, y - 2), (x + w, y - 2)], col)
    p.line([(286, 114), (299, 114), (301, 113), (326, 113)], "#ffe5b2", 2)
    for x, y, s in [(216, 51, 4), (229, 48, 3), (237, 54, 2), (252, 49, 2), (345, 77, 3), (355, 74, 2)]:
        p.line([(x - s, y - 1), (x - 2, y - 1), (x, y + 1), (x + 2, y - 1), (x + s, y - 2)], "#756780")
    for y, amp, co in [(143, 14, "#bc9aa8"), (151, 11, "#a08ba0"), (162, 7, "#8a8398")]:
        ridge = [
            (x, round(y + amp * (sin(x / 80) + 0.39 * sin(x / 23) + 0.16 * cos(x / 10))))
            for x in range(-2, W + 8, 4)
        ]
        p.shape(ridge + [(W, 221), (0, 221)], co)
    for x in range(-8, W, 12):
        y = p.r.randint(144, 162)
        p.box(x, y, p.r.randint(8, 22), 36, "#ae91a0")
        p.box(x + 3, y - 2, 5, 3, "#ae91a0")
        if x % 3 == 0:
            p.box(x + 2, y + 4, 2, 1, "#dfb1a4")


def cloud_tree(p, x, y, r, colors):
    for _ in range(max(9, round(r * 1.8))):
        a = p.r.uniform(0, 2 * pi)
        q = p.r.random() ** 0.66
        xx = round(x + cos(a) * q * r)
        yy = round(y + sin(a) * q * r * 0.66)
        w = p.r.randint(max(3, r // 4), max(4, r // 2 + 2))
        p.oval(xx - w // 2, yy - w // 3, w, max(3, w * 2 // 3), colors[0])
    for _ in range(round(r * 2.6)):
        a = p.r.uniform(0, 2 * pi)
        q = p.r.random() ** 0.62
        lx = cos(a) * q
        ly = sin(a) * q
        xx = round(x + lx * r)
        yy = round(y + ly * r * 0.66)
        w = p.r.randint(3, max(4, r // 3 + 2))
        h = max(2, w // 2)
        lit = -lx * 0.60 - ly * 0.76 + p.r.uniform(-0.31, 0.31)
        k = 2 if lit > 0.3 else (1 if lit > -0.45 else 0)
        p.shape(
            [
                (xx, yy),
                (xx + 2, yy - h // 2),
                (xx + w - 2, yy - h // 2 - 1),
                (xx + w, yy),
                (xx + w - 3, yy + h // 2),
                (xx + 1, yy + h // 2 + 1),
            ],
            colors[k],
        )
        if lit > 0.58 and w > 3:
            p.line([(xx, yy - 1), (xx + 2, yy - h // 2 - 1), (xx + w - 3, yy - h // 2 - 1)], colors[3])


def wing(p, x, y, w, h, n):
    p.box(x, y, w, h, "#bd837f")
    p.box(x + 2, y + 2, w - 4, h - 2, "#d49a87")
    p.shape([(x + w, y), (x + w + 15, y - 4), (x + w + 15, y + h - 5), (x + w, y + h)], "#947585")
    p.shape([(x - 4, y), (x + 4, y - 7), (x + w + 9, y - 11), (x + w + 17, y - 5), (x + w, y + 1)], "#827589")
    p.line([(x - 3, y + 1), (x + w, y + 1), (x + w + 17, y - 4)], "#ecc197", 2)
    for row in range(2):
        wy = y + 9 + row * 16
        p.box(x, wy + 10, w, 2, "#b68480")
        p.box(x, wy + 10, w, 1, "#efb799")
        for i in range(n):
            wx = x + 6 + round(i * (w - 14) / max(1, n - 1))
            lit = p.r.choice(("#efb685", "#e9c79f", "#a8a1ac", "#dba38b"))
            p.box(wx - 1, wy - 2, 7, 1, "#f0bd9f")
            p.box(wx, wy - 1, 6, 9, "#866c7d")
            p.box(wx + 1, wy, 4, 6, lit)
            p.box(wx + 3, wy, 1, 7, "#aa8888")
            p.box(wx + 1, wy + 3, 4, 1, "#b49391")
            p.box(wx - 1, wy + 8, 8, 1, "#f1bc99")
    for i in range(3, w - 2, 14):
        p.box(x + i, y + 3, 1, h - 3, "#e5b092")
    for i in (3, 9):
        p.line([(x + w + i, y + 7 - i // 3), (x + w + i, y + 20 - i // 3)], "#b6989a", 2)


def campus(p):
    for x in range(-8, W, 15):
        cloud_tree(p, x, 176 + p.r.randint(-6, 6), 13, ("#898493", "#9a919a", "#b19ca0", "#ccb0a4"))
    wing(p, 12, 158, 104, 42, 8)
    wing(p, 111, 149, 115, 48, 9)
    wing(p, 227, 157, 125, 44, 9)
    wing(p, 378, 147, 122, 47, 10)
    wing(p, 570, 156, 135, 42, 10)
    x = 186
    p.box(x - 13, 105, 26, 72, "#d99a83")
    p.box(x - 13, 106, 3, 66, "#f0be94")
    p.box(x + 9, 106, 5, 67, "#b07c7c")
    p.shape([(x + 14, 106), (x + 24, 100), (x + 24, 167), (x + 14, 173)], "#9c7784")
    for row in range(110, 168, 5):
        for x0 in range(x - 11 + (row % 2) * 3, x + 9, 7):
            p.box(x0, row, p.r.randint(2, 4), 1, "#ce8a7d")
    p.box(x - 16, 104, 32, 3, "#f2c099")
    p.box(x - 16, 108, 32, 1, "#b77f7e")
    p.box(x - 14, 132, 28, 2, "#f3c29a")
    p.shape(
        [
            (x - 18, 105),
            (x - 12, 98),
            (x - 8, 96),
            (x - 4, 85),
            (x, 77),
            (x + 5, 86),
            (x + 7, 95),
            (x + 16, 103),
        ],
        "#665c79",
    )
    p.shape([(x - 15, 103), (x - 8, 96), (x, 79), (x + 1, 91), (x - 2, 102)], "#a68c96")
    p.line([(x - 17, 104), (x - 8, 102), (x + 14, 103), (x + 23, 99)], "#e2a594", 2)
    p.line([(x, 80), (x, 69)], "#70657f")
    p.oval(x - 1, 67, 3, 3, "#efd8aa")
    p.oval(x - 10, 111, 20, 20, "#98767c")
    p.oval(x - 9, 111, 18, 18, "#f9ce99")
    p.oval(x - 7, 113, 14, 14, "#796b80")
    p.oval(x - 6, 114, 12, 12, "#ffe4ae")
    p.line([(x - 2, 116), (x, 120), (x + 4, 118)], "#6b6076")
    p.oval(x - 1, 119, 2, 2, "#705b69")
    p.oval(x + 15, 112, 8, 14, "#825f73")
    p.oval(x + 16, 112, 6, 12, "#e7ba91")
    p.line([(x + 18, 115), (x + 18, 118), (x + 20, 116)], "#7e6b7a")
    for k in (-7, 0, 7):
        p.oval(x + k - 2, 136, 5, 6, "#edb992")
        p.box(x + k - 2, 139, 5, 10, "#edb992")
        p.box(x + k - 1, 138, 3, 10, "#927481")
        p.box(x + k, 139, 1, 8, "#ddb19a")
    for yy in (128, 131, 150):
        p.line([(x - 14, yy), (x + 13, yy), (x + 24, yy - 4)], "#e4b196")
    p.shape([(155, 158), (187, 140), (217, 158)], "#9e7b85")
    p.shape([(156, 156), (187, 142), (216, 156)], "#f1bd94")
    p.shape([(164, 155), (187, 145), (208, 155)], "#c88e80")
    p.box(156, 158, 60, 4, "#efbc94")
    p.box(164, 162, 45, 31, "#a67c7f")
    for xc in (160, 171, 184, 198, 210):
        p.box(xc, 161, 4, 30, "#e9b79a")
        p.box(xc + 3, 163, 1, 26, "#c58f85")
        p.box(xc - 1, 160, 6, 2, "#ffe0a6")
    for k in range(3):
        p.box(155 - k * 2, 191 + k * 2, 64 + k * 4, 2, ("#e3ae92", "#b88c8e", "#d7a590")[k])
    p.box(0, 203, W, 46, "#9a8b9c")
    for y in range(204, 250):
        t = (y - 204) / 46
        p.line([(0, y), (W, y)], mix((156, 139, 155), (106, 111, 138), round(t * 8) / 8))
        for k in range(14):
            xx = round(p.r.gauss(301, 14 + (y - 200) * 0.86))
            p.box(xx, y, p.r.randint(2, 18), 1, p.r.choice(("#f7c69b", "#dab1a2", "#ffdda6", "#c5a3aa")))
    for _ in range(240):
        p.box(
            p.r.randrange(W),
            p.r.randint(205, 246),
            p.r.randint(2, 12),
            1,
            p.r.choice(("#b6a1ab", "#898497", "#a08fa0")),
        )
    p.line([(0, 202), (319, 202), (370, 199), (W, 197)], "#e6b69b", 3)
    for x in range(-6, W, 16):
        cy = 194 + p.r.randint(-3, 3)
        rad = p.r.randint(10, 16)
        p.line([(x, cy - 2), (x + 1, cy + 12)], "#8b7881", 2)
        p.oval(x - rad, cy - rad // 2, 2 * rad, rad, "#9b7781")
        cloud_tree(p, x, cy, rad, ("#966e79", "#b07c78", "#cf926e", "#ecaf7d"))
    bridge = curve((-12, 229), (40, 216, 77, 213, 110, 211), (138, 209, 163, 206, 183, 203))
    p.line(bridge, "#756678", 6)
    p.line([(a, b - 2) for a, b in bridge], "#efb899", 2)
    p.line([(a, b - 6) for a, b in bridge], "#9e7f87")
    for i in range(3, len(bridge), 4):
        a, b = bridge[i]
        p.line([(a, b - 1), (a, b - 6)], "#937582")
        p.box(a - 1, b - 7, 3, 1, "#e9b494")
    for a, b in [(22, 222), (71, 214), (117, 210), (158, 206)]:
        p.box(a, b + 1, 3, 8, "#887386")
    p.shape([(0, 236), (62, 227), (143, 222), (196, 222), (121, 231), (64, 239), (0, 244)], "#bfa5a4")
    for x, y, s in [(47, 219, 1), (94, 214, 0), (126, 211, 0), (273, 202, 0), (339, 201, 0)]:
        p.line([(x, y), (x, y - 11 - s * 4)], "#7a6c7c", 1 + s)
        p.box(x - 2, y - 14 - s * 4, 5, 4, "#977b82")
        p.box(x - 1, y - 13 - s * 4, 3, 2, "#ffe0a3")
    for x, y in [(79, 216), (85, 215), (145, 207)]:
        p.oval(x, y - 7, 2, 2, "#635b72")
        p.line([(x, y - 5), (x + 1, y - 3), (x - 1, y)], "#6a6179")
        p.line([(x + 1, y - 3), (x + 2, y)], "#6a6179")
    for x, y, r in [(-5, 188, 35), (39, 194, 18), (390, 188, 20), (711, 179, 26)]:
        p.line([(x - 2, y + 48), (x + 2, y + 16), (x - 2, y)], "#766778", 3)
        cloud_tree(p, x, y, r, ("#645f76", "#866d7c", "#a58181", "#e7a581"))


def foreground(p):
    p.box(0, 247, W, 16, "#645665")
    p.box(0, 246, W, 3, "#f4c596")
    p.box(0, 250, W, 3, "#ac8680")
    p.box(0, 254, W, 3, "#7f6b73")
    for x, w in [(10, 12), (367, 7), (739, 17)]:
        p.box(x, 0, w, 246, "#66576c")
        p.box(x + w - 3, 0, 3, 247, "#bc958e")
        p.box(x + w - 1, 0, 1, 247, "#f1bd96")
    p.shape([(0, 0), (15, 0), (14, 170), (11, 251), (0, 257)], "#4b4258")
    p.line([(1, 6), (10, 6), (10, 243)], "#796578", 2)
    p.shape([(730, 0), (768, 0), (768, 261), (754, 259), (747, 212), (749, 151), (738, 76)], "#514661")
    p.shape([(734, 0), (748, 0), (757, 149), (752, 164), (752, 209), (746, 168), (742, 91)], "#8d6c81")
    p.shape([(748, 0), (756, 0), (763, 110), (758, 160), (755, 130)], "#6c5770")
    p.line([(731, 0), (739, 75), (748, 145)], "#d19993", 2)
    for i in range(4):
        p.line([(748, 148 + i), (766, 146 + i)], ("#e8bb88", "#8b7172", "#a18479", "#796273")[i])
    p.line(curve((763, 149), (772, 159, 751, 167, 754, 177)), "#c1a285")
    p.line([(754, 177), (753, 183)], "#b0907b", 3)
    for y in range(261, H):
        t = (y - 261) / (H - 261)
        p.line([(0, y), (W, y)], mix((208, 150, 114), (137, 94, 96), round(t * 10) / 10))
    p.shape([(73, 261), (157, 261), (298, 352), (164, 352)], "#e6ac7c")
    p.shape([(170, 261), (187, 261), (334, 352), (305, 352)], "#eab481")
    p.shape([(318, 261), (387, 261), (495, 352), (398, 352)], "#bb8980")
    p.shape([(0, 263), (12, 261), (126, 352), (95, 352)], "#936e79")
    for y in (283, 312, 346):
        p.line([(0, y + 7), (W, y - 7)], "#906a72")
        p.line([(0, y + 8), (W, y - 6)], "#d09a7d")
    for _ in range(210):
        x = p.r.randrange(W)
        y = p.r.randrange(263, H)
        l = p.r.randint(2, 23)
        base = p.im.getpixel((x, y))
        p.line(
            [(x, y), (x + l // 2, y), (x + l, y - p.r.randint(0, 1))],
            mix(base, p.r.choice(((105, 74, 88), (243, 189, 136))), 0.26),
        )
    p.line(curve((8, -8), (49, 12, 95, 12, 138, 36)), "#695871", 3)
    for a, b, l, drop in [
        (22, 0, 27, 28),
        (44, 6, 18, 21),
        (61, 12, 27, 17),
        (74, 12, 27, -7),
        (90, 17, 21, 21),
        (106, 22, 27, 11),
        (122, 28, 24, 8),
    ]:
        p.line(curve((a, b), (a + l * 0.4, b + 1, a + l * 0.7, b + drop - 5, a + l, b + drop)), "#846b76", 2)
        for i in range(2, 7):
            t = i / 8
            xx = round(a + l * t)
            yy = round(b + drop * t)
            s = i % 2 * 2 - 1
            dx = p.r.randint(3, 7)
            dy = p.r.randint(7, 12)
            p.line([(xx, yy), (xx + s * dx, yy + dy // 2)], "#9b7876")
            lx = xx + s * dx
            ly = yy + dy // 2
            hw = p.r.randint(3, 6)
            lean = s * 2
            fan = [
                (lx, ly),
                (lx - hw + lean, ly + dy - 3),
                (lx - hw + lean, ly + dy),
                (lx + lean - 1, ly + dy + 1),
                (lx + lean + 1, ly + dy - 1),
                (lx + lean + 2, ly + dy + 1),
                (lx + hw + lean, ly + dy - 1),
                (lx + hw + lean, ly + dy - 4),
            ]
            p.shape(fan, p.r.choice(("#8c747a", "#a37e78", "#ba8e77", "#cc997b")))
            p.line([(lx, ly + 1), (lx + lean + hw - 1, ly + dy - 2)], "#e0ab85")
    for xx, yy in [
        (81, 74),
        (138, 62),
        (242, 208),
        (259, 216),
        (314, 242),
        (334, 177),
        (350, 198),
        (379, 225),
        (534, 78),
        (616, 95),
    ]:
        p.box(xx, yy, 2, 1, "#f3d6b1")


def lamp(p):
    p.oval(249, 272, 88, 10, "#ac8078")
    p.oval(262, 266, 64, 12, "#635664")
    p.oval(262, 265, 62, 9, "#998078")
    p.oval(269, 265, 47, 6, "#c8a187")
    p.oval(275, 262, 34, 7, "#827478")
    p.box(288, 195, 7, 70, "#635b66")
    p.box(290, 198, 3, 64, "#ca9e79")
    p.box(291, 200, 1, 59, "#f2c38a")
    p.box(285, 259, 12, 3, "#796877")
    p.line(curve((291, 217), (310, 212, 318, 201, 317, 183)), "#625765", 4)
    p.line(curve((291, 215), (311, 210, 315, 201, 316, 183)), "#c6a186")
    p.shape(
        curve(
            (254, 186),
            (254, 176, 259, 165, 269, 162),
            (280, 159, 303, 159, 314, 161),
            (322, 162, 329, 176, 329, 183),
            (309, 190, 278, 194, 254, 190),
        ),
        "#3e4d57",
    )
    p.shape(
        curve(
            (257, 184),
            (258, 174, 262, 168, 272, 165),
            (286, 162, 303, 161, 313, 164),
            (319, 166, 323, 173, 325, 180),
            (305, 184, 276, 190, 257, 187),
        ),
        "#58847e",
    )
    p.shape(
        curve(
            (261, 178),
            (263, 170, 267, 166, 276, 165),
            (287, 163, 303, 163, 311, 165),
            (296, 166, 285, 168, 277, 170),
            (269, 172, 265, 176, 261, 178),
        ),
        "#92aaa0",
    )
    p.line(curve((256, 189), (274, 191, 311, 184, 328, 182)), "#ffdb98", 3)
    p.line(curve((257, 190), (281, 192, 310, 187, 326, 184)), "#fff0b9")
    p.line([(323, 186), (323, 203)], "#9d827d")
    p.oval(321, 202, 4, 5, "#d9aa7a")


def book_spread(p):
    p.shape(
        [(314, 283), (392, 267), (417, 270), (505, 258), (557, 308), (448, 329), (429, 325), (346, 330)],
        "#8c6c70",
    )
    p.shape(
        [(306, 276), (393, 263), (416, 267), (501, 256), (550, 304), (440, 324), (427, 320), (340, 326)],
        "#3f515c",
    )
    p.shape(
        [(310, 274), (393, 262), (416, 266), (501, 254), (545, 301), (440, 322), (427, 318), (341, 323)],
        "#c6a486",
    )
    p.line([(340, 321), (425, 315), (439, 319), (544, 299)], "#f7daaa", 2)
    p.shape(
        curve(
            (308, 272),
            (342, 268, 382, 252, 411, 263),
            (419, 274, 429, 298, 436, 316),
            (407, 305, 378, 317, 341, 319),
        ),
        "#ecd3a6",
    )
    p.shape(
        curve(
            (411, 263),
            (440, 253, 468, 252, 496, 251),
            (511, 267, 531, 286, 543, 299),
            (506, 301, 471, 308, 436, 316),
        ),
        "#fff0c3",
    )
    p.line(curve((411, 263), (420, 281, 427, 298, 436, 316)), "#bda38a", 2)
    p.line(curve((413, 264), (426, 281, 428, 299, 438, 314)), "#f8e2b7")
    for i in range(6):
        for x, n in ((331, p.r.randint(33, 55)), (434, p.r.randint(28, 57))):
            xx = x + i * 3
            yy = 276 + i * 5 - (8 if x > 400 else 0)
            p.line(curve((xx, yy), (xx + n * 0.3, yy - 3, xx + n * 0.7, yy - 7, xx + n, yy - 7)), "#c4b69e")
    p.shape([(441, 313), (447, 312), (459, 329), (454, 328), (451, 332)], "#3b7a7b")
    p.line([(444, 314), (454, 327)], "#77a89c")
    p.shape([(487, 255), (495, 253), (503, 260), (494, 262)], "#e0a179")


def desk_items(p):
    def book(x, y, w, h, color, light):
        p.shape(
            [
                (x, y + 2),
                (x + w - 12, y - 5),
                (x + w + 8, y + 3),
                (x + w + 8, y + h + 4),
                (x + 20, y + h + 14),
                (x, y + h + 4),
            ],
            "#5d5260",
        )
        p.shape([(x, y + 1), (x + w - 12, y - 6), (x + w + 8, y + 2), (x + 20, y + 11)], color)
        p.shape([(x + 20, y + 12), (x + w + 7, y + 3), (x + w + 6, y + h + 1), (x + 20, y + h + 11)], "#ddbd98")
        p.line([(x + 22, y + h + 7), (x + w + 5, y + h - 2)], "#af9186")
        p.shape([(x, y + 1), (x + 20, y + 11), (x + 20, y + h + 12), (x, y + h + 3)], light)
        p.line([(x + 21, y + 11), (x + w + 7, y + 2)], light, 2)
        p.line([(x + 2, y + 2), (x + w - 13, y - 5)], light)
        p.line([(x + 5, y + 6), (x + 13, y + 10)], "#e2be91", 2)

    p.oval(-12, 319, 183, 18, "#98747a")
    book(-16, 306, 142, 10, "#64657c", "#8e7e89")
    book(-8, 295, 134, 8, "#a46e68", "#be8a72")
    book(-11, 286, 124, 6, "#537a78", "#81a292")
    p.shape([(26, 290), (79, 285), (92, 290), (40, 296)], "#72948a")
    p.line([(38, 291), (69, 288)], "#b2b399")
    p.oval(133, 304, 49, 9, "#ad837d")
    p.oval(166, 281, 19, 18, "#625f69")
    p.oval(169, 284, 12, 11, "#c0927b")
    p.oval(172, 285, 8, 8, "#d5a27d")
    p.shape(
        curve(
            (137, 279),
            (137, 274, 169, 274, 171, 280),
            (172, 298, 168, 307, 156, 308),
            (143, 309, 138, 304, 137, 279),
        ),
        "#466a72",
    )
    p.shape(
        curve(
            (138, 282),
            (142, 286, 159, 287, 166, 283),
            (168, 301, 162, 305, 153, 305),
            (143, 304, 140, 301, 138, 282),
        ),
        "#70928a",
    )
    p.line([(142, 286), (143, 295), (145, 298)], "#b6bba2", 2)
    p.oval(136, 274, 36, 12, "#d9c6a2")
    p.oval(139, 276, 29, 8, "#654f5b")
    p.oval(141, 279, 25, 4, "#966f68")
    p.line([(146, 281), (154, 280)], "#d0a282")
    p.line(curve((150, 271), (151, 264, 143, 262, 149, 253)), "#e5c5ab")
    p.line(curve((157, 268), (162, 261, 153, 260, 158, 253)), "#d8b8a6")
    p.line([(653, 320), (701, 305)], "#7c626c", 4)
    p.line([(652, 317), (700, 303)], "#577979", 4)
    p.line([(653, 316), (695, 303)], "#a3b1a0")
    p.line([(699, 303), (705, 301)], "#eac79b", 2)
    p.box(704, 301, 2, 1, "#584c5b")
