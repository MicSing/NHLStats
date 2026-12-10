"""
The score by counting goals, not by reading digits.

Tesseract reads EA NHL's heavy score digits badly on a hazy capture (a 5 as 6, an 8 as 6, again and again),
but it doesn't need to know the value: a goal is one team's digit turning into another picture. So the score
is read once (when the match is recognised) and from then on each team's digit is compared with the picture
it had at the last goal. When one side's picture changes and the new picture holds for a few frames while
the other side stays as it was, that side scored: +1, whatever the digit reads as.

Both sides changing at once is not a goal (a fade, another overlay, the regions moved); when that lasts and
the read score agrees with the count, the pictures are taken afresh.
"""
from __future__ import annotations


def difference(a: list[int], b: list[int]) -> float:
    """Mean absolute pixel difference of two thumbnails (as vision.difference)."""
    if not a or len(a) != len(b):
        return 255.0
    return sum(abs(x - y) for x, y in zip(a, b)) / len(a)


CHANGE = 6.0    # mean pixel difference of a digit's thumbnail from its picture at the last goal: a new digit
                # (noise stays about 2; a 2 turning into a 3 is about 9, measured on the 2026-12-08 recording)
STEADY = 6.0    # consecutive frames of the new picture differ less than this: it holds (not a slide or a fade)
NEED = 3        # frames the new picture must hold
REBASE = 5      # frames of both sides changed (and the read score agreeing) before taking new pictures


class ScoreCounter:
    def __init__(self):
        self.base: list[list[int] | None] = [None, None]
        self._start: list[list[list[int]]] = []
        self._cand: list[list[list[int]]] = [[], []]
        self._both = 0
        self.absorb = [0, 0]  # changes already counted another way (a pause header showed the goal first)

    def reset(self) -> None:
        self.__init__()

    @property
    def ready(self) -> bool:
        return self.base[0] is not None

    def feed(self, sigs: tuple[list[int], list[int]], read_agrees: bool = False) -> int | None:
        """
        One frame with the scoreboard on screen: the thumbnails of the top and bottom digit. Returns the side
        that scored (0 top, 1 bottom) or None. `read_agrees`: the digits read now equal the counted score.
        """
        if not self.ready:
            self._start = (self._start + [list(sigs)])[-NEED:]
            if len(self._start) == NEED and all(_steady([f[k] for f in self._start]) for k in (0, 1)):
                self.base = [list(sigs[0]), list(sigs[1])]
            return None
        changed = [difference(sigs[k], self.base[k]) > CHANGE for k in (0, 1)]
        for k in (0, 1):
            self._cand[k] = (self._cand[k] + [sigs[k]])[-NEED:] if changed[k] else []
        if all(changed):
            self._both += 1
            if self._both >= REBASE and read_agrees:
                self.base, self._cand, self._both = [list(sigs[0]), list(sigs[1])], [[], []], 0
            return None
        self._both = 0
        for k in (0, 1):
            if changed[k] and len(self._cand[k]) >= NEED and _steady(self._cand[k]):
                self.base[k] = list(sigs[k])
                self._cand = [[], []]
                if self.absorb[k]:
                    self.absorb[k] -= 1
                    return None
                return k
        return None

    def rebase(self) -> None:
        """Take the pictures afresh on the next steady frames (the regions moved)."""
        self.base, self._start, self._cand, self._both = [None, None], [], [[], []], 0


def _steady(frames: list[list[int]]) -> bool:
    return all(difference(a, b) < STEADY for a, b in zip(frames, frames[1:]))
