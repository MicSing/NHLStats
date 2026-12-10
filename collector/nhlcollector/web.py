from __future__ import annotations

import json
import re
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources

from .recorder import Recorder, event_from_answer
from .session import CommandError
from .vision import FrameWatcher

STATUS_LABELS = {"Proposed": "čaká na potvrdenie", "Confirmed": "potvrdené", "Rejected": "zamietnuté"}


class WebApp:
    """Local page (127.0.0.1 only) that shows what the Collector sees and asks what happened."""

    def __init__(self, recorder: Recorder | None, watcher: FrameWatcher, runner=None, speed: float = 1.0):
        self._recorder = recorder
        self.speed = speed
        self.watcher = watcher
        self.runner = runner  # MatchRunner: the match changes during the run
        self._status_checked = 0.0
        self._status_error: str | None = None

    @property
    def recorder(self) -> Recorder | None:
        return self.runner.recorder if self.runner else self._recorder

    def _active(self) -> Recorder:
        r = self.recorder
        if r is None:
            raise CommandError("Zápas ešte nezačal (čakám, kým sa na obrazovke objaví ďalší zápas z NHLStats).")
        return r

    def _common(self) -> dict:
        w = self.watcher
        return {
            "runner": self.runner.status() if self.runner else None,
            "questions": [{"id": q.id, "kind": q.kind, "text": q.text, "createdAt": q.created_at,
                           "suggestion": q.suggestion, "version": q.version}
                          for q in w.questions.open()],
            "ocr": {"available": w.ocr,
                    "error": getattr(w.reader, "error", None) if w.reader else "vypnuté",
                    "readings": w.readings},
            "frame": {"at": w.latest_at, "error": w.error},
            "detector": {"enabled": w.detector_enabled, "available": w.pillow,
                         "diff": round(w.detector.last_diff, 1), "threshold": w.detector.threshold},
            "regions": [r for r in w.regions.all() if r["name"] != "controlled" or w.controlled_box],
            "rings": [{"userId": uid, **lab} for uid, lab in w.ring_labels.items()],
            "player": self._player(),
        }

    def _player(self) -> dict | None:
        """The video's controls for the page (only when replaying a file)."""
        v = getattr(self.runner, "video", None) if self.runner else None
        if v is None:
            return None
        return {"position": v.position, "duration": v.duration, "paused": v.paused,
                "speed": self.speed, "finished": v.finished}

    def control(self, body: dict) -> dict:
        """Pause, play, jump (to a time or by seconds) and speed of the replayed video."""
        v = getattr(self.runner, "video", None) if self.runner else None
        if v is None:
            raise CommandError("Ovládanie je iba pri prehrávaní videa (--video).")
        action = body.get("action")
        if action == "pause":
            v.pause()
        elif action == "play":
            v.play()
        elif action == "seek":
            target = float(body["to"]) if "to" in body else (v.position or v.start) + float(body.get("by", 0))
            v.seek(target)
        elif action == "speed":
            self.speed = float(body["speed"])
            step = v.step
            self.watcher.interval = 0 if self.speed <= 0 else step / self.speed
        else:
            raise CommandError(f"Neznáma akcia: {action}")
        return {"ok": True, "player": self._player()}

    # ─── state for the page ───────────────────────────────────────────────

    def state(self) -> dict:
        r = self.recorder
        if r is None:  # waiting for the next match to show on the screen
            bridge = self.runner.bridge if self.runner else None
            return {**self._common(), "match": None, "period": "čakám na zápas", "users": [], "roster": [],
                    "events": [],
                    "obs": {"connected": bool(bridge and bridge.connected), "error": getattr(bridge, "error", None)},
                    "server": {"flushError": None, "statusError": None}}
        if time.monotonic() - self._status_checked > 5:
            self._status_checked = time.monotonic()
            self._status_error = r.refresh_server_status()

        events = []
        for item in reversed(r.outbox.items):
            e = item["event"]
            if item["error"]:
                status, label = "error", f"odmietnuté pri odoslaní: {item['error']}"
            elif not item["sent"]:
                status, label = "pending", "neodoslané, skúšam znova"
            elif item.get("offline"):
                status, label = "confirmed", "uložené lokálne (bez backendu)"
            elif item.get("applied") and r.status_of(item["proposalId"]) in (None, "Confirmed"):
                status, label = "confirmed", "zapísané"
            else:
                server = r.status_of(item["proposalId"]) or "Proposed"
                status, label = server.lower(), STATUS_LABELS.get(server, server)
                if item.get("applyError") and server == "Proposed":
                    label += f" (nezapísané: {item['applyError']})"
            events.append({
                "id": e["clientEventId"], "type": e["eventType"], "opponent": e["isOpponent"],
                "subtype": e.get("eventSubtype"), "goalType": e.get("goalType"),
                "display": e.get("_display"), "period": e.get("period"), "clock": e.get("gameClock"),
                "note": e.get("note"), "status": status, "statusLabel": label, "confidence": e.get("confidence"),
                "at": e.get("occurredAt"),
            })

        m = r.ctx["match"]
        return {
            **self._common(),
            "match": {"id": m["id"], "number": m.get("matchNumber"), "home": m.get("homeTeamShortName"),
                      "away": m.get("awayTeamShortName"), "hostedIsHome": r.ctx.get("hostedIsHome")},
            "period": r.session.period_label,
            "users": r.ctx["users"],
            "roster": r.ctx["roster"],
            "events": events,
            "obs": {"connected": r.obs.connected, "error": r.obs.error},
            "server": {"flushError": r.last_flush_error, "statusError": self._status_error},
        }

    # ─── actions ──────────────────────────────────────────────────────────

    def _event_from_answer(self, body: dict) -> dict:
        return event_from_answer(self._active().session, body)

    def answer(self, qid: int, body: dict) -> dict:
        q = self.watcher.questions.get(qid)
        if q is None or q.status != "open":
            raise CommandError("Otázka už nie je otvorená.")
        if body.get("kind") == "none":
            self.watcher.questions.resolve(qid, "dismissed", "nič")
            return {"ok": True}
        event = self._event_from_answer(body)
        self._active().record_event(event, note=f"Odpoveď na otázku: {q.text}")
        self.watcher.questions.resolve(qid, "answered", event["eventType"])
        return {"ok": True}

    def quick(self, body: dict) -> dict:
        self._active().record_event(self._event_from_answer(body))
        return {"ok": True}

    def command(self, line: str) -> dict:
        event, display = self._active().record(line)
        return {"ok": True, "recorded": event is not None, "display": display}

    def ask_now(self) -> dict:
        q = self.watcher.questions.ask("manual", "Ručne otvorená otázka. Čo sa stalo?", self.watcher.latest)
        return {"ok": True, "id": q.id}


def _make_handler(app: WebApp):
    page = resources.files("nhlcollector").joinpath("static/index.html").read_bytes()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # keep the terminal clean for typed commands
            pass

        def _send(self, status: int, body: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj, status: int = 200) -> None:
            self._send(status, json.dumps(obj, ensure_ascii=False).encode(), "application/json; charset=utf-8")

        def _body(self) -> dict:
            length = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(length) or b"{}") if length else {}

        def do_GET(self):
            path = self.path.split("?", 1)[0]
            if path == "/":
                return self._send(200, page, "text/html; charset=utf-8")
            if path == "/api/state":
                return self._json(app.state())
            if path == "/api/frame.jpg":
                frame = app.watcher.latest
                return self._send(200, frame, "image/jpeg") if frame else self._json({}, 404)
            m = re.fullmatch(r"/api/questions/(\d+)/frame\.jpg", path)
            if m:
                q = app.watcher.questions.get(int(m.group(1)))
                return self._send(200, q.frame, "image/jpeg") if q and q.frame else self._json({}, 404)
            self._json({"error": "not found"}, 404)

        def do_POST(self):
            path = self.path.split("?", 1)[0]
            # The page is only for this computer; refuse cross-site requests from other tabs.
            origin = self.headers.get("Origin")
            if origin and not re.fullmatch(r"http://(127\.0\.0\.1|localhost):\d+", origin):
                return self._json({"error": "forbidden"}, 403)
            try:
                body = self._body()
                if path == "/api/command":
                    return self._json(app.command(str(body.get("line", ""))))
                if path == "/api/quick":
                    return self._json(app.quick(body))
                if path == "/api/ask":
                    return self._json(app.ask_now())
                if path == "/api/player":
                    return self._json(app.control(body))
                if path == "/api/detector":
                    app.watcher.detector_enabled = bool(body.get("enabled"))
                    if "threshold" in body:
                        app.watcher.detector.threshold = float(body["threshold"])
                    return self._json({"ok": True})
                m = re.fullmatch(r"/api/questions/(\d+)/answer", path)
                if m:
                    return self._json(app.answer(int(m.group(1)), body))
                m = re.fullmatch(r"/api/regions/(\w+)", path)
                if m:
                    region = app.watcher.regions.update(m.group(1), body["x"], body["y"], body["w"], body["h"])
                    app.watcher.detector.baseline = None  # new area → new reference look
                    return self._json({"ok": True, "region": region.__dict__})
            except CommandError as exc:
                return self._json({"error": str(exc)}, 400)
            except (KeyError, ValueError, TypeError) as exc:
                return self._json({"error": f"zlá požiadavka: {exc}"}, 400)
            self._json({"error": "not found"}, 404)

    return Handler


def start_web(app: WebApp, port: int) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer(("127.0.0.1", port), _make_handler(app))
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
