"""Render the story's campus stills and marking illustration with Pillow."""

from functools import cache
from math import cos, sin
from pathlib import Path
from random import Random

from PIL import Image, ImageColor, ImageDraw, ImageOps

from campus_backdrop import H, W, Painting, book_spread, campus, curve, desk_items, foreground, lamp, mix, sky
from draw_grader import reader
from story_cast import contact_sprite

OUT = Path(__file__).resolve().parents[1] / "public" / "story-art"
STORY_HEIGHT = 280
N = Image.Resampling.NEAREST


def canvas(seed=46):
    p = Painting()
    p.r = Random(seed)
    return p


def wash(p, polygon, rgba):
    layer = Image.new("RGBA", p.im.size)
    ImageDraw.Draw(layer).polygon(polygon, fill=rgba)
    p.im.paste(layer, mask=layer.getchannel("A"))


def shade(p, y0, y1, color1, color2):
    a, b = map(ImageColor.getrgb, (color1, color2))
    for y in range(y0, y1 + 1):
        p.line([(0, y), (W, y)], mix(a, b, (y - y0) / max(1, y1 - y0)))


@cache
def panorama(phase):
    p = canvas()
    sky(p)
    campus(p)
    view = p.im.crop((0, 0, W, 248))
    if phase == "sunset":
        return view
    if phase in ("day", "afternoon"):
        air = Image.new("RGB", view.size)
        d = ImageDraw.Draw(air)
        for y in range(248):
            d.line([(0, y), (W, y)], fill=mix((100, 165, 195), (255, 204, 152), min(y, 172) / 172))
        lit = Image.blend(view, air, 0.26)
        if phase == "afternoon":
            return lit
        # At midday the sun is out of frame. The high sky still carries the warm campus palette.
        day = canvas(94)
        shade(day, 0, 176, "#86a9c1", "#ffdfa9")
        for x, y, w in [(10, 47, 155), (163, 32, 105), (318, 63, 117), (475, 24, 193), (626, 66, 145)]:
            day.shape(
                curve(
                    (x, y),
                    (x + w * 0.10, y - 2, x + w * 0.25, y - 5, x + w * 0.34, y - 5),
                    (x + w * 0.43, y - 15, x + w * 0.60, y - 10, x + w * 0.68, y - 6),
                    (x + w * 0.82, y - 4, x + w * 0.92, y - 2, x + w, y),
                ),
                "#f3d9c5",
            )
            day.line([(x + 8, y + 1), (x + w // 2, y - 1), (x + w - 3, y)], "#fce8cb")
        edge = [
            (0, 144),
            (46, 145),
            (84, 139),
            (145, 130),
            (167, 137),
            (168, 105),
            (180, 93),
            (185, 79),
            (186, 68),
            (187, 80),
            (195, 94),
            (210, 104),
            (210, 137),
        ]
        edge += [
            (x, round(143 + 12 * (sin(x / 80) + 0.39 * sin(x / 23) + 0.16 * sin(x / 10))))
            for x in range(212, W + 5, 4)
        ]
        mask = Image.new("L", view.size)
        ImageDraw.Draw(mask).polygon([(0, 0), (W, 0)] + edge[::-1], fill=255)
        lit.paste(day.im.crop((0, 0, W, 248)), mask=mask)
        return lit
    if phase == "dawn":
        return Image.blend(view, ImageOps.colorize(ImageOps.grayscale(view), "#526077", "#ffeabe"), 0.53)
    # A fresh night sky replaces the sun; the clock tower keeps its lit windows.
    dusk = ImageOps.colorize(ImageOps.grayscale(view), "#192941", "#8b83a4")
    p.im = dusk.copy()
    p.d = ImageDraw.Draw(p.im)
    night = canvas()
    shade(night, 0, 175, "#202c54", "#b08ba7")
    for _ in range(90):
        x, y = p.r.randrange(W), p.r.randrange(119)
        night.box(x, y, 1, 1, p.r.choice(("#dae0e3", "#b1b5d1", "#9597b7")))
    night.oval(328, 28, 19, 19, "#f4dbb6")
    night.oval(334, 24, 17, 19, "#434262")
    for x, y, w in [(16, 68, 122), (204, 90, 66), (456, 46, 163), (503, 85, 73)]:
        night.shape(
            curve(
                (x, y),
                (x + w * 0.3, y - 6, x + w * 0.31, y - 12, x + w * 0.51, y - 6),
                (x + w * 0.72, y - 8, x + w * 0.83, y - 2, x + w, y + 1),
            ),
            "#807c9a",
        )
        night.line([(x + 6, y + 1), (x + w // 2, y - 1), (x + w - 3, y + 1)], "#a790a9")
    # Trace the skyline and tower spire so the night sky has the same architecture.
    edge = [
        (0, 146),
        (47, 146),
        (60, 140),
        (100, 143),
        (130, 135),
        (162, 140),
        (181, 140),
        (181, 106),
        (167, 104),
        (180, 94),
        (185, 79),
        (186, 68),
        (188, 80),
        (195, 95),
        (208, 103),
        (210, 102),
        (210, 141),
    ]
    edge += [
        (x, round(143 + 12 * (sin(x / 80) + 0.39 * sin(x / 23) + 0.16 * cos(x / 10))))
        for x in range(212, W + 5, 4)
    ]
    mask = Image.new("L", view.size)
    ImageDraw.Draw(mask).polygon([(0, 0), (W, 0)] + edge[::-1], fill=255)
    p.im.paste(night.im.crop((0, 0, W, 248)), mask=mask)
    for x, y, w, n in [
        (12, 158, 104, 8),
        (111, 149, 115, 9),
        (227, 157, 125, 9),
        (378, 147, 122, 10),
        (570, 156, 135, 10),
    ]:
        for row in range(2):
            for i in range(n):
                if p.r.random() < 0.43:
                    xx = x + 7 + round(i * (w - 14) / (n - 1))
                    yy = y + 9 + row * 16
                    p.box(xx, yy, 2, 5, p.r.choice(("#ffdc94", "#ebbb94", "#cfadad")))
    for _ in range(80):
        x = round(p.r.gauss(305, 27))
        y = p.r.randint(206, 244)
        p.box(x, y, p.r.randint(2, 12), 1, p.r.choice(("#a69bab", "#c5a7aa", "#8e8caa")))
    return p.im


def wall(p, cool="#65596b", warm="#e4b18c"):
    shade(p, 0, H - 1, cool, warm)
    for _ in range(180):
        x, y = p.r.randrange(W), p.r.randrange(H)
        p.box(x, y, p.r.choice((1, 2, 4)), 1, mix(p.im.getpixel((x, y)), (244, 202, 162), 0.16))


def window(p, bounds, phase="sunset", crop=(0, 0, 768, 248), panes=3):
    x, y, w, h = bounds
    view = ImageOps.fit(
        panorama(phase).crop(crop), (w, h), method=Image.Resampling.LANCZOS, centering=(0.38, 0.54)
    )
    p.box(x - 6, y - 6, w + 12, h + 14, "#564b60")
    p.im.paste(view, (x, y))
    for i in range(panes + 1):
        xx = x + round((w - 4) * i / panes)
        p.box(xx, y, 5, h, "#625565")
        p.box(xx + 3, y, 2, h, "#cca28e")
        p.box(xx + 5, y, 1, h, "#f9cfa0")
    p.box(x - 6, y + h - 1, w + 12, 3, "#f6d19e")
    p.box(x - 8, y + h + 2, w + 16, 5, "#ab837a")
    p.box(x - 8, y + h + 5, w + 16, 3, "#6b5966")
    p.box(x + w - 12, y + int(h * 0.66), 3, 11, "#655768")
    p.box(x + w - 15, y + int(h * 0.66), 6, 2, "#edc490")


@cache
def prop_image(painter):
    p = canvas()
    p.im = Image.new("RGBA", (W, H))
    p.d = ImageDraw.Draw(p.im)
    painter(p)
    return p.im


def place(p, image, bounds, crop=None, flip=False):
    tile = image.crop(crop) if crop else image
    if flip:
        tile = ImageOps.mirror(tile)
    x, y, w, h = bounds
    tile = tile.resize((w, h), N)
    p.im.paste(tile, (x, y), tile.getchannel("A"))


def notes(p, x, y, w=157):
    tile = prop_image(book_spread)
    place(p, tile, (x, y, w, round(w * 0.34)), (303, 250, 558, 337))


def books(p, x, y, w=116):
    place(p, prop_image(desk_items), (x, y, w, round(w * 0.38)), (0, 278, 138, 330))


def cup(p, x, y, w=46):
    place(p, prop_image(desk_items), (x, y, w, round(w * 1.10)), (132, 252, 187, 313))


def reading_lamp(p, x, y, w=94):
    tile = prop_image(lamp)
    place(p, tile, (x, y, w, round(w * 1.5)), tile.getbbox())


def contact(p, role, x, y, scale):
    tile = contact_sprite(role, "offer" if role == "lin" else "phone")
    place(p, tile, (x, y, round(tile.width * scale), round(tile.height * scale)))


def desk(p, y, night=False):
    shade(p, y, H - 1, "#a47b76" if night else "#d49b74", "#665369" if night else "#936975")
    p.box(0, y, W, 2, "#e8b58c" if not night else "#ab8e8c")
    for offset, width in ((-55, 83), (81, 120), (298, 27), (459, 15)):
        wash(
            p,
            [(offset, y), (offset + width, y), (offset + width + 155, H), (offset + 163, H)],
            (255, 213, 144, 38 if night else 96),
        )
    for yy in range(y + 24, H, 35):
        p.line([(0, yy + 3), (W, yy - 5)], "#795e6a")
        p.line([(0, yy + 4), (W, yy - 4)], "#c99884")
    for _ in range(155):
        xx = p.r.randrange(W)
        yy = p.r.randrange(y + 4, H)
        base = p.im.getpixel((xx, yy))
        col = mix(base, (255, 208, 157) if p.r.random() < 0.44 else (85, 64, 81), 0.24)
        p.line([(xx, yy), (xx + 7, yy), (xx + p.r.randint(9, 35), yy - 1)], col)


def bookcase(p, x, y, w, h):
    p.box(x, y, w, h, "#493f54")
    colors = ("#828787", "#9b727d", "#696984", "#b78a77", "#607d7c", "#907a8d")
    for yy in range(y + 45, y + h + 5, 49):
        xx = x + 7
        while xx < x + w - 9:
            height = p.r.randint(22, 40)
            bw = p.r.randint(4, 11)
            col = p.r.choice(colors)
            p.box(xx, yy - height, bw, height, col)
            p.box(xx, yy - height, 1, height, "#544859")
            p.box(xx + 2, yy - height + 3, max(bw - 4, 1), 1, "#c4a795")
            p.box(xx + 2, yy - 7, max(bw - 3, 1), 2, "#b39c94")
            if bw > 7:
                p.box(xx + 3, yy - height + 8, 2, 6, "#c9ada0")
            xx += bw + p.r.choice((0, 1, 2, 3))
        p.box(x, yy, w, 5, "#644e5a")
        p.box(x, yy, w, 2, "#c29580")
    p.box(x, y, 6, h, "#9b786e")
    p.box(x + w - 6, y, 6, h, "#59495b")


def notice_board(p, x, y, w, h):
    p.box(x - 3, y - 2, w + 6, h + 5, "#645461")
    p.box(x, y, w, h, "#cca07d")
    p.box(x + 4, y + 4, w - 8, h - 8, "#ac7d70")
    for i in range(5):
        xx = x + 9 + i * ((w - 17) // 5)
        yy = y + 9 + (i % 3) * 3
        bw = (w - 18) // 5 - 4
        bh = h // 2 + p.r.randint(-3, 12)
        p.box(xx + 1, yy + 2, bw, bh, "#916f70")
        p.box(xx, yy, bw, bh, p.r.choice(("#f0cfa3", "#e1c1a0", "#ecd5b9")))
        p.box(xx + bw // 2, yy, 3, 3, "#92666d")
        for j in range(3):
            p.box(xx + 4, yy + 8 + j * 5, bw - p.r.randint(7, 12), 1, "#b39b92")


def phone(p, x, y, w=70, night=False):
    # Angled glass, two abstract message bubbles and a reflected window edge.
    def pts(points):
        return [(round(x + a * w / 64), round(y + b * w / 64)) for a, b in points]

    p.shape(pts([(-3, 5), (40, -4), (68, 40), (20, 51)]), "#785d6b")
    p.shape(pts([(-4, 1), (39, -7), (65, 36), (19, 48)]), "#343747")
    p.shape(pts([(-1, 2), (38, -5), (61, 34), (19, 44)]), "#71849a")
    p.shape(pts([(2, 3), (36, -3), (56, 29), (19, 37)]), "#b1cbd5" if night else "#c4d1c8")
    p.shape(pts([(6, 7), (27, 3), (30, 7), (10, 11)]), "#839cae")
    p.shape(pts([(19, 17), (39, 13), (43, 19), (23, 23)]), "#edf0d2")
    p.line(pts([(16, 39), (61, 30)]), "#596c80")
    p.line(pts([(29, 40), (41, 37)]), "#bcc0bb")


def pin_light(p, x, y, w, h, tilt=40):
    wash(p, [(x, y), (x + w, y), (x + w + tilt, y + h), (x + tilt, y + h)], (255, 213, 143, 42))


def ginkgo(p, x, y, reach):
    """Fan-shaped foreground leaves and branching stems silhouetted against the glass."""
    branch = curve((x, y), (x + reach * 0.20, y + 19, x + reach * 0.63, y + 5, x + reach, y + 39))
    p.line(branch, "#665768", 3)
    for i in range(2, len(branch) - 1, 3):
        xx, yy = branch[i]
        side = -1 if i % 2 else 1
        tip = (xx + 7, yy + side * p.r.randint(11, 21))
        p.line([(xx, yy), tip], "#957576")
        a, b = tip
        s = p.r.randint(4, 8)
        fan = [
            (a, b),
            (a - s, b + 6),
            (a - s - 2, b + 10),
            (a - 3, b + 12),
            (a, b + 10),
            (a + 2, b + 12),
            (a + s + 2, b + 10),
            (a + s, b + 6),
        ]
        p.shape(fan, p.r.choice(("#a57d79", "#c28b71", "#cc9770", "#d9a873")))
        p.line([(a, b + 2), (a + s, b + 9)], "#efbd87")


def bicycle(p, x, y, s):
    def xy(dx, dy):
        return (round(x + dx * s), round(y + dy * s))

    for cx in (0, 34):
        p.d.ellipse([xy(cx - 10, -10), xy(cx + 10, 10)], outline="#605c6b", width=max(1, round(s * 2)))
        for dx, dy in ((8, 5), (0, -9), (-7, 5)):
            p.line([xy(cx, 0), xy(cx + dx, dy)], "#a79a9b")
    p.line(
        [xy(0, 0), xy(12, -13), xy(18, 0), xy(0, 0), xy(18, 0), xy(28, -15), xy(12, -13)],
        "#746779",
        max(1, round(2 * s)),
    )
    p.line([xy(34, 0), xy(27, -19), xy(30, -21)], "#665f6d", max(1, round(2 * s)))
    p.line([xy(12, -13), xy(10, -19), xy(6, -19), xy(14, -19)], "#685d66", max(1, round(2 * s)))


def chalkboard(p, x, y, w, h):
    p.box(x - 6, y - 5, w + 12, h + 12, "#755f61")
    p.box(x - 4, y - 4, w + 8, h + 8, "#d5a67b")
    p.box(x, y, w, h, "#436a65")
    p.box(x + 4, y + 4, w - 8, h - 8, "#4d736b")
    pin_light(p, x + 3, y + 2, w // 3, h - 5, -41)
    for k in range(4):
        for i in range(9 - k):
            a = x + 16 + i * 6
            b = y + 18 + k * 7
            p.line([(a, b), (a + 1, b - 3), (a + 3, b), (a + 4, b - 2)], "#a0b29b")
    for i in range(3):
        points = [(x + w - 101 + j, y + 41 + i * 6 + round(sin(j / 15 + i) * 8)) for j in range(78)]
        p.line(points, ("#9aaf98", "#b8b89e", "#77998c")[i])
    p.line([(x + w - 107, y + 15), (x + w - 107, y + 65), (x + w - 15, y + 65)], "#94a994")
    p.box(x - 7, y + h + 3, w + 14, 4, "#e0b787")
    p.box(x + w - 55, y + h, 12, 3, "#e8d6b1")
    p.box(x + w - 26, y + h - 1, 16, 4, "#9a8988")


def classroom():
    p = canvas(12)
    wall(p)
    window(p, (-9, -7, 411, 165), "day", (41, 14, 565, 229), 3)
    ginkgo(p, -10, 0, 104)
    chalkboard(p, 438, 18, 296, 87)
    p.box(407, 0, 10, 173, "#a3827f")
    p.box(410, 0, 2, 172, "#ebc398")
    shade(p, 170, H - 1, "#c2a18a", "#977d81")
    for n, (yy, step) in enumerate([(165, 120), (193, 156), (240, 194)]):
        for xx in range(-31 - 22 * n, 800, step):
            p.shape([(xx + 3, yy - 11), (xx + 29, yy - 14), (xx + 31, yy + 5), (xx + 5, yy + 10)], "#6c837e")
            p.line([(xx + 7, yy + 8), (xx + 10, yy + 28)], "#695f69", 3)
            p.shape([(xx - 8, yy + 4), (xx + 67, yy - 1), (xx + 88, yy + 8), (xx + 11, yy + 17)], "#e2b080")
            p.line([(xx + 10, yy + 17), (xx + 88, yy + 8)], "#936e66", 4)
            for leg in (15, 73):
                p.line([(xx + leg, yy + 15), (xx + leg + 1, yy + 36)], "#726572", 3)
    p.shape([(-4, 288), (357, 208), (667, 198), (W, 211), (W, 320), (-4, 320)], "#c68e70")
    p.line([(-4, 288), (357, 208), (667, 198), (W, 211)], "#f9d29a", 3)
    notes(p, 387, 207, 160)
    phone(p, 571, 205, 55)
    p.line([(531, 249), (574, 235)], "#626b72", 3)
    for j in range(30):
        x = p.r.randint(184, 741)
        y = p.r.randint(211, 279)
        if x > 640 or y > 259:
            p.line([(x, y), (x + p.r.randint(4, 21), y - 1)], "#ba8972")
    return p


def window_seat():
    p = canvas(19)
    wall(p)
    window(p, (12, -14, 715, 213), "day", (6, 10, 691, 248), 3)
    ginkgo(p, 6, -7, 168)
    p.box(0, 184, 14, 40, "#6c5b64")
    p.box(730, 0, 38, 225, "#94747c")
    p.box(28, 207, 195, 7, "#e1af83")
    p.box(31, 214, 189, 5, "#745e68")
    for xx in (48, 196):
        p.box(xx, 219, 5, 36, "#695b66")
    contact(p, "wang", 334, 26, 2.67)
    desk(p, 226)
    books(p, 59, 223, 116)
    phone(p, 531, 224, 56)
    cup(p, 659, 198, 49)
    return p


def consultant():
    p = canvas(22)
    wall(p, "#685b70", "#e6b38e")
    window(p, (-9, -9, 291, 184), "afternoon", (90, 36, 597, 238), 2)
    notice_board(p, 309, 22, 157, 78)
    bookcase(p, 646, -5, 135, 193)
    contact(p, "chen", 388, 36, 2.40)
    desk(p, 217)
    # An open laptop, seen across the consultant's desk.
    p.shape([(92, 125), (206, 119), (218, 204), (109, 216)], "#45465a")
    p.shape([(98, 129), (201, 124), (211, 199), (113, 208)], "#859ca5")
    p.shape([(102, 131), (176, 127), (149, 204), (114, 207)], "#a9b4ad")
    p.line([(103, 129), (201, 123)], "#dac2ab", 2)
    p.shape([(107, 216), (218, 204), (266, 224), (146, 238)], "#b0aaa4")
    p.line([(145, 237), (266, 224)], "#625e6e", 3)
    for j in range(3):
        p.line([(123 + j * 6, 216 + j * 4), (213 + j * 7, 207 + j * 4)], "#787e85", 2)
    notes(p, 286, 219, 145)
    cup(p, 589, 192, 45)
    return p


def booth():
    p = canvas(32)
    wall(p)
    window(p, (-12, -44, 795, 197), "afternoon", (0, 42, 767, 230), 5)
    # Skylight trusses frame the exhibition hall; distant stands diminish to the left.
    for x in range(-75, W + 30, 142):
        p.line([(x, 0), (x + 66, 34), (x + 138, 0)], "#514e62", 6)
        p.line([(x + 4, 0), (x + 66, 29), (x + 123, 1)], "#ddc7aa", 2)
    shade(p, 165, H - 1, "#ad9291", "#7c7183")
    for x, dy, ww in [(14, 22, 61), (88, 15, 78), (183, 5, 94)]:
        p.box(x, 84 + dy, ww, 73, "#797e85")
        p.box(x + 3, 87 + dy, ww - 6, 65, "#d7bda8")
        p.box(x + 5, 88 + dy, ww - 10, 9, "#aa8794")
        p.box(x + 10, 104 + dy, ww // 2, 20, "#b99d9c")
        for i in range(3):
            p.box(x + 10, 130 + dy + i * 4, ww - 24 - i * 5, 1, "#ad9698")
    for x, sz in [(45, 24), (127, 30), (225, 32), (721, 41)]:
        yy = 192 - sz
        p.oval(x, yy, sz // 3, sz // 3, "#766779")
        p.shape(
            [(x - 3, yy + sz // 3), (x + sz // 3, yy + sz // 3), (x + sz // 2, yy + sz), (x - 4, yy + sz)],
            "#7e7b88",
        )
        p.line([(x, yy + sz), (x - 1, yy + sz + 9)], "#776e7c", 3)
    p.box(298, 53, 7, 144, "#637778")
    p.box(663, 52, 7, 146, "#5a6f73")
    p.box(305, 64, 356, 88, "#e5cfaa")
    p.box(312, 69, 345, 78, "#f1ddba")
    p.box(291, 40, 386, 18, "#5c837e")
    p.box(286, 37, 395, 5, "#b8c8ad")
    for xx in range(295, 665, 40):
        p.box(xx, 45, 18, 10, "#739b8b")
    p.box(322, 79, 73, 51, "#9fb4a6")
    p.line([(329, 116), (343, 97), (358, 104), (379, 87)], "#e2d9ac", 2)
    contact(p, "lin", 425, 63, 1.99)
    p.shape([(273, 192), (593, 178), (695, 198), (363, 223)], "#efcc99")
    p.shape([(363, 223), (695, 198), (695, 250), (363, 282)], "#638680")
    p.shape([(273, 192), (363, 223), (363, 282), (274, 244)], "#46696d")
    p.line([(365, 226), (693, 201)], "#adc2a3", 3)
    books(p, 320, 180, 78)
    # A visitor's shoulder in the near plane gives the booth scale.
    p.oval(105, 156, 49, 54, "#554b61")
    p.shape(
        curve(
            (53, 280),
            (60, 254, 88, 222, 105, 210),
            (123, 211, 147, 207, 157, 216),
            (174, 230, 183, 252, 186, 281),
        ),
        "#666a7d",
    )
    p.line(curve((145, 216), (163, 226, 177, 248, 177, 277)), "#af9188", 3)
    return p


def reading_room(phase):
    p = canvas(54)
    wall(p)
    if phase == "sunset":
        window(p, (72, -14, 632, 213), phase, (0, 8, 757, 243), 3)
        bookcase(p, -17, -13, 100, 225)
        bookcase(p, 692, -10, 104, 228)
        desk(p, 208)
        reading_lamp(p, 149, 127, 66)
        books(p, 601, 210, 118)
        notes(p, 322, 213, 174)
        phone(p, 264, 220, 53)
        cup(p, 540, 187, 42)
    else:
        window(p, (-18, -28, 588, 224), "dawn", (50, 0, 647, 227), 3)
        bookcase(p, 606, -18, 167, 254)
        desk(p, 216)
        books(p, 44, 211, 155)
        cup(p, 228, 185, 47)
        notes(p, 470, 209, 180)
    return p


def monitor(p, x, y, w, h):
    p.box(x + w // 2 - 6, y + h, 12, 21, "#6b6675")
    p.shape(
        [
            (x + w // 2 - 22, y + h + 21),
            (x + w // 2 + 13, y + h + 19),
            (x + w // 2 + 25, y + h + 25),
            (x + w // 2 - 27, y + h + 27),
        ],
        "#77717b",
    )
    p.shape([(x - 3, y + 4), (x + w, y - 4), (x + w + 3, y + h - 4), (x, y + h + 5)], "#484855")
    p.shape([(x + 2, y + 8), (x + w - 5, y), (x + w - 2, y + h - 10), (x + 4, y + h - 2)], "#c6d3c6")
    p.shape([(x + 2, y + 8), (x + w - 5, y), (x + w - 5, y + 11), (x + 2, y + 17)], "#809d98")
    for i in range(4):
        yy = y + 26 + i * 13
        p.box(x + 12, yy, 8, 7, "#a2b7ac")
        p.line([(x + 29, yy + 1), (x + w - 23 - i * 9, yy - 4)], "#99a9a3", 2)
        p.line([(x + 29, yy + 5), (x + w - 47, yy + 2)], "#b6c3b6")


def office(phase):
    p = canvas(68)
    wall(p, "#625971", "#d2a69a")
    night = phase == "night"
    window(p, (-8, -4, 288, 185), phase, (70, 28, 663, 244), 2)
    notice_board(p, 329, 17, 194, 86)
    bookcase(p, 679, -4, 102, 197)
    desk(p, 209, night)
    monitor(p, 337, 88, 186, 89)
    notes(p, 95, 216, 148)
    reading_lamp(p, 593, 132, 64)
    books(p, 623, 217, 83)
    p.shape([(334, 222), (486, 214), (509, 229), (354, 241)], "#666474")
    for j in range(3):
        p.line([(342 + j * 5, 222 + 4 * j), (487 + 4 * j, 216 + 4 * j)], "#a7aaa5", 2)
    return p


def lamplight(p, x, y, rx, ry):
    glow = Image.new("RGBA", p.im.size)
    d = ImageDraw.Draw(glow)
    for radius in range(100, 0, -1):
        r = radius / 100
        d.ellipse(
            (x - rx * r, y - ry * r, x + rx * r, y + ry * r), fill=(255, 205, 129, round((1 - r * r) * 65))
        )
    p.im.paste(glow, mask=glow.getchannel("A"))


def message_desk(evidence=False):
    p = canvas(72)
    wall(p, "#37364f", "#8d7789")
    window(p, (-3, -12, 580, 198), "night", (0, 4, 767, 247), 3)
    bookcase(p, 620, -3, 151, 208)
    desk(p, 194, True)
    lamplight(p, 331, 240, 245, 58)
    reading_lamp(p, 80, 88, 88)
    books(p, 595, 204, 132)
    if evidence:
        for x, y, w in [(254, 202, 124), (367, 190, 117)]:
            p.shape([(x, y + 9), (x + w, y), (x + w + 32, y + 50), (x + 24, y + 62)], "#cfbca9")
            p.shape([(x + 2, y + 6), (x + w - 2, y - 3), (x + w + 29, y + 46), (x + 25, y + 58)], "#f0d9b4")
            for i in range(5):
                xx = x + 14 + i * 3
                yy = y + 16 + i * 6
                p.line([(xx, yy), (xx + w - (43 if i % 2 else 23), yy - 6)], "#aa9d99", 2)
        phone(p, 489, 211, 66, True)
    else:
        phone(p, 281, 188, 114, True)
        notes(p, 409, 212, 131)
        cup(p, 209, 174, 46)
    return p


def morning_gate():
    p = canvas(83)
    p.im.paste(panorama("dawn").resize((W, 233), N), (0, 0))
    p.shape([(0, 217), (377, 197), (W, 203), (W, 290), (0, 290)], "#b59e99")
    p.shape([(0, 250), (347, 205), (417, 204), (189, 282), (0, 282)], "#dac2a6")
    for x, y in [(61, 210), (186, 204), (614, 203), (703, 205)]:
        p.line([(x, y + 15), (x, y - 90)], "#645d70", 3)
        p.box(x - 5, y - 94, 11, 8, "#847782")
        p.box(x - 3, y - 92, 7, 4, "#ead0a7")
    ginkgo(p, -8, 0, 189)
    for x, y, s in ((88, 225, 0.82), (122, 226, 0.92), (157, 227, 0.88)):
        bicycle(p, x, y, s)
    contact(p, "wang", 455, 89, 2.16)
    return p


def grading():
    p = canvas(1948)
    for layer in (sky, campus, foreground, lamp, desk_items, book_spread, reader):
        layer(p)
    return p


def render():
    OUT.mkdir(parents=True, exist_ok=True)
    scenes = {
        "classroom": classroom,
        "window": window_seat,
        "consultant": consultant,
        "fair": booth,
        "library": lambda: reading_room("sunset"),
        "study": lambda: reading_room("dawn"),
        "careers": lambda: office("sunset"),
        "duty": lambda: office("night"),
        "night": message_desk,
        "evidence": lambda: message_desk(True),
        "gate": morning_gate,
        "reader": grading,
    }
    for key, draw in scenes.items():
        painting = draw().im
        if key != "reader":
            painting = painting.crop((0, 0, W, STORY_HEIGHT))
        else:
            face = painting.crop((440, 13, 634, 207)).resize((112, 112), Image.Resampling.LANCZOS)
            face.save(OUT / "reader-avatar.webp", lossless=True, method=6)
        painting.save(OUT / f"{key}.webp", lossless=True, method=6)


if __name__ == "__main__":
    render()
