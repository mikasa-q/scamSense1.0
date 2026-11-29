"""Character cels with the same faces and outfits as the dialogue portraits."""

from pathlib import Path
from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parents[1] / "public/pixel"
INK, PAPER = "#363649", "#f5dfb4"
SKIN, SKIN_D, SKIN_L = "#eebe9e", "#c48a7b", "#ffcfac"


def contact_sprite(role, pose="phone"):
    sw, sh = 80, 91
    tile = Image.new("RGBA", (sw, sh))
    d = ImageDraw.Draw(tile)
    p = d.polygon
    l = d.line
    coat, shade, lit, collar = {
        "wang": ("#658d83", "#3b5d62", "#94b0a0", "#c8d6b4"),
        "chen": ("#b68470", "#795b60", "#d9a58a", "#ede0c3"),
        "lin": ("#8984a5", "#595770", "#b4a7c0", "#efe0c8"),
    }[role]
    p(
        [(19, 41), (28, 34), (35, 32), (45, 32), (50, 35), (57, 39), (61, 53), (62, 88), (11, 89), (12, 59)],
        fill=INK,
    )
    p(
        [(20, 42), (29, 36), (34, 34), (43, 34), (53, 39), (57, 44), (59, 64), (57, 88), (13, 88), (14, 60)],
        fill=coat,
    )
    p([(15, 55), (20, 46), (26, 46), (29, 71), (27, 88), (13, 88)], fill=shade)
    p([(46, 38), (54, 42), (56, 48), (54, 61), (49, 62)], fill=lit)
    p([(32, 29), (43, 28), (44, 36), (39, 40), (32, 36)], fill=SKIN_D)
    if role == "wang":
        p([(27, 36), (32, 33), (38, 38), (44, 33), (47, 37), (43, 43), (39, 42), (33, 45)], fill=shade)
        l([(28, 36), (34, 40), (37, 39)], fill=lit)
        l([(33, 43), (33, 49)], fill=collar)
        l([(44, 42), (43, 48)], fill=collar)
    else:
        p([(31, 35), (37, 38), (43, 34), (45, 37), (38, 53)], fill=collar)
        l([(29, 38), (32, 45), (30, 47), (36, 54)], fill=shade)
        l([(46, 39), (43, 46), (45, 47), (39, 54)], fill=shade)
        if role == "chen":
            p([(37, 39), (40, 39), (41, 43), (38, 48), (36, 43)], fill="#696176")
    if pose == "offer":
        p(
            [(46, 55), (54, 50), (63, 52), (67, 57), (75, 55), (77, 60), (66, 65), (52, 63), (44, 60)],
            fill=shade,
        )
        p([(64, 55), (72, 54), (77, 55), (75, 57), (79, 58), (76, 61), (67, 62)], fill=SKIN)
        p([(59, 53), (74, 48), (79, 51), (65, 57)], fill=PAPER)
        l([(60, 53), (73, 49)], fill="#d4aa89")
        p([(20, 48), (25, 48), (30, 65), (41, 66), (42, 72), (24, 71), (17, 62)], fill=coat)
        p([(38, 66), (46, 66), (50, 69), (47, 72), (39, 71)], fill=SKIN)
    else:
        p(
            [
                (17, 49),
                (23, 46),
                (28, 51),
                (33, 62),
                (44, 57),
                (49, 61),
                (36, 70),
                (30, 71),
                (21, 66),
                (16, 56),
            ],
            fill=shade,
        )
        p([(19, 47), (23, 46), (27, 51), (32, 61), (30, 64), (23, 61)], fill=lit)
        p([(54, 46), (58, 47), (60, 54), (58, 63), (53, 68), (46, 66), (45, 61), (51, 56)], fill=coat)
        p(
            [
                (44, 57),
                (50, 54),
                (52, 54),
                (52, 57),
                (48, 59),
                (53, 57),
                (55, 58),
                (52, 61),
                (47, 63),
                (43, 62),
            ],
            fill=SKIN,
        )
        p([(48, 46), (58, 44), (55, 58), (46, 61)], fill=INK)
        l([(50, 47), (56, 46), (54, 54)], fill="#91aaa7")
        p([(55, 57), (58, 53), (59, 54), (58, 59), (54, 63), (51, 62)], fill=SKIN_L)
    for bx, by in ((17, 55), (23, 76), (48, 76), (28, 83)):
        l([(bx, by), (bx + 3, by + 1), (bx + 5, by + 1)], fill=shade)
    # Keep the already-established face and hairstyle; the pose and environment are drawn for each shot.
    portrait = Image.open(OUT / f"portrait-{role}.png").convert("RGBA")
    bg = {portrait.getpixel((0, 0)), portrait.getpixel((0, 24)), portrait.getpixel((2, 25))}
    bg |= {
        tuple(bytes.fromhex(v)) + (255,)
        for v in {"wang": ["a7cec2", "94bfb6"], "lin": ["c7bbde", "b5abcf"], "chen": ["f2c7a7", "deba9e"]}[role]
    }
    head = portrait.crop((7, 3, 32, 28))
    head.putdata([px if px not in bg else (0, 0, 0, 0) for px in head.get_flattened_data()])
    tile.alpha_composite(head, (22, 8))
    return tile
