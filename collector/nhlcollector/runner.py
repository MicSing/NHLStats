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
from .session import PERIODS, CommandError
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
    if s.get("sideUnknown"):
        parts.append("NEISTÉ: nezistil som, ktorý tím je náš (beriem domácich)")
    return " · ".join(parts) or None


def local_details(s: dict) -> dict:
    """The suggestion's who/colour/strength facts, kept with the event locally (events.jsonl), never sent."""
    keys = {"whoLabel": "_who", "assistWho": "_assists", "opponentLabel": "_opponent", "strength": "_strength",
            "minusFor": "_minusFor", "minusLabels": "_minus", "minutes": "_minutes"}
    return {local: s[k] for k, local in keys.items() if s.get(k) not in (None, [], "")}


def confidence(suggestion: dict) -> str:
    """How sure the app is about an event it recorded on its own."""
    kind = suggestion.get("kind", "")
    if suggestion.get("sideUnknown"):
        return "Low"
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
        # Fight detection hasn't been checked against hand-recorded fights yet (the 2026-12-08 recording gave
        # only false ones): fights are asked on the page, never written on their own. --auto-fights turns it on.
        self.auto_fights = False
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
        self._seen_teams: tuple[str, str] | None = None
        self._seen_count = 0
        self._board_ticks = 0
        self.unknown_teams_after = 90  # analysed frames of a running game without readable teams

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

    def _any_match(self) -> bool:
        """Offline without --match: whatever match comes on screen, by the teams on the scoreboard."""
        return self.match_ids is None and getattr(self.client, "any_match", False)

    def _wait_any(self) -> None:
        self.watcher.waiting = True
        self.expected, self.state, self.error = None, "waiting", None
        self._verifier = None
        self._seen_teams, self._seen_count, self._board_ticks = None, 0, 0
        if not self.verify or not self.watcher.ocr:
            self._bind_any(None)
            return
        self.log.say("Čakám, kým sa na obrazovke začne zápas (berie sa ktorýkoľvek, tímy podľa scoreboardu)…")

    def _bind_any(self, teams: tuple[str, str] | None) -> None:
        match, home_first, note = self.client.match_for_teams(teams, exclude=self.finished_ids,
                                                              home_first=self.home_first, aliases=self.team_aliases)
        self.expected = match
        if note:
            self.log.say("  " + note)
        self._bind(home_first)
        if teams is None:
            self._game_verifier = None  # unknown teams: a later reading isn't "another match"

    def _advance(self) -> None:
        if self._any_match():
            self._wait_any()
            return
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
            if self.state == "waiting" and self._any_match():
                if period == "FINAL" or not teams or min(len(t) for t in teams) < 3 or teams[0] == teams[1]:
                    return
                self._seen_count = self._seen_count + 1 if teams == self._seen_teams else 1
                self._seen_teams = teams
                if self._seen_count >= 3:  # the same two teams three times: not an OCR slip
                    self._bind_any(teams)
            elif self.state == "waiting" and self._verifier:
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
        where = "náš tím zatiaľ neviem" if not ctx.get("hostedKnown", True) else "doma" if ctx["hostedIsHome"] else "vonku"
        self.log.say(f"✓ Začal sa zápas {describe(ctx['match'])} ({where}), {mode}.")
        self.log.say("  Hráči: " + ", ".join(u["name"] + (f" [{u['position']}]" if u.get("position") else "")
                                           for u in ctx["users"]))
        self._start_first_period()

    def _start_first_period(self) -> None:
        """
        The Collector runs from the start of the match: once it is recognised, the 1st period has begun,
        unless the scoreboard already showed a later period or a clock well into one.
        """
        state = (self.watcher.readings or {}).get("state") or {}
        clock = state.get("clock")
        secs = int(clock[:2]) * 60 + int(clock[3:]) if clock else None
        if self.watcher.game.period is None and state.get("period") in (None, "P1") and (secs is None or secs >= 15 * 60):
            self.watcher.game.period = "P1"
            self._on_game_change("period", "P1")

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
            if self.state == "waiting" and self._any_match():
                g = self.watcher.game
                # A running game whose teams can't be read (hazy picture): after a while take it as '? – ?'.
                self._board_ticks = self._board_ticks + 1 if g.score is not None and g.clock and \
                    g.period not in (None, "FINAL") else 0
                if self._board_ticks >= self.unknown_teams_after:
                    self._bind_any(None)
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
                if q.suggestion.get("sideUnknown") and not force:
                    continue  # which team is ours isn't known yet: the goal waits (written at the end if never)
                card = getattr(self.watcher, "_penalty_card", None)
                if card and card[0] == q.id and now < card[1] and not force:
                    continue  # the penalised player's name is still being looked for
                if q.suggestion.get("kind") == "fight" and (not q.suggestion.get("fightOutcome") or not self.auto_fights):
                    if force:
                        self._log_open_fight(q)
                    # Who won couldn't be seen, or fights aren't written automatically yet (detection unchecked):
                    # the operator confirms it on the page; at the match end it is kept in events.jsonl.
                    continue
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
        if s.get("scorerLabel") and not event.get("userId") and not event.get("rosterPlayerId"):
            # Who scored is known, but not whose ring: keep the names for the person checking it.
            event["_display"] = ("strelec bez používateľa (krúžok ho nevidel): " + s["scorerLabel"]
                                 + (", asist. " + ", ".join(s["assistLabels"]) if s.get("assistLabels") else ""))
            s = {"kind": s.get("kind")}
        if described:
            event["_display"] = described  # who with the ring colour, strength, minus
        event.update(details)
        label = q.suggestion.get("periodLabel")
        if label in PERIODS:
            event["period"] = PERIODS.index(label) + 1  # when it happened, not when the waiting time ran out
        event["confidence"] = confidence(s)
        # When it happened (the goal banner, the fight prompt) or was seen, not when the waiting time ran out.
        event["_at"] = q.suggestion.get("seenAt") or q.created_at
        self.recorder.record_event(event, note=f"Automaticky: {q.text}")
        self.watcher.questions.resolve(q.id, "answered", event["eventType"])
        self._say_event(event)

    def _found_in_video(self, ctx: dict) -> str | None:
        """Offline from the video: what was found out (our team, the players under each ring) to confirm."""
        if not ctx.get("learnRoster") and ctx.get("hostedKnown", True) and not self.watcher.ring_history:
            return None
        w = self.watcher
        names = {u["userId"]: u["name"] for u in ctx["users"]}
        rings = "; ".join(f"{names.get(uid, uid)}: {', '.join(players)}" for uid, players in w.ring_history.items())
        side = w.side_note or ("Náš tím som nezistil (žiadny gól hráča spod krúžku), bral som domácich"
                               if not ctx.get("hostedKnown", True) else None)
        parts = [x for x in (side, f"Krúžky – {rings}" if rings else "Krúžky som nevidel") if x]
        return "Zistené z videa: " + ". ".join(parts) + "."

    def _log_open_fight(self, q) -> None:
        """A fight not written (no winner seen, or not confirmed on the page): kept in events.jsonl to check."""
        s = q.suggestion
        at = s.get("seenAt") or q.created_at
        event = {"eventType": "Fight", "isOpponent": False, "userId": s.get("userId"), "gameClock": s.get("clock"),
                 "period": self.recorder.session.period, "fightOutcome": s.get("fightOutcome"), "confidence": "Low",
                 "clientEventId": f"fight-{q.id}-{int(at)}",  # stable, so label --run imports it once
                 "_display": (describe_event(s) or "bitka") + (" – nezapísané, doplň výsledok" if not s.get("fightOutcome")
                                                                else " – nezapísané, potvrď na stránke"), **local_details(s)}
        self.log.event(self.recorder.match_id, event, self._video_time(at))
        self.log.say(f"  ? Bitka {'bez výsledku' if not s.get('fightOutcome') else 'nepotvrdená'}: {event['_display']}")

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
        found = self._found_in_video(recorder.ctx)
        if found:
            note = (note + " " if note else "") + found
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
                found = self._found_in_video(self.recorder.ctx)
                self.log.say(self.log.summary(self.recorder.ctx["match"], self.recorder.outbox.items,
                                              "Video skončilo pred koncom zápasu." + (" " + found if found else "")))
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
