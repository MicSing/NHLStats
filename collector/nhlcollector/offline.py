"""
Running without NHLStats (--offline FILE): the matches, users and roster come from a local JSON file
and the events stay in the run folder (summary.txt, events.jsonl). For testing on a recording.

The file is either written by hand:

  {
    "hosted": "COL",                       # the team the users play as (optional; default: the home team)
    "users":  [{"userId": 1, "name": "Michal", "position": "C", "color": "yellow"}, ...],
    "roster": [{"rosterPlayerId": 1, "firstName": "Nathan", "surname": "MacKinnon", "position": "C"}, ...],
    "matches": [{"id": 1, "home": "COL", "away": "ANA"}, ...]      # in the order of the recording
  }

or exported from NHLStats once (nhlcollector offline-export --match 101,102 --out offline.json): then
it holds {"contexts": [...]}, exactly what the server would answer, and the run uses the real ids.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

TEMPLATE = {
    "hosted": "COL",
    "users": [
        {"userId": 1, "name": "Hráč 1", "position": "C", "color": "yellow"},
        {"userId": 2, "name": "Hráč 2", "position": "LD", "color": "green"},
    ],
    "roster": [
        {"rosterPlayerId": 1, "firstName": "Nathan", "surname": "MacKinnon", "position": "C"},
        {"rosterPlayerId": 2, "firstName": "Cale", "surname": "Makar", "position": "D"},
    ],
    "matches": [
        {"id": 1, "home": "COL", "away": "ANA"},
        {"id": 2, "home": "ANA", "away": "COL"},
    ],
}


class OfflineClient:
    """Stands in for NhlStatsClient: serves contexts from a file, keeps submitted events in memory."""

    offline = True

    def __init__(self, path: Path):
        data = json.loads(path.read_text(encoding="utf-8"))
        self.contexts: dict[int, dict] = {}
        if "contexts" in data:
            for ctx in data["contexts"]:
                self.contexts[int(ctx["match"]["id"])] = ctx
        else:
            hosted = (data.get("hosted") or "").upper() or None
            for i, m in enumerate(data.get("matches") or [], 1):
                home, away = str(m["home"]).upper(), str(m["away"]).upper()
                mid = int(m.get("id", i))
                self.contexts[mid] = {
                    "match": {"id": mid, "seasonId": 0, "seasonName": "offline", "matchNumber": int(m.get("matchNumber", mid)),
                              "homeTeamId": 0, "homeTeamShortName": home, "awayTeamId": 0, "awayTeamShortName": away,
                              "homeScore": 0, "awayScore": 0, "completionType": "None", "matchDate": None},
                    "hostedTeamId": None,
                    "hostedIsHome": bool(m["hostedIsHome"]) if "hostedIsHome" in m else (hosted is None or hosted == home),
                    "users": m.get("users", data.get("users") or []),
                    "roster": m.get("roster", data.get("roster") or []),
                }
        if not self.contexts:
            raise ValueError(f"V {path} nie sú žiadne zápasy (matches alebo contexts).")
        self.submitted: list[tuple[int, dict]] = []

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


def load_or_template(path: Path) -> OfflineClient:
    """The offline client, or a template written to `path` (and an exit) when the file isn't there yet."""
    if not path.exists():
        path.write_text(json.dumps(TEMPLATE, ensure_ascii=False, indent=2), encoding="utf-8")
        sys.exit(f"Vytvoril som vzor {path}: doplň zápasy z nahrávky (v poradí), používateľov a súpisku a spusti znova.\n"
                 f"Alebo ho raz stiahni z NHLStats: nhlcollector offline-export --match 101,102 --out {path}")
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
