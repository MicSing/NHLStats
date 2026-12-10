from __future__ import annotations

ORDER = ["P1", "P2", "P3", "OT", "SO", "FINAL"]

PERIOD_START = 19 * 60   # a regulation period starts at 20:00: a clock this high is its first minute
PERIOD_END = 60          # a clock at or below 1:00 means the period is ending
LATE = 4 * 60           # a period whose clock got this low and then shows 20:00 again has ended
OT_START = 3 * 60        # overtime starts at 5:00 (3 on 3): anything above 3:00 after the 3rd ran out
JUMP_READS = 8           # a score that isn't one goal away must be read this many times in a row
EARLY_GOAL = 15 * 60     # a 1:0 first read before this clock of the 1st period: the goal that was missed
NO_CLOCK_GAP = 90        # readings without a clock in a row: an intermission (or a long pause)


def _secs(clock: str | None) -> int | None:
    if not clock:
        return None
    m, s = clock.split(":")
    return int(m) * 60 + int(s)


class Stable:
    """A value read from the screen that only counts once it was read the same way `need` times in a row."""

    def __init__(self, need: int = 2):
        self.need = need
        self.value = None
        self._candidate = None
        self._count = 0

    def feed(self, value) -> bool:
        """Returns True when the stable value changed."""
        if value is None:
            return False
        if value == self._candidate:
            self._count += 1
        else:
            self._candidate, self._count = value, 1
        if self._count >= self.need and value != self.value:
            self.value = value
            return True
        return False


def _one_goal(old: tuple[int, int], new: tuple[int, int]) -> bool:
    return (new[0] - old[0], new[1] - old[1]) in ((1, 0), (0, 1))


class GameState:
    """
    Period, clock and score as read from the scoreboard.

    The period label is tiny and misreads ('28T' for 1ST), so it never decides alone: the next period
    counts only once the clock ran out (two reads at 1:00 or less), or the clock itself starts again
    (20:00 after the end of a period, 5:00 for overtime when tied). Periods only move forward, one at a
    time. A goal is one side going up by one; anything else (a pause screen's numbers, a replay showing
    an older score) has to stay on the screen a while and then only resyncs, without goals.
    """

    def __init__(self):
        self._period = Stable()
        self._clock = Stable(need=1)
        self._score = Stable()
        self.period: str | None = None
        self.clock: str | None = None
        self.score: tuple[int, int] | None = None
        self._clock_known = False
        self._low_reads = 0
        self._period_over = False
        self._restart_reads = 0
        self._no_clock = 0
        self._score_candidate: tuple[int, int] | None = None
        self._score_count = 0
        self._best_total = -1
        self._goal_clock: str | None = None  # the clock at the last goal
        self._last_secs: int | None = None
        self._min_secs: int | None = None  # lowest confirmed clock of the current period

    def feed(self, period: str | None = None, clock: str | None = None,
             score: tuple[int, int] | None = None) -> list[tuple[str, object]]:
        changes: list[tuple[str, object]] = []
        self._feed_clock(clock, changes)
        self._feed_period(period, changes)
        self._feed_score(score, changes)
        return changes

    # ─── clock ───────────────────────────────────────────────────────────────

    def _feed_clock(self, clock: str | None, changes: list) -> None:
        if self._clock.feed(clock):
            self.clock = self._clock.value
        secs = _secs(clock)
        if secs is None:
            self._no_clock += 1
            return
        self._clock_known = True
        gap = self._no_clock >= NO_CLOCK_GAP
        self._no_clock = 0
        if self._period_over:
            restart = (self.period in ("P1", "P2") and secs >= PERIOD_START) or \
                      (self.period == "P3" and secs >= OT_START and self.score and self.score[0] == self.score[1])
            self._restart_reads = self._restart_reads + 1 if restart else 0
            if self._restart_reads >= 2:
                self._advance(ORDER[ORDER.index(self.period) + 1], changes)
            return
        # The lowest clock of this period, counting only reads the next read agrees with (stray misreads don't).
        if self._last_secs is not None and abs(self._last_secs - secs) <= 30:
            low = min(self._last_secs, secs)
            self._min_secs = low if self._min_secs is None else min(self._min_secs, low)
        self._last_secs = secs
        self._low_reads = self._low_reads + 1 if secs <= PERIOD_END else 0
        if self._low_reads >= 2:
            self._period_over = True
        elif secs >= PERIOD_START and (gap or (self._min_secs is not None and self._min_secs <= LATE)):
            # A fresh 20:00 after the period had nearly run out (or after a long break): the end wasn't seen.
            self._period_over, self._restart_reads = True, 1

    def _advance(self, new: str, changes: list) -> None:
        previous, self.period = self.period, new
        self._period_over, self._low_reads, self._restart_reads = False, 0, 0
        self._min_secs = None
        changes.append(("final", previous) if new == "FINAL" else ("period", new))

    # ─── period label ────────────────────────────────────────────────────────

    def _feed_period(self, period: str | None, changes: list) -> None:
        if not self._period.feed(period):
            return
        new = self._period.value
        if self.period is None:
            self.period = new  # the first label of the match: where we are, the clock state stays
            changes.append(("final", None) if new == "FINAL" else ("period", new))
            return
        if ORDER.index(new) <= ORDER.index(self.period):
            return
        if not self._clock_known or self._allowed(new):
            self._advance(new, changes)

    def _allowed(self, new: str) -> bool:
        current = self.period
        if new == "FINAL":
            return self._period_over or current in ("OT", "SO")
        if new == "SO":
            return current == "OT" or (current == "P3" and self._period_over)
        if new == "OT" and not (self.score and self.score[0] == self.score[1]):
            return False  # overtime only after a tied 3rd ('OT' misread from another screen)
        return ORDER.index(new) == ORDER.index(current) + 1 and self._period_over

    # ─── score ───────────────────────────────────────────────────────────────

    def _feed_score(self, score: tuple[int, int] | None, changes: list) -> None:
        if score is None:
            return
        if score == self._score_candidate:
            self._score_count += 1
        else:
            self._score_candidate, self._score_count = score, 1
        if score == self.score:
            return
        if self.score is None:
            if self._score_count >= 2:
                self.score = score
                self._best_total = max(self._best_total, sum(score))
                if self.period in (None, "P1") and sum(score):
                    # Already scored when the match was recognised: a goal in the first minutes (before the
                    # scoreboard read well) is still that goal; more than that is only noted.
                    early = (_secs(self.clock) or 0) >= EARLY_GOAL
                    changes.append(("score" if early and sum(score) == 1 else "resync", ((0, 0), score)))
            return
        # Two goals at one game clock can't be: the clock runs between them (a 5 read as 6 right after a goal).
        same_stoppage = self._goal_clock is not None and self.clock == self._goal_clock
        if _one_goal(self.score, score) and sum(score) > self._best_total and not same_stoppage:
            if self._score_count >= 2:
                previous, self.score = self.score, score
                self._best_total = sum(score)
                self._goal_clock = self.clock
                changes.append(("score", (previous, score)))
            return
        if self._score_count >= JUMP_READS:
            previous, self.score = self.score, score
            self._best_total = max(self._best_total, sum(score))
            changes.append(("resync", (previous, score)))

    def goal(self, side: int) -> list[tuple[str, object]]:
        """A goal counted from the scoreboard's digit pictures (scorecount.py): side 0 top, 1 bottom."""
        if self.score is None:
            return []
        new = (self.score[0] + 1, self.score[1]) if side == 0 else (self.score[0], self.score[1] + 1)
        previous, self.score = self.score, new
        self._best_total = max(self._best_total, sum(new))
        self._goal_clock = self.clock
        self._score_candidate, self._score_count = new, JUMP_READS
        return [("score", (previous, new))]

    # ─── pause / intermission header ─────────────────────────────────────────

    def checkpoint(self, period: str | None, over: bool, score: tuple[int, int] | None) -> list[tuple[str, object]]:
        """
        The pause or intermission header ('COL 3 - VAN 1 / 1ST INTERMISSION'), read the same way twice: a
        reliable statement of the period and score (in scoreboard order). The period moves on to it (the
        break after it: that period is over); a score one goal ahead is that goal, any other difference
        a resync.
        """
        changes: list[tuple[str, object]] = []
        if period == "FINAL":
            if self.period != "FINAL":
                self._advance("FINAL", changes)
        elif period in ORDER:
            if self.period is None:
                self.period = period
                changes.append(("period", period))
            else:
                while ORDER.index(period) > ORDER.index(self.period) and self.period not in ("SO", "FINAL"):
                    self._advance(ORDER[ORDER.index(self.period) + 1], changes)
            if over and self.period == period:
                self._period_over = True
        if score is not None and score != self.score:
            if self.score is None:
                self.score = score
            elif _one_goal(self.score, score) and sum(score) > self._best_total:
                changes.append(("score", (self.score, score)))
                self.score = score
                self._goal_clock = self.clock
            elif score[0] >= self.score[0] and score[1] >= self.score[1]:
                changes.append(("resync", (self.score, score)))
                self.score = score
            else:
                # Fewer goals than counted: the header misread a digit as often as the scoreboard does
                # (8 as 6). Goals aren't taken back; the person checking is told.
                changes.append(("mismatch", (self.score, score)))
                return changes
            self._score_candidate, self._score_count = score, JUMP_READS
            self._best_total = max(self._best_total, sum(score))
        return changes
