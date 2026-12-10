"""
Coloured player indicators. In NHL each human player has a coloured ring under their skater and a
name tag below it ('X MACKINNON'). The ring colour tells which user it is, the tag which hockey
player that user is skating with right now. This finds the ring of each configured colour; the
tag under it is then read by OCR.
"""
from __future__ import annotations

# Hue bands on Pillow's 0–255 HSV scale, measured on EA NHL rings.
NAMED_HUES: dict[str, tuple[tuple[int, int], ...]] = {
    "red": ((233, 256), (0, 10)),  # on hazy video the red ring looks pinkish (hue ~240)
    "orange": ((10, 28),),
    "yellow": ((8, 52),),  # on video the yellow ring often looks orange: still yellow
    "green": ((52, 108),),
    "cyan": ((108, 142),),
    "blue": ((142, 185),),
    "pink": ((215, 233),),
}

COLOR_NAMES_SK = {"red": "červený", "orange": "oranžový", "yellow": "žltý", "green": "zelený", "cyan": "tyrkysový",
                  "blue": "modrý", "pink": "ružový"}

WORK_WIDTH = 919  # rings are searched on a half-size copy of a 1080p frame


def hue_band(color: str) -> tuple[tuple[int, int], ...]:
    """'green' or '#22cc44' → hue ranges. Raises ValueError for anything else."""
    c = color.strip().lower()
    if c in NAMED_HUES:
        return NAMED_HUES[c]
    if c.startswith("#") and len(c) == 7:
        import colorsys

        r, g, b = (int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))
        h = int(colorsys.rgb_to_hsv(r, g, b)[0] * 255)
        lo, hi = h - 12, h + 12
        if lo < 0:
            return ((0, hi), (256 + lo, 256))
        if hi > 256:
            return ((lo, 256), (0, hi - 256))
        return ((lo, hi),)
    raise ValueError(f"neznáma farba '{color}' (použi {', '.join(NAMED_HUES)} alebo #rrggbb)")


def _components(mask) -> list[tuple[int, int, int, int, int]]:
    """Bounding boxes (x0, y0, x1, y1, pixel count) of the white blobs in a mask."""
    w, _ = mask.size
    data = bytearray(mask.tobytes())
    out = []
    size = len(data)
    i = -1
    while True:
        # Jump to the next white pixel in C (bytearray.find) instead of looking at every pixel in Python.
        i = data.find(255, i + 1)
        if i < 0:
            break
        stack, data[i] = [i], 0
        x0 = y0 = 10 ** 9
        x1 = y1 = n = 0
        while stack:
            j = stack.pop()
            x, y = j % w, j // w
            x0, y0, x1, y1, n = min(x0, x), min(y0, y), max(x1, x), max(y1, y), n + 1
            for k in (j - 1, j + 1, j - w, j + w):
                if 0 <= k < size and data[k] and abs(k % w - x) <= 1:
                    data[k] = 0
                    stack.append(k)
        out.append((x0, y0, x1, y1, n))
    return out


def _share(mask, box) -> float:
    """Share of white pixels of a mask inside a box (clipped to the mask)."""
    w, h = mask.size
    x0, y0, x1, y1 = max(box[0], 0), max(box[1], 0), min(box[2], w), min(box[3], h)
    if x1 <= x0 or y1 <= y0:
        return 0.0
    data = mask.crop((x0, y0, x1, y1)).tobytes()
    return data.count(255) / len(data)


def _in_bands(h: int, ranges) -> bool:
    return any(lo <= h < hi for lo, hi in ranges)


def find_rings_by_bars(image, colors: dict[str, tuple[tuple[int, int], ...]]) -> dict[str, tuple[float, float, float, float]]:
    """
    Newer EA NHL draws a green stamina bar under every ring: find the bars (all rings at once), then read
    each ring's colour from the front half of the ellipse just above its bar, where the legs don't cover it.
    A ring hidden behind another player (no clear colour) is skipped. Returns the name-tag box per colour.
    """
    from PIL import ImageChops

    W, H = image.size
    scale = W / WORK_WIDTH
    small = image.convert("RGB").resize((WORK_WIDTH, max(int(H / scale), 1)))
    sw, sh = small.size
    hsv = small.convert("HSV")
    hue, sat, val = hsv.split()
    green = ImageChops.multiply(hue.point(lambda p: 255 if 55 <= p < 100 else 0),
                                sat.point(lambda p: 255 if p > 60 else 0))
    green = ImageChops.multiply(green, val.point(lambda p: 255 if p > 80 else 0))
    px = hsv.load()
    best: dict[str, tuple[int, tuple]] = {}
    for x0, y0, x1, y1, n in _components(green):
        bw, bh = x1 - x0 + 1, y1 - y0 + 1
        if not (13 <= bw <= 60 and bh <= 10 and bw / bh >= 2.5):  # (narrower: the bottom of an A button)
            continue
        if y0 < sh * 0.10 or y1 > sh * 0.90 or (y1 > sh * 0.74 and (x1 < sw * 0.14 or x0 > sw * 0.86)):
            continue  # HUD, the line-change panels
        b = max(bw, 20)
        cx, rx, ry = (x0 + x1) / 2, 0.72 * b, 0.42 * b
        cy = y0 - ry
        counts = dict.fromkeys(colors, 0)
        for x in range(int(cx - rx * 1.2), int(cx + rx * 1.2) + 1):
            for y in range(int(cy - 0.2 * ry), y0):
                if not (0 <= x < sw and 0 <= y < sh):
                    continue
                if not 0.7 <= ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1.35:
                    continue
                h, s_, v = px[x, y]
                if s_ <= 20 or v <= 90:
                    continue
                for name, ranges in colors.items():
                    if _in_bands(h, ranges):
                        counts[name] += 1
        ranked = sorted(counts.items(), key=lambda kv: -kv[1])
        if not ranked or ranked[0][1] < 12 or (len(ranked) > 1 and ranked[0][1] < 2 * ranked[1][1]):
            continue  # no clear colour: hidden behind a player, or no ring at all (a goalie's bar)
        name, count = ranked[0]
        left, top = max(cx - 65, 0), y1 + 1
        right, bottom = min(cx + 75, sw), min(y1 + 22, sh)
        box = (left / sw, top / sh, (right - left) / sw, (bottom - top) / sh)
        if name not in best or count > best[name][0]:
            best[name] = (count, box)
    return {name: box for name, (_, box) in best.items()}


def find_rings(image, colors: dict[str, tuple[tuple[int, int], ...]]) -> dict[str, tuple[float, float, float, float]]:
    """
    Every user's ring: by the stamina bars first (find_rings_by_bars), then, for colours not found that
    way (older footage has no bars), by the colour alone (find_rings_by_color).
    """
    found = find_rings_by_bars(image, colors)
    rest = {k: v for k, v in colors.items() if k not in found}
    if rest:
        found.update(find_rings_by_color(image, rest))
    return found


def find_rings_by_color(image, colors: dict[str, tuple[tuple[int, int], ...]]) -> dict[str, tuple[float, float, float, float]]:
    """
    For each colour, where its name tag probably is, as (x, y, w, h) fractions of the frame:
    just under the most ring-like blob of that colour (an ellipse about 2–4x wider than tall,
    hollow). Lines on the ice and the HUD at the top and bottom are ignored.
    """
    from PIL import ImageChops, ImageFilter

    W, H = image.size
    scale = W / WORK_WIDTH
    small = image.convert("RGB").resize((WORK_WIDTH, max(int(H / scale), 1)))
    sw, sh = small.size
    hue, sat, val = small.convert("HSV").split()
    # Rings are thin and lose colour in video compression: a low saturation threshold, with the
    # crowd (just as colourful) ruled out by requiring ice around the ring.
    vivid = ImageChops.multiply(sat.point(lambda p: 255 if p > 25 else 0),
                                val.point(lambda p: 255 if p > 90 else 0))
    ice = ImageChops.multiply(sat.point(lambda p: 255 if p < 35 else 0),
                              val.point(lambda p: 255 if p > 110 else 0))
    found = {}
    for name, ranges in colors.items():
        band = None
        for lo, hi in ranges:
            part = hue.point(lambda p, lo=lo, hi=hi: 255 if lo <= p < hi else 0)
            band = part if band is None else ImageChops.lighter(band, part)
        mask = ImageChops.multiply(band, vivid).filter(ImageFilter.MaxFilter(5))  # close dashed rings
        best = None
        for x0, y0, x1, y1, n in _components(mask):
            bw, bh = x1 - x0 + 1, y1 - y0 + 1
            # A ring is a hollow ellipse; the stamina bar under every ring is a filled arc (fill > 0.7).
            if not (25 <= bw <= 100 and 10 <= bh <= 45 and 1.2 <= bw / bh <= 4.5 and n / (bw * bh) < 0.7):
                continue
            if y0 < sh * 0.10 or y1 > sh * 0.90:
                continue  # scoreboard / controlled-player box
            if y1 > sh * 0.74 and (x1 < sw * 0.14 or x0 > sw * 0.86):
                continue  # the line-change panels in the bottom corners
            if _share(ice, (x0 - bw // 2, y0 - bh // 2, x1 + bw // 2, y1 + bh // 2)) < 0.5:
                continue  # not on the ice: the crowd, the benches, the boards
            if best is None or n > best[4]:
                best = (x0, y0, x1, y1, n)
        if best:
            x0, _, x1, y1, _ = best
            cx = (x0 + x1) / 2
            left, top = max(cx - 65, 0), y1 + 1
            right, bottom = min(cx + 75, sw), min(y1 + 22, sh)
            found[name] = (left / sw, top / sh, (right - left) / sw, (bottom - top) / sh)
    return found


def tag_name(text: str | None) -> str | None:
    """'DX DISPOSABLE' / 'X MACKINNON' → the name: the longest word of 3+ letters."""
    if not text:
        return None
    import re

    words = [w for w in re.findall(r"[^\W\d_]{3,}", text)
             if w.upper() not in NOT_NAMES and len(set(w.upper())) > 1]
    return max(words, key=len) if words else None


# Words that are painted on the ice or boards, or belong to the line-change panel, next to the rings.
NOT_NAMES = {"DX", "PRESSURE", "FWD", "DEF", "DISCOVER", "EDGE", "ADVANCED", "STATS", "ARENA", "ROGERS",
             "SPORTS", "APP", "NHL", "OFFICIAL", "CREDIT", "CARD", "THE"}


def resolve_colors(raw: dict, users: list[dict]) -> tuple[dict[int, str], list[str]]:
    """The [colors] config section ("Michal" = "green") → {userId: colour}, plus warnings."""
    out: dict[int, str] = {}
    warnings: list[str] = []
    for who, color in (raw or {}).items():
        q = str(who).strip().lower()
        user = next((u for u in users if u["name"].lower() == q or str(u["userId"]) == q), None) \
            or next((u for u in users if q and q in u["name"].lower()), None)
        if not user:
            warnings.append(f"Farba pre '{who}': používateľ nie je v sezóne.")
            continue
        try:
            hue_band(str(color))
        except ValueError as exc:
            warnings.append(f"Farba pre '{who}': {exc}")
            continue
        out[user["userId"]] = str(color)
    return out, warnings
