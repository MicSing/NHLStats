"""
Running without NHLStats (--offline): the events stay in the run folder (summary.txt, events.jsonl).

With no file everything comes from the video: the matches from the teams on the scoreboard, a user for
every ring colour (the user *is* the ring: "žltý", "zelený", …), the players from the names read under
the rings, and which team is ours from the goal banners (a scorer seen under a ring scored for us).

A file (--offline FILE) can add what is known:

  {
    "hosted": ["COL"],                     # the team(s) the users play as (optional; default: the home team)
    "users":  [{"userId": 1, "name": "Michal", "position": "C", "color": "yellow"}, ...],
    "roster": [{"rosterPlayerId": 1, "firstName": "Nathan", "surname": "MacKinnon", "position": "C"}, ...],
    "matches": [{"id": 1, "home": "COL", "away": "ANA"}, ...]      # optional, in any order
  }

Without --match any match is taken as it comes on screen: the teams are read from the scoreboard, a
listed match with those teams is used, else a new one is made up (the away team is the top row).

or exported from NHLStats once (nhlcollector offline-export --match 101,102 --out offline.json): then
it holds {"contexts": [...]}, exactly what the server would answer, and the run uses the real ids.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

RING_COLORS = ("blue", "red", "yellow", "green", "cyan")  # EA NHL's five rings (yellow may look orange)


def color_users() -> list[dict]:
    """A user for every ring colour: the ring is the user."""
    from .rings import COLOR_NAMES_SK

    return [{"userId": i, "name": COLOR_NAMES_SK[c], "position": None, "color": c}
            for i, c in enumerate(RING_COLORS, 1)]


class OfflineClient:
    """Stands in for NhlStatsClient: serves contexts from a file, keeps submitted events in memory."""

    offline = True
    any_match = True  # without --match: whatever match comes on screen (see match_for_teams)

    def __init__(self, path: Path | None = None):
        data = json.loads(path.read_text(encoding="utf-8")) if path else {}
        self.contexts: dict[int, dict] = {}
        hosted = data.get("hosted") or []
        self.hosted = [str(h).upper() for h in ([hosted] if isinstance(hosted, str) else hosted)]
        self.users = data.get("users") or []
        self.roster = data.get("roster") or []
        if "contexts" in data:
            for ctx in data["contexts"]:
                self.contexts[int(ctx["match"]["id"])] = ctx
            if not self.users and self.contexts:
                first = next(iter(self.contexts.values()))
                self.users, self.roster = first.get("users") or [], first.get("roster") or []
        else:
            for i, m in enumerate(data.get("matches") or [], 1):
                mid = int(m.get("id", i))
                ctx = self._context(mid, str(m["home"]).upper(), str(m["away"]).upper(), int(m.get("matchNumber", mid)))
                if "hostedIsHome" in m:
                    ctx["hostedIsHome"] = bool(m["hostedIsHome"])
                ctx["users"], ctx["roster"] = m.get("users", self.users), m.get("roster", self.roster)
                self.contexts[mid] = ctx
        if not self.users:
            self.users = color_users()  # nobody named: every ring colour is a user
        # No roster: the players are learnt from the names read under the rings (the vision adds them).
        self.learn_roster = not self.roster
        self.submitted: list[tuple[int, dict]] = []

    def _hosted_is_home(self, home: str, away: str) -> bool | None:
        """Whether the users play the home team; None when no hosted team is on screen (or none is set)."""
        if home in self.hosted:
            return True
        if away in self.hosted:
            return False
        return None

    def _context(self, mid: int, home: str, away: str, number: int) -> dict:
        hosted_is_home = self._hosted_is_home(home, away)
        return {
            "match": {"id": mid, "seasonId": 0, "seasonName": "offline", "matchNumber": number,
                      "homeTeamId": 0, "homeTeamShortName": home, "awayTeamId": 0, "awayTeamShortName": away,
                      "homeScore": 0, "awayScore": 0, "completionType": "None", "matchDate": None},
            "hostedTeamId": None,
            "hostedIsHome": True if hosted_is_home is None else hosted_is_home,
            "hostedKnown": hosted_is_home is not None,  # else decided from the first goal of a ring player
            "learnRoster": getattr(self, "learn_roster", False),
            "users": self.users,
            "roster": self.roster,
        }

    def match_for_teams(self, teams: tuple[str, str] | None, *, exclude: list[int] | None = None,
                        home_first: bool = False, aliases: dict | None = None) -> tuple[dict, bool, str | None]:
        """
        The match for the teams on the scoreboard (top row, bottom row): a listed one not played yet, else a
        new one with the away team on top (as EA NHL shows it). Returns (match, home_first, a note or None).
        With no teams read (None) the match is '? – ?' and `home_first` is kept.
        """
        from .matchcheck import compare

        if teams:
            for mid, c in self.contexts.items():
                if mid in (exclude or []):
                    continue
                verdict = compare(teams, c["match"], home_first=True, aliases=aliases)
                if verdict in ("ok", "swapped"):
                    return c["match"], verdict == "ok", None
            top, bottom = teams
            home, away, home_first = bottom, top, False
        else:
            home = away = "?"
        mid = max(self.contexts, default=0) + 1
        ctx = self._context(mid, home, away, len(self.contexts) + 1)
        self.contexts[mid] = ctx
        note = None
        if not teams:
            note = "Tímy sa zo scoreboardu nedali prečítať: zápas zapisujem ako „? – ?“."
        if not ctx["hostedKnown"]:
            note = (note + " " if note else "") + ("Ktorý tím je náš, zistím z prvého gólu hráča spod krúžku "
                                                    "(dovtedy beriem domácich).")
        return ctx["match"], home_first, note

    # The NhlStatsClient interface the Collector uses.
    def whoami(self) -> dict:
        return {"apiKeyId": 0, "name": "bez backendu"}

    def next_match(self, exclude: list[int] | None = None) -> dict | None:
        return next((c["match"] for mid, c in self.contexts.items() if mid not in (exclude or [])), None)

    def context(self, match_id: int) -> dict:
        if match_id not in self.contexts:
            from .api import ApiError
            raise ApiError(404, f"Zápas {match_id} nie je v súbore pre beh bez backendu.")
        return self.contexts[match_id]

    def submit_events(self, match_id: int, events: list[dict], *, apply: bool = False) -> list[dict]:
        results = []
        for e in events:
            self.submitted.append((match_id, e))
            results.append({"clientEventId": e["clientEventId"], "proposalId": len(self.submitted),
                            "duplicate": False, "error": None, "applied": False, "offline": True})
        return results

    def proposals(self, match_id: int) -> list[dict]:
        return []

    def close(self) -> None:
        pass


def load_or_template(path: Path | None) -> OfflineClient:
    """The offline client: from the file when given, else everything from the video."""
    if path is None:
        return OfflineClient(None)
    if not path.exists():
        sys.exit(f"Súbor {path} neexistuje. Bez súboru spusti iba --offline: všetko sa zistí z videa.")
    try:
        return OfflineClient(path)
    except (ValueError, KeyError, json.JSONDecodeError) as exc:
        sys.exit(f"Súbor {path} sa nedá použiť: {exc}")


def run_export(argv: list[str]) -> None:
    """nhlcollector offline-export --match 101,102 [--out offline.json]: saves the contexts from NHLStats."""
    import argparse

    from .api import NhlStatsClient
    from .config import load_config

    parser = argparse.ArgumentParser(prog="nhlcollector offline-export",
                                     description="Uloží zápasy, používateľov a súpisku z NHLStats pre beh bez backendu.")
    parser.add_argument("--config", type=Path, default=Path("config.toml"))
    parser.add_argument("--match", required=True, help="Id zápasov v poradí nahrávky, napr. 101,102,103.")
    parser.add_argument("--out", type=Path, default=Path("offline.json"))
    args = parser.parse_args(argv)
    cfg = load_config(args.config)
    client = NhlStatsClient(cfg.api.url, cfg.api.key)
    ids = [int(x) for x in args.match.replace(" ", "").split(",") if x]
    contexts = [client.context(i) for i in ids]
    args.out.write_text(json.dumps({"contexts": contexts}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Uložené {len(contexts)} zápasov do {args.out}. Beh bez backendu: nhlcollector --offline {args.out} --video …")
