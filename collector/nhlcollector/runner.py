"""
Runs a whole evening (or a recording of one): asks NHLStats which match is next, waits until that
match shows on the screen, records it, and after the final whistle moves on to the next match.

  waiting  – the next match is known; only the scoreboard's teams are read. Nothing is recorded.
             Other teams on the screen → an error, and it keeps waiting.
  active   – the teams matched: events are recorded for this match. Questions the app can answer
             itself (it has a suggestion) are recorded automatically after `auto_after` seconds.
  done     – no match left, or the video ended.
"""
from __future__ import annotations

import threading
from datetime import datetime
from pathlib import Path
from typing import Callable

import httpx

from .api import ApiError, NhlStatsClient
from .matchcheck import MatchVerifier, describe
from .ocr import resolve_aliases
from .outbox import Outbox
from .recorder import Recorder, event_from_answer
from .rings import resolve_colors
from .runlog import TYPE_NAMES, RunLog
from .session import CommandError
from .video import format_time
from .vision import FrameWatcher


def configure_watcher(watcher: FrameWatcher, ctx: dict, cfg, say: Callable[[str], None]) -> None:
    """Match-specific settings: ring colours, the console's user and in-game name aliases."""
    watcher.home_first = cfg.vision.home_first
    watcher.controlled_box = cfg.vision.controlled_box
    watcher.user_colors = {u["userId"]: u["color"] for u in ctx["users"] if u.get("color")}
    overrides, warnings = resolve_colors(cfg.colors, ctx["users"])
    watcher.user_colors.update(overrides)
    if watcher.user_colors:
        names = {u["userId"]: u["name"] for u in ctx["users"]}
        say("  Farby: " + ", ".join(f"{names.get(uid, uid)} {c}" for uid, c in watcher.user_colors.items()))
    watcher.controlled_user_id = None
    if cfg.vision.controlled_user:
        q = cfg.vision.controlled_user.strip().lower()
        u = next((u for u in ctx["users"] if u["name"].lower() == q or str(u["userId"]) == q), None) \
            or next((u for u in ctx["users"] if q in u["name"].lower()), None)
        if u:
            watcher.controlled_user_id = u["userId"]
        else:
            warnings.append(f"[vision] controlled_user '{cfg.vision.controlled_user}' nie je v sezóne.")
    watcher.aliases, alias_warnings = resolve_aliases(cfg.aliases, ctx["users"], ctx["roster"])
    for warning in warnings + alias_warnings:
        say(f"  {warning}")


STRENGTH_NAMES = {"PP": "v presilovke", "SH": "v oslabení"}


def describe_event(s: dict) -> str | None:
    """
    Who did it, with the ring colour, from the app's suggestion: 'Michal (žltý, Nathan Roy), asist. Jano
    (zelený, Cale Makar) · v presilovke'. For a goal against us on our penalty kill, whom the minus goes to.
    """
    kind = s.get("kind", "")
    parts = []
    if kind == "goal" and s.get("whoLabel"):
        parts.append(s["whoLabel"] + (", asist. " + ", ".join(s["assistWho"]) if s.get("assistWho") else ""))
    elif kind == "fight" and s.get("whoLabel"):
        outcome = {"Won": "vyhral", "Lost": "prehral", "Draw": "remíza"}.get(s.get("fightOutcome"), "výsledok neviem")
        parts.append(f"{s['whoLabel']}: {outcome}" + (f" (proti {s['opponentLabel']})" if s.get("opponentLabel") else ""))
    elif kind in ("penalty", "opp_penalty") and s.get("whoLabel"):
        parts.append(f"{s['whoLabel']}, {s.get('minutes', 2)} min")
    if kind in ("goal", "opp_goal") and s.get("strength") in STRENGTH_NAMES:
        parts.append(("súper " if kind == "opp_goal" else "") + STRENGTH_NAMES[s["strength"]])
    if s.get("minusLabels"):
        parts.append("mínus: " + ", ".join(s["minusLabels"]))
    return " · ".join(parts) or None


def local_details(s: dict) -> dict:
    """The suggestion's who/colour/strength facts, kept with the event locally (events.jsonl), never sent."""
    keys = {"whoLabel": "_who", "assistWho": "_assists", "opponentLabel": "_opponent", "strength": "_strength",
            "minusFor": "_minusFor", "minusLabels": "_minus", "minutes": "_minutes"}
    return {local: s[k] for k, local in keys.items() if s.get(k) not in (None, [], "")}


def confidence(suggestion: dict) -> str:
    """How sure the app is about an event it recorded on its own."""
    kind = suggestion.get("kind", "")
    if kind.startswith("opp_"):
        return "High"
    if kind == "fight":
        return "Medium" if suggestion.get("userSure") else "Low"  # the outcome is read from movement: never High
    if suggestion.get("rosterPlayerId") and suggestion.get("userId"):
        return "High" if suggestion.get("userSure") else "Medium"
    return "Low"


class MatchRunner:
    def __init__(self, client: NhlStatsClient, watcher: FrameWatcher, bridge, *, data_dir: Path, log: RunLog,
                 apply: bool, match_ids: list[int] | None = None, verify: bool = True, auto_after: float = 20.0,
                 home_first: bool = True, team_aliases: dict | None = None,
                 configure: Callable[[FrameWatcher, dict], None] | None = None, video=None):
        self.client = client
        self.watcher = watcher
        self.bridge = bridge
        self.data_dir = data_dir
        self.log = log
        self.apply = apply
        self.match_ids = match_ids
        self.verify = verify
        self.auto_after = auto_after
        self.home_first = home_first
        self.team_aliases = team_aliases or {}
        self.configure = configure or (lambda w, ctx: None)
        self.video = video  # VideoSource when replaying a recording
        self.buffer = watcher.buffer  # black box, when enabled

        self.state = "idle"
        self.expected: dict | None = None
        self.recorder: Recorder | None = None
        self.recorders: list[Recorder] = []
        self.finished_ids: list[int] = []
        self.error: str | None = None
        self.ended = threading.Event()  # the video is over (or no match is left)
        self._verifier: MatchVerifier | None = None
        self._game_verifier: MatchVerifier | None = None
        self._finish_pending = False
        self._lock = threading.RLock()

        watcher.on_teams = self.on_teams
        watcher.on_tick_done = self.on_tick_done
        watcher.on_no_frame = self.on_no_frame
        watcher.on_readings = self.on_readings
        watcher.on_note = log.say

    # ─── which match ──────────────────────────────────────────────────────

    def _next_expected(self) -> dict | None:
        if self.match_ids is not None:
            remaining = [i for i in self.match_ids if i not in self.finished_ids]
            return self.client.context(remaining[0])["match"] if remaining else None
        return self.client.next_match(self.finished_ids)

    def start(self) -> None:
        with self._lock:
            self._advance()

    def _advance(self) -> None:
        try:
            expected = self._next_expected()
        except (httpx.HTTPError, ApiError) as exc:
            self.error = f"Nepodarilo sa zistiť ďalší zápas: {exc}"
            self.log.say(self.error)
            self.state = "done"
            self.ended.set()
            return
        self.watcher.waiting = True
        if expected is None:
            self.expected, self.state = None, "done"
            self.log.say("Žiadny ďalší zápas: v NHLStats nie je otvorený zápas aktívnej sezóny"
                         + (" (alebo sú zápasy z --match odohrané)." if self.match_ids is not None else "."))
            self.ended.set()
            return
        self.expected, self.state, self.error = expected, "waiting", None
        self._verifier = MatchVerifier(expected, home_first=self.home_first, aliases=self.team_aliases,
                                       need=3, need_mismatch=8)
        if not self.verify:
            self.log.say(f"Ďalší zápas: {describe(expected)} (bez overenia tímov, --no-verify).")
            self._bind()
        elif not self.watcher.ocr:
            self.log.say(f"Ďalší zápas: {describe(expected)}. Bez OCR (Tesseract) sa nedá overiť, "
                         "ktorý zápas je na obrazovke: zapisujem do neho bez overenia.")
            self._bind()
        else:
            self.log.say(f"Ďalší zápas podľa NHLStats: {describe(expected)}. Čakám, kým sa začne na obrazovke…")

    # ─── screen → match ───────────────────────────────────────────────────

    def on_teams(self, teams: tuple[str, str] | None, period: str | None) -> None:
        with self._lock:
            if self.state == "waiting" and self._verifier:
                if period == "FINAL":
                    return  # the last game's final screen, not the next match yet
                verdict = self._verifier.feed(teams)
                if verdict == "ok":
                    self._bind(self.home_first)
                elif verdict == "swapped":
                    # The right two teams, rows the other way round than home_first says: the team
                    # abbreviations tell which row is whose, so the scores are read that way round.
                    top, bottom = self._verifier.seen or ("?", "?")
                    self.log.say(f"Scoreboard ukazuje {top} hore a {bottom} dole, teda "
                                 f"{'hostí' if self.home_first else 'domácich'} hore: skóre čítam podľa toho.")
                    self._bind(not self.home_first)
                elif verdict:
                    top, bottom = self._verifier.seen or ("?", "?")
                    self.error = (f"CHYBA: na obrazovke je {top} – {bottom}, ale ďalší zápas v NHLStats je "
                                  f"{describe(self.expected)}. Nič sa nezapisuje, čakám na správny zápas.")
                    self.log.say(self.error)
            elif self.state == "active" and self._game_verifier and period != "FINAL":
                if self._game_verifier.feed(teams) == "mismatch":
                    top, bottom = self._game_verifier.seen or ("?", "?")
                    self.log.say(f"Na obrazovke sú iné tímy ({top} – {bottom}): koniec zápasu "
                                 f"{describe(self.recorder.ctx['match'])} sa nezachytil.")
                    self._finish(note="Koniec zápasu sa nezachytil: na obrazovke sa začal iný zápas.")

    def _bind(self, home_first: bool | None = None) -> None:
        match = self.expected
        try:
            ctx = self.client.context(match["id"])
        except (httpx.HTTPError, ApiError) as exc:
            self.error = f"Kontext zápasu {describe(match)} sa nepodarilo načítať: {exc}"
            self.log.say(self.error)
            return
        match_dir = self.data_dir / f"match-{match['id']}"
        if hasattr(self.bridge, "media_dir"):
            self.bridge.media_dir = match_dir.resolve()
        recorder = Recorder(self.client, ctx, self.bridge, Outbox(match_dir / "outbox.json"), apply=self.apply)
        self.watcher.reset(ctx)
        self.configure(self.watcher, ctx)
        home_first = self.home_first if home_first is None else home_first
        self.watcher.home_first = home_first
        recorder.game = self.watcher.game
        recorder.on_recorded = lambda event, d=match_dir: self._on_recorded(event, d)
        self.watcher.on_game_change = self._on_game_change
        self.watcher.on_moment = lambda label, before, after, d=match_dir: self._clip(d / "clips", label, before, after)
        self._game_verifier = MatchVerifier(ctx["match"], home_first=home_first, aliases=self.team_aliases,
                                            need=3, need_mismatch=6)
        self.recorder = recorder
        self.recorders.append(recorder)
        self.state, self.error = "active", None
        self.watcher.waiting = False
        mode = ("BEZ BACKENDU: udalosti ukladám iba do výstupu behu" if getattr(self.client, "offline", False)
                else "zapisujem priamo do NHLStats" if self.apply else "TEST: posielam iba návrhy na potvrdenie")
        self.log.say(f"✓ Začal sa zápas {describe(ctx['match'])} ({'doma' if ctx['hostedIsHome'] else 'vonku'}), {mode}.")
        self.log.say("  Hráči: " + ", ".join(u["name"] + (f" [{u['position']}]" if u.get("position") else "")
                                           for u in ctx["users"]))

    # ─── during the match ─────────────────────────────────────────────────

    def _on_game_change(self, kind: str, value) -> None:
        recorder = self.recorder
        if recorder is None:
            return
        before = len(recorder.outbox.items)
        recorder.on_game_change(kind, value)
        for item in recorder.outbox.items[before:]:
            self._say_event(item["event"])
        if kind == "final":
            self._finish_pending = True

    def on_tick_done(self) -> None:
        with self._lock:
            if self.state == "active":
                self._auto_answer()
            if self._finish_pending:
                self._finish_pending = False
                if self.state == "active":
                    self._finish()

    def _auto_answer(self, force: bool = False) -> None:
        if self.recorder is None or (self.auto_after <= 0 and not force):
            return
        now = self.watcher.now()
        for q in self.watcher.questions.open():
            if q.suggestion and (force or now - q.created_at >= self.auto_after):
                if q.suggestion.get("kind") == "fight" and not q.suggestion.get("fightOutcome"):
                    if force:
                        self._log_open_fight(q)
                    continue  # who won couldn't be seen: leave it to the operator (logged at the match end)
                self._record_suggestion(q)

    def _record_suggestion(self, q) -> None:
        s = dict(q.suggestion)
        details, described = local_details(s), describe_event(s)
        session = self.recorder.session
        try:
            event = event_from_answer(session, s)
        except CommandError:
            # The user is known but not the player (or the like): record the event without the player.
            try:
                event = event_from_answer(session, {k: s.get(k) for k in ("kind", "clock", "goalType", "userId", "fightOutcome")})
            except CommandError as exc:
                self.log.say(f"  Otázku „{q.text}“ sa nepodarilo zapísať: {exc}")
                self.watcher.questions.resolve(q.id, "dismissed", str(exc))
                return
            s = {**{"kind": s.get("kind")}, **{k: s[k] for k in ("scorerLabel", "assistLabels") if k in s}}
        if s.get("scorerLabel") and not event.get("userId"):
            # Who scored is known, but not whose ring: keep the names for the person checking it.
            event["_display"] = ("strelec bez používateľa (krúžok ho nevidel): " + s["scorerLabel"]
                                 + (", asist. " + ", ".join(s["assistLabels"]) if s.get("assistLabels") else ""))
            s = {"kind": s.get("kind")}
        if described:
            event["_display"] = described  # who with the ring colour, strength, minus
        event.update(details)
        event["confidence"] = confidence(s)
        # When it happened (the goal banner, the fight prompt) or was seen, not when the waiting time ran out.
        event["_at"] = q.suggestion.get("seenAt") or q.created_at
        self.recorder.record_event(event, note=f"Automaticky: {q.text}")
        self.watcher.questions.resolve(q.id, "answered", event["eventType"])
        self._say_event(event)

    def _log_open_fight(self, q) -> None:
        """A fight whose winner couldn't be seen: not written (it needs an outcome), but kept in events.jsonl."""
        s = q.suggestion
        at = s.get("seenAt") or q.created_at
        event = {"eventType": "Fight", "isOpponent": False, "userId": s.get("userId"), "gameClock": s.get("clock"),
                 "period": self.recorder.session.period, "fightOutcome": None, "confidence": "Low",
                 "clientEventId": f"fight-{q.id}-{int(at)}",  # stable, so label --run imports it once
                 "_display": (describe_event(s) or "bitka") + " – nezapísané, doplň výsledok", **local_details(s)}
        self.log.event(self.recorder.match_id, event, self._video_time(at))
        self.log.say(f"  ? Bitka bez výsledku: {event['_display']}")

    def _on_recorded(self, event: dict, match_dir: Path) -> None:
        """Every recorded event (automatic or answered on the page): a black-box clip and a line in events.jsonl."""
        now = self.watcher.now()
        at = event.get("_at") or now
        self._clip(match_dir / "clips", event["eventType"].lower(), at=at)
        self.log.event(self.recorder.match_id if self.recorder else None, event, self._video_time(at))

    def _video_time(self, at: float) -> float | None:
        """Watcher time → seconds in the video file (None live)."""
        pos = self.video.position if self.video else None
        return None if pos is None else max(0.0, pos - (self.watcher.now() - at))

    def _say_event(self, event: dict) -> None:
        what = TYPE_NAMES.get(event["eventType"], event["eventType"]) + (" súpera" if event["isOpponent"] else "")
        if event["eventType"] == "PeriodChange":
            what += f" {event.get('eventSubtype')}"
        when = " ".join(x for x in (f"P{event['period']}" if event.get("period") else "", event.get("gameClock") or "") if x)
        conf = event.get("confidence")
        self.log.say(f"  ✓ {what}{' – ' + event['_display'] if event.get('_display') else ''}"
                     f"{f'  ({when})' if when else ''}{f'  [istota: {conf}]' if conf and conf != 'High' else ''}")

    def _finish(self, note: str | None = None) -> None:
        recorder = self.recorder
        if recorder is None:
            return
        self._auto_answer(force=True)
        dropped = self.watcher.questions.dismiss_all("koniec zápasu")
        if dropped:
            note = (note + " " if note else "") + f"Nezodpovedané otázky bez tipu: {dropped}."
        recorder.flush()
        self.log.say(self.log.summary(recorder.ctx["match"], recorder.outbox.items, note))
        self.finished_ids.append(recorder.match_id)
        self.recorder = None
        self.watcher.on_game_change = None
        self.watcher.on_moment = None
        self._advance()

    # ─── black box ────────────────────────────────────────────────────────

    def _clip(self, folder: Path, label: str, before: float = 20.0, after: float = 10.0, *,
              at: float | None = None) -> None:
        """Saves the picture around `at` (default now: the moment an event was recognised) from the black box."""
        if self.buffer is None:
            return
        at = self.watcher.now() if at is None else at
        pos = self._video_time(at)
        stamp = format_time(pos).replace(":", "-") if pos is not None else f"{datetime.now():%H-%M-%S}"
        self.buffer.clip(folder / f"{stamp}-{label}", at, before=before, after=after)

    # ─── housekeeping ─────────────────────────────────────────────────────

    def on_no_frame(self) -> None:
        if self.video is None or not self.video.finished or self.ended.is_set():
            return
        with self._lock:
            if self.video.error:
                self.log.say(f"Chyba pri čítaní videa: {self.video.error}")
            if self.state == "active":
                self._auto_answer(force=True)
                self.watcher.questions.dismiss_all("koniec videa")
                self.recorder.flush()
                self.log.say(self.log.summary(self.recorder.ctx["match"], self.recorder.outbox.items,
                                              "Video skončilo pred koncom zápasu."))
                self.recorder = None
            self.state = "done"
            if self.buffer is not None:
                self.buffer.flush()
            self.log.say(f"Video skončilo. Výstup behu: {self.log.dir}")
            self.ended.set()

    def on_readings(self, readings: dict, frame: bytes) -> None:
        self.log.readings(readings, frame, self.recorder.match_id if self.recorder else None)

    def flush_all(self) -> list[str]:
        """Sends what is still unsent for every match of this run; returns connection errors."""
        errors = []
        for r in list(self.recorders):
            _, error = r.flush()
            if error:
                errors.append(error)
        return errors

    @property
    def pending_count(self) -> int:
        return sum(r.outbox.pending_count for r in self.recorders)

    def status(self) -> dict:
        v = self.video
        return {
            "state": self.state,
            "expected": describe(self.expected) if self.expected else None,
            "error": self.error,
            "apply": self.apply,
            "finished": len(self.finished_ids),
            "video": {"position": v.position, "duration": v.duration} if v else None,
        }
