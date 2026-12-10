"""
What one Collector run saw and did, kept in collector-data/run-<date-time>/ so OCR can be tuned
on it afterwards (a few MB, easy to send, unlike the recording itself):

  log.txt          every message, with the time in the video (or the wall clock live)
  readings.jsonl   one line per analysed frame: raw OCR texts and what was made of them
  frames/          the frame whenever something changed (banner, score, period, teams), plus a sample
                   every `sample_every` seconds for checking the calibration
  summary.txt      per match: the events written, in game order
  events.jsonl     every event written, with the time in the video when it happened: the label page
                   (nhlcollector label VIDEO --run DIR) lists them for checking
"""
from __future__ import annotations

import json
import threading
from datetime import datetime
from pathlib import Path
from typing import Callable

from .video import format_time

TYPE_NAMES = {"Goal": "Gól", "Penalty": "Trest", "ShootoutGoal": "Nájazd", "PeriodChange": "Perióda",
              "MatchEnd": "Koniec zápasu", "Fight": "Bitka"}


LOCAL_KEYS = ("_who", "_assists", "_opponent", "_strength", "_minusFor", "_minus", "_minutes")


class RunLog:
    def __init__(self, root: Path, *, position: Callable[[], float | None] = lambda: None,
                 echo: Callable[[str], None] = print, sample_every: float = 120.0):
        self.dir = root / f"run-{datetime.now():%Y%m%d-%H%M%S}"
        self.frames = self.dir / "frames"
        self.frames.mkdir(parents=True, exist_ok=True)
        self.position = position  # video seconds, None live
        self.echo = echo
        self.sample_every = sample_every
        self._last: dict = {}
        self._last_sample: float | None = None
        self._lock = threading.Lock()

    def _stamp(self) -> str:
        pos = self.position()
        return format_time(pos) if pos is not None else f"{datetime.now():%H:%M:%S}"

    def say(self, message: str) -> None:
        """Prints a message and keeps it in log.txt."""
        self.echo(message)
        with self._lock, open(self.dir / "log.txt", "a", encoding="utf-8") as f:
            for line in message.strip("\n").splitlines():
                f.write(f"[{self._stamp()}] {line}\n")

    def readings(self, readings: dict, frame: bytes, match_id: int | None) -> None:
        state = readings.get("state") or {}
        pos = self.position()
        row = {"t": pos if pos is not None else datetime.now().isoformat(timespec="seconds"),
               "match": match_id, **{k: v for k, v in readings.items() if k != "userPlayers"}}
        reasons = []
        if readings.get("bannerRead"):
            reasons.append("banner")
        for key in ("score", "period"):
            if state.get(key) != self._last.get(key):
                reasons.append(key)
        teams = readings.get("teams")
        if teams and teams != self._last.get("teams"):
            reasons.append("teams")
        now = pos if pos is not None else datetime.now().timestamp()
        if self._last_sample is None or now - self._last_sample >= self.sample_every:
            reasons.append("sample")
            self._last_sample = now
        self._last = {"score": state.get("score"), "period": state.get("period"), "teams": teams or self._last.get("teams")}
        with self._lock:
            if reasons:
                name = f"{self._stamp().replace(':', '-')}_{'-'.join(reasons)}.jpg"
                (self.frames / name).write_bytes(frame)
                row["frame"] = name
            with open(self.dir / "readings.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")

    def event(self, match_id: int | None, event: dict, t: float | None) -> None:
        """Keeps a written event with the video time it happened at (t; None live)."""
        row = {"t": round(t, 2) if t is not None else datetime.now().isoformat(timespec="seconds"),
               "match": match_id, "type": event["eventType"], "opponent": event.get("isOpponent", False),
               "subtype": event.get("eventSubtype"), "goalType": event.get("goalType"),
               "period": event.get("period"), "clock": event.get("gameClock"), "display": event.get("_display"),
               "fightOutcome": event.get("fightOutcome"), "confidence": event.get("confidence"),
               "clientEventId": event.get("clientEventId"), "userId": event.get("userId"),
               "assists": [a.get("userId") for a in event.get("assists") or []] or None,  # None: an AI teammate
               "rosterPlayerId": event.get("rosterPlayerId")}
        # Who with the ring colour, the strength, the minus (local facts, see runner.local_details).
        row.update({k[1:]: v for k, v in event.items() if k in LOCAL_KEYS})
        with self._lock, open(self.dir / "events.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    def summary(self, match: dict, items: list[dict], note: str | None = None) -> str:
        """Writes and returns the list of events written for a match."""
        title = f"Zápas #{match.get('matchNumber')} {match.get('homeTeamShortName')} – {match.get('awayTeamShortName')}"
        events = [i for i in items]
        goals_us = sum(1 for i in events if i["event"]["eventType"] == "Goal" and not i["event"]["isOpponent"])
        goals_them = sum(1 for i in events if i["event"]["eventType"] == "Goal" and i["event"]["isOpponent"])
        lines = [f"{title}: {len(events)} udalostí, góly {goals_us}:{goals_them} (náš:súper)"]
        if note:
            lines.append(f"  {note}")
        for i in events:
            e = i["event"]
            period = e.get("eventSubtype") if e["eventType"] == "PeriodChange" else (f"P{e['period']}" if e.get("period") else "")
            what = TYPE_NAMES.get(e["eventType"], e["eventType"]) + (" súpera" if e["isOpponent"] else "")
            if e.get("goalType"):
                what += f" ({e['goalType']})"
            status = "chyba: " + i["error"] if i.get("error") else \
                "neodoslané" if not i.get("sent") else \
                "uložené lokálne" if i.get("offline") else \
                "zapísané" if i.get("applied") else \
                f"návrh ({i['applyError']})" if i.get("applyError") else "návrh"
            conf = e.get("confidence")
            lines.append(f"  {period:<3} {e.get('gameClock') or '':>5}  {what:<16} {e.get('_display') or ''}"
                         f"{'  [istota: ' + conf + ']' if conf and conf != 'High' else ''}  · {status}")
        text = "\n".join(lines)
        with self._lock, open(self.dir / "summary.txt", "a", encoding="utf-8") as f:
            f.write(text + "\n\n")
        return text
