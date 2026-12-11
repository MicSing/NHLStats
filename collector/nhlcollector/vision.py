from __future__ import annotations

import io
import json
import logging
import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable

log = logging.getLogger(__name__)


@dataclass
class Region:
    """A watched area of the screen, in fractions of the frame (0–1), so it works at any resolution."""
    name: str
    label: str
    x: float
    y: float
    w: float
    h: float

    def clamp(self) -> "Region":
        self.w = min(max(self.w, 0.01), 1.0)
        self.h = min(max(self.h, 0.01), 1.0)
        self.x = min(max(self.x, 0.0), 1.0 - self.w)
        self.y = min(max(self.y, 0.0), 1.0 - self.h)
        return self


# Starting points measured on EA NHL's scoreboard (top-left: two stacked team rows with the score
# on the right of each, then shots, then clock over period). Goal and assist banners replace the
# team rows in the same box. Calibrate them on the page by dragging over the real scoreboard.
DEFAULT_REGIONS = [
    # Only the score digits of both rows: the game clock next to them changes every second.
    Region("score", "Skóre (len čísla)", 0.134, 0.036, 0.027, 0.068),
    Region("clock", "Čas", 0.190, 0.045, 0.070, 0.031),
    Region("period", "Tretina", 0.190, 0.072, 0.063, 0.023),
    Region("banner", "Banner (gól / asistencie / nájazd)", 0.060, 0.030, 0.150, 0.072),
    # Team abbreviations left of the score, one per row: tells which match is being played.
    Region("teams", "Tímy (skratky)", 0.064, 0.036, 0.047, 0.068),
    # Bottom corner: names of the players who will probably fight. A first guess: calibrate it on a recording.
    Region("fight", "Bitka (mená v rohu)", 0.010, 0.780, 0.300, 0.130),
    # Right of each team row: 'POWER PLAY 2:00' (that team's power play) or 'DELAYED PENALTY'.
    Region("pp_top", "Presilovka (pás pri hornom tíme)", 0.238, 0.033, 0.130, 0.034),
    Region("pp_bottom", "Presilovka (pás pri dolnom tíme)", 0.238, 0.069, 0.130, 0.034),
    # Top left of the pause and intermission screens: 'PAUSE COL 3 - VAN 1 / 1ST INTERMISSION'.
    Region("pause", "Pauza / prestávka (hlavička)", 0.012, 0.055, 0.260, 0.028),
    # Bottom left at a faceoff: our line ('COL / LW B. NELSON / C N. KADRI / RW V. NICHUSHKIN / FWD 2').
    Region("panel", "Formácia (panel vľavo dole)", 0.0, 0.73, 0.172, 0.27),
    Region("panel_right", "Formácia (panel vpravo dole)", 0.855, 0.73, 0.145, 0.27),
    # Bottom left: number and name of the player the console is controlling ('33 H. DISPOSABLE').
    Region("controlled", "Ovládaný hráč", 0.040, 0.920, 0.110, 0.042),
]


class RegionStore:
    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.Lock()
        self.regions: dict[str, Region] = {r.name: Region(**asdict(r)) for r in DEFAULT_REGIONS}
        if path.exists():
            for raw in json.loads(path.read_text(encoding="utf-8")):
                if raw.get("name") in self.regions:
                    self.regions[raw["name"]] = Region(**raw).clamp()

    def get(self, name: str) -> Region:
        with self._lock:
            return self.regions[name]

    def all(self) -> list[dict]:
        with self._lock:
            return [asdict(r) for r in self.regions.values()]

    def update(self, name: str, x: float, y: float, w: float, h: float) -> Region:
        with self._lock:
            if name not in self.regions:
                raise KeyError(name)
            r = self.regions[name]
            r.x, r.y, r.w, r.h = float(x), float(y), float(w), float(h)
            r.clamp()
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps([asdict(v) for v in self.regions.values()], indent=1), encoding="utf-8")
            return r


def signature(image, region: Region, size: tuple[int, int] = (32, 16)) -> list[int]:
    """Small grayscale thumbnail of a region: cheap to compare, tolerant of compression noise."""
    width, height = image.size
    box = (int(region.x * width), int(region.y * height),
           int((region.x + region.w) * width), int((region.y + region.h) * height))
    thumb = image.crop(box).convert("L").resize(size)
    return list(thumb.tobytes())


def difference(a: list[int], b: list[int]) -> float:
    """Mean absolute pixel difference, 0 (same) – 255 (inverted)."""
    if not a or len(a) != len(b):
        return 255.0
    return sum(abs(x - y) for x, y in zip(a, b)) / len(a)


class ChangeDetector:
    """
    Fires when a region changes and stays changed: `confirm_frames` frames in a row must differ
    from the last stable look by more than `threshold`. One-frame flickers (camera cuts,
    compression) don't fire, and `cooldown` seconds after firing it stays quiet while the
    scoreboard animates.
    """

    def __init__(self, threshold: float = 6.0, confirm_frames: int = 2, cooldown: float = 6.0,
                 clock: Callable[[], float] = time.monotonic):
        self.threshold = threshold
        self.confirm_frames = confirm_frames
        self.cooldown = cooldown
        self._clock = clock
        self.baseline: list[int] | None = None
        self._streak = 0
        self._quiet_until = 0.0
        self.last_diff = 0.0

    def feed(self, sig: list[int]) -> bool:
        if self.baseline is None:
            self.baseline = sig
            return False
        self.last_diff = difference(sig, self.baseline)
        now = self._clock()
        if now < self._quiet_until:
            self.baseline = sig  # follow the animation, compare against where it settles
            self._streak = 0
            return False
        if self.last_diff > self.threshold:
            self._streak += 1
            if self._streak >= self.confirm_frames:
                self.baseline = sig
                self._streak = 0
                self._quiet_until = now + self.cooldown
                return True
        else:
            self._streak = 0
        return False


@dataclass
class Question:
    id: int
    kind: str
    text: str
    created_at: float
    frame: bytes | None
    status: str = "open"  # open / answered / dismissed
    answer: str | None = None
    # What the app thinks happened, pre-filled on the card: {"kind", "userId", "rosterPlayerId", "assists", ...}
    suggestion: dict | None = None
    version: int = 0


class QuestionQueue:
    def __init__(self, max_items: int = 50, clock: Callable[[], float] = time.time):
        self.clock = clock  # video time when replaying a recording
        self._items: list[Question] = []
        self._next = 1
        self._lock = threading.Lock()
        self._max = max_items

    def ask(self, kind: str, text: str, frame: bytes | None, suggestion: dict | None = None) -> Question:
        with self._lock:
            q = Question(self._next, kind, text, self.clock(), frame, suggestion=suggestion)
            self._next += 1
            self._items.append(q)
            del self._items[:-self._max]
            return q

    def get(self, qid: int) -> Question | None:
        with self._lock:
            return next((q for q in self._items if q.id == qid), None)

    def resolve(self, qid: int, status: str, answer: str | None = None) -> Question | None:
        with self._lock:
            q = next((q for q in self._items if q.id == qid and q.status == "open"), None)
            if q:
                q.status, q.answer = status, answer
            return q

    def suggest(self, qid: int, suggestion: dict, text: str | None = None) -> None:
        with self._lock:
            q = next((q for q in self._items if q.id == qid and q.status == "open"), None)
            if q:
                q.suggestion = suggestion
                if text:
                    q.text = text
                q.version += 1

    def open(self) -> list[Question]:
        with self._lock:
            return [q for q in self._items if q.status == "open"]

    def dismiss_all(self, answer: str) -> int:
        """Closes every open question (a match ended: its questions can't be answered any more)."""
        with self._lock:
            open_ = [q for q in self._items if q.status == "open"]
            for q in open_:
                q.status, q.answer = "dismissed", answer
            return len(open_)


# What a goal suggestion carries about the power play (kept when a later banner improves the suggestion).
def player_label(p: dict) -> str:
    """'Nathan MacKinnon', or only 'Roy' for a player learnt from the name under a ring."""
    return f"{p.get('firstName') or ''} {p['surname']}".strip()


PP_GONE = 45.0  # seconds without the power play strip: that power play is over


def _pp_fresh(secs: int) -> bool:
    """A power play time just after its start: 2:00, 4:00 (double minor) or 5:00 (major), within 15 s."""
    return any(full - 15 <= secs <= full for full in (120, 240, 300))


# The ring colour of each position on the line panel (NHLStats' default colours of the positions).
POSITION_COLORS = {"LW": "blue", "C": "yellow", "RW": "red", "LD": "green", "RD": "cyan"}

RING_MEMORY = 180.0  # seconds of video: which ring a player's name was read under (a few line changes)

STRENGTH_KEYS = ("goalType", "strength", "minusFor", "minusLabels", "sideUnknown", "homeScored", "alt")


class FrameWatcher:
    """
    Pulls a frame from OBS about once a second and works out what is going on:

    * score: a pixel-change detector on the score digits (always), plus OCR of the numbers
      when Tesseract is installed, which also tells which team scored;
    * period and clock: OCR of the scoreboard, so every event gets its exact time, period
      changes / overtime / shootout are recorded automatically and FINAL proposes the match end;
    * banner: OCR of goal and shootout banners, matched against the roster to suggest the scorer,
      the assists and, through the ring the player was last seen under, the user.

    Anything the app is unsure about becomes a question on the page with its guess pre-filled.
    """

    def __init__(self, grab: Callable[[], bytes | None], regions: RegionStore, questions: QuestionQueue,
                 interval: float = 1.0, detector: ChangeDetector | None = None, reader=None):
        from .gamestate import GameState

        self._grab = grab
        self.regions = regions
        self.questions = questions
        self.interval = interval
        # Seconds now: the wall clock live, the position in the video when replaying a recording,
        # so "40 s after the goal" means 40 s of the game even at --speed 4.
        self.now: Callable[[], float] = time.time
        self.detector = detector or ChangeDetector(clock=lambda: self.now())
        self.banner_detector = ChangeDetector(threshold=8.0, confirm_frames=1, cooldown=2.0, clock=lambda: self.now())
        # Before a match is confirmed on the screen only the scoreboard's teams, period and clock
        # are read; nothing is asked or recorded.
        self.waiting = False
        self.teams_every = 5  # during a match the teams are read every n-th frame (a new game started?)
        self.on_teams: Callable[[tuple[str, str] | None, str | None], None] | None = None
        self.on_tick_done: Callable[[], None] | None = None
        self.on_no_frame: Callable[[], None] | None = None  # no frame this tick (OBS gone, or the video ended)
        # Power plays from the penalty banners (see strength.py).
        from .strength import Strength
        self.strength = Strength()
        # Fights: announced by names in the fight corner, decided by the rings (see fight.py).
        from .fight import FightTracker
        self.fights = FightTracker(window=25.0)
        self.fight_detector = ChangeDetector(threshold=8.0, confirm_frames=1, cooldown=2.0, clock=lambda: self.now())
        self._panel_detectors: dict[str, ChangeDetector] = {}
        self._panel_rereads: dict[str, list[float]] = {}
        self._card_until = 0.0  # look for the goal card over the scorer until then
        self._banner_burst_until = 0.0  # read the banner on every frame until then (the assists banner)
        self._penalty_card: tuple[int, float] | None = None  # (question, until): look for the penalised player
        self._fight_reread_at: float | None = None
        # Automatic calibration of the scoreboard regions (autocal.py) when the clock or the score stop reading.
        self.autocal = True
        self.autocal_after = 5      # analysed frames in a row with a bad read before trying
        self.autocal_pause = 30     # analysed frames between two tries
        self._misses = 0
        self._autocal_at = -10 ** 9
        self.on_note: Callable[[str], None] | None = None  # messages for the log
        # A moment worth a black-box clip that is not an event yet (a fight being decided): (label, before, after).
        self.on_moment: Callable[[str, float, float], None] | None = None
        # Black box (blackbox.FrameBuffer): every frame is kept for a few seconds; frames come in faster
        # than they are analysed, only every `analyze_every`-th goes through OCR.
        self.buffer = None
        self.analyze_every = 1
        self._grabs = 0
        # Every tick's raw readings, for tuning OCR on recordings (see runlog.py).
        self.on_readings: Callable[[dict, bytes], None] | None = None
        self.reader = reader
        self.game = GameState()
        self.context: dict = {"users": [], "roster": [], "hostedIsHome": True}
        self.aliases: list[dict] = []  # in-game names → user / roster player (config [aliases])
        self.home_first = True  # the scoreboard lists the home team first (top or left)
        # The user playing on the streamed console: the controlled player belongs to them.
        self.controlled_user_id: int | None = None
        # Some game modes show the controlled player bottom left ('33 H. DISPOSABLE'); off by default.
        self.controlled_box = False
        self.controlled: dict | None = None  # last controlled player: {"at", "label", "rosterPlayerId", ...}
        # Ring colour → user (config [colors]); the watcher remembers which hockey player each
        # user skated with last, read from the name tag under their ring.
        self.user_colors: dict[int, str] = {}
        self.user_players: dict[int, dict] = {}  # userId → {"rosterPlayerId", "label", "at"}
        self._tag_candidates: dict[int, tuple] = {}
        self._tag_votes: dict[int, list] = {}  # userId → the last name tag readings under the ring
        self._ring_reads: list[tuple[float, int, int]] = []  # (time, userId, rosterPlayerId) of every matched tag read
        self._panel_owner: dict[int, int] = {}  # rosterPlayerId → userId, from the line panels (the surest)
        self.ring_labels: dict[int, dict] = {}  # userId → where the ring is now and what was read (the page)
        self._after_seek = False
        self._teams_seen = False  # the team rows were read at least once: new scores are checked against them
        self._pp_rows: dict[str, dict] = {}  # power play strip per scoreboard row (see _on_strips)
        self._pause_reads: list = []  # last pause header reads (teams, score, period, intermission)
        self._new_goal = False  # handling a new score change (banners already used don't count)
        # Count goals from the digits' pictures instead of reading their values (scorecount.py); the CLI turns it on.
        self.count_goals = False
        from .scorecount import ScoreCounter
        self.score_counter = ScoreCounter()
        self._pause_done = None       # the last one acted on
        self._last_penalty: tuple[int, float, str] | None = None  # (question id, when, from) of the last penalty
        self.ring_frames = 0  # also read the rings on every n-th frame between analysed ones (0 = no)
        self._last_goal_side = True
        self.ring_history: dict[int, list[str]] = {}  # userId → players read under the ring this match
        self.side_note: str | None = None  # how our team was decided (offline, from the video)
        self._ticks = 0
        self.ring_every = 2  # read the rings every n-th frame: it's the slowest part
        self._controlled_candidate: tuple[str, int] | None = None
        self.on_game_change: Callable[[str, object], None] | None = None
        self.latest: bytes | None = None
        self.latest_at: float | None = None
        self.detector_enabled = True
        self.error: str | None = None
        self.readings: dict = {}
        self.banners: list[tuple[float, str]] = []  # recent banner texts (time, text)
        self._banner_rereads: list[float] = []  # when to read the banner again after it changed
        self.parsed_banners: list[dict] = []  # recent recognised banners: {"at", "type", "names", "clock"}
        self._score_question: tuple[int, float] | None = None  # (question id, asked at) awaiting a banner
        self._stop = threading.Event()
        try:
            from PIL import Image  # noqa: F401
            self.pillow = True
        except ImportError:
            self.pillow = False

    @property
    def ocr(self) -> bool:
        return bool(self.reader is not None and getattr(self.reader, "available", False))

    def start(self) -> None:
        threading.Thread(target=self._run, daemon=True).start()

    def stop(self) -> None:
        self._stop.set()

    def _run(self) -> None:
        # Fixed schedule: a slow OCR frame is not followed by a full extra wait. Replaying a video
        # as fast as possible (interval 0) just runs tick after tick.
        next_at = time.monotonic()
        while not self._stop.is_set():
            next_at += self.interval
            delay = next_at - time.monotonic()
            if delay > 0 and self._stop.wait(delay):
                break
            if delay < -5 * max(self.interval, 0.001):
                next_at = time.monotonic()  # far behind: don't race to catch up
            self.tick()

    def reset(self, context: dict | None = None) -> None:
        """Forget the previous match: game state, detectors, banners and who skated with whom."""
        from .gamestate import GameState

        self.game = GameState()
        self.detector.baseline = None
        self.banner_detector.baseline = None
        self.banners, self.parsed_banners = [], []
        self._banner_rereads = []
        self._score_question = None
        self.controlled, self._controlled_candidate = None, None
        self.user_players, self._tag_candidates, self._tag_votes = {}, {}, {}
        self._ring_reads, self._panel_owner = [], {}
        self.ring_history, self.side_note = {}, None
        from .strength import Strength
        self.strength = Strength()
        self.fights.current, self.fight_detector.baseline, self._fight_reread_at = None, None, None
        self._pp_rows, self._last_penalty = {}, None
        self._pause_reads, self._pause_done = [], None
        self.score_counter.reset()
        self.readings = {}
        if context is not None:
            self.context = context

    def forget_game(self) -> None:
        """After a jump in the video: the scoreboard is read afresh (no goals from the jump), rings stay known."""
        from .gamestate import GameState

        self.game = GameState()
        self.detector.baseline = None
        self.banner_detector.baseline = None
        self.fight_detector.baseline = None
        self.banners, self.parsed_banners = [], []
        self._banner_rereads = []
        self._score_question = None
        self.fights.current = None
        self.ring_labels = {}
        self.score_counter.reset()
        self._after_seek = True

    def tick(self) -> None:
        try:
            frame = self._grab()
        except Exception as exc:  # noqa: BLE001 - keep watching, show the error on the page
            self.error = str(exc) or exc.__class__.__name__
            return
        if frame is None:
            if self.on_no_frame:
                self.on_no_frame()
            return
        self.error = None
        self.latest, self.latest_at = frame, time.time()  # wall clock: how fresh the page's picture is
        if self.buffer is not None:
            self.buffer.add(self.now(), frame)
        if self.fights.current is not None and not self.waiting:
            self._track_fight_rings(frame)
        self._grabs += 1
        if (self._grabs - 1) % max(self.analyze_every, 1):
            if self.now() < self._banner_burst_until and self.ocr and self.pillow and not self.waiting:
                # Just after a goal banner: the assists banner shows about a second, so every frame is read.
                self._burst_banner(frame)
            # Between the analysed frames: only the rings and their names (they need many looks).
            if self.ring_frames and not self.waiting and self.user_colors and self.ocr and self.pillow \
                    and (self._grabs - 1) % self.ring_frames == 0:
                from PIL import Image
                try:
                    image = Image.open(io.BytesIO(frame))
                    image.load()
                except Exception:  # noqa: BLE001
                    return
                self._track_colors(image, self.now())
            return
        if not (self.pillow and self.detector_enabled):
            return
        from PIL import Image

        try:
            image = Image.open(io.BytesIO(frame))
            image.load()
            sig = signature(image, self.regions.get("score"))
        except Exception as exc:  # noqa: BLE001
            self.error = f"frame decode: {exc}"
            return

        if self.waiting:
            self._read_waiting(image, frame)
        else:
            pixel_change = self.detector.feed(sig)
            if self.ocr:
                self._read_screen(image, frame)
            # Without a readable score, fall back to "something changed in the score area".
            if pixel_change and self.game.score is None and not self.waiting:
                self._ask("score_change", "Zmenilo sa skóre. Čo sa stalo?", frame)
        if self.on_tick_done:
            self.on_tick_done()

    def _prefetch(self, image, items) -> None:
        """Starts these reads of the frame at once (ocr.ParallelReader); names are this watcher's regions."""
        prefetch = getattr(self.reader, "prefetch", None)
        if prefetch and self.ocr:
            prefetch(image, [(self.regions.get(r) if isinstance(r, str) else r, mode) for r, mode in items])

    def _read_teams(self, image) -> str | None:
        return self.reader.read(image, self.regions.get("teams"), "teams") if self.ocr else None

    def _read_waiting(self, image, frame: bytes) -> None:
        """No match yet: read which teams play (and the period, to skip a FINAL screen of the last game)."""
        from .matchcheck import parse_teams
        from .ocr import parse_clock, parse_period

        if not self.ocr:
            return
        r = self.reader
        self._prefetch(image, [("period", "period"), ("clock", "clock"), ("teams", "teams")])
        raw_period = r.read(image, self.regions.get("period"), "period")
        raw_clock = r.read(image, self.regions.get("clock"), "clock")
        raw_teams = self._read_teams(image)
        self._ticks += 1
        teams = parse_teams(raw_teams)
        if teams:
            self._teams_seen = True
        # 'ANA OL': a letter cut off means the regions sit a little off: that is a miss too.
        self._check_calibration(image, bool(parse_clock(raw_clock) and teams and min(map(len, teams)) >= 3))
        period = parse_period(raw_period)
        self.readings = {"period": raw_period, "clock": raw_clock, "teams": raw_teams,
                         "state": {"period": period, "clock": parse_clock(raw_clock), "score": None}}
        if self.on_readings:
            self.on_readings(self.readings, frame)
        if self.on_teams:
            self.on_teams(parse_teams(raw_teams), period)

    # ─── OCR-driven logic ─────────────────────────────────────────────────

    def _read_screen(self, image, frame: bytes) -> None:
        from .matchcheck import parse_teams
        from .ocr import parse_banner, parse_clock, parse_period, parse_score

        r = self.reader
        teams_due = bool(self.on_teams) and (self._ticks + 1) % self.teams_every == 0
        self._prefetch(image, [("period", "period"), ("clock", "clock"), ("score", "score"),
                               ("pp_top", "strip"), ("pp_bottom", "strip")] + ([("teams", "teams")] if teams_due else []))
        raw_period = r.read(image, self.regions.get("period"), "period")
        raw_clock = r.read(image, self.regions.get("clock"), "clock")
        raw_score = r.read(image, self.regions.get("score"), "score")
        banner_text = None
        now = self.now()
        first_banner = self.banner_detector.baseline is None
        if self.banner_detector.feed(signature(image, self.regions.get("banner"))) or first_banner:
            banner_text = r.read(image, self.regions.get("banner"), "banner")
            # Banners slide in and stay about two seconds: read again on the next frames, until it has settled.
            self._banner_rereads = [now + 0.9, now + 1.9, now + 2.9]
        elif self._banner_rereads and now >= self._banner_rereads[0]:
            self._banner_rereads = [t for t in self._banner_rereads if t > now]
            banner_text = r.read(image, self.regions.get("banner"), "banner")
        if banner_text:
            self.banners.append((now, banner_text))
            self.banners = [(t, x) for t, x in self.banners if now - t < 30]
            if "GOA" in banner_text.upper() and not (parse_banner(banner_text) or {}).get("names"):
                self._card_until = now + 12  # the big GOAL banner: the card over the scorer comes now
        if now < self._card_until:
            self._look_for_goal_card(image, now)
        if self._penalty_card and now < self._penalty_card[1]:
            self._look_for_penalty_name(image)

        self._ticks += 1
        if self.user_colors and self._ticks % self.ring_every == 1 % self.ring_every:
            self._track_colors(image, now)
        raw_fight = self._read_fight_corner(image, now)
        raw_panel = self._read_panel(image, now)
        raw_controlled = r.read(image, self.regions.get("controlled"), "line") if self.controlled_box else None
        self._track_controlled(raw_controlled, now)

        raw_teams = self._read_teams(image) if self.on_teams and self._ticks % self.teams_every == 0 else None

        score = parse_score(raw_score)
        raw_strips = self._read_strips(image, now) if score is not None else None
        if score is not None and self.game.score is not None and score != self.game.score:
            # A new score only counts where the scoreboard is: a pause or stats screen puts other numbers there.
            raw_teams = raw_teams if raw_teams is not None else self._read_teams(image)
            if not self._board_shows_match(raw_teams):
                score = None
        if raw_teams and parse_teams(raw_teams):
            self._teams_seen = True
        self._check_calibration(image, bool(parse_clock(raw_clock)) and (score is not None or banner_text is not None
                                                                        or bool(self._recent_banner_text(5))))
        # A banner covering the scoreboard (goal, assists, penalty) shows the time *elapsed* in the period,
        # the scoreboard the time left; the clock is stopped then anyway, so it is read only with the score.
        counted = self.count_goals and self.game.score is not None
        changes = self.game.feed(parse_period(raw_period), parse_clock(raw_clock) if score else None,
                                 None if counted else score)
        if counted and score is not None and parse_clock(raw_clock):
            side = self.score_counter.feed(self._digit_sigs(image), read_agrees=score == self.game.score)
            if side is not None:
                changes += self.game.goal(side)
        if self._after_seek:
            changes = []  # the first readings after a jump are where we landed, not a new period or goal
            if self.game.period and self.game.score is not None:
                self._after_seek = False
        self.readings = {
            "period": raw_period, "clock": raw_clock, "score": raw_score, "controlled": raw_controlled,
            "teams": raw_teams or self.readings.get("teams"),
            "fight": raw_fight,
            "panel": raw_panel,
            "strips": raw_strips,
            "fightTracking": bool(self.fights.current),
            "controlledPlayer": (self.controlled or {}).get("label"),
            "userPlayers": [{"userId": uid, "color": self.user_colors.get(uid), "player": m["label"],
                             "ago": round(now - m["at"])} for uid, m in self.user_players.items()],
            "banner": self.banners[-1][1] if self.banners else None,
            "state": {"period": self.game.period, "clock": self.game.clock,
                      "score": list(self.game.score) if self.game.score else None},
        }

        if self.on_readings:
            self.on_readings({**self.readings, "bannerRead": banner_text}, frame)

        self._dispatch(changes, frame)
        if (score is None or not parse_clock(raw_clock)) and self._dark(image, "pause"):
            self._on_pause(r.read(image, self.regions.get("pause"), "line"), frame)

        if banner_text:
            self._on_banner(banner_text, frame)
        if raw_strips and not self.game.period == "SO":
            self._on_strips(raw_strips, frame)
        if self.fights.due(now):
            self._on_fight_decided(frame)
        if raw_teams and self.on_teams:
            from .matchcheck import parse_teams
            self.on_teams(parse_teams(raw_teams), self.game.period)

    def _ask(self, kind: str, text: str, frame: bytes | None, suggestion: dict | None = None):
        """A question; its suggestion remembers the period it happened in (it may be recorded much later)."""
        if suggestion is not None and self.game.period and "periodLabel" not in suggestion:
            suggestion = {**suggestion, "periodLabel": self.game.period}
        return self.questions.ask(kind, text, frame, suggestion)

    def _digit_sigs(self, image) -> tuple[list[int], list[int]]:
        """Thumbnails of the top and bottom score digit."""
        r = self.regions.get("score")
        top = Region("score_top", "", r.x, r.y, r.w, r.h / 2)
        bottom = Region("score_bottom", "", r.x, r.y + r.h / 2, r.w, r.h / 2)
        return signature(image, top, (12, 16)), signature(image, bottom, (12, 16))

    def _dispatch(self, changes: list, frame: bytes) -> None:
        for kind, value in changes:
            if kind == "score":
                self._on_score_change(value, frame)
            elif kind == "mismatch":
                (a, b), (c, d) = value
                if self.on_note:
                    self.on_note(f"  Pozor: hra ukazuje {c}:{d}, napočítal som {a}:{b}. Góly neruším (číslica sa mohla "
                                 f"prečítať zle), skontroluj na videu.")
            elif kind == "resync":
                (a, b), (c, d) = value
                if self.on_note:
                    self.on_note(f"  Skóre na obrazovke sa zmenilo z {a}:{b} na {c}:{d} naraz (nie o jeden gól): "
                                 f"beriem ho bez gólov, skontroluj na videu.")
            elif self.on_game_change:
                self.on_game_change(kind, value)

    # ─── pause and intermission header ────────────────────────────────────

    def _dark(self, image, region_name: str, limit: float = 90.0) -> bool:
        """The pause screens are dark grey: only then is their header worth reading."""
        sig = signature(image, self.regions.get(region_name), (16, 4))
        return sum(sig) / len(sig) < limit

    def _on_pause(self, raw: str | None, frame: bytes) -> None:
        """
        The header of a pause or intermission screen, read the same twice in a row: the score and period as
        the game itself states them. Goals or a period end the scoreboard reading missed are caught up here.
        """
        from .ocr import _edits, parse_pause

        p = parse_pause(raw)
        if p and max(p["score"]) >= 30:
            p = None  # two digits glued together ('COLS5')
        key = (p["teams"], p["score"], p["period"], p["intermission"]) if p else None
        # The same header twice among the last four reads: the end screen is short and every read differs a bit.
        self._pause_reads = (self._pause_reads + [key])[-4:]
        if key is None or key == self._pause_done:
            return
        once = self._pause_reads.count(key) < 2
        self._pause_done = key
        m = self.context.get("match") or {}
        home, away = (m.get("homeTeamShortName") or "").upper(), (m.get("awayTeamShortName") or "").upper()
        same = lambda read, team: bool(team) and team != "?" and (team.startswith(read) or _edits(read, team) <= 1)  # noqa: E731
        (a, b), (sa, sb) = p["teams"], p["score"]
        if same(a, home) and same(b, away):
            home_score, away_score = sa, sb
        elif same(a, away) and same(b, home):
            home_score, away_score = sb, sa
        elif not (home and away) or "?" in (home, away):
            home_score, away_score = (sa, sb) if self.home_first else (sb, sa)  # header in scoreboard order
        else:
            return  # another match's header
        score = (home_score, away_score) if self.home_first else (away_score, home_score)
        if p["period"] == "FINAL":
            # The end screen of this match (its teams): the match is over. Its digits misread like any (5 as 6),
            # so it adds no goals; a different score is only noted.
            if self.on_note:
                self.on_note(f"  Koniec zápasu podľa obrazovky: {a} {sa} – {b} {sb}.")
            changes = self.game.checkpoint("FINAL", True, None)
            if self.game.score is not None and score != self.game.score:
                changes.append(("mismatch", (self.game.score, score)))
            self._dispatch(changes, frame)
            return
        if once:
            self._pause_done = None  # a pause header counts when read the same twice
            return
        if self.on_note:
            what = "prestávky" if p["intermission"] else "pauzy"
            self.on_note(f"  Kontrola podľa {what}: {a} {sa} – {b} {sb}, {p['period']}"
                         + (f" {p['clock']}" if p.get("clock") else "") + ".")
        before = self.game.score
        changes = self.game.checkpoint(p["period"], p["intermission"], score)
        if before is not None and self.game.score != before:
            # Goals the header showed first: the digits will change for them later, that's no new goal.
            for k in (0, 1):
                self.score_counter.absorb[k] += max(self.game.score[k] - before[k], 0)
        self._dispatch(changes, frame)

    # ─── power play strips ────────────────────────────────────────────────

    def _read_strips(self, image, now: float) -> dict:
        """The strips right of the team rows (read only with the scoreboard on screen)."""
        return {row: self.reader.read(image, self.regions.get(f"pp_{row}"), "strip") for row in ("top", "bottom")}

    def _on_strips(self, raw: dict, frame: bytes) -> None:
        """
        A power play starting next to one row is a penalty of the other team. It runs until the strip has been
        gone for a while (PP_GONE seconds: replays and stoppages hide it too). It counts once, when read twice
        with a time just after its start (2:00, 4:00 or 5:00). A second penalty during it is the time jumping
        back to such a start and staying there three reads in a row; one stray read ('0:22' as '2:18') isn't.
        """
        from .ocr import parse_strip

        now = self.now()
        for row in ("top", "bottom"):
            parsed = parse_strip(raw.get(row))
            st = self._pp_rows.setdefault(row, {"active": False, "reads": 0, "seen": -1e9, "times": [], "double": 0})
            if not parsed or parsed[0] not in ("pp", "pp2"):
                if st["active"] and now - st["seen"] > PP_GONE:
                    st.update(active=False, reads=0, times=[], double=0)
                continue
            if parsed[0] == "pp2":
                # 5 on 3: the other team took a second penalty. Read twice, counted once per 5-on-3.
                st["double"] = st.get("double", 0) + 1
                if st["double"] == 2:
                    if not st["active"]:
                        st.update(active=True, times=[])
                        self._count_strip_penalty(row, None, frame)  # both at once: the first one too
                    self._count_strip_penalty(row, None, frame)
                st["seen"] = now
                continue
            st["double"] = 0 if st.get("double", 0) < 2 else st["double"]
            secs = parsed[1] if parsed[1] is not None and parsed[1] <= 300 else None
            gap = now - st["seen"]
            st["seen"] = now
            if not st["active"]:
                st["reads"] = st["reads"] + 1 if gap < 5 else 1
                if st["reads"] >= 2 and (secs is None or _pp_fresh(secs)):
                    st.update(active=True, times=[secs] if secs is not None else [])
                    self._count_strip_penalty(row, secs, frame)
                continue
            if secs is None:
                continue
            st["times"] = (st["times"] + [secs])[-8:]
            last3, before = st["times"][-3:], st["times"][:-3]
            if len(last3) == 3 and all(_pp_fresh(t) for t in last3) and before and min(before) < 90:
                st["times"] = last3
                self._count_strip_penalty(row, secs, frame)

    def _count_strip_penalty(self, row: str, secs: int | None, frame: bytes) -> None:
        minutes = 5 if (secs or 0) > 240 else 4 if (secs or 0) > 125 else 2
        # The row with the power play is not the one penalised; the top row is the first team.
        penalised_first = row == "bottom"
        self._on_strip_penalty(penalised_first == self.home_first, minutes, frame)

    def _on_strip_penalty(self, home_penalised: bool, minutes: int, frame: bytes) -> None:
        from .strength import game_seconds

        now = self.now()
        if self._last_penalty and self._last_penalty[2] == "banner" and now - self._last_penalty[1] < 40:
            self._last_penalty = (self._last_penalty[0], self._last_penalty[1], "banner+strip")
            return  # the penalty banner already told it (with the player's name)
        ours = home_penalised == bool(self.context.get("hostedIsHome", True))
        clock = self.game.clock
        m = self.context.get("match") or {}
        team = m.get("homeTeamShortName" if home_penalised else "awayTeamShortName")
        def make(our: bool) -> dict:
            return ({"kind": "penalty", "userId": None, "rosterPlayerId": None, "userSure": False,
                     "whoLabel": f"hráč {team or 'nášho tímu'} (kto, neviem)"} if our
                    else {"kind": "opp_penalty", "whoLabel": team or "súper"}) | \
                   {"clock": clock, "seenAt": now, "minutes": minutes, "source": "strip"}
        s = make(ours)
        if not self.context.get("hostedKnown", True):
            s.update(sideUnknown=True, homeScored=home_penalised, alt=make(not ours))
        at = game_seconds(self.game.period, clock)
        if at is not None:
            self.strength.add(ours=ours, user_id=None, label=s["whoLabel"], at=at, minutes=minutes)
        q = self._ask("penalty", self._penalty_text(s), frame, s)
        self._last_penalty = (q.id, now, "strip")
        if ours or s.get("sideUnknown"):
            # The penalised player is shown next: on the boards, a full-screen card, at the penalty box.
            self._penalty_card = (q.id, now + 25)

    @staticmethod
    def _penalty_text(s: dict) -> str:
        if s.get("kind") == "penalty":
            return f"Trest ({s.get('minutes', 2)} min): {s.get('whoLabel')}?"
        return f"Trest súpera ({s.get('minutes', 2)} min, {s.get('whoLabel')}): naša presilovka?"

    def _board_shows_match(self, raw_teams: str | None) -> bool:
        """The scoreboard's team rows show this match's teams (loosely: 'CO VA' is COL – VAN cut short)."""
        from .matchcheck import parse_teams
        from .ocr import _edits

        if not self._teams_seen:
            return True  # teams never read on this video: nothing to check against
        teams = parse_teams(raw_teams)
        if not teams:
            return False
        m = self.context.get("match") or {}
        expected = [t.upper() for t in (m.get("homeTeamShortName"), m.get("awayTeamShortName")) if t and t != "?"]
        if not expected:
            return True
        return all(any(e.startswith(row) or _edits(row, e) <= 1 for e in expected) for row in teams)

    def _track_controlled(self, text: str | None, now: float) -> None:
        """
        Remembers who the console controls. The box disappears during banners and replays, so the
        last reading is the player who had the puck before the goal. A name counts after two equal reads.
        """
        from .ocr import find_controlled, parse_controlled

        c = parse_controlled(text)
        if not c:
            return
        key = f"{c['number']} {c['surname']}"
        count = self._controlled_candidate[1] + 1 if self._controlled_candidate and self._controlled_candidate[0] == key else 1
        self._controlled_candidate = (key, count)
        if count < 2:
            return
        if self.controlled and self.controlled["key"] == key:
            self.controlled["at"] = now
            return
        player = find_controlled(c, self.context.get("roster", []))
        users = self.context.get("users", [])
        mem_uid = self._user_by_memory(player["rosterPlayerId"]) if player else None
        # Who: the console's own user, else the ring the player was last seen under. Never by position:
        # users swap players (a bad line change, a game glitch).
        user = next((u for u in users if u["userId"] == self.controlled_user_id), None) \
            or next((u for u in users if u["userId"] == mem_uid), None)
        self.controlled = {
            "key": key, "at": now, "number": c["number"],
            "label": player_label(player) if player else f"{c['number']} {c['initial']}. {c['surname']}",
            "rosterPlayerId": player["rosterPlayerId"] if player else None,
            "userId": user["userId"] if user else None,
            "userSure": bool(user),
        }

    # ─── calibration ───────────────────────────────────────────────────────

    def _check_calibration(self, image, read_ok: bool) -> None:
        """After a few bad reads in a row, fits the scoreboard regions to the picture (see autocal.py)."""
        self._misses = 0 if read_ok else self._misses + 1
        if not self.autocal or self._misses < self.autocal_after or self._ticks - self._autocal_at < self.autocal_pause:
            return
        from .autocal import calibrate

        self._autocal_at = self._ticks
        result = calibrate(image, self.reader)
        if not result:
            return
        regions, (dx, dy) = result
        changed = any(abs(self.regions.get(n).x - r.x) > 1e-4 or abs(self.regions.get(n).y - r.y) > 1e-4
                      for n, r in regions.items())
        if not changed:
            return
        for name, r in regions.items():
            self.regions.update(name, r.x, r.y, r.w, r.h)
        self._misses = 0
        self.score_counter.rebase()  # the digits sit elsewhere in the region now
        if self.on_note:
            self.on_note(f"Oblasti scoreboardu som nastavil automaticky (posun {dx:+d}, {dy:+d} px pri 1080p).")

    def _burst_banner(self, frame: bytes) -> None:
        from PIL import Image

        try:
            image = Image.open(io.BytesIO(frame))
            image.load()
        except Exception:  # noqa: BLE001
            return
        text = self.reader.read(image, self.regions.get("banner"), "banner")
        if text:
            now = self.now()
            self.banners.append((now, text))
            self._on_banner(text, frame)

    # ─── goal card over the scorer ────────────────────────────────────────

    def _look_for_goal_card(self, image, now: float) -> None:
        """
        Right after a goal EA NHL floats a card over the scorer ('GOAL N. KADRI C#91'), anywhere on the
        ice. The whole frame is read for it; a name on our roster becomes a goal banner, for when the
        banner with the scorer's name slides by unread.
        """
        from .ocr import find_players

        import re

        text = self.reader.read(image, Region("card", "", 0.0, 0.0, 1.0, 1.0), "card") or ""
        # The card puts the jersey number right after the name ('KADRI C#91'); the name tags under the rings
        # have no number, so a name counts only next to one.
        names = re.findall(r"([A-Z][A-Z'’\-]{2,})\W{0,3}[A-Z]{0,2}#\d{1,2}", text.upper())
        players = [p for n in names for p in find_players(n, self.context.get("roster", []))[:1]]
        if not players:
            return
        self._card_until = 0.0
        self.parsed_banners.append({"type": "goal", "names": [players[0]["surname"].upper()], "at": now,
                                    "clock": self.game.clock, "card": True})
        if self.on_note:
            self.on_note(f"  Karta gólu nad hráčom: {player_label(players[0])}.")

    def _look_for_penalty_name(self, image) -> None:
        """
        After our penalty EA NHL names the player ('TRIPPING 91 N. KADRI' on the boards, a 'NAZEM KADRI C91'
        card, 'PENALTY TRIPPING NAZEM KADRI 2:00' at the box). The whole frame is read; a word that is the
        only roster player's surname (or its start, four letters or more) or first name names him.
        """
        import re

        from .ocr import _key

        qid = self._penalty_card[0]
        q = self.questions.get(qid)
        if q is None or q.status != "open":
            self._penalty_card = None
            return
        text = self.reader.read(image, Region("card", "", 0.0, 0.0, 1.0, 1.0), "card") or ""
        roster = self.context.get("roster", [])
        player = None
        upper = text.upper()
        # Only as the penalty screens write it: a first name ('NAZEM'), or a surname after an initial or a
        # number ('N. KADRI', '91 N. KADRI') or before one ('KADRI C91'). A bare surname is a name tag on the ice.
        for m in re.finditer(r"([A-Z][A-Z'’\-]{3,})", upper):
            word, before, after = m.group(1), upper[max(0, m.start() - 4):m.start()], upper[m.end():m.end() + 5]
            k = _key(word)
            by_first = {p["rosterPlayerId"]: p for p in roster if _key(p.get("firstName") or "") == k}
            marked = re.search(r"(\b[A-Z]\s*[.,]|\d)\s*$", before) or re.match(r"\W{0,2}[A-Z]{0,2}#?\d", after)
            by_surname = {p["rosterPlayerId"]: p for p in roster if _key(p["surname"]).startswith(k)} if marked else {}
            for found in (by_first, by_surname):
                if len(found) == 1:
                    player = next(iter(found.values()))
                    break
            if player:
                break
        if not player:
            return
        self._penalty_card = None
        r = self._resolve(player["surname"]) or {}
        s = {**q.suggestion, "kind": "penalty", "rosterPlayerId": player["rosterPlayerId"], "userId": r.get("userId"),
             "userSure": bool(r.get("userId")), "whoLabel": self._who(r.get("userId"), player_label(player))}
        if s.get("sideUnknown"):
            s = {k: v for k, v in s.items() if k not in ("sideUnknown", "homeScored", "alt")}  # a name on our roster: ours
        self.questions.suggest(qid, s, self._penalty_text(s))
        if self.on_note:
            self.on_note(f"  Trest dostal: {s['whoLabel']}.")

    # ─── line panel ───────────────────────────────────────────────────────

    def _read_panel(self, image, now: float) -> str | None:
        """
        The line panels show for about three seconds at a faceoff, the away team's bottom left and the home
        team's bottom right: both are read when their corner changes and just after; _on_panel keeps ours.
        """
        texts = []
        for name in ("panel", "panel_right"):
            region = self.regions.get(name)
            detector = self._panel_detectors.setdefault(name, ChangeDetector(threshold=8.0, confirm_frames=1,
                                                                            cooldown=2.0, clock=lambda: self.now()))
            rereads = self._panel_rereads.setdefault(name, [])
            first = detector.baseline is None
            if detector.feed(signature(image, region)) or first:
                self._panel_rereads[name] = [now + 0.9, now + 1.9]
            elif rereads and now >= rereads[0]:
                self._panel_rereads[name] = [t for t in rereads if t > now]
            else:
                continue
            text = self.reader.read(image, region, "panel")
            self._on_panel(text, now)
            texts.append(text or "")
        return " | ".join(texts) if texts else None

    def _on_panel(self, text: str | None, now: float) -> None:
        """
        Our line at a faceoff: each position's player is skated by the user whose ring has that position's
        colour (LW blue, C yellow, RW red, LD green, RD cyan). Only a complete line counts (all three
        forwards, or both defencemen, all on our roster): a penalty-kill unit of two doesn't follow the rule.
        """
        from .ocr import find_controlled, parse_panel
        from .rings import COLOR_NAMES_SK

        slots = parse_panel(text)
        roster = self.context.get("roster", [])
        by_color = {c.lower(): uid for uid, c in self.user_colors.items()}
        for group in (("LW", "C", "RW"), ("LD", "RD")):
            if not all(p in slots for p in group):
                continue
            players = [find_controlled({"surname": slots[p][1], "initial": slots[p][0]}, roster) for p in group]
            if not all(players) or len({p["rosterPlayerId"] for p in players}) < len(group):
                continue
            changed = []
            for pos, player in zip(group, players):
                uid = by_color.get(POSITION_COLORS[pos])
                if uid is None:
                    continue
                pid = player["rosterPlayerId"]
                if (self.user_players.get(uid) or {}).get("rosterPlayerId") != pid:
                    changed.append(f"{COLOR_NAMES_SK.get(POSITION_COLORS[pos], POSITION_COLORS[pos])} {player_label(player)}")
                for other, mem in list(self.user_players.items()):
                    if other != uid and mem["rosterPlayerId"] == pid:
                        del self.user_players[other]
                self.user_players[uid] = {"rosterPlayerId": pid, "label": player_label(player), "at": now}
                self._ring_reads += [(now, uid, pid)] * 4  # the panel is surer than a name tag read on the ice
                self._panel_owner[pid] = uid
                seen = self.ring_history.setdefault(uid, [])
                if player_label(player) not in seen:
                    seen.append(player_label(player))
            if changed and self.on_note:
                self.on_note("  Formácia pri buly: " + ", ".join(changed) + ".")

    # ─── fights ───────────────────────────────────────────────────────────

    def _read_fight_corner(self, image, now: float) -> str | None:
        """Reads the fight corner when it changes (and once more when it has settled); announces a possible fight."""
        from .fight import parse_fight_names
        from .ocr import find_players

        region = self.regions.get("fight")
        text = None
        first = self.fight_detector.baseline is None
        if self.fight_detector.feed(signature(image, region)) or first:
            text = self.reader.read(image, region, "text")
            self._fight_reread_at = now + 1.5
        elif self._fight_reread_at and now >= self._fight_reread_at:
            self._fight_reread_at = None
            text = self.reader.read(image, region, "text")
        self._side_from_panel(text)
        names = parse_fight_names(text)
        # One of the names must be one of ours (on the roster, or learnt under a ring): that corner also shows
        # stray words of other overlays ('SHOOTING', 'SAVES', 'THREAT') that are no fight at all.
        roster = self.context.get("roster", [])
        if any(len(n) >= 3 and find_players(n, roster) for n in names):
            self.fights.announce(names, now)
        return text

    def _track_fight_rings(self, frame: bytes) -> None:
        """While a possible fight is tracked: ring positions of every user on every black-box frame."""
        if not (self.user_colors and self.pillow):
            return
        from PIL import Image

        from .fight import ring_center
        from .rings import find_rings, hue_band

        try:
            image = Image.open(io.BytesIO(frame))
            image.load()
        except Exception:  # noqa: BLE001
            return
        bands = {}
        for uid, color in self.user_colors.items():
            try:
                bands[str(uid)] = hue_band(color)
            except ValueError:
                continue
        spots = find_rings(image, bands)
        self.fights.add_rings(self.now(), {int(k): ring_center(box) for k, box in spots.items()})

    def _on_fight_decided(self, frame: bytes) -> None:
        r = self.fights.decide()
        if self.on_moment:
            self.on_moment("fight", self.fights.window + 5, 5)
        users = self.context.get("users", [])
        # One of the two names in the corner is ours (on the roster); the other is the opponent.
        by_name = next((x for n in r["names"] if (x := self._resolve(n)) and x.get("rosterPlayerId")), None)
        # Who: the ring seen in the fight, else the ring that player's name was last read under.
        uid = r["userId"] if r["userId"] is not None else (by_name or {}).get("userId")
        user = next((u for u in users if u["userId"] == uid), None)
        if user is None:
            return  # no ring of ours: not our users' fight (or not a fight at all)
        # The player: the name last read under that ring, else our name from the corner.
        player_id = (self.user_players.get(uid) or {}).get("rosterPlayerId") or (by_name or {}).get("rosterPlayerId")
        outcome = r["outcome"]
        suggestion = {"kind": "fight", "userId": uid, "rosterPlayerId": player_id, "fightOutcome": outcome,
                      "userSure": r["userId"] is not None, "clock": self.game.clock, "seenAt": r["at"]}
        label = {"Won": "vyhral", "Lost": "prehral"}.get(outcome, "výsledok neviem")
        who = self._who(uid, self._player_name(player_id))
        opponents = [n for n in r["names"] if not ((x := self._resolve(n)) and x.get("rosterPlayerId"))]
        suggestion["whoLabel"] = who
        if opponents:
            suggestion["opponentLabel"] = opponents[0]
        how = "podľa krúžku" if r["userId"] is not None else "podľa mena v rohu, krúžok som nevidel"
        self._ask("fight", f"Bitka: {who}, {label}? ({how})", frame, suggestion)

    def _track_colors(self, image, now: float) -> None:
        """Reads the name tag under each user's ring and remembers the player once read twice in a row."""
        from .ocr import _key, find_controlled, match_alias
        from .rings import find_rings, hue_band, tag_name

        bands = {}
        for uid, color in self.user_colors.items():
            try:
                bands[uid] = hue_band(color)
            except ValueError:
                continue
        spots = find_rings(image, {str(uid): band for uid, band in bands.items()})
        self._prefetch(image, [(Region(f"tag:{self.user_colors[int(k)]}", "", x, y, w, h), "tag")
                               for k, (x, y, w, h) in spots.items()])
        self.ring_labels = {}
        for key, (x, y, w, h) in spots.items():
            uid = int(key)
            name = tag_name(self.reader.read(image, Region(f"tag:{self.user_colors[uid]}", "", x, y, w, h), "tag"))
            mem = self.user_players.get(uid)
            # For the page: a label at each ring with its colour, what was read now and the player it counts as.
            self.ring_labels[uid] = {"color": self.user_colors[uid], "colorName": self._color_sk(uid),
                                     "box": [round(v, 4) for v in (x, y, w, h)], "read": name,
                                     "player": mem["label"] if mem else None}
            if not name:
                continue
            player = find_controlled({"surname": name.upper(), "initial": ""}, self.context.get("roster", []))
            if not player:
                alias = match_alias(name, self.aliases)
                if alias and alias.get("rosterPlayerId"):
                    player = next((p for p in self.context.get("roster", [])
                                   if p["rosterPlayerId"] == alias["rosterPlayerId"]), None)
            longer = False
            if not player and self.context.get("learnRoster"):
                player, longer = self._similar_learned(name)
            elif player and player.get("learned"):
                longer = len(_key(name)) - len(_key(player["surname"])) >= 3 and _key(player["surname"]) in _key(name)
            if not player and not self.context.get("learnRoster"):
                continue
            key = player["rosterPlayerId"] if player else name.upper()
            # The tag is small and the video hazy: a name counts once it is the reading in 3 of the last 7
            # (a new three-letter name in 5: short scraps of longer names read like that too).
            votes = self._tag_votes.setdefault(uid, [])
            votes.append(key)
            del votes[:-7]
            count = votes.count(key)
            self._tag_candidates[uid] = (key, count)
            if player:
                self._ring_reads.append((now, uid, player["rosterPlayerId"]))
                self._ring_reads = [r for r in self._ring_reads if now - r[0] <= RING_MEMORY]
            if count < (3 if player or len(name) >= 4 else 5):
                continue
            if not player:
                player = self._learn_player(name)
            elif longer:
                self._complete_learned(player, name)
            pid = player["rosterPlayerId"]
            seen = self.ring_history.setdefault(uid, [])
            if player_label(player) not in seen:
                seen.append(player_label(player))
            self.user_players[uid] = {"rosterPlayerId": pid, "label": player_label(player), "at": now}
            self.ring_labels[uid]["player"] = player_label(player)
            for other, mem in list(self.user_players.items()):
                if other != uid and mem["rosterPlayerId"] == pid:
                    del self.user_players[other]  # a player is skated by one user at a time

    def _similar_learned(self, name: str) -> tuple[dict | None, bool]:
        """
        A player already learnt under a ring that this reading is a slip of: cut short at either end (LEHK,
        CKINNON for MACKINNON), a letter or two wrong (ROV for ROY, LANOESKOG), or the learnt name was the
        cut one (LANDE, now LANDESKOG). Returns (player, the reading is the longer, fuller name).
        """
        from .ocr import _edits, _key

        k = _key(name)
        if len(k) < 3:
            return None, False
        for p in self.context.get("roster", []):
            if not p.get("learned"):
                continue
            pk = _key(p["surname"])
            if len(k) >= 4 and k in pk:
                return p, False
            if len(pk) >= 4 and pk in k:
                # A full name is longer by a few letters (LANDE → LANDESKOG); one or two more are the
                # initial and the dot read into the tag (JTOEWS, COCONNOR): the same player, the name stays.
                return p, len(k) - len(pk) >= 3
            if len(k) >= 4 and _edits(k, pk) <= (1 if max(len(k), len(pk)) < 7 else 2):
                return p, False
        return None, False

    def _complete_learned(self, player: dict, name: str) -> None:
        """A learnt name that was read cut short ('Lande') gets the full reading ('Landeskog')."""
        old = player_label(player)
        player["surname"] = name.strip().title()
        new = player_label(player)
        for seen in self.ring_history.values():
            seen[:] = [new if x == old else x for x in seen]
        for mem in self.user_players.values():
            if mem["rosterPlayerId"] == player["rosterPlayerId"]:
                mem["label"] = new
        if self.on_note:
            self.on_note(f"  Hráč spod krúžku {old} je celým menom {new}.")

    def _learn_player(self, name: str) -> dict:
        """A player not on any roster, read twice under a ring: added to the match's roster (it is ours)."""
        roster = self.context.setdefault("roster", [])
        p = {"rosterPlayerId": max((r["rosterPlayerId"] for r in roster), default=9000) + 1,
             "firstName": "", "surname": name.strip().title(), "position": None, "learned": True}
        roster.append(p)  # the same list the recorder's session checks players against
        if self.on_note:
            self.on_note(f"  Nový hráč spod krúžku {self._color_sk(self._tag_owner(name))}: {p['surname']}")
        return p

    def _tag_owner(self, name: str) -> int | None:
        return next((uid for uid, (key, _) in self._tag_candidates.items() if key == name.upper()), None)

    def _color_sk(self, user_id) -> str:
        from .rings import COLOR_NAMES_SK

        color = self.user_colors.get(user_id) or ""
        return COLOR_NAMES_SK.get(color.lower(), color)

    def _user_by_memory(self, roster_player_id) -> int | None:
        """
        The user whose ring this hockey player's name was read under most in the last minutes. A tag box
        catches a neighbour's name now and then, so one stray read must not move the player to another ring.
        Without such reads: the ring the name was last read under (only the last name per ring counts).
        """
        from collections import Counter

        if roster_player_id in self._panel_owner:
            # The line panel put him at a position, and each user keeps one position all match: that ring.
            return self._panel_owner[roster_player_id]
        now = self.now()
        votes = Counter(uid for at, uid, pid in self._ring_reads if pid == roster_player_id and now - at <= RING_MEMORY)
        if votes:
            (uid, n), *rest = votes.most_common()
            if n >= 2 and (not rest or n > rest[0][1]):
                return uid
        hits = [(m["at"], uid) for uid, m in self.user_players.items() if m["rosterPlayerId"] == roster_player_id]
        return max(hits)[1] if hits else None

    def _controlled_before(self, at: float, seconds: float = 30) -> dict | None:
        """The controlled player seen last before `at` (the goal), if seen recently enough."""
        c = self.controlled
        return c if c and at - seconds <= c["at"] <= at + 1 and c.get("rosterPlayerId") else None

    def _recent_banner_text(self, seconds: float = 20) -> str:
        now = self.now()
        return " | ".join(x for t, x in self.banners if now - t < seconds)

    def _recent(self, kind: str, seconds: float = 40) -> dict | None:
        """
        The last banner of a kind, if recent. A goal or assists banner also stays valid while the game clock
        stands where it stood when the banner showed: the same stoppage (celebration and replays take a minute).
        """
        now = self.now()
        b = next((b for b in reversed(self.parsed_banners) if b["type"] == kind), None)
        if b is None:
            return None
        if self._new_goal and b.get("used"):
            return None  # a banner names one goal: this score change is another one
        if now - b["at"] < seconds:
            return self._best_read(b)
        if kind not in ("goal", "assists"):
            return None
        # Not used by a goal yet: the score it belongs to can be read late (after the replays, even after
        # the faceoff when the score row didn't read). Two goals are never this close together.
        return self._best_read(b) if not b.get("used") and now - b["at"] < 150 else None

    def _best_read(self, b: dict) -> dict:
        """
        A banner is read several times as it slides in and out ('ROY AS', then 'R .'): of the reads of the same
        banner, the one whose names are found on the roster, else the last.
        """
        if b["type"] not in ("goal", "assists"):
            return b
        same = [x for x in self.parsed_banners if x["type"] == b["type"] and abs(x["at"] - b["at"]) <= 15
                and bool(x.get("used")) == bool(b.get("used"))]
        return max(same, key=lambda x: (sum(1 for n in x["names"] if self._resolve(n)), x["at"]))

    def _use_goal_banners(self) -> None:
        """The goal and assists banners shown so far belong to the goal just handled."""
        for b in self.parsed_banners:
            if b["type"] in ("goal", "assists"):
                b["used"] = True

    def _on_score_change(self, change, frame: bytes) -> None:
        self._new_goal = True
        try:
            self._score_change(change, frame)
        finally:
            self._new_goal = False

    def _score_change(self, change, frame: bytes) -> None:
        # The scorer's banner comes with the new score (at the faceoff after the replays) and slides by in
        # about two seconds: read the banner on every frame now.
        self._banner_burst_until = self.now() + 8
        (old_first, old_second), (first, second) = change
        if first + second <= old_first + old_second:
            return  # a correction or replay, not a new goal
        if self.game.period == "SO":
            return  # shootout goals come from the banner
        home, away = (first, second) if self.home_first else (second, first)
        old_home = old_first if self.home_first else old_second
        home_scored = home > old_home
        self._last_goal_side = home_scored
        self._decide_side(home_scored)
        ours = home_scored == bool(self.context.get("hostedIsHome", True))
        suggestion = self._goal_suggestion(ours)
        if not ours:
            suggestion.update(self._opponent_scorer())
        if not self.context.get("hostedKnown", True):
            # Which team is ours isn't known yet: keep the other reading too, and wait (see _apply_side).
            alt = self._goal_suggestion(not ours)
            if ours:
                alt.update(self._opponent_scorer())
            suggestion.update(sideUnknown=True, homeScored=home_scored, alt=alt)
        # The goal banner covers the score, so the score changes seconds after the goal: prefer
        # the clock read when the banner appeared.
        goal_banner = self._recent("goal")
        suggestion["clock"] = (goal_banner or {}).get("clock") or self.game.clock
        if goal_banner:
            suggestion["seenAt"] = goal_banner["at"]  # the moment of the goal, for the black box and the check
        suggestion.update(self._goal_strength(ours, suggestion["clock"]))
        q = self._ask("score_change", self._goal_text(suggestion, home, away), frame, suggestion)
        self._score_question = (q.id, self.now())
        if goal_banner:
            self._use_goal_banners()

    def _decide_side(self, home_scored: bool) -> bool:
        """
        Offline, from the video: which team is ours is not known until a player seen under a ring (ours)
        scores. Returns True when it was decided now.
        """
        if self.context.get("hostedKnown", True):
            return False
        goal = self._recent("goal")
        scorer = next((r for n in (goal or {}).get("names", [])[:1] if (r := self._resolve(n))), None)
        if not (scorer and scorer.get("userId")):
            return False
        m = self.context.get("match") or {}
        team = m.get("homeTeamShortName" if home_scored else "awayTeamShortName") or ("domáci" if home_scored else "hostia")
        self._set_side(home_scored, f"náš tím {team} (gól {scorer['label']} spod krúžku "
                                    f"{self._color_sk(scorer['userId'])})")
        return True

    def _set_side(self, hosted_is_home: bool, note: str) -> None:
        self.context["hostedIsHome"] = hosted_is_home
        self.context["hostedKnown"] = True
        self.side_note = note
        if self.on_note:
            self.on_note(f"  Zistené: {note}.")
        self._apply_side()

    def _apply_side(self) -> None:
        """Goals that waited for our side: the reading that matches it (ours or the opponent's)."""
        score = self.game.score or (0, 0)
        home, away = score if self.home_first else (score[1], score[0])
        for q in self.questions.open():
            s = q.suggestion or {}
            if not s.get("sideUnknown"):
                continue
            ours = s["homeScored"] == bool(self.context["hostedIsHome"])
            keep = {k: s[k] for k in ("clock", "seenAt", "periodLabel") if k in s}
            new = s if (s.get("kind") in ("goal", "penalty")) == ours else {**s.get("alt", {}), **keep}
            new = {k: v for k, v in new.items() if k not in ("sideUnknown", "homeScored", "alt")}
            text = self._penalty_text(new) if new.get("kind") in ("penalty", "opp_penalty") else self._goal_text(new, home, away)
            self.questions.suggest(q.id, new, text)

    def _side_from_panel(self, text: str | None) -> None:
        """
        A line-change panel ('COL R. COLTON G. LANDESKOG N. ROY FWD 3') naming a player seen under a ring:
        that team is ours (only our players have rings).
        """
        import re

        if not text or self.context.get("hostedKnown", True) or not re.search(r"\b(FWD|DEF)\s*\d", text.upper()):
            return
        m = self.context.get("match") or {}
        home, away = m.get("homeTeamShortName"), m.get("awayTeamShortName")
        words = set(re.findall(r"[A-Z]{2,}", text.upper()))
        team = home if home in words else away if away in words else None
        ringed = {mem["label"].split()[-1].upper() for mem in self.user_players.values()}
        player = next((w for w in words if w in ringed), None)
        if team and player and team != "?":
            self._set_side(team == home, f"náš tím {team} (striedanie s hráčom {player.title()} spod krúžku)")

    def _opponent_scorer(self) -> dict:
        """The names from the goal banner of an opponent goal, for the person checking it."""
        goal = self._recent("goal")
        if not goal or not goal["names"]:
            return {}
        return {"whoLabel": goal["names"][0], "assistWho": goal["names"][1:3]}

    def _resolve(self, name: str) -> dict | None:
        """A name from a banner → {"userId", "rosterPlayerId", "label"}: roster surname first, then aliases."""
        from .ocr import _key, find_players, match_alias

        roster = self.context.get("roster", [])
        players = find_players(name, roster)
        if not players:
            # A name cut to a few letters at the edge of the banner ('KAD'): the only surname starting so.
            key = _key(name)
            starts = [p for p in roster if len(key) >= 3 and _key(p["surname"]).startswith(key)]
            players = starts if len({_key(p["surname"]) for p in starts}) == 1 else []
        if players:
            p = players[0]
            users = self.context.get("users", [])
            # Who skated with this player: an alias set in config.toml, else the ring the player's name was
            # last read under. Never by position: users swap players (a bad line change, a game glitch).
            alias = match_alias(name, self.aliases)
            uid = (alias or {}).get("userId") or self._user_by_memory(p["rosterPlayerId"])
            user = next((u for u in users if u["userId"] == uid), None) if uid else None
            return {"userId": user["userId"] if user else None, "rosterPlayerId": p["rosterPlayerId"],
                    "label": player_label(p), "userSure": user is not None}
        alias = match_alias(name, self.aliases)
        if alias:
            return {"userId": alias["userId"], "rosterPlayerId": alias["rosterPlayerId"],
                    "label": alias["label"], "userSure": alias["userId"] is not None}
        return None

    def _goal_suggestion(self, ours: bool) -> dict:
        if not ours:
            return {"kind": "opp_goal"}
        s: dict = {"kind": "goal"}
        goal = self._recent("goal")
        assists_banner = self._recent("assists")
        if goal:
            scorer = next((r for n in goal["names"][:1] if (r := self._resolve(n))), None)
            assist_names = goal["names"][1:]
            if assists_banner and assists_banner["at"] >= goal["at"]:
                assist_names = assists_banner["names"]
        elif assists_banner:
            # Only the assists banner was read (the scorer's slid by): those are the assists, the scorer is unknown.
            scorer, assist_names = None, assists_banner["names"]
        else:
            # No recognised banner: look for any roster name in the recent banner texts.
            from .ocr import find_players
            found = find_players(self._recent_banner_text(), self.context.get("roster", []))
            scorer = self._resolve(found[0]["surname"]) if found else None
            assist_names = [p["surname"] for p in found[1:]]
        # Who the console controlled just before the goal (the banner time, else now).
        controlled = self._controlled_before(goal["at"] if goal else self.now())
        if controlled:
            if not scorer:
                scorer = {**controlled, "source": "controlled"}
            elif scorer.get("rosterPlayerId") == controlled["rosterPlayerId"]:
                # banner and controlled player agree: take the controlled player's user, it's surer
                if controlled.get("userId"):
                    scorer = {**scorer, "userId": controlled["userId"], "userSure": True}
            else:
                s["controlledLabel"] = controlled["label"]
        if scorer:
            s.update(rosterPlayerId=scorer["rosterPlayerId"], userId=scorer["userId"],
                     userSure=scorer["userSure"], scorerLabel=scorer["label"])
            if scorer.get("source") == "controlled":
                s["scorerSource"] = "controlled"
            # One player can be named twice (gamertag and surname): keep each once, never the scorer.
            s["whoLabel"] = self._who_or_ai(scorer)
            assists, labels, who, seen = [], [], [], {scorer["rosterPlayerId"]}
            for n in assist_names:
                r = self._resolve(n)
                if r and r["rosterPlayerId"] not in seen:
                    seen.add(r["rosterPlayerId"])
                    labels.append(r["label"])
                    who.append(self._who_or_ai(r))
                    # A player seen under a user's ring is that user's; under no ring, a computer-controlled
                    # (AI) teammate: recorded without a user (statistics only).
                    assists.append({"userId": r["userId"], "rosterPlayerId": r["rosterPlayerId"]})
            s["assists"] = assists[:2]
            s["assistLabels"] = labels[:2]
            s["assistWho"] = who[:2]
        elif goal and goal["names"]:
            # Names nobody saw under a ring (a teammate of the console, or a misread): kept for the check.
            s.update(scorerLabel=goal["names"][0], whoLabel=f"{goal['names'][0]} (bez krúžku)",
                     assistWho=goal["names"][1:3])
        elif assist_names:
            assists, labels, who, seen = [], [], [], set()
            for n in assist_names:
                r = self._resolve(n)
                if r and r["rosterPlayerId"] not in seen:
                    seen.add(r["rosterPlayerId"])
                    labels.append(r["label"])
                    who.append(self._who_or_ai(r))
                    assists.append({"userId": r["userId"], "rosterPlayerId": r["rosterPlayerId"]})
            s.update(assists=assists[:2], assistLabels=labels[:2], assistWho=who[:2])
        return s

    def _goal_text(self, s: dict, home: int, away: int) -> str:
        score = f"{home}:{away}"
        if s.get("kind") == "opp_goal":
            text = f"Skóre {score}: gól súpera"
            if s.get("strength") == "PP":
                text += " v našom oslabení" + (f" (mínus: {', '.join(s['minusLabels'])})" if s.get("minusLabels") else "")
            return text + "?"
        name = s.get("scorerLabel") or self._player_name(s.get("rosterPlayerId"))
        kind = {"PP": "náš gól v presilovke", "SH": "náš gól v oslabení"}.get(s.get("strength"), "náš gól")
        if name and s.get("rosterPlayerId") and not s.get("userId"):
            name += " (AI)"  # under no user's ring: a computer-controlled teammate
        text = f"Skóre {score}: {kind}" + (f", strelec {name}?" if name else ". Kto skóroval?")
        if s.get("scorerSource") == "controlled":
            text += " (podľa ovládaného hráča)"
        elif s.get("controlledLabel"):
            text += f" Pred gólom bol ovládaný {s['controlledLabel']}."
        return text

    def _who_or_ai(self, r: dict) -> str:
        """A resolved player: the user who played them, or 'Name (AI)' for a computer-controlled teammate."""
        return self._who(r["userId"], r["label"]) if r.get("userId") else f"{r['label']} (AI)"

    def _who(self, user_id, player_label: str | None = None) -> str:
        """'Michal (žltý, Nathan Roy)': the user, their ring colour and the player, as far as known."""
        user = next((u for u in self.context.get("users", []) if u["userId"] == user_id), None)
        color = self._color_sk(user_id) or None
        if user and user["name"] == color:
            color = None  # the user is the ring ("žltý"): say the colour once
        inner = ", ".join(x for x in (color, player_label) if x)
        if user is None:
            return (player_label or "neznámy") + " (krúžok nevidel)"
        return user["name"] + (f" ({inner})" if inner else "")

    def _goal_strength(self, ours: bool, clock: str | None) -> dict:
        """Power play, short-handed or even for a goal, and on our penalty kill whom the minus goes to."""
        from .strength import game_seconds

        at = game_seconds(self.game.period, clock or self.game.clock)
        if at is None:
            return {}
        st = self.strength.on_goal(ours=ours, at=at)
        out: dict = {"strength": st["strength"]}
        if st["strength"] != "EV":
            out["goalType"] = "PowerPlay" if st["strength"] == "PP" else "ShortHanded"
        if st["against"]:
            out["minusFor"] = [p.user_id for p in st["against"]]
            out["minusLabels"] = [p.label for p in st["against"]]
        return out

    def _on_penalty_banner(self, parsed: dict, text: str, frame: bytes) -> None:
        """A penalty: ours when a name is on our roster (the user: by ring), else the opponent's."""
        import re

        from .strength import game_seconds

        now = self.now()
        recent = [b for b in self.parsed_banners[:-1] if b["type"] == "penalty" and now - b["at"] < 30]
        if recent:
            return  # the same penalty shown again (the banner slides, replays)
        strip_q = self.questions.get(self._last_penalty[0]) \
            if self._last_penalty and self._last_penalty[2] == "strip" and now - self._last_penalty[1] < 40 else None
        m = re.search(r"\b(2|4|5|10)\s*(?:MIN|:00|')", text.upper())
        minutes = int(m.group(1)) if m else 2
        who = next((r for n in parsed["names"] if (r := self._resolve(n)) and r.get("rosterPlayerId")), None)
        clock = self.game.clock
        at = game_seconds(self.game.period, clock)
        if who:
            label = self._who(who["userId"], who["label"])
            s = {"kind": "penalty", "userId": who["userId"], "rosterPlayerId": who["rosterPlayerId"],
                 "userSure": who["userSure"], "clock": clock, "seenAt": now, "minutes": minutes, "whoLabel": label}
            text_q = f"Trest ({minutes} min): {label}?"
        else:
            label = ", ".join(parsed["names"]) or "súper"
            s = {"kind": "opp_penalty", "clock": clock, "seenAt": now, "minutes": minutes, "whoLabel": label}
            text_q = f"Trest súpera ({minutes} min, {label}): naša presilovka?"
        if strip_q is not None:
            # The power play strip came first: its question gets the name, the power play is counted already.
            if strip_q.status == "open" and who:
                keep = {k: strip_q.suggestion[k] for k in ("clock", "seenAt", "minutes") if k in strip_q.suggestion}
                self.questions.suggest(strip_q.id, {**s, **keep}, text_q)
            return
        if at is not None:
            self.strength.add(ours=bool(who), user_id=(who or {}).get("userId"), label=label, at=at, minutes=minutes)
        q = self._ask("penalty", text_q, frame, s)
        self._last_penalty = (q.id, now, "banner")

    def _player_name(self, roster_player_id) -> str | None:
        p = next((p for p in self.context.get("roster", []) if p["rosterPlayerId"] == roster_player_id), None)
        return player_label(p) if p else None

    def _on_banner(self, text: str, frame: bytes) -> None:
        from .ocr import banner_outcome, parse_banner

        parsed = parse_banner(text)
        if parsed and parsed["type"] == "assists" and not parsed["names"] and not parsed.get("unassisted"):
            return  # only the word ASSIST read, the names slid by: that tells nothing
        if parsed:
            now = self.now()
            last = self.parsed_banners[-1] if self.parsed_banners else None
            if last and now - last["at"] < 10 and last["type"] == parsed["type"] and last["names"] == parsed["names"]:
                return  # the same banner read again
            self.parsed_banners.append({**parsed, "at": now, "clock": self.game.clock})
            self.parsed_banners = [b for b in self.parsed_banners if now - b["at"] < 180]
            if parsed["type"] == "goal":
                self._banner_burst_until = now + 6  # the assists banner follows
            if parsed["type"] == "penalty" and self.game.period != "SO":
                self._on_penalty_banner(parsed, text, frame)
                return

        if self.game.period == "SO":
            if banner_outcome(text) != "goal":
                return
            names = (parsed or {}).get("names") or [text]
            shooter = next((r for n in names if (r := self._resolve(n))), None)
            if shooter:
                suggestion = {"kind": "so_goal", "rosterPlayerId": shooter["rosterPlayerId"],
                              "userId": shooter["userId"], "userSure": shooter["userSure"]}
                self._ask("shootout", f"Nájazd: gól, {shooter['label']}?", frame, suggestion)
            else:
                self._ask("shootout", "Nájazd: gól súpera?", frame, {"kind": "opp_so_goal"})
            return

        # A goal or assists banner shortly after the score changed: fill in the open question.
        if self._score_question and self.now() - self._score_question[1] < 40:
            if parsed and parsed["type"] in ("goal", "assists"):
                self._use_goal_banners()  # it belongs to this goal, never to the next one
            qid = self._score_question[0]
            q = self.questions.get(qid)
            if q and q.status == "open" and q.suggestion and q.suggestion.get("sideUnknown"):
                self._decide_side(self._last_goal_side)  # the banner may show our ring player
                q = self.questions.get(qid)
            if q and q.status == "open" and q.suggestion and q.suggestion.get("kind") == "opp_goal":
                s = {**q.suggestion, **self._opponent_scorer()}
                if s.get("alt", {}).get("kind") == "goal":
                    s["alt"] = {**self._goal_suggestion(True), **{k: v for k, v in s["alt"].items() if k in ("clock", "periodLabel")}}
                self.questions.suggest(qid, s, q.text)
            if q and q.status == "open" and q.suggestion and q.suggestion.get("kind") == "goal":
                s = self._goal_suggestion(True)
                old = q.suggestion
                better = (s.get("rosterPlayerId") and not old.get("rosterPlayerId")) or \
                         (len(s.get("assists") or []) > len(old.get("assists") or []))
                if better:
                    s["clock"] = old.get("clock")
                    if old.get("periodLabel"):
                        s["periodLabel"] = old["periodLabel"]
                    s.update({k: old[k] for k in STRENGTH_KEYS if k in old})
                    score = self.game.score or (0, 0)
                    home, away = score if self.home_first else (score[1], score[0])
                    self.questions.suggest(qid, s, self._goal_text(s, home, away))
