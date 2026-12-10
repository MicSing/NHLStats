"""
Power plays from the penalties read on screen.

Each penalty runs for its minutes of game time (from the period and the clock left). A goal by the
team with more players is a power-play goal and ends the earliest minor of the team that is short;
a goal against us while one of ours sits in the box is charged (the minus) to that user.
"""
from __future__ import annotations

from dataclasses import dataclass, field

PERIOD_BASE = {"P1": 0, "P2": 1200, "P3": 2400, "OT": 3600}


def game_seconds(period: str | None, clock: str | None, *, period_minutes: int = 20, ot_minutes: int = 5) -> float | None:
    """Seconds of play since the start of the game, from the period and the clock (time left)."""
    if period not in PERIOD_BASE or not clock or ":" not in clock:
        return None
    m, s = clock.split(":", 1)
    try:
        left = int(m) * 60 + int(s)
    except ValueError:
        return None
    length = (ot_minutes if period == "OT" else period_minutes) * 60
    return PERIOD_BASE[period] + max(0, length - left)


@dataclass
class Penalty:
    ours: bool
    user_id: int | None
    label: str
    start: float
    end: float
    minutes: int = 2


@dataclass
class Strength:
    penalties: list[Penalty] = field(default_factory=list)

    def add(self, *, ours: bool, user_id: int | None, label: str, at: float, minutes: int = 2) -> Penalty:
        p = Penalty(ours, user_id, label, at, at + minutes * 60, minutes)
        self.penalties.append(p)
        return p

    def active(self, at: float) -> list[Penalty]:
        return [p for p in self.penalties if p.start <= at < p.end]

    def state(self, at: float) -> str:
        """'PP' we have more players, 'PK' they have, 'EV' even."""
        act = self.active(at)
        ours, theirs = sum(p.ours for p in act), sum(not p.ours for p in act)
        return "PP" if theirs > ours else "PK" if ours > theirs else "EV"

    def on_goal(self, *, ours: bool, at: float) -> dict:
        """
        The strength for a goal (from the scoring team's view: 'PP', 'SH' short-handed, 'EV') and, for a
        goal against us on our penalty kill, the penalties it is charged to. A power-play goal ends the
        short team's earliest minor.
        """
        state = self.state(at)
        if state == "EV":
            return {"strength": "EV", "against": []}
        we_have_more = state == "PP"
        strength = "PP" if ours == we_have_more else "SH"
        against = [p for p in self.active(at) if p.ours] if not ours and state == "PK" else []
        if strength == "PP":
            short_side = not ours  # the team scored on
            minors = sorted((p for p in self.active(at) if p.ours == short_side and p.minutes == 2),
                            key=lambda p: p.start)
            if minors:
                minors[0].end = at
        return {"strength": strength, "against": against}
