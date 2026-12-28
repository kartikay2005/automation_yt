"""CPU-only editorial motion graphics for sourced history and news briefs."""

import math
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlparse

from PIL import Image, ImageDraw, ImageFont


W, H = 720, 1280
NAVY = "#101B2C"
PANEL = "#23364E"
CREAM = "#F6F0E4"
MUTED = "#B8C8D7"
GOLD = "#F2C66D"
CORAL = "#F27D71"
TEAL = "#6ED6C3"


@lru_cache(maxsize=1)
def background():
    image = Image.new("RGB", (W, H), NAVY)
    draw = ImageDraw.Draw(image)
    for y in range(H):
        t = y / H
        draw.line((0, y, W, y), fill=(int(16 + 15*t), int(27 + 23*t), int(44 + 31*t)))
    for x in range(0, W, 45):
        draw.line((x, 0, x, H), fill="#20364D", width=1)
    for y in range(0, H, 45):
        draw.line((0, y, W, y), fill="#20364D", width=1)
    return image


@lru_cache(maxsize=32)
def face(size, bold=False):
    names = (["C:/Windows/Fonts/arialbd.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
             if bold else ["C:/Windows/Fonts/arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"])
    for name in names:
        if Path(name).is_file():
            return ImageFont.truetype(name, size)
    return ImageFont.load_default()


def ease(t):
    t = max(0.0, min(1.0, t))
    return t*t*(3 - 2*t)


def wrap(draw, text, font, max_width, max_lines=3):
    rows = []
    current = ""
    for word in text.split():
        candidate = f"{current} {word}".strip()
        if current and draw.textlength(candidate, font=font) > max_width:
            rows.append(current)
            current = word
        else:
            current = candidate
    if current:
        rows.append(current)
    return rows[:max_lines]


def centered(draw, text, y, font, fill):
    draw.text(((W - draw.textlength(text, font=font)) / 2, y), text, font=font, fill=fill)


def round_box(draw, coords, fill, outline=None, radius=24, width=3):
    draw.rounded_rectangle(coords, radius=radius, fill=fill, outline=outline, width=width)


def source_label(script, scene):
    sources = script.get("sources", [])
    index = scene.get("source", 0)
    if isinstance(index, int) and 0 <= index < len(sources):
        item = sources[index]
        return item.get("name") or urlparse(item.get("url", "")).netloc
    return "SOURCE ON FILE"


def clock_visual(draw, p, scene):
    cx, cy = 360, 575
    radius = 178
    draw.ellipse((cx-radius, cy-radius, cx+radius, cy+radius), outline="#43617D", width=14)
    draw.arc((cx-radius, cy-radius, cx+radius, cy+radius), -90, -90 + 300*ease(min(1,p*5)), fill=GOLD, width=15)
    for n in range(12):
        angle = (n / 12) * math.tau
        x1 = cx + math.sin(angle) * 145
        y1 = cy - math.cos(angle) * 145
        x2 = cx + math.sin(angle) * 159
        y2 = cy - math.cos(angle) * 159
        draw.line((x1, y1, x2, y2), fill=MUTED, width=4)
    centered(draw, "38", 478, face(132, True), CREAM)
    centered(draw, "MINUTES", 634, face(34, True), GOLD)
    centered(draw, "commonly cited", 780, face(25), MUTED)


def succession_visual(draw, p, scene):
    step = ease(min(1, p*12))
    left = int(55 - 90*(1-step))
    right = int(380 + 90*(1-step))
    round_box(draw, (left, 407, left+280, 722), PANEL, "#526D86")
    round_box(draw, (right, 407, right+280, 722), PANEL, GOLD)
    draw.ellipse((left+93, 453, left+187, 547), fill=CORAL)
    draw.polygon([(left+88, 487), (left+105, 443), (left+139, 476),
                  (left+172, 443), (left+192, 488)], fill=GOLD)
    draw.text((left+33, 577), "KHALID", font=face(41, True), fill=CREAM)
    draw.text((left+32, 633), "claimed the throne", font=face(24), fill=MUTED)
    draw.ellipse((right+91, 453, right+189, 550), outline=GOLD, width=8)
    draw.text((right+38, 581), "BRITAIN", font=face(33, True), fill=CREAM)
    draw.text((right+28, 634), "wanted another ruler", font=face(22), fill=MUTED)
    if p > 0.42:
        draw.ellipse((332, 546, 388, 602), fill=CORAL)
        draw.text((341, 559), "VS", font=face(23, True), fill=NAVY)


def ultimatum_visual(draw, p, scene):
    offset = int((1-ease(min(1,p*9))) * 80)
    round_box(draw, (94, 363+offset, 626, 757+offset), CREAM, None, 17)
    draw.text((138, 409+offset), "27 AUGUST 1896", font=face(27, True), fill="#526174")
    draw.line((138, 468+offset, 574, 468+offset), fill="#B6C0C4", width=3)
    for y, fraction in ((516, .85), (557, .68), (598, .76)):
        draw.line((139, y+offset, 139+435*fraction*ease(min(1,p*2)), y+offset), fill="#9CAAB2", width=9)
    draw.text((140, 667+offset), "ULTIMATUM", font=face(57, True), fill="#1D3044")
    if p > .38:
        stamp = (430, 372+offset, 599, 510+offset)
        draw.ellipse(stamp, outline=CORAL, width=8)
        draw.text((449, 421+offset), "EXPIRED", font=face(22, True), fill=CORAL)


def harbor_visual(draw, p, scene):
    draw.rectangle((38, 607, 682, 812), fill="#183D59")
    for y in range(622, 799, 34):
        shift = math.sin(p*math.tau*2 + y)*15
        draw.line((60+shift, y, 654+shift, y), fill="#2C6881", width=4)
    draw.polygon([(398, 520), (620, 520), (646, 607), (365, 607)], fill="#D4AD77")
    for x in (418, 460, 502, 544, 586):
        draw.rectangle((x, 471, x+24, 525), fill="#E7D7B6")
    draw.polygon([(380, 470), (509, 405), (632, 470)], fill="#B78569")
    ship_x = 58 + int(p*125)
    draw.polygon([(ship_x, 658), (ship_x+214, 658), (ship_x+181, 695), (ship_x+25, 695)], fill="#0C1829")
    draw.rectangle((ship_x+68, 605, ship_x+159, 660), fill="#23354B")
    draw.line((ship_x+113, 543, ship_x+113, 606), fill=CREAM, width=6)
    if p > .35:
        for n in range(3):
            x = 344 + n*55 + 13*math.sin(p*12+n)
            y = 550 - n*30 - 25*math.sin(p*9+n)
            draw.ellipse((x-18, y-18, x+18, y+18), fill="#D9C2A4")
    centered(draw, "ZANZIBAR HARBOUR", 728, face(28, True), CREAM)


def outcome_visual(draw, p, scene):
    round_box(draw, (63, 398, 657, 734), PANEL, "#4B6680")
    draw.text((102, 435), "THE RECORD", font=face(26, True), fill=GOLD)
    draw.text((100, 484), "38–45", font=face(103, True), fill=CREAM)
    draw.text((106, 610), "minutes in different accounts", font=face(28), fill=MUTED)
    line_width = int(486*ease(min(1,p*2)))
    draw.line((103, 688, 103+line_width, 688), fill=CORAL, width=7)
    if p > .35:
        centered(draw, "But the consequences lasted.", 785, face(30, True), GOLD)


def stat_visual(draw, p, scene):
    round_box(draw, (65, 401, 655, 767), PANEL, "#4B6680")
    centered(draw, "THE KEY NUMBER", 441, face(25, True), TEAL)
    value = scene.get("value", "?")[:12]
    size = 119 if len(value) <= 6 else 75
    centered(draw, value, 513, face(size, True), CREAM)
    draw.line((126, 695, 126+470*ease(p), 695), fill=TEAL, width=12)


def timeline_visual(draw, p, scene):
    points = scene.get("points", ["BEFORE", "EVENT", "AFTER"])[:3]
    draw.line((143, 424, 143, 766), fill="#49647D", width=9)
    draw.line((143, 424, 143, 424+342*ease(p)), fill=TEAL, width=9)
    for i, label in enumerate(points):
        y = 437+i*154
        draw.ellipse((125, y-18, 161, y+18), fill=TEAL if p > i/3 else "#49647D")
        round_box(draw, (187, y-47, 629, y+61), PANEL)
        draw.text((211, y-18), label[:24], font=face(30, True), fill=CREAM)


def document_visual(draw, p, scene):
    offset = int((1-ease(min(1,p*3))) * 90)
    round_box(draw, (112, 380+offset, 608, 775+offset), CREAM, radius=14)
    draw.text((156, 416+offset), "DOCUMENT", font=face(27, True), fill="#556B7C")
    for y, length in ((492, 385), (542, 315), (592, 355), (642, 245)):
        draw.line((157, y+offset, 157+length*ease(min(1,p*2)), y+offset), fill="#9AABB5", width=10)
    if p > .45:
        draw.ellipse((433, 631+offset, 566, 764+offset), outline=CORAL, width=8)
        draw.text((453, 679+offset), "FILED", font=face(24, True), fill=CORAL)


def quote_visual(draw, p, scene):
    round_box(draw, (72, 405, 648, 773), PANEL, "#4B6680")
    draw.text((102, 405), "“", font=face(132, True), fill=GOLD)
    quote = scene.get("quote", scene["body"])
    rows = wrap(draw, quote, face(44, True), 480, 4)
    for i, row in enumerate(rows):
        draw.text((117, 534+i*62), row, font=face(44, True), fill=CREAM)
    draw.line((117, 731, 117+440*ease(p), 731), fill=GOLD, width=7)


def compare_visual(draw, p, scene):
    left = scene.get("left", "BEFORE")[:17]
    right = scene.get("right", "AFTER")[:17]
    round_box(draw, (49, 451, 344, 740), PANEL, "#4B6680")
    round_box(draw, (376, 451, 671, 740), PANEL, TEAL)
    draw.text((72, 491), "BEFORE", font=face(25, True), fill=MUTED)
    draw.text((399, 491), "AFTER", font=face(25, True), fill=MUTED)
    for x, label in ((72, left), (399, right)):
        for i, row in enumerate(wrap(draw, label, face(34, True), 245, 3)):
            draw.text((x, 575+i*47), row, font=face(34, True), fill=CREAM)
    if p > .4:
        draw.polygon([(358, 574), (374, 589), (358, 604)], fill=GOLD)


def distances_visual(draw, p, scene):
    round_box(draw, (48, 372, 672, 814), PANEL)
    centered(draw, "FOUR FLIGHTS  /  FEET", 404, face(23, True), MUTED)
    for i, distance in enumerate((120, 175, 200, 852)):
        y = 500 + i * 80
        draw.text((79, y - 18), f"0{i+1}", font=face(23, True), fill=MUTED)
        width = 398 * distance / 852 * ease((p - i * .14) * 2.5)
        draw.line((146, y, 146 + width, y), fill=TEAL if i < 3 else GOLD, width=21)
        draw.text((559, y - 19), str(distance), font=face(30, True), fill=CREAM)


def members_visual(draw, p, scene):
    round_box(draw, (62, 358, 658, 819), PANEL)
    for i in range(50):
        x, y = 126 + i % 10 * 52, 430 + i // 10 * 51
        draw.ellipse((x-14, y-14, x+14, y+14), fill=TEAL if p * 85 >= i else "#49647D")
    radius = 18 * ease((p - .6) * 4)
    draw.ellipse((213-radius, 746-radius, 213+radius, 746+radius), fill=GOLD)
    if p > .65:
        draw.text((262, 726), "+ POLAND", font=face(34, True), fill=GOLD)


def orbit_visual(draw, p, scene):
    cx, cy = 360, 575
    draw.ellipse((114, 329, 606, 821), outline="#55738D", width=3)
    draw.ellipse((201, 416, 519, 734), fill="#B4C5D2")
    for x, y, r in ((317, 516, 41), (434, 493, 17), (281, 606, 23),
                    (426, 624, 55), (355, 695, 12)):
        draw.ellipse((x-r, y-r, x+r, y+r), fill="#8DA5BB", outline=CREAM, width=2)
    angle = math.tau * p - math.pi / 2
    draw.arc((114, 329, 606, 821), -90, math.degrees(angle), fill=TEAL, width=5)
    x, y = cx + 246 * math.cos(angle), cy + 246 * math.sin(angle)
    draw.ellipse((x-20, y-20, x+20, y+20), fill=NAVY, outline=GOLD, width=3)
    draw.ellipse((x-11, y-11, x+11, y+11), fill=GOLD)
    centered(draw, "COLUMBIA  /  LUNAR ORBIT", 853, face(22, True), GOLD)


VISUALS = {"distances": distances_visual, "members": members_visual, "orbit": orbit_visual,
           "clock": clock_visual, "succession": succession_visual,
           "ultimatum": ultimatum_visual, "harbor": harbor_visual,
           "outcome": outcome_visual, "stat": stat_visual,
           "timeline": timeline_visual, "document": document_visual,
           "quote": quote_visual, "compare": compare_visual}


def draw_editorial_frame(scene, progress, number, total, script):
    image = background().copy()
    draw = ImageDraw.Draw(image)
    p = max(0, min(1, progress))
    accent = GOLD if script.get("category") == "history" else TEAL
    draw.rectangle((0, 0, W, 13), fill=accent)
    draw.text((42, 38), "THE WORLD IN CONTEXT", font=face(22, True), fill=accent)
    draw.text((42, 79), script.get("category", "EXPLAINER").upper(), font=face(20, True), fill=MUTED)
    date = script.get("date", "")
    draw.text((W-42-draw.textlength(date, font=face(21)), 79), date, font=face(21), fill=MUTED)
    width = (W - 84 - 14*(total-1)) // total
    for i in range(total):
        left = 42 + i*(width+14)
        draw.rounded_rectangle((left, 127, left+width, 135), radius=4, fill="#4A647B")
        if i < number-1:
            draw.rounded_rectangle((left, 127, left+width, 135), radius=4, fill=accent)
        elif i == number-1:
            draw.rounded_rectangle((left, 127, left+max(4,round(width*p)), 135), radius=4, fill=accent)
    headline = scene["headline"]
    rows = wrap(draw, headline, face(51, True), 640, 2)
    for i, row in enumerate(rows):
        draw.text((42, 173+i*60), row, font=face(51, True), fill=CREAM)
    VISUALS[scene["visual"]](draw, p, scene)
    round_box(draw, (34, 915, 686, 1161), "#F2EBDD", None, 27)
    draw.rectangle((34, 915, 47, 1161), fill=accent)
    draw.text((70, 945), scene.get("marker", "THE FACT").upper(), font=face(24, True), fill="#B26749")
    for i, row in enumerate(wrap(draw, scene["body"], face(35, True), 570, 3)):
        draw.text((70, 1000+i*46), row, font=face(35, True), fill="#1C2B3D")
    label = "SOURCE  " + source_label(script, scene)
    draw.text((42, 1200), label.upper(), font=face(20, True), fill=MUTED)
    draw.text((625, 1198), f"{number:02d}/{total:02d}", font=face(20, True), fill=accent)
    return image
