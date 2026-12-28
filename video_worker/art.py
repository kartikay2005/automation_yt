"""Lightweight, original colored 2D cartoon renderer. No GPU or model inference."""

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


S = 4 / 3
WIDTH, HEIGHT = 1280, 720
PORTRAIT_WIDTH, PORTRAIT_HEIGHT = 720, 1280
INK = "#30323b"
PAPER = "#f6efe2"
IVORY = "#fffaf1"
CORAL = "#de785f"
SAGE = "#87a98a"
BLUE = "#709db6"
SKIN = "#efc5a5"


def q(value):
    return round(value * S)


def box(values):
    return tuple(q(value) for value in values)


def font(size, bold=False):
    names = (["C:/Windows/Fonts/arialbd.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
             if bold else ["C:/Windows/Fonts/arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"])
    for name in names:
        if Path(name).exists():
            return ImageFont.truetype(name, q(size))
    return ImageFont.load_default()


def line(draw, points, color=INK, width=3, joint="curve"):
    draw.line([(q(x), q(y)) for x, y in points], fill=color, width=q(width), joint=joint)


def ellipse(draw, values, fill, outline=None, width=2):
    draw.ellipse(box(values), fill=fill, outline=outline, width=q(width))


def rect(draw, values, fill, outline=None, width=2, radius=0):
    draw.rounded_rectangle(box(values), radius=q(radius), fill=fill, outline=outline, width=q(width))


def polygon(draw, points, fill, outline=INK):
    scaled = [(q(x), q(y)) for x, y in points]
    draw.polygon(scaled, fill=fill)
    if outline:
        draw.line(scaled + [scaled[0]], fill=outline, width=q(3), joint="curve")


def background(draw, setting, progress):
    if setting in {"bedroom", "kitchen", "office", "classroom", "cafe"}:
        colors = {"bedroom": ("#e9ded0", "#c8a47c"), "kitchen": ("#e4ebdb", "#ccb494"),
                  "office": ("#e4e9e3", "#b9a386"), "classroom": ("#f0e5cf", "#bd9e76"),
                  "cafe": ("#eddfca", "#b88366")}
        wall, floor = colors[setting]
        rect(draw, (0, 0, 960, 426), wall)
        rect(draw, (0, 426, 960, 540), floor)
        line(draw, [(0, 426), (960, 426)], "#7e685c", 3)
        rect(draw, (76, 92, 265, 300), IVORY, INK, 3, 8)
        rect(draw, (85, 101, 256, 291), "#bcd9e1", None, 0, 3)
        line(draw, [(170, 101), (170, 291)], INK, 3)
        line(draw, [(85, 196), (256, 196)], INK, 3)
        ellipse(draw, (125, 147, 174, 196), "#fff6d7")
        if setting == "bedroom":
            rect(draw, (30, 354, 295, 435), "#7998a7", INK, 3, 14)
            rect(draw, (54, 338, 132, 371), IVORY, INK, 2, 12)
            rect(draw, (45, 415, 315, 456), "#d29b86", INK, 3, 8)
        elif setting == "office":
            rect(draw, (654, 333, 915, 356), "#927c68", INK, 3, 5)
            line(draw, [(682, 356), (682, 438)], INK, 5)
            line(draw, [(885, 356), (885, 438)], INK, 5)
            rect(draw, (710, 249, 819, 331), "#6d8190", INK, 3, 6)
            rect(draw, (723, 260, 806, 315), "#dae9e9", None, 0, 3)
        elif setting == "kitchen":
            rect(draw, (642, 327, 956, 423), "#b88f6e", INK, 3, 4)
            rect(draw, (660, 287, 947, 327), "#f8f1df", INK, 2, 3)
            rect(draw, (687, 112, 890, 263), "#a7bda9", INK, 3, 6)
            line(draw, [(786, 112), (786, 263)], INK, 2)
        elif setting == "classroom":
            rect(draw, (587, 91, 917, 284), "#55766b", INK, 4, 6)
            rect(draw, (606, 315, 910, 335), "#ae8766", INK, 2, 4)
        elif setting == "cafe":
            rect(draw, (627, 350, 945, 424), "#ad8064", INK, 3, 7)
            ellipse(draw, (665, 299, 714, 351), "#fff8e8", INK, 2)
            line(draw, [(713, 316), (732, 316), (732, 339), (713, 339)], INK, 2)
    else:
        rect(draw, (0, 0, 960, 420), "#bee0e8")
        ellipse(draw, (741, 55, 841, 155), "#fff1af")
        if setting == "park":
            ellipse(draw, (-120, 316, 476, 581), "#9bc18f")
            ellipse(draw, (343, 307, 1047, 584), "#79ad84")
            polygon(draw, [(505, 540), (718, 540), (612, 362)], "#dcc6a2", None)
            for x, y in ((156, 256), (790, 250)):
                rect(draw, (x - 9, y, x + 9, 411), "#84684f")
                ellipse(draw, (x - 73, y - 84, x + 70, y + 56), "#619a73")
                ellipse(draw, (x - 50, y - 104, x + 44, y + 17), "#77ad7a")
        else:
            rect(draw, (0, 414, 960, 540), "#aaa29b")
            rect(draw, (0, 392, 960, 415), "#e8d6b6")
            for x, height, color in ((30, 212, "#aab9bb"), (213, 258, "#c5ae9f"), (720, 221, "#a6b6b4")):
                rect(draw, (x, 392 - height, x + 159, 392), color, INK, 2, 2)
                for wx in (x + 24, x + 92):
                    rect(draw, (wx, 420 - height, wx + 36, 455 - height), "#f4e8bb", None, 0, 2)
            rect(draw, (602, 227, 612, 396), INK)
            rect(draw, (568, 215, 647, 229), "#f7f0df", INK, 2, 3)


def prop(draw, name, progress, x=774, y=313):
    if name == "phone":
        x += math.sin(progress * 9 * math.pi) * 7
    elif name == "shoes":
        y += (1 - progress) ** 2 * 68
    elif name == "bus":
        x += (1 - progress) * 145
    if name == "none":
        return
    if name == "clock":
        ellipse(draw, (x - 72, y - 72, x + 72, y + 72), IVORY, INK, 5)
        ellipse(draw, (x - 6, y - 6, x + 6, y + 6), CORAL)
        line(draw, [(x, y), (x + 34, y - 32)], INK, 5)
        line(draw, [(x, y), (x + 10 + 15 * progress, y + 39)], INK, 4)
        for angle in range(0, 360, 90):
            a = math.radians(angle)
            line(draw, [(x + 56 * math.cos(a), y + 56 * math.sin(a)),
                        (x + 63 * math.cos(a), y + 63 * math.sin(a))], INK, 3)
    elif name == "phone":
        rect(draw, (x - 53, y - 93, x + 53, y + 95), "#394b58", INK, 4, 13)
        rect(draw, (x - 42, y - 75, x + 42, y + 65), "#e7f4ed", None, 0, 4)
        for n in range(3):
            rect(draw, (x - 28, y - 49 + 34 * n, x + 28, y - 35 + 34 * n),
                 ("#e78e79", "#8fb4ab", "#d2bd89")[n], None, 0, 4)
        ellipse(draw, (x - 5, y + 73, x + 5, y + 83), "#e5e5d8")
    elif name == "shoes":
        for offset, color in ((-44, CORAL), (45, BLUE)):
            polygon(draw, [(x + offset - 45, y + 45), (x + offset + 18, y + 34),
                           (x + offset + 50, y + 58), (x + offset + 50, y + 78),
                           (x + offset - 45, y + 78)], color)
            line(draw, [(x + offset - 42, y + 67), (x + offset + 48, y + 67)], IVORY, 4)
    elif name == "note":
        rect(draw, (x - 85, y - 98, x + 75, y + 96), "#f7e9bd", INK, 3, 5)
        draw.text((q(x - 64), q(y - 82)), "REMEMBER", font=font(14, True), fill=INK)
        for n in range(3):
            yy = y - 48 + n * 47
            rect(draw, (x - 59, yy - 3, x - 39, yy + 17), IVORY, INK, 2, 2)
            if n < progress * 3:
                line(draw, [(x - 56, yy + 6), (x - 49, yy + 13), (x - 35, yy - 5)], SAGE, 4)
            line(draw, [(x - 23, yy + 7), (x + 46, yy + 7)], "#b4a98e", 3)
    elif name == "plant":
        polygon(draw, [(x - 48, y + 31), (x + 48, y + 31), (x + 34, y + 100), (x - 34, y + 100)], CORAL)
        line(draw, [(x, y + 31), (x, y - 80)], "#5a8a63", 7)
        for dx, dy in ((-55, -45), (40, -55), (-38, -83), (34, -91)):
            ellipse(draw, (x + dx - 20, y + dy - 13, x + dx + 20, y + dy + 13), "#6b9c6d", INK, 2)
    elif name == "cup":
        rect(draw, (x - 56, y - 12, x + 42, y + 79), "#e3a683", INK, 3, 8)
        ellipse(draw, (x + 29, y + 3, x + 72, y + 54), PAPER, INK, 4)
        for dx in (-16, 18):
            line(draw, [(x + dx, y - 28), (x + dx - 6, y - 48 - 6 * progress)], "#a9a8a0", 3)
    elif name == "bus":
        rect(draw, (x - 127, y - 62, x + 123, y + 82), "#e3a963", INK, 4, 14)
        for xx in (x - 88, x - 13, x + 62):
            rect(draw, (xx - 28, y - 41, xx + 29, y + 16), "#cde5e6", INK, 2, 3)
        for xx in (x - 74, x + 77):
            ellipse(draw, (xx - 20, y + 61, xx + 20, y + 101), INK)
    elif name == "book":
        polygon(draw, [(x - 102, y - 44), (x - 4, y - 22), (x - 4, y + 83), (x - 102, y + 60)], BLUE)
        polygon(draw, [(x - 4, y - 22), (x + 95, y - 46), (x + 95, y + 59), (x - 4, y + 83)], CORAL)
        line(draw, [(x - 4, y - 22), (x - 4, y + 83)], INK, 3)
    elif name == "backpack":
        rect(draw, (x - 72, y - 80, x + 72, y + 105), BLUE, INK, 4, 18)
        rect(draw, (x - 53, y - 36, x + 53, y + 93), "#8bb2c4", INK, 3, 12)
        rect(draw, (x - 30, y + 32, x + 30, y + 77), CORAL, INK, 2, 7)
        draw.arc(box((x - 25, y - 110, x + 25, y - 55)), 180, 360, fill=INK, width=q(4))


def character(draw, scene, progress, x=445, y=238, travel=35):
    action = scene["action"]
    emotion = scene["expression"]
    x += travel * progress if action in {"walk", "rush"} else 0
    bob = math.sin(progress * 4 * math.pi) * (5 if action in {"walk", "rush"} else 2)
    y += bob
    skin = SKIN
    hair = "#4b3a39"
    shirt = CORAL
    pants = "#526a7d"
    step = math.sin(progress * 5 * math.pi) * (28 if action in {"walk", "rush"} else 4)
    # Legs, sleeves, and torso use filled shapes with simple ink outlines.
    line(draw, [(x - 15, y + 127), (x - 28 - step, y + 229)], INK, 20)
    line(draw, [(x + 15, y + 127), (x + 31 + step, y + 229)], INK, 20)
    line(draw, [(x - 15, y + 127), (x - 28 - step, y + 229)], pants, 15)
    line(draw, [(x + 15, y + 127), (x + 31 + step, y + 229)], pants, 15)
    rect(draw, (x - 67 - step, y + 221, x - 18 - step, y + 239), hair, INK, 2, 9)
    rect(draw, (x + 16 + step, y + 221, x + 67 + step, y + 239), hair, INK, 2, 9)
    polygon(draw, [(x - 47, y + 17), (x + 47, y + 17), (x + 58, y + 140), (x - 58, y + 140)], shirt)
    if action == "celebrate":
        lift = min(1, progress * 2)
        arms = [[(x - 40, y + 38), (x - 86, y + 104 - 141 * lift)],
                [(x + 40, y + 38), (x + 87, y + 104 - 141 * lift)]]
    elif action in {"point", "plan"}:
        reach = min(1, progress * 2)
        arms = [[(x - 40, y + 38), (x - 69, y + 108)],
                [(x + 40, y + 38), (x + 55 + 78 * reach, y + 94 - 76 * reach)]]
    elif action == "think":
        arms = [[(x - 40, y + 38), (x - 54, y + 112)], [(x + 40, y + 38), (x + 8, y + 9)]]
    elif action == "wake":
        lift = min(1, progress * 2)
        arms = [[(x - 40, y + 38), (x - 65, y + 112)],
                [(x + 40, y + 38), (x + 68, y + 107 - 158 * lift)]]
    else:
        arms = [[(x - 40, y + 38), (x - 62 + step, y + 110)], [(x + 40, y + 38), (x + 62 - step, y + 110)]]
    for arm in arms:
        line(draw, arm, INK, 22)
        line(draw, arm, shirt, 16)
        hx, hy = arm[-1]
        ellipse(draw, (hx - 10, hy - 10, hx + 10, hy + 10), skin, INK, 2)
    ellipse(draw, (x - 45, y - 101, x + 45, y + 13), skin, INK, 3)
    polygon(draw, [(x - 46, y - 66), (x - 48, y - 101), (x + 38, y - 102),
                   (x + 48, y - 62), (x + 17, y - 78), (x - 18, y - 72)], hair, None)
    for dx in (-18, 18):
        if emotion == "tired" or 0.43 < progress < 0.48:
            line(draw, [(x + dx - 7, y - 32), (x + dx + 7, y - 30)], INK, 3)
        else:
            ellipse(draw, (x + dx - 4, y - 38, x + dx + 4, y - 27), INK)
        eyebrow = -4 if emotion in {"worried", "surprised"} else 1
        line(draw, [(x + dx - 11, y - 51 + eyebrow), (x + dx + 9, y - 51 - eyebrow)], INK, 2)
    if emotion == "happy":
        draw.arc(box((x - 18, y - 28, x + 18, y - 1)), 5, 175, fill=INK, width=q(3))
    elif emotion in {"surprised", "curious"}:
        ellipse(draw, (x - 5, y - 19, x + 5, y - 6), IVORY, INK, 2)
    elif emotion == "worried":
        draw.arc(box((x - 16, y - 14, x + 16, y + 12)), 186, 355, fill=INK, width=q(3))
    else:
        line(draw, [(x - 11, y - 10), (x + 11, y - 10)], INK, 2)
    if action == "rush":
        for dx in (-78, -100):
            line(draw, [(x + dx, y + 35), (x + dx - 20, y + 35)], BLUE, 3)


def caption(draw, text):
    text = text.strip()[:55]
    face = font(25, True)
    while draw.textlength(text, font=face) > q(700) and len(text) > 8:
        text = text[:-2]
    if text != text.strip():
        text = text.strip()
    width = draw.textlength(text, font=face)
    left = (WIDTH - width) / 2
    rect(draw, ((left - q(22)) / S, 462, (left + width + q(22)) / S, 511), IVORY, None, 0, 12)
    draw.text((round(left), q(468)), text, font=face, fill=INK)


def draw_frame(scene, progress, number, total, script):
    image = Image.new("RGB", (WIDTH, HEIGHT), PAPER)
    draw = ImageDraw.Draw(image)
    background(draw, scene["setting"], progress)
    prop(draw, scene["prop"], progress)
    character(draw, scene, progress)
    rect(draw, (25, 21, 479, 67), IVORY, None, 0, 11)
    heading = script["title"][:38]
    draw.text((q(43), q(27)), heading, font=font(22, True), fill=INK)
    rect(draw, (846, 25, 924, 66), IVORY, None, 0, 12)
    draw.text((q(862), q(31)), f"{number}/{total}", font=font(18, True), fill=INK)
    caption(draw, scene["caption"])
    return image


def portrait_background(draw, setting, visual_event=None):
    indoor = setting in {"bedroom", "kitchen", "office", "classroom", "cafe"}
    if indoor:
        wall, floor = {
            "bedroom": ("#eee2d2", "#bf9c79"),
            "kitchen": ("#e3ecdf", "#c6ac8d"),
            "office": ("#e2e9e5", "#baa18a"),
            "classroom": ("#f0e3ca", "#b8946f"),
            "cafe": ("#f2ddc9", "#a9795e"),
        }[setting]
        rect(draw, (0, 0, 540, 780), wall)
        rect(draw, (0, 780, 540, 960), floor)
        line(draw, [(0, 780), (540, 780)], "#84695c", 3)
        rect(draw, (28, 258, 195, 518), IVORY, INK, 3, 9)
        rect(draw, (38, 268, 185, 508), "#b8dbe1", None, 0, 3)
        line(draw, [(112, 268), (112, 508)], INK, 3)
        line(draw, [(38, 387), (185, 387)], INK, 3)
        ellipse(draw, (93, 307, 150, 364), "#fff2b8")
        if setting == "bedroom":
            rect(draw, (4, 684, 231, 803), "#8ba7ad", INK, 3, 13)
            rect(draw, (12, 674, 91, 705), IVORY, INK, 2, 9)
            rect(draw, (0, 792, 248, 830), "#d09986", INK, 3, 5)
        elif setting == "kitchen":
            rect(draw, (348, 683, 540, 784), "#aa876d", INK, 3, 5)
            rect(draw, (348, 654, 540, 684), IVORY, INK, 2, 3)
            rect(draw, (346, 288, 526, 475), "#a4c1ab", INK, 3, 7)
        elif setting == "office":
            rect(draw, (340, 692, 540, 716), "#967e68", INK, 3, 4)
            line(draw, [(363, 716), (363, 796)], INK, 5)
            if not visual_event:
                rect(draw, (393, 608, 501, 692), "#6d8190", INK, 3, 6)
                rect(draw, (405, 619, 489, 677), "#dcebec", None, 0, 2)
        elif setting == "classroom":
            rect(draw, (286, 273, 522, 516), "#587568", INK, 4, 4)
            line(draw, [(306, 480), (486, 480)], IVORY, 2)
            rect(draw, (305, 697, 540, 723), "#ac8565", INK, 2, 4)
        elif setting == "cafe":
            rect(draw, (350, 677, 540, 788), "#aa785f", INK, 3, 6)
            rect(draw, (348, 664, 540, 689), "#e1bd97", INK, 2, 3)
    elif setting == "park":
        rect(draw, (0, 0, 540, 790), "#bfe0e8")
        ellipse(draw, (390, 188, 501, 299), "#fff0ad")
        ellipse(draw, (-138, 673, 311, 1007), "#a2c595")
        ellipse(draw, (234, 628, 758, 1015), "#79ac82")
        polygon(draw, [(253, 960), (478, 960), (360, 722)], "#dec9a7", None)
        for x, y in ((63, 609), (498, 581)):
            rect(draw, (x - 9, y, x + 9, 784), "#83694f")
            ellipse(draw, (x - 77, y - 105, x + 75, y + 60), "#6da478")
            ellipse(draw, (x - 53, y - 126, x + 53, y + 9), "#83b681")
    else:
        rect(draw, (0, 0, 540, 790), "#c5e2e9")
        ellipse(draw, (401, 184, 494, 277), "#fff0ad")
        for x, height, color in ((-21, 370, "#aab7b5"), (139, 468, "#c1a99c"), (370, 414, "#a4b7b9")):
            rect(draw, (x, 790 - height, x + 171, 790), color, INK, 2, 2)
            for yy in (790 - height + 64, 790 - height + 156):
                rect(draw, (x + 30, yy, x + 73, yy + 58), "#f8eaba", None, 0, 2)
        rect(draw, (0, 790, 540, 960), "#aaa39b")
        rect(draw, (0, 767, 540, 792), "#e7d6b4")


def portrait_caption(draw, text):
    face = font(28, True)
    words = text.strip().split()
    rows = []
    row = ""
    for word in words:
        candidate = (row + " " + word).strip()
        if row and draw.textlength(candidate, font=face) > q(450):
            rows.append(row)
            row = word
        else:
            row = candidate
    if row:
        rows.append(row)
    rows = rows[:2]
    top = 848 if len(rows) == 1 else 824
    rect(draw, (25, top, 515, 930), IVORY, None, 0, 17)
    for index, row in enumerate(rows):
        width = draw.textlength(row, font=face)
        draw.text(((PORTRAIT_WIDTH - width) / 2, q(top + 15 + index * 44)), row, font=face, fill=INK)


def _flat_phone(draw, x=443, y=718):
    rect(draw, (x - 70, y - 20, x + 70, y + 18), "#465762", INK, 3, 8)
    rect(draw, (x - 56, y - 12, x + 56, y + 10), "#cce8e1", None, 0, 4)


def _cover_cup(draw, x, y):
    # A wide upside-down cup can visibly cover the phone.
    polygon(draw, [(x - 82, y - 72), (x + 82, y - 72), (x + 70, y + 27), (x - 70, y + 27)], CORAL)
    ellipse(draw, (x - 82, y - 86, x + 82, y - 58), "#f5d5bb", INK, 3)
    line(draw, [(x - 69, y + 25), (x + 69, y + 25)], INK, 3)


def _small_cup(draw, x, y):
    polygon(draw, [(x - 38, y - 46), (x + 38, y - 46), (x + 31, y + 19), (x - 31, y + 19)], CORAL)
    ellipse(draw, (x - 38, y - 53, x + 38, y - 37), "#f5d5bb", INK, 2)


def _door(draw):
    rect(draw, (359, 353, 534, 785), "#7d9da6", INK, 4, 5)
    rect(draw, (372, 366, 521, 773), "#9db9bf", INK, 2, 4)
    rect(draw, (384, 397, 509, 512), "#aac5c8", INK, 2, 3)
    ellipse(draw, (490, 582, 508, 600), "#eac17c", INK, 2)


def _written_note(draw, text, x=437, y=525, size=18):
    rect(draw, (x - 70, y - 54, x + 70, y + 74), "#faedb8", INK, 2, 3)
    rows = text.split("|")
    for n, row in enumerate(rows):
        draw.text((q(x - 56), q(y - 30 + n * 29)), row, font=font(size, True), fill=INK)


def story_event(draw, scene, progress):
    event = scene.get("visual_event")
    if event == "phone_buzz":
        prop(draw, "phone", progress, 443, 613)
        radius = 63 + 14 * math.sin(progress * 5 * math.pi) ** 2
        draw.arc(box((443 - radius, 613 - radius, 443 + radius, 613 + radius)), 280, 345,
                 fill=CORAL, width=q(4))
        draw.arc(box((443 - radius, 613 - radius, 443 + radius, 613 + radius)), 100, 165,
                 fill=CORAL, width=q(4))
    elif event == "phone_hide":
        _flat_phone(draw)
        _cover_cup(draw, 443, 556 + min(1, progress * 1.5) * 165)
    elif event == "search_plant":
        prop(draw, "plant", progress, 408, 637)
        _small_cup(draw, 501, 706)
        ellipse(draw, (393, 628, 400, 636), INK)
        ellipse(draw, (416, 628, 423, 636), INK)
        line(draw, [(397, 646), (418, 646)], INK, 2)
        draw.text((q(363), q(489)), "TALK!", font=font(25, True), fill=CORAL)
    elif event == "drawer_search":
        rect(draw, (359, 718, 540, 804), "#ae8f70", INK, 3, 4)
        rect(draw, (364, 720, 540, 776), IVORY, INK, 3, 4)
        rect(draw, (375, 772, 540, 804 + 33 * progress), "#c6a181", INK, 3, 4)
        ellipse(draw, (449, 787, 464, 801), "#e2c687", INK, 2)
        cup_x = 501 - 15 * progress + 5 * math.sin(progress * 19 * math.pi)
        _small_cup(draw, cup_x, 671)
        if progress > 0.35:
            draw.arc(box((cup_x - 58, 600, cup_x + 58, 715)), 265, 335, fill=CORAL, width=q(3))
    elif event == "cup_reveal":
        _flat_phone(draw)
        if progress < 0.7:
            _cover_cup(draw, 443, 720 - 178 * min(1, progress * 1.4))
        if progress < 0.45:
            draw.text((q(381), q(532)), "BUZZ!", font=font(22, True), fill=CORAL)
    elif event == "books_ready":
        prop(draw, "book", progress, 417, 634)
        prop(draw, "backpack", progress, 507, 689)
    elif event == "bag_packed":
        prop(draw, "backpack", progress, 431, 651)
        if progress < 0.45:
            prop(draw, "book", progress, 430, 503 + 157 * progress)
    elif event == "bag_left":
        prop(draw, "backpack", progress, 83, 716)
        line(draw, [(52, 815), (145, 815)], INK, 3)
    elif event == "empty_hands":
        draw.text((q(330), q(507)), "?", font=font(70, True), fill=CORAL)
    elif event == "bag_waiting":
        prop(draw, "backpack", progress, 421, 649)
        ellipse(draw, (389, 618, 397, 629), INK)
        ellipse(draw, (443, 618, 451, 629), INK)
        draw.arc(box((397, 638, 444, 670)), 10, 170, fill=INK, width=q(3))
    elif event in {"note_write", "note_stick", "note_read", "note_rewrite"}:
        if event in {"note_stick", "note_read"}:
            _door(draw)
            _written_note(draw, "DON'T|FORGET IT", 442, 501, 17)
        elif event == "note_rewrite":
            _written_note(draw, "WRITE WHAT|IT MEANS", 432, 642, 16)
        else:
            _written_note(draw, "DON'T|FORGET IT", 432, 642, 17)
    elif event == "search_items":
        prop(draw, "phone", progress, 392, 580)
        prop(draw, "shoes", progress, 441, 754)
        prop(draw, "book", progress, 493, 586)
    else:
        prop(draw, scene["prop"], progress, 424 if scene["action"] in {"plan", "point"} else 449, 632)


def draw_frame_portrait(scene, progress, number, total, script):
    image = Image.new("RGB", (PORTRAIT_WIDTH, PORTRAIT_HEIGHT), PAPER)
    draw = ImageDraw.Draw(image)
    portrait_background(draw, scene["setting"], scene.get("visual_event"))
    story_event(draw, scene, progress)
    actor = {**scene, "expression": "happy"} if scene.get("visual_event") == "cup_reveal" and progress >= 0.7 else scene
    character(draw, actor, progress, x=242, y=524, travel=48)
    if scene.get("visual_event") == "cup_reveal" and progress >= 0.7:
        _small_cup(draw, 242, 423)
    rect(draw, (22, 31, 518, 114), IVORY, None, 0, 15)
    title = script["title"][:42]
    title_font = font(25, True)
    if draw.textlength(title, font=title_font) > q(455):
        midpoint = len(title) // 2
        split = min(range(max(1, midpoint - 12), min(len(title), midpoint + 13)),
                    key=lambda i: abs(i - midpoint) if title[i] == " " else 1000)
        title_lines = [title[:split].strip(), title[split:].strip()]
    else:
        title_lines = [title]
    for index, row in enumerate(title_lines):
        draw.text((q(41), q(40 + 39 * index)), row, font=title_font, fill=INK)
    rect(draw, (411, 141, 518, 191), IVORY, None, 0, 12)
    draw.text((q(433), q(149)), f"{number}/{total}", font=font(19, True), fill=INK)
    final_caption = "A place he can't lose" if scene.get("visual_event") == "cup_reveal" and progress >= 0.7 else scene["caption"]
    portrait_caption(draw, final_caption)
    return image
