"""CPU-only editorial motion graphics for sourced history and news briefs."""

import math
import re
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


@lru_cache(maxsize=120)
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
    return rows if max_lines is None else rows[:max_lines]


@lru_cache(maxsize=1024)
def fitted(text, width, size, minimum, lines):
    """Never silently drop the last line, word, date or unit."""
    for pt in range(size, minimum - 1, -1):
        font = face(pt, True)
        rows = wrap(ImageDraw.Draw(background()), text, font, width, None)
        if rows and len(rows) <= lines and all(font.getlength(row) <= width for row in rows):
            return font, tuple(rows)
    raise ValueError("Text does not fit the phone layout. Shorten this label or phrase.")


@lru_cache(maxsize=256)
def phrases(text):
    """Break on punctuation where possible, with a cost for short trailing cues."""
    words = text.split()
    if not words:
        raise ValueError("Empty spoken line")
    best = {len(words): (0, [])}
    for i in reversed(range(len(words))):
        options = []
        for j in range(i+1, min(i+8, len(words))+1):
            if j not in best:
                continue
            phrase = " ".join(words[i:j])
            # Only fit the chosen lines at full size. Most candidate breaks
            # are discarded, so measure them once at the minimum size.
            if len(wrap(ImageDraw.Draw(background()), phrase, face(32, True), 548, None)) > 2:
                continue
            cost = (j-i-6)**2 + (15 if j-i == 1 else 0)
            if j != len(words) and not phrase.endswith((".", "!", "?", ",", ";", ":")):
                cost += 7
            cost += 14 * sum(w.endswith((".", "?", "!")) for w in words[i:j-1])
            options.append((cost+best[j][0], [phrase, *best[j][1]]))
        if options:
            best[i] = min(options, key=lambda item: item[0])
    if 0 not in best:
        raise ValueError("A spoken word is too wide for the mobile captions")
    chunks = best[0][1]
    for line in chunks:
        fitted(line, 548, 40, 32, 2)
    weights = [sum(max(2, len(re.sub(r"[^\w]", "", w)))**.5 for w in line.split())
               + (.55 if line.endswith((".", "!", "?")) else 0) for line in chunks]
    total = sum(weights)
    return tuple((sum(weights[:i])/total, sum(weights[:i+1])/total, line)
                 for i, line in enumerate(chunks))


def block(draw, text, box, size, minimum, lines, color=CREAM):
    x, y, w, h = box
    font, rows = fitted(text, w, size, minimum, lines)
    step = int(font.size*1.17)
    for i, row in enumerate(rows):
        draw.text((x+w//2, y+h//2+int((i-(len(rows)-1)/2)*step)), row,
                  font=font, fill=color, anchor="mm")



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
    round_box(draw, (53, 365, 667, 805), PANEL, "#46617B")
    for i in range(31):
        x = 105 + i*17
        draw.line((x, 425, x, 425-(21 if i%5 == 0 else 10)),
                  fill=GOLD if i <= 30*ease(p*1.7) else "#536C83", width=4)
    block(draw, scene["value"], (75, 440, 570, 175), 136, 48, 1, GOLD)
    draw.line((300, 627, 420, 627), fill=TEAL, width=4)
    block(draw, scene["body"], (90, 644, 540, 137), 33, 22, 4)


def timeline_visual(draw, p, scene):
    points = scene["points"]
    for i, label in enumerate(points):
        y = 585 + (i-(len(points)-1)/2)*162
        active = p >= i / len(points)
        if i:
            draw.line((102, y-162, 102, y), fill="#425B76", width=5)
            draw.line((102, y-162, 102, y-162+162*ease(p*len(points)-i+1)), fill=TEAL, width=5)
        round_box(draw, (156, y-66, 672, y+66), PANEL, TEAL if active else "#425B76")
        block(draw, label, (170, y-57, 488, 114), 36, 24, 2, CREAM if active else MUTED)
    for i in range(len(points)):
        y = 585 + (i-(len(points)-1)/2)*162
        active = p >= i / len(points)
        draw.ellipse((68, y-34, 136, y+34), fill=TEAL if active else "#425B76")
        draw.text((102,y), str(i+1), font=face(31,True), fill=NAVY if active else CREAM, anchor="mm")


def document_visual(draw, p, scene):
    # A typeset summary. Avoid invented document seals or fake quotations.
    y = int(385+30*(1-ease(p*4)))
    round_box(draw, (88, y+14, 650, y+417), "#0B1521", radius=14)
    round_box(draw, (70, y, 632, y+400), CREAM, radius=14)
    draw.polygon([(562,y),(632,y+70),(562,y+70)], fill="#D3C9B5")
    draw.text((112,y+40), "CONTEXT   /   BRIEF", font=face(24,True), fill="#43576C")
    draw.line((112,y+96,582,y+96), fill="#C5BBA6", width=3)
    block(draw, scene["body"], (108,y+110,486,228), 37, 24, 6, NAVY)
    draw.line((112,y+355,112+460*ease(p*1.6),y+355), fill="#BB734E", width=7)


def record_visual(draw, p, scene):
    """Illustrated excerpts for the two archival puzzles, never facsimiles."""
    telegram = scene["visual"] == "telegram"
    ink = "#24354C"
    rust = "#A74229"
    round_box(draw, (80, 362, 664, 826), "#0A1422", radius=12)
    round_box(draw, (64, 346, 648, 810), CREAM, radius=12)
    for x in range(88, 634, 26):
        draw.ellipse((x, 359, x+7, 366), fill="#C8BDA8")
    label = "TELEGRAM" if telegram else "UN CHARTER"
    centered(draw, label, 398, face(44, True), ink)
    centered(draw, "ILLUSTRATION", 458, face(22, True), "#655A4A")
    draw.line((103, 510, 610, 510), fill=ink, width=3)
    if telegram:
        centered(draw, "57 seconds", 549, face(55, True), ink)
        draw.line((207, 616, 207+305*ease(p*4), 616), fill=rust, width=6)
        if p > .5:
            centered(draw, "Orevelle", 681, face(53, True), rust)
            draw.ellipse((196,659,524,767), outline=rust, width=4)
    else:
        for y, length in ((549,430), (586,485), (623,365)):
            draw.line((110,y,110+length,y), fill="#ABAB9E", width=9)
        draw.line((127, 755, 586, 755), fill=ink, width=3)
        if p > .68:
            centered(draw, "POLAND", 683, face(49, True), rust)
        draw.arc((91, 654, 615, 785), -90, -90+359*ease((p-.2)*2), fill=rust, width=5)


def quote_visual(draw, p, scene):
    round_box(draw, (72, 378, 648, 803), PANEL, "#4B6680")
    draw.text((100, 355), chr(8220), font=face(130, True), fill=GOLD)
    block(draw, scene["quote"], (108, 478, 504, 269), 52, 27, 4)
    draw.line((117, 759, 117+440*ease(p), 759), fill=GOLD, width=7)


def compare_visual(draw, p, scene):
    for i, key in enumerate(("left", "right")):
        y = 368+i*237
        color = (GOLD, TEAL)[i]
        round_box(draw, (65, y, 655, y+194), PANEL, color)
        block(draw, scene[key], (90,y+12,540,165), 63, 27, 3)
        draw.line((140,y+173,140+440*ease((p-i*.36)*3),y+173),fill=color,width=5)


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


def accuracy_visual(draw, p, scene):
    # Schematic street grid. The two endpoint radii use the same scale.
    round_box(draw, (71, 319, 649, 859), PANEL)
    for x in range(103, 635, 64):
        draw.line((x,340,x,780), fill="#425972", width=4)
    for y in range(356, 775, 64):
        draw.line((87,y,634,y), fill="#425972", width=4)
    draw.line((90,722,615,390), fill="#617B91", width=8)
    draw.ellipse((160,360,560,760), outline=GOLD, width=4)
    reveal = bool(scene.get("reveal"))
    radius = 200 - round(160*ease((p-.39)/.34 if reveal else p/.6))
    draw.ellipse((360-radius,560-radius,360+radius,560+radius), outline=TEAL, width=6)
    draw.ellipse((344,544,376,576), fill=CREAM, outline=NAVY, width=5)
    if reveal:
        draw.text((245,810), "100 m", anchor="mm", font=face(34,True), fill=GOLD)
        if p >= .73:
            draw.text((475,810), "~20 m", anchor="mm", font=face(34,True), fill=TEAL)
    else:
        centered(draw, "POSITION ERROR  /  ILLUSTRATION", 800, face(23,True), CREAM)


VISUALS = {"accuracy": accuracy_visual, "telegram": record_visual, "signature": record_visual,
           "distances": distances_visual, "members": members_visual, "orbit": orbit_visual,
           "clock": clock_visual, "succession": succession_visual,
           "ultimatum": ultimatum_visual, "harbor": harbor_visual,
           "outcome": outcome_visual, "stat": stat_visual,
           "timeline": timeline_visual, "document": document_visual,
           "quote": quote_visual, "compare": compare_visual}


def draw_editorial_frame(scene, progress, number, total, script, cue=None):
    p = max(0, min(1, progress))
    accent = GOLD if script.get("category") == "history" else TEAL
    image = background().copy()
    # Draw the subject in its original coordinate system, then inset it for the Shorts controls.
    layer = Image.new("RGBA", (W, 900))
    VISUALS[scene["visual"]](ImageDraw.Draw(layer), p, scene)
    subject = layer.crop((0, 290, 720, 890)).resize((606,505), Image.Resampling.BILINEAR)
    image.paste(subject, (32,306), subject)
    draw = ImageDraw.Draw(image)
    # Small globe and wordmark. Keep the top and bottom clear of essential story details.
    draw.ellipse((46,79,80,113), outline=accent, width=2)
    draw.ellipse((55,79,71,113), outline=accent, width=2)
    draw.line((46,96,80,96), fill=accent, width=2)
    draw.text((94,96), "WORLD IN CONTEXT", font=face(23,True), fill=CREAM, anchor="lm")
    date = script.get("date","")
    if date:
        font, _ = fitted(date, 242, 21, 15, 1)
        draw.text((620,96),date,font=font, fill=MUTED, anchor="rm")
    for i in range(total):
        x = 46 + i*580//total
        width = 580//total-8
        draw.rounded_rectangle((x,136,x+width,142),radius=3,fill="#44607A")
        if i < number:
            draw.rounded_rectangle((x,136,x+int(width*(p if i == number-1 else 1)),142),
                                   radius=3,fill=accent)
    block(draw, scene["headline"], (45,162,580,142), 53, 32, 3)
    line = cue or next((text for _, end, text in phrases(scene["narration"]) if p < end),
                       phrases(scene["narration"])[-1][2])
    round_box(draw, (36, 835, 632, 1036), "#0D1928", "#40556D", 22, 2)
    marker = scene["marker"].upper()
    font, _ = fitted(marker, 545, 22, 16, 1)
    draw.text((334,871),marker,font=font,fill=accent,anchor="mm")
    block(draw,line,(60,897,548,110),40,32,2)
    source = source_label(script,scene)
    font, _ = fitted(source, 488, 21, 14, 1)
    draw.text((48,1075),source,font=font,fill=MUTED,anchor="lm")
    draw.text((618,1075),f"{number:02d} / {total:02d}",font=face(19,True),fill=accent,anchor="rm")
    return image
