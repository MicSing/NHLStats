"""
Automatic calibration of the scoreboard regions.

Recordings differ a little: the scoreboard can sit a few pixels higher, lower or more to the side
(another capture card, a cropped picture). A few pixels are enough to cut a digit in half. So the
default regions (measured on one EA NHL frame) are tried shifted by a few pixels each way, and the
shift in the middle of those where the clock and the score read well wins.
"""
from __future__ import annotations

from .ocr import parse_clock, parse_score
from .vision import DEFAULT_REGIONS, Region

SCOREBOARD = ("score", "clock", "period", "banner", "teams", "pp_top", "pp_bottom")
STEPS = (-12, -8, -4, 0, 4, 8, 12)  # pixels of a 1080p frame


def _teams_whole(text: str | None) -> bool:
    from .matchcheck import parse_teams

    teams = parse_teams(text)
    return bool(teams and min(map(len, teams)) >= 3 and teams[0] != teams[1])


def _shifted(r: Region, dx: float, dy: float) -> Region:
    return Region(r.name, r.label, r.x + dx, r.y + dy, r.w, r.h).clamp()


def calibrate(image, reader) -> tuple[dict[str, Region], tuple[int, int]] | None:
    """
    Scoreboard regions fitted to this frame and the shift used (pixels at 1080p), or None when the
    clock and the score don't read at any shift (no scoreboard on screen: replay, banner, menu).
    """
    defaults = {r.name: r for r in DEFAULT_REGIONS}
    good = []
    for dy in STEPS:
        for dx in STEPS:
            fx, fy = dx / 1920, dy / 1080
            if not parse_clock(reader.read(image, _shifted(defaults["clock"], fx, fy), "clock")):
                continue
            score = parse_score(reader.read(image, _shifted(defaults["score"], fx, fy), "score"))
            good.append((dx, dy, score is not None))
    # The score region is tight: where it reads, the shift is right. Without a score on screen
    # (a banner covers it) the clock alone is too loose: better try again on another frame.
    best = [g for g in good if g[2]]
    if not best:
        return None
    # Where the score reads, the team rows can still be cut ('CO VA'): prefer the shifts that read them whole.
    whole = [g for g in best if _teams_whole(reader.read(image, _shifted(defaults["teams"], g[0] / 1920, g[1] / 1080), "teams"))]
    best = whole or best
    dx = sorted(g[0] for g in best)[len(best) // 2]
    dy = sorted(g[1] for g in best)[len(best) // 2]
    regions = {n: _shifted(defaults[n], dx / 1920, dy / 1080) for n in SCOREBOARD}
    return regions, (dx, dy)
