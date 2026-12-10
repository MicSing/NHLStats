"""
Is the match on the screen the one NHLStats expects next? The scoreboard shows both teams'
abbreviations (top row and bottom row); they are compared with the match's home and away team.
"""
from __future__ import annotations

import re

from .ocr import _edits


def parse_teams(text: str | None) -> tuple[str, str] | None:
    """'ITC WIZ' (top row, bottom row) → ('ITC', 'WIZ')."""
    if not text:
        return None
    parts = re.findall(r"[A-Za-z]{2,4}", text)
    return (parts[0].upper(), parts[1].upper()) if len(parts) == 2 else None


def _norm_aliases(aliases: dict | None) -> dict[str, str]:
    return {str(k).upper(): str(v).upper() for k, v in (aliases or {}).items()}


def _same(read: str, expected: str | None, aliases: dict[str, str]) -> bool:
    if not expected:
        return False
    read, expected = read.upper(), expected.upper()
    if aliases.get(read) == expected or read == expected:
        return True
    # OCR drops or confuses a letter now and then ('IT' for 'ITC'); an alias may be misread the same way.
    candidates = [expected] + [screen for screen, short in aliases.items() if short == expected]
    return any(len(c) >= 3 and _edits(read, c) <= 1 for c in candidates)


def compare(teams: tuple[str, str], match: dict, *, home_first: bool,
            aliases: dict | None = None) -> str | None:
    """
    'ok' when the screen shows the match's teams in the expected order, 'swapped' when home and
    away are the other way round (wrong match or `home_first` set wrong), 'mismatch' when the
    screen clearly shows other teams, None when the reading is too weak to tell.
    """
    al = _norm_aliases(aliases)
    home, away = match.get("homeTeamShortName"), match.get("awayTeamShortName")
    top, bottom = teams
    first, second = (home, away) if home_first else (away, home)
    if _same(top, first, al) and _same(bottom, second, al):
        return "ok"
    if _same(top, second, al) and _same(bottom, first, al):
        return "swapped"
    # A clear (3+ letter) row that is neither team: other teams are playing.
    if any(len(row) >= 3 and not _same(row, home, al) and not _same(row, away, al) for row in teams):
        return "mismatch"
    return None


def describe(match: dict) -> str:
    return f"#{match.get('matchNumber')} {match.get('homeTeamShortName')} – {match.get('awayTeamShortName')}"


class MatchVerifier:
    """
    Collects team readings until the same verdict comes enough times in a row: `need` for 'ok',
    `need_mismatch` (longer) for an error, because goal banners cover the team rows for a few
    seconds. A 'mismatch' / 'swapped' verdict is returned once per pair of teams on the screen,
    so the error is not printed every second.
    """

    def __init__(self, match: dict, *, home_first: bool, aliases: dict | None = None, need: int = 3,
                 need_mismatch: int | None = None):
        self.match = match
        self.home_first = home_first
        self.aliases = aliases
        self.need = need
        self.need_mismatch = need_mismatch or need
        self.seen: tuple[str, str] | None = None  # last teams that produced a verdict
        self._verdict: str | None = None
        self._count = 0
        self._reported: set[tuple[str, tuple[str, str]]] = set()

    def feed(self, teams: tuple[str, str] | None) -> str | None:
        if teams is None:
            return None
        verdict = compare(teams, self.match, home_first=self.home_first, aliases=self.aliases)
        if verdict is None:
            return None
        if verdict == self._verdict:
            self._count += 1
        else:
            self._verdict, self._count = verdict, 1
        if self._count < (self.need if verdict == "ok" else self.need_mismatch):
            return None
        self.seen = teams
        if verdict == "ok":
            return "ok"
        key = (verdict, teams)
        if key in self._reported:
            return None
        self._reported.add(key)
        return verdict
