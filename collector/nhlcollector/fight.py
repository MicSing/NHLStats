"""
Fights. EA NHL shows who will probably fight in a bottom corner before the fight starts (right about
nine times out of ten). That only announces a possible fight; the ring under the player who really
fights decides the user. After the fight the winner skates straight to the penalty box, the loser
lies on the ice and gets up slowly. There are no draws, so the outcome comes from how the fighter's
ring moves right after the fight:

  announce   names in the fight corner (region 'fight'), read the same twice
  track      for `window` seconds every frame's ring positions are kept (black box rate)
  decide     the user whose ring was seen most; Won when their ring moves away soon after the
             fighting stops, Lost when it stays put; None when that can't be told from the rings
"""
from __future__ import annotations

import math
import re
from collections import Counter

from .ocr import fold

# Words of the fight prompt that are not names.
_NOT_NAMES = {"FIGHT", "FIGHTING", "VS", "GLOVES", "DROP", "THE", "ACCEPT", "DECLINE", "PRESS", "HOLD", "INSTIGATE"}


def parse_fight_names(text: str | None) -> list[str]:
    """Names shown in the fight corner: words of 3+ letters that are not part of the prompt, top to bottom."""
    if not text:
        return []
    upper = fold(text).upper()
    # The line-change panels (team, three skaters, 'FWD 1' / 'DEF 2') sit in the same corners.
    if re.search(r"\b(FWD|DEF|LINE|PP[FD]?|PK[FD]?)\s*\d", upper):
        return []
    # Panel names are written 'J. DRURY' (initial, dot, surname); a part of the panel can be all that reads.
    if re.search(r"\b[A-Z]\s*\.\s*[A-Z'’]{3,}", upper):
        return []
    names = []
    for word in re.findall(r"[^\W\d_][^\W\d_'.-]{2,}", upper):
        if word not in _NOT_NAMES and word not in names:
            names.append(word)
    return names if len(names) <= 2 else []  # a fight has two players: more names is a line, not a fight


def ring_center(tag_box: tuple[float, float, float, float]) -> tuple[float, float]:
    """find_rings gives the name-tag box just under a ring; the ring sits on its top edge, about centred."""
    x, y, w, _ = tag_box
    return x + w * 0.46, y


def fight_outcome(samples: list[tuple[float, float, float]], *, end: float | None = None, still: float = 0.012,
                  away: float = 0.06, settle: float = 3.0) -> str | None:
    """
    Won / Lost from one fighter's ring positions (t, x, y as frame fractions) during and after a fight.

    The fight itself is the longest stretch where the ring hardly moves (two players holding each other);
    then the winner leaves for the penalty box at once (`away` of the frame within `settle` seconds),
    the loser stays near the spot (lies on the ice) for `settle` seconds. The loser's stillness runs on
    into the fight's, so a ring that stays put until tracking ended (`end`) counts as Lost; a ring that
    vanished early (the camera cut away) tells nothing. None when neither is clear.
    """
    if len(samples) < 4:
        return None
    samples = sorted(samples)
    # Longest run of small steps = the fight.
    best, run_start = (0, 0), 0
    for i in range(1, len(samples)):
        (t0, x0, y0), (t1, x1, y1) = samples[i - 1], samples[i]
        speed = math.hypot(x1 - x0, y1 - y0) / max(t1 - t0, 1e-6)
        if speed > still / 0.2:  # `still` per black-box frame (0.2 s)
            run_start = i
        elif i - run_start > best[1] - best[0]:
            best = (run_start, i)
    if best[1] - best[0] < 2:
        return None
    end_t, end_x, end_y = samples[best[1]]
    if best[1] == len(samples) - 1:
        # Still until the last sight of the ring: lying on the ice, if it was still in view at the end.
        long_enough = end_t - samples[best[0]][0] >= settle * 2
        return "Lost" if long_enough and end is not None and end - end_t <= 1.0 else None
    after = [s for s in samples[best[1] + 1:] if s[0] - end_t <= settle]
    moved = max(math.hypot(x - end_x, y - end_y) for _, x, y in after)
    if moved >= away:
        return "Won"
    if after[-1][0] - end_t >= settle * 0.8:
        return "Lost"
    return None


class FightTracker:
    """One possible fight at a time: announced by names, decided by rings after `window` seconds."""

    def __init__(self, window: float = 30.0):
        self.window = window
        self.current: dict | None = None
        self._candidate: tuple[tuple[str, ...], int] | None = None
        self._done: tuple[tuple[str, ...], float] | None = None  # the last decided fight: (names, decided at)
        self.quiet = 90.0  # the same names right after a decided fight are still that fight's prompt

    def announce(self, names: list[str], at: float) -> bool:
        """Feeds the names read in the fight corner. True when a new possible fight starts."""
        if not names:
            return False
        key = tuple(names)
        if self._done and self._done[0] == key and at - self._done[1] < self.quiet:
            return False
        count = self._candidate[1] + 1 if self._candidate and self._candidate[0] == key else 1
        self._candidate = (key, count)
        if count < 2 or self.current is not None:
            return False
        self.current = {"names": names, "at": at, "rings": {}}
        return True

    def add_rings(self, t: float, centers: dict[int, tuple[float, float]]) -> None:
        if self.current is None:
            return
        for uid, (x, y) in centers.items():
            self.current["rings"].setdefault(uid, []).append((t, x, y))

    def due(self, now: float) -> bool:
        """The tracking window is over (call decide())."""
        return self.current is not None and now - self.current["at"] >= self.window

    def decide(self) -> dict:
        """Ends the possible fight: {"names", "at", "userId" (most seen ring or None), "outcome", "ringFrames"}."""
        fight, self.current, self._candidate = self.current, None, None
        end = fight["at"] + self.window if fight else None
        if fight:
            self._done = (tuple(fight["names"]), end)
        rings = fight["rings"] if fight else {}
        counts = Counter({uid: len(s) for uid, s in rings.items()})
        uid, frames = counts.most_common(1)[0] if counts else (None, 0)
        return {"names": fight["names"] if fight else [], "at": fight["at"] if fight else None,
                "userId": uid, "ringFrames": frames,
                "outcome": fight_outcome(rings[uid], end=end) if uid is not None else None}
