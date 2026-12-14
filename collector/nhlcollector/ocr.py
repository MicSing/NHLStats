"""
Reading text from the scoreboard and banners. Tesseract does the OCR (optional: install it with
`brew install tesseract`, `apt install tesseract-ocr` or the Windows installer, plus
`pip install -e ".[ocr]"`). The parsers below are pure functions so they can be tested and tuned
on screenshots from the actual game.
"""
from __future__ import annotations

import logging
import re
import unicodedata

log = logging.getLogger(__name__)

_CLOCK_RE = re.compile(r"(\d{1,2})\s*[:.;]\s*(\d{2})")


def parse_clock(text: str | None) -> str | None:
    """'12:34', '12.34', ' 0:45 ' → 'MM:SS'. Returns None when it isn't a plausible period clock."""
    if not text:
        return None
    cleaned = text.replace("O", "0").replace("o", "0").replace("l", "1").replace("I", "1")
    tenths = re.fullmatch(r"\s*:?\s*(\d{1,2})\.(\d)\.?\s*", cleaned)
    if tenths:  # the last minute: seconds and tenths ('33.2', ':29.3')
        return f"00:{int(tenths.group(1)):02d}" if int(tenths.group(1)) <= 59 else None
    m = _CLOCK_RE.search(cleaned)
    if not m:
        digits = re.sub(r"\D", "", cleaned)
        if len(digits) in (3, 4):  # colon not read: '1234' → 12:34
            m = re.match(r"(\d{1,2})(\d{2})$", digits)
    if not m:
        return None
    minutes, seconds = int(m.group(1)), int(m.group(2))
    if minutes > 20 or seconds > 59:
        return None
    return f"{minutes:02d}:{seconds:02d}"


def parse_period(text: str | None) -> str | None:
    """'1st' → 'P1', '2ND' → 'P2', '3rd' → 'P3', 'OT' → 'OT', 'SO'/'Shootout' → 'SO', 'Final' → 'FINAL'."""
    if not text:
        return None
    t = re.sub(r"[^A-Z0-9/]", "", fold(text).upper())
    if not t:
        return None
    if t.startswith("FIN"):
        return "FINAL"
    if "SO" in t or "SHOOT" in t:
        return "SO"
    if "OT" in t or t.startswith("0T"):
        return "OT"
    m = re.search(r"([123])(ST|ND|RD)?", t) or re.search(r"P([123])", t)
    if m:
        return f"P{m.group(1)}"
    for word, p in (("FIRST", "P1"), ("SECOND", "P2"), ("THIRD", "P3")):
        if word in t:
            return p
    # The digit got lost ('2ND' read as 'IND' or 'aND'): the ordinal ending still tells the period.
    m = re.fullmatch(r"[A-Z]{0,2}(ST|ND|RD)", t)
    if m:
        return {"ST": "P1", "ND": "P2", "RD": "P3"}[m.group(1)]
    return None


def fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


GOAL_WORDS = ("GOAL", "SCORES", "SCORED", "GÓL")
MISS_WORDS = ("SAVE", "SAVED", "MISS", "MISSED", "STOPPED", "NO GOAL", "POST")


def banner_outcome(text: str | None) -> str | None:
    """'goal' / 'miss' / None from a banner's text (used in the shootout)."""
    if not text:
        return None
    t = fold(text).upper()
    if any(w in t for w in MISS_WORDS):
        return "miss"
    if any(w in t for w in GOAL_WORDS):
        return "goal"
    return None


def find_players(text: str | None, roster: list[dict]) -> list[dict]:
    """Roster players whose surname appears in the text, in reading order (scorer first, then assists)."""
    if not text:
        return []
    t = fold(text).upper()
    hits = []
    for p in roster:
        surname = fold(p["surname"]).upper()
        if len(surname) < 3:
            continue
        i = t.find(surname)
        if i < 0 and len(surname) >= 6:
            # tolerate one wrong letter in long names: compare on a sliding window
            i = _fuzzy_find(t, surname)
        if i < 0 and len(surname) >= 6:
            # the banner cut the name short ('LEHKONE', 'BLANKENBUF'): 5+ letters of its start, one may be wrong
            for m in re.finditer(r"[A-Z']{5,}", t):
                w = m.group(0)
                if len(w) < len(surname) and sum(a != b for a, b in zip(w, surname)) <= (len(w) >= 7):
                    i = m.start()
                    break
        if i >= 0:
            hits.append((i, p))
    hits.sort(key=lambda h: h[0])
    seen, ordered = set(), []
    for _, p in hits:
        if p["rosterPlayerId"] not in seen:
            seen.add(p["rosterPlayerId"])
            ordered.append(p)
    return ordered


def _fuzzy_find(text: str, word: str) -> int:
    n = len(word)
    for i in range(0, max(len(text) - n + 1, 0)):
        if sum(a != b for a, b in zip(text[i:i + n], word)) <= 1:
            return i
    return -1


class TesseractReader:
    """Crops a region, cleans it up and runs Tesseract on it. `available` is False without Tesseract."""

    def __init__(self):
        self.available = False
        self.error: str | None = None
        try:
            import pytesseract

            pytesseract.get_tesseract_version()
            self._tess = pytesseract
            self.available = True
        except Exception as exc:  # noqa: BLE001 - missing module or binary
            self.error = "Tesseract nie je nainštalovaný" if "not installed" in str(exc) or isinstance(exc, ImportError) else str(exc)

    def read(self, image, region, mode: str) -> str | None:
        """Text in a region. Modes: 'clock', 'period', 'line' (one line of text), 'tag' (name tag on the ice), 'text' (banners), 'score', 'teams'."""
        if not self.available:
            return None
        w, h = image.size
        crop = image.crop((int(region.x * w), int(region.y * h),
                           int((region.x + region.w) * w), int((region.y + region.h) * h)))
        try:
            if mode == "score":
                return self._score(crop)
            if mode == "teams":
                return self._teams(crop)
            if mode == "text":
                return self._tess.image_to_string(clean_crop(crop), config="--psm 6").strip()
            if mode == "banner":
                return self._banner(crop)
            if mode == "card":  # the whole frame, sparse: words read with some confidence, in reading order
                from PIL import ImageOps

                d = self._tess.image_to_data(ImageOps.grayscale(crop), config="--psm 11",
                                             output_type=self._tess.Output.DICT)
                words = [d["text"][i].strip() for i in range(len(d["text"]))
                         if d["text"][i].strip() and float(d["conf"][i]) > 40]
                return " ".join(words)
            if mode == "panel":  # a line panel: grey letters on dark glass; two cleanings, each finds other lines
                from PIL import ImageOps

                gray = ImageOps.grayscale(crop)
                inverted = ImageOps.invert(gray.resize((gray.width * 3, gray.height * 3)))
                return (self._tess.image_to_string(clean_crop(crop, scale=2), config="--psm 6").strip() + "\n#\n"
                        + self._tess.image_to_string(inverted, config="--psm 6").strip())
            if mode == "strip":  # 'POWER PLAY 2:00' next to the scoreboard; reads best cleaned at 3x
                return self._tess.image_to_string(tight(clean_crop(crop, scale=3)), config="--psm 7").strip()
            if mode == "tag":  # small name tag under a player's ring
                return self._tess.image_to_string(tight(clean_crop(crop, scale=2)), config="--psm 7").strip()
            # Clock and period: one short line. Tesseract reads it best at the original size,
            # cropped tight (measured on EA NHL screenshots; 3x read '5:42' as '9:42').
            config = {"clock": "--psm 7 -c tessedit_char_whitelist=0123456789:.",
                      "period": "--psm 7", "line": "--psm 7"}[mode]
            return self._tess.image_to_string(tight(clean_crop(crop, scale=1)), config=config).strip()
        except Exception as exc:  # noqa: BLE001
            log.warning("OCR failed: %s", exc)
            return None

    def _banner(self, crop) -> str | None:
        """
        A banner. The usual cleaned read first; when that is not a banner (the scorer's photo next to
        the name upsets the threshold), the text column alone and a sparse read of the plain grey
        picture are tried too, and the read with the most names wins.
        """
        from PIL import ImageOps

        text = self._tess.image_to_string(clean_crop(crop), config="--psm 6").strip()
        if parse_banner(text):
            return text
        reads = [text]
        # The text column alone, without the photo that follows a short name.
        reads.append(self._tess.image_to_string(
            clean_crop(crop.crop((0, 0, int(crop.width * 0.6), crop.height))), config="--psm 6").strip())
        gray = ImageOps.grayscale(crop)
        gray = gray.resize((gray.width * 2, gray.height * 2))
        d = self._tess.image_to_data(gray, config="--psm 11", output_type=self._tess.Output.DICT)
        words = [(d["top"][i], d["left"][i], d["height"][i], d["text"][i].strip())
                 for i in range(len(d["text"])) if d["text"][i].strip() and float(d["conf"][i]) >= 50]
        lines: list[list[tuple]] = []
        for w in sorted(words):
            if lines and abs(w[0] - lines[-1][0][0]) <= max(w[2], lines[-1][0][2]) * 0.6:
                lines[-1].append(w)
            else:
                lines.append([w])
        reads.append("\n".join(" ".join(x[3] for x in sorted(line, key=lambda x: x[1])) for line in lines))
        parsed = [(len(b["names"]), -i, r) for i, r in enumerate(reads) if (b := parse_banner(r))]
        return max(parsed)[2] if parsed else text

    def _score(self, crop) -> str | None:
        """
        Both scores. A region taller than wide is a stacked scoreboard (one team per row, as in
        EA NHL): each half is read on its own, because the rows can have opposite colours.
        Otherwise the two numbers sit side by side.
        """
        if crop.height >= crop.width * 0.9:
            half = crop.height // 2
            rows = [self._digits(crop.crop((0, 0, crop.width, half))),
                    self._digits(crop.crop((0, half, crop.width, crop.height)))]
            return " ".join(rows) if all(rows) else None
        return self._tess.image_to_string(
            clean_crop(crop), config="--psm 7 -c tessedit_char_whitelist=0123456789-: ").strip()

    def _teams(self, crop) -> str | None:
        """
        Team abbreviations of a stacked scoreboard, top row first ('ITC WIZ'). Each row is read at a
        few scales and the most common answer wins: one scale alone drops a letter now and then.
        """
        from collections import Counter

        half = crop.height // 2
        rows = []
        for row in (crop.crop((0, 0, crop.width, half)), crop.crop((0, half, crop.width, crop.height))):
            votes: Counter[str] = Counter()
            variants = [tight(clean_crop(row, scale=scale)) for scale in (4, 3, 2)]
            # Hazy video: the white letters are only light grey and the orange or red row is light too in
            # grey. The darkest channel of each pixel keeps them apart (white stays high, colours drop).
            variants += [white_text(row, scale) for scale in (3, 2)]
            for img in variants:
                text = self._tess.image_to_string(
                    img, config="--psm 7 -c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZ").strip()
                if 2 <= len(text) <= 4 and text.isalpha():
                    votes[text] += 1
                    if votes[text] >= 2 and len(text) >= 3:
                        break  # two reads agree: enough (each read costs time)
            if not votes:
                return None
            best = max(votes.items(), key=lambda kv: (kv[1], len(kv[0])))[0]  # a tie goes to the longer read
            rows.append(best)
        return " ".join(rows)

    def _digits(self, crop) -> str:
        """
        One score number. Scoreboard fonts are wide and heavy, which Tesseract reads badly as they
        are: squeezing them horizontally helps. A few variants vote; the most common answer wins.
        """
        from collections import Counter

        from PIL import ImageOps

        clean = clean_crop(crop, scale=2)
        box = ImageOps.invert(clean).getbbox()
        if not box:
            return ""
        glyphs = clean.crop(box)
        votes: Counter[str] = Counter()
        for squeeze, psm in ((0.5, 13), (0.5, 7), (0.4, 13), (0.6, 13), (0.75, 13)):
            img = glyphs.resize((max(1, int(glyphs.width * squeeze)), glyphs.height))
            img = ImageOps.expand(img, border=20, fill=255)
            text = self._tess.image_to_string(
                img, config=f"--psm {psm} -c tessedit_char_whitelist=0123456789").strip()
            if text.isdigit() and len(text) <= 2:
                votes[text] += 1
                if votes[text] >= 2:
                    break  # two variants agree: good enough, saves Tesseract runs
        return votes.most_common(1)[0][0] if votes else ""


class ParallelReader:
    """
    Runs several Tesseract reads of one frame at once. Each read is its own Tesseract process, so threads
    really run in parallel on separate cores; the watcher still handles frames one after another, in order.
    `prefetch` starts the reads a frame will need; `read` returns a prefetched result (waiting for it if
    needed) or reads right away. With threads=1 it is just the wrapped reader.
    """

    def __init__(self, reader, threads: int = 4):
        from concurrent.futures import ThreadPoolExecutor

        self.reader = reader
        self._pool = ThreadPoolExecutor(threads, thread_name_prefix="ocr") if threads > 1 else None
        self._image = None
        self._futures: dict = {}

    def __getattr__(self, name):  # available, error, … of the wrapped reader
        return getattr(self.reader, name)

    @staticmethod
    def _key(region, mode) -> tuple:
        return (round(region.x, 5), round(region.y, 5), round(region.w, 5), round(region.h, 5), mode)

    def prefetch(self, image, items) -> None:
        if self._pool is None or not getattr(self.reader, "available", False):
            return
        if image is not self._image:
            self._image, self._futures = image, {}  # a new frame: what wasn't used of the last one is dropped
        for region, mode in items:
            key = self._key(region, mode)
            if key not in self._futures:
                self._futures[key] = self._pool.submit(self.reader.read, image, region, mode)

    def read(self, image, region, mode):
        if self._pool is not None and image is self._image:
            future = self._futures.pop(self._key(region, mode), None)
            if future is not None:
                return future.result()
        return self.reader.read(image, region, mode)

    def close(self) -> None:
        if self._pool is not None:
            self._pool.shutdown(wait=False, cancel_futures=True)


def _otsu(gray) -> int:
    """Threshold that best separates the two colours of a crop (text and background)."""
    hist = gray.histogram()
    total = sum(hist)
    sum_all = sum(i * n for i, n in enumerate(hist))
    weight_bg = sum_bg = 0
    best, threshold = 0.0, 128
    for t in range(256):
        weight_bg += hist[t]
        if not weight_bg:
            continue
        weight_fg = total - weight_bg
        if not weight_fg:
            break
        sum_bg += t * hist[t]
        mean_bg, mean_fg = sum_bg / weight_bg, (sum_all - sum_bg) / weight_fg
        between = weight_bg * weight_fg * (mean_bg - mean_fg) ** 2
        if between > best:
            best, threshold = between, t
    return threshold


def clean_crop(crop, scale: int = 3):
    """
    Black text on white, which is what Tesseract wants: enlarge, split the two colours, make the
    rarer colour (the text) black, and wipe everything touching the edge of the crop (separator
    lines, logos, half-visible neighbouring text).
    """
    from PIL import Image, ImageOps

    gray = ImageOps.grayscale(crop)
    gray = gray.resize((max(gray.width * scale, 1), max(gray.height * scale, 1)), Image.LANCZOS)
    t = _otsu(gray)
    bw = gray.point(lambda p: 255 if p > t else 0)
    pixels = bw.tobytes()
    if pixels.count(0) > len(pixels) / 2:
        bw = ImageOps.invert(bw)
    return ImageOps.expand(_wipe_edges(bw), border=15, fill=255)


def _wipe_edges(bw):
    """Turns white every black blob that touches the edge of a black-and-white image (one pass over it)."""
    from PIL import Image

    w, h = bw.size
    data = bytearray(bw.tobytes())
    stack = [i for i in range(w) if not data[i]] + [i for i in range((h - 1) * w, h * w) if not data[i]] \
        + [y * w for y in range(h) if not data[y * w]] + [y * w + w - 1 for y in range(h) if not data[y * w + w - 1]]
    for i in stack:
        data[i] = 255
    size = len(data)
    while stack:
        j = stack.pop()
        x = j % w
        if x and not data[j - 1]:
            data[j - 1] = 255
            stack.append(j - 1)
        if x < w - 1 and not data[j + 1]:
            data[j + 1] = 255
            stack.append(j + 1)
        if j >= w and not data[j - w]:
            data[j - w] = 255
            stack.append(j - w)
        if j + w < size and not data[j + w]:
            data[j + w] = 255
            stack.append(j + w)
    return Image.frombytes("L", (w, h), bytes(data))


def white_text(crop, scale: int = 3):
    """White letters on a coloured background as black on white: the darkest channel, split by Otsu."""
    from PIL import Image, ImageChops, ImageOps

    r, g, b = crop.convert("RGB").split()
    low = ImageChops.darker(ImageChops.darker(r, g), b)
    low = low.resize((max(low.width * scale, 1), max(low.height * scale, 1)), Image.LANCZOS)
    t = _otsu(low)
    return tight(ImageOps.expand(low.point(lambda p: 0 if p > t else 255), border=15, fill=255))


def tight(clean, border: int = 10):
    """A cleaned crop cut down to its text, with a white margin."""
    from PIL import ImageOps

    box = ImageOps.invert(clean).getbbox()
    return ImageOps.expand(clean.crop(box), border=border, fill=255) if box else clean


# ─── banners ───────────────────────────────────────────────────────────────

_GOAL_LINE = re.compile(r"\b[GQ6][O0Q]{1,2}ALS?\b|\b[GQ6][O0Q]{1,2}AL[\[(|I1]|SCORES|GÓL", re.I)  # 'QOALItH' is GOAL[11]
_ASSIST_LINE = re.compile(r"ASS[I1l]ST", re.I)
_PENALTY_LINE = re.compile(r"PENALTY|MINOR|MAJOR|TRIPPING|HOOKING|SLASHING|ROUGHING|INTERFERENCE|HOLDING", re.I)
_UNASSISTED = re.compile(r"UNASSISTED", re.I)


def parse_banner(text: str | None) -> dict | None:
    """
    Kind and names from a banner, e.g. EA NHL's two-line banners:
      'PIŤŤŠY / GOAL[1]'        → {'type': 'goal', 'names': ['PIŤŤŠY']}
      'WZRD, GOGUEN / ASSISTS'  → {'type': 'assists', 'names': ['WZRD', 'GOGUEN']}
    Names are the other lines, split on commas. None when the banner isn't recognised.
    """
    if not text:
        return None
    lines = [ln.strip(" |[]{}()") for ln in text.splitlines() if ln.strip(" |[]{}()")]
    kind, keyword_line = None, None
    for i, ln in enumerate(lines):
        if _UNASSISTED.search(ln):
            return {"type": "assists", "names": [], "unassisted": True}
        if _GOAL_LINE.search(fold(ln)) or _GOAL_LINE.search(ln):
            kind, keyword_line = "goal", i  # 'GOAL X Assist: Y' on one line is a goal banner
        elif _ASSIST_LINE.search(ln):
            kind, keyword_line = "assists", i
        elif _PENALTY_LINE.search(ln):
            kind, keyword_line = "penalty", i
        if kind:
            break
    if not kind:
        return None
    names: list[str] = []
    for i, ln in enumerate(lines):
        if i == keyword_line:
            ln = re.sub(r"[GQ6][O0Q]{1,2}AL\s*(?:[\[(|{]\s*\w{1,2}\s*[\])|}]?|\w{1,2}\s*[\])|}])", "GOAL", ln, flags=re.I)  # 'GOAL[1]'
            # 'GOAL MACKINNON Assist: MAKAR' on one line: keep what follows the keyword
            ln = ",".join(re.split(r"[GQ6][O0Q]{1,2}AL\S*|ASS[I1l]STS?:?|SCORES", ln, flags=re.I))
            if kind == "penalty":  # 'SMITH HOOKING 2 MIN': the infraction and its minutes aren't names
                ln = ",".join(re.split(_PENALTY_LINE.pattern + r"|\d+\s*(?:MIN\w*|:00)?", ln, flags=re.I))
        for part in re.split(r"[,;/]", ln):
            part = re.sub(r"[^\w' .-]", "", part).strip(" .-'")
            part = " ".join(w for w in part.split() if len(w) > 1 or w.isupper())  # 'ROY r': a stray mark
            if len(part) >= 3 and not part.isdigit():  # shorter bits are OCR noise ('GOAL[1]' read as 'IT')
                names.append(part)
    return {"type": kind, "names": names}


_CONTROLLED_RE = re.compile(r"(\d{1,2})\s+([A-Z])\s*[.,]?\s*([A-Z][A-Z'\- ]+[A-Z])", re.I)


def parse_controlled(text: str | None) -> dict | None:
    """
    The controlled-player box, EA NHL bottom left: '33 H. DISPOSABLE' → {'number': 33,
    'initial': 'H', 'surname': 'DISPOSABLE'}. None when no number + name is there.
    """
    if not text:
        return None
    m = _CONTROLLED_RE.search(fold(text))
    if not m:
        return None
    return {"number": int(m.group(1)), "initial": m.group(2).upper(), "surname": m.group(3).strip().upper()}


def find_controlled(c: dict, roster: list[dict]) -> dict | None:
    """The roster player for a controlled-player reading: surname, with the initial deciding between namesakes."""
    players = [p for p in find_players(c["surname"], roster) if _key(p["surname"]) == _key(c["surname"])] \
        or find_players(c["surname"], roster)
    if len(players) > 1:
        players = [p for p in players if fold(p["firstName"])[:1].upper() == c["initial"]] or players
    return players[0] if players else None


def _key(name: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", fold(name).upper())


def _edits(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def match_alias(name: str, aliases: list[dict]) -> dict | None:
    """
    The alias entry for an in-game name. OCR drops or confuses a letter now and then, so names
    of 5+ characters may differ by one edit ('PITTS' finds 'PIŤŤŠY'), longer ones by two.
    """
    key = _key(name)
    if len(key) < 2:
        return None
    best, best_d = None, 99
    for a in aliases:
        for alias in a["names"]:
            ak = _key(alias)
            d = _edits(key, ak)
            allowed = 0 if len(ak) < 5 else 1 if len(ak) < 9 else 2
            if d <= allowed and d < best_d:
                best, best_d = a, d
    return best


def resolve_aliases(raw: dict, users: list[dict], roster: list[dict]) -> tuple[list[dict], list[str]]:
    """
    Turns the [aliases] config section into entries with ids:
      "PIŤŤŠY" = "Michal"                               → that user
      "WZRD"   = { user = "Peter", player = "Makar" }   → that user and roster player
    Users are matched by name (or id), players by surname. Returns (entries, warnings).
    """
    entries: list[dict] = []
    warnings: list[str] = []
    for alias, target in (raw or {}).items():
        spec = target if isinstance(target, dict) else {"user": target}
        user_q, player_q = spec.get("user"), spec.get("player")
        user = None
        if user_q is not None:
            q = _key(str(user_q))
            user = next((u for u in users if str(u["userId"]) == str(user_q) or _key(u["name"]) == q), None) \
                or next((u for u in users if q and q in _key(u["name"])), None)
            if not user:
                warnings.append(f"Alias '{alias}': používateľ '{user_q}' nie je v sezóne.")
                continue
        player = None
        if player_q:
            q = _key(str(player_q))
            player = next((p for p in roster if str(p["rosterPlayerId"]) == str(player_q) or _key(p["surname"]) == q), None)
            if not player:
                warnings.append(f"Alias '{alias}': hráč '{player_q}' nie je na súpiske.")
        names = [alias] + [n for n in spec.get("names", []) if isinstance(n, str)]
        entries.append({"names": names, "userId": user["userId"] if user else None,
                        "rosterPlayerId": player["rosterPlayerId"] if player else None,
                        "label": user["name"] if user else alias})
    return entries, warnings


_PANEL_LINE = re.compile(r"^\W*(LW|RW|LD|RD|C)\b[\s.]*([^\s.,]{1,2})\s*[.,]\s*([A-Z][A-Z'’\-]{2,})")
_INITIAL_FIX = {"8": "B", "0": "O", "1": "I", "5": "S", "6": "G", "€": "C"}
_PANEL_NAME = re.compile(r"(\S)\s*[.,]\s*([A-Z][A-Z'’\-]{2,})\b")


def parse_panel(text: str | None) -> dict[str, tuple[str, str]]:
    """
    The line-change panel EA NHL shows bottom left at a faceoff ('COL / LW B. NELSON / C N. KADRI /
    RW V. NICHUSHKIN / FWD 2') → {position: (initial, surname)}. Positions that don't read are left out,
    so a complete line has all three forwards (or both defencemen).
    """
    out: dict[str, tuple[str, str]] = {}
    for block in re.split(r"\n\s*#\s*\n", fold(text or "").upper()):  # several reads of one panel
        found: dict[str, tuple[str, str]] = {}
        names: list[tuple[str, str]] = []
        for line in block.splitlines():
            m = _PANEL_LINE.match(line.strip())
            if m:
                pos, initial, surname = m.groups()
                initial = _INITIAL_FIX.get(initial[-1], initial[-1])  # 'WN.KADRI': a mark read before the initial
                if pos not in found:
                    found[pos] = (initial if initial.isalpha() else "", surname.replace("’", "'").strip("'-"))
            n = _PANEL_NAME.search(line)
            if n:
                initial = _INITIAL_FIX.get(n.group(1), n.group(1))
                names.append((initial if initial.isalpha() else "", n.group(2).replace("’", "'").strip("'-")))
        # No position labels read (the home panel's are faint): three names are LW, C, RW top to bottom.
        if not found and len(names) == 3:
            found = dict(zip(("LW", "C", "RW"), names))
        elif not found and len(names) == 2 and re.search(r"\bDEF\b|\bDEF\s*\d", block):
            found = dict(zip(("LD", "RD"), names))
        for pos, value in found.items():
            out.setdefault(pos, value)
    return out


_STRIP_TIME = re.compile(r"(\d)\s*[:.;]\s*(\d{2})")


def parse_strip(text: str | None) -> tuple[str, int | None] | None:
    """
    The strip EA NHL shows next to a team's row of the scoreboard: 'POWER PLAY 2:00' (that team's power
    play and the time left of it) → ('pp', 120); 'DELAYED PENALTY' → ('delayed', None); else None.
    """
    if not text:
        return None
    t = fold(text).upper().replace("0WER", "OWER")
    squeezed = re.sub(r"\s+", "", t)
    two = re.search(r"5[O0]N3", squeezed)
    if two:  # '5 ON 3 1:02': a second penalty of the same team during the power play
        m = _STRIP_TIME.search(t[two.end():] if two.end() < len(t) else t)
        m = m or _STRIP_TIME.search(t)
        return ("pp2", int(m.group(1)) * 60 + int(m.group(2)) if m else None)
    if "POWER" in squeezed or "PLAY" in squeezed or re.search(r"P[O0][UVW]\w{1,3}PLA", squeezed):
        m = _STRIP_TIME.search(t) or re.search(r"PLA\w*?(\d)(\d{2})\b", squeezed)  # '2:00' or '200'
        secs = int(m.group(1)) * 60 + int(m.group(2)) if m else None
        return ("pp", secs if secs is not None and secs <= 300 else None)
    if re.search(r"DELAY|PENALT", t):
        return ("delayed", None)
    return None


_PAUSE_PERIOD = {"1": "P1", "I": "P1", "2": "P2", "3": "P3"}


def parse_pause(text: str | None) -> dict | None:
    """
    The header of EA NHL's pause and intermission screens: 'PAUSE COL 3 - VAN 1 / 1ST INTERMISSION' or
    'PAUSE COL 3 - VAN 2 / 17:25 / 2ND PERIOD' → teams (as listed), score, period, whether it is the break
    after that period, and the clock. Tesseract reads 0 as O and glues it to the team ('COLO', 'NSHO').
    """
    if not text:
        return None
    t = fold(text).upper().replace("!", "I")
    end = re.search(r"(?:END\s*OF\s*)?G?AME\s+([A-Z]{3})\s*([0-9OS]{1,2})\s*[-~–—]+\s*([A-Z]{3})\s*([0-9OS]{1,2})?", t)
    if end and "PAUSE" not in t:
        # 'END OF GAME NYI 0 - COL 5': the final score. 5 is read as S, a 0 glued to the team ('COLS').
        team_b, sb = end.group(3), end.group(4)
        if sb is None:
            return None
        num = lambda x: int(x.replace("O", "0").replace("S", "5"))  # noqa: E731
        return {"teams": (end.group(1), team_b), "score": (num(end.group(2)), num(sb)), "period": "FINAL",
                "intermission": True, "clock": None}
    m = re.search(r"PAUSE\s+(.*)", t)
    if not m:
        return None
    body = m.group(1)
    parts = re.split(r"\s*/\s*", body)
    if len(parts) < 2:
        return None
    sm = re.match(r"\s*([A-Z]{3})\s*([0-9O]{1,2})\s*[-~–—]+\s*([A-Z]{3})\s*([0-9O]{1,2})\b", parts[0])
    if not sm:
        return None
    num = lambda x: int(x.replace("O", "0"))  # noqa: E731
    tail = " ".join(parts[1:])
    pm = re.search(r"\b([123I])[^\s/\d]?\d?\s*(?:ST|ND|NO|RD|RO)\b|\b(OT)\b", tail)  # '18ST' is 1ST
    if not pm:
        return None
    period = "OT" if pm.group(2) else _PAUSE_PERIOD[pm.group(1)]
    cm = re.search(r"(\d{1,2}):(\d{2})", tail)
    return {"teams": (sm.group(1), sm.group(3)), "score": (num(sm.group(2)), num(sm.group(4))),
            "period": period, "intermission": "INTERM" in tail,
            "clock": f"{int(cm.group(1)):02d}:{cm.group(2)}" if cm else None}


_SCORE_RE = re.compile(r"(\d{1,2})\D+(\d{1,2})")


def parse_score(text: str | None) -> tuple[int, int] | None:
    """'2 1', '2-1', '2 : 1' → (2, 1): first (left or top) number first, as the scoreboard shows them."""
    if not text:
        return None
    m = _SCORE_RE.search(text.replace("O", "0").replace("o", "0"))
    if not m:
        digits = re.sub(r"\D", "", text)
        return (int(digits[0]), int(digits[1])) if len(digits) == 2 else None
    a, b = int(m.group(1)), int(m.group(2))
    return (a, b) if a < 30 and b < 30 else None
