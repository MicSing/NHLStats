"""
Marking hits, fights and other moments on a recording, to teach and check the detectors:

  nhlcollector label zapasy.mp4          page with the video, keys mark the current moment
  nhlcollector label zapasy.mp4 --cut    cuts a short clip around every mark (the training set)
  nhlcollector label zapasy.mp4 --run collector-data/run-…
                                         adds what that Collector run wrote, to be checked: ✓ right, ✗ wrong;
                                         marks of your own are what it missed
  nhlcollector label zapasy.mp4 --report how well the Collector did, from the checked marks

Marks are kept in collector-data/labels/<video name>.json. Needs no NHLStats connection.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import threading
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from pathlib import Path

from .config import load_config
from .video import format_time

KINDS = {"hit": "Hit", "fight": "Bitka", "goal": "Gól", "penalty": "Trest", "other": "Iné"}
COLORS = ["red", "orange", "yellow", "green", "cyan", "blue", "pink"]
VIDEO_TYPES = {".mp4": "video/mp4", ".m4v": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm",
               ".mkv": "video/x-matroska", ".ts": "video/mp2t"}


# What a Collector run wrote → the kind of mark it is checked as. Period changes and the match end come
# from the scoreboard and are left out of the check.
RUN_KINDS = {"Goal": "goal", "ShootoutGoal": "goal", "Penalty": "penalty", "Fight": "fight"}
STATUSES = ("ok", "wrong")
MATCH_SECONDS = 10.0  # a mark of yours this close to a Collector mark of the same kind is the same moment


class LabelStore:
    """Marks of one video: [{id, t, kind, color, note, source?, status?}], sorted by time, saved on every change.

    source "collector" = written by a Collector run (status: None unchecked, "ok", "wrong"); otherwise yours.
    """

    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.Lock()
        self.marks: list[dict] = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.marks.sort(key=lambda m: m["t"])
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.marks, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.path)

    def add(self, t: float, kind: str, color: str | None = None, note: str | None = None) -> dict:
        if kind not in KINDS:
            raise ValueError(f"neznámy druh '{kind}'")
        mark = {"id": uuid.uuid4().hex[:8], "t": round(float(t), 2), "kind": kind,
                "color": _color(color), "note": (note or "")[:200] or None}
        with self._lock:
            self.marks.append(mark)
            self._save()
        return mark

    def update(self, mark_id: str, **changes) -> dict:
        with self._lock:
            mark = next(m for m in self.marks if m["id"] == mark_id)
            if "kind" in changes:
                if changes["kind"] not in KINDS:
                    raise ValueError(f"neznámy druh '{changes['kind']}'")
                mark["kind"] = changes["kind"]
            if "color" in changes:
                mark["color"] = _color(changes["color"])
            if "note" in changes:
                mark["note"] = (changes["note"] or "")[:200] or None
            if "t" in changes:
                mark["t"] = round(float(changes["t"]), 2)
            if "status" in changes:
                if changes["status"] not in (*STATUSES, None):
                    raise ValueError(f"neznámy stav '{changes['status']}'")
                mark["status"] = changes["status"]
            self._save()
            return mark

    def import_run(self, events_path: Path) -> int:
        """Adds the events a Collector run wrote (its events.jsonl) as marks to check. Returns how many are new."""
        added = 0
        with self._lock:
            known = {m["id"] for m in self.marks}
            for line in events_path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                e = json.loads(line)
                kind = RUN_KINDS.get(e.get("type"))
                if not kind or not isinstance(e.get("t"), (int, float)):
                    continue  # not checked, or a live run (no video time)
                mid = "c" + (e.get("clientEventId") or uuid.uuid4().hex)[:9]
                if mid in known:
                    continue
                what = KINDS[kind] + (" súpera" if e.get("opponent") else "")
                if e.get("fightOutcome"):
                    what += {"Won": " (vyhral)", "Lost": " (prehral)"}.get(e["fightOutcome"], "")
                when = " ".join(x for x in (f"P{e['period']}" if e.get("period") else "", e.get("clock") or "") if x)
                note = " · ".join(x for x in (what, e.get("display"), when,
                                              f"istota {e['confidence']}" if e.get("confidence") else None) if x)
                self.marks.append({"id": mid, "t": round(float(e["t"]), 2), "kind": kind, "color": None,
                                   "note": note[:200], "source": "collector", "status": None,
                                   "opponent": bool(e.get("opponent")), "match": e.get("match")})
                known.add(mid)
                added += 1
            if added:
                self._save()
        return added

    def remove(self, mark_id: str) -> bool:
        with self._lock:
            before = len(self.marks)
            self.marks = [m for m in self.marks if m["id"] != mark_id]
            if len(self.marks) != before:
                self._save()
            return len(self.marks) != before


def report(marks: list[dict]) -> dict:
    """Per kind: what the Collector wrote (right / wrong / unchecked) and what it missed (your own marks)."""
    out = {}
    for kind in KINDS:
        found = [m for m in marks if m["kind"] == kind and m.get("source") == "collector"]
        mine = [m for m in marks if m["kind"] == kind and m.get("source") != "collector"]
        caught = [m for m in found if m.get("status") != "wrong"]
        missed = [m for m in mine if not any(abs(m["t"] - c["t"]) <= MATCH_SECONDS for c in caught)]
        if found or mine:
            out[kind] = {"found": len(found), "ok": sum(m.get("status") == "ok" for m in found),
                         "wrong": sum(m.get("status") == "wrong" for m in found),
                         "unchecked": sum(m.get("status") is None for m in found),
                         "missed": len(missed), "marked": len(mine)}
    return out


def format_report(rep: dict) -> str:
    if not rep:
        return "Zatiaľ žiadne značky."
    lines = []
    for kind, r in rep.items():
        if r["found"]:
            line = (f"{KINDS[kind]}: Collector zapísal {r['found']} – správne {r['ok']}, zle {r['wrong']}, "
                    f"neskontrolované {r['unchecked']}; vynechal {r['missed']}")
        else:
            line = f"{KINDS[kind]}: tvojich značiek {r['marked']} (Collector ich zatiaľ nerozpoznáva)"
        lines.append(line)
    return "\n".join(lines)


def _color(color: str | None) -> str | None:
    if not color:
        return None
    if color in COLORS or re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        return color
    raise ValueError(f"neznáma farba '{color}'")


def cut_clips(video: Path, marks: list[dict], out_dir: Path, *, before: float = 6.0, after: float = 3.0,
              ffmpeg: str = "ffmpeg") -> list[Path]:
    """A short clip (with sound: hits are loud) around every mark, named <time>-<kind>-<colour>.mp4."""
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for m in marks:
        name = f"{format_time(m['t']).replace(':', '-')}-{m['kind']}-{m.get('color') or 'neviem'}-{m['id']}.mp4"
        out = out_dir / name
        if out.exists():
            written.append(out)
            continue
        start = max(0.0, m["t"] - before)
        cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{start:.2f}", "-i", str(video),
               "-t", f"{before + after:.2f}", "-vf", "scale=-2:720", "-c:v", "libx264", "-crf", "26",
               "-preset", "veryfast", "-c:a", "aac", str(out)]
        subprocess.run(cmd, check=True)
        written.append(out)
    return written


def _handler(video: Path, store: LabelStore):
    page = resources.files("nhlcollector").joinpath("static/label.html").read_bytes()
    size = video.stat().st_size
    content_type = VIDEO_TYPES.get(video.suffix.lower(), "application/octet-stream")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _json(self, obj, status: int = 200) -> None:
            body = json.dumps(obj, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _body(self) -> dict:
            length = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(length) or b"{}") if length else {}

        def _video(self) -> None:
            # Range requests: the browser seeks in a 12 GB file without reading all of it.
            start, end = 0, size - 1
            m = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range") or "")
            if m and (m.group(1) or m.group(2)):
                if m.group(1):
                    start = int(m.group(1))
                    end = int(m.group(2)) if m.group(2) else size - 1
                else:
                    start = size - int(m.group(2))
                end = min(end, size - 1)
                if start > end:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.end_headers()
                    return
                self.send_response(206)
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            else:
                self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(end - start + 1))
            self.end_headers()
            with open(video, "rb") as f:
                f.seek(start)
                left = end - start + 1
                try:
                    while left > 0:
                        chunk = f.read(min(1 << 20, left))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        left -= len(chunk)
                except (BrokenPipeError, ConnectionResetError):
                    pass  # the browser jumped elsewhere

        def do_GET(self):
            path = self.path.split("?", 1)[0]
            if path == "/":
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(page)))
                self.end_headers()
                self.wfile.write(page)
            elif path == "/video":
                self._video()
            elif path == "/api/marks":
                self._json({"video": video.name, "kinds": KINDS, "colors": COLORS, "marks": store.marks,
                            "report": report(store.marks)})
            else:
                self._json({"error": "not found"}, 404)

        def do_POST(self):
            origin = self.headers.get("Origin")
            if origin and not re.fullmatch(r"http://(127\.0\.0\.1|localhost):\d+", origin):
                return self._json({"error": "forbidden"}, 403)
            path = self.path.split("?", 1)[0]
            try:
                body = self._body()
                if path == "/api/marks":
                    return self._json(store.add(body["t"], body["kind"], body.get("color"), body.get("note")))
                m = re.fullmatch(r"/api/marks/(\w+)", path)
                if m:
                    if body.get("delete"):
                        return self._json({"ok": store.remove(m.group(1))})
                    return self._json(store.update(m.group(1), **{k: body[k] for k in ("kind", "color", "note", "t", "status")
                                                                  if k in body}))
            except StopIteration:
                return self._json({"error": "značka neexistuje"}, 404)
            except (KeyError, ValueError, TypeError) as exc:
                return self._json({"error": f"zlá požiadavka: {exc}"}, 400)
            self._json({"error": "not found"}, 404)

    return Handler


def start_label_server(video: Path, store: LabelStore, port: int) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer(("127.0.0.1", port), _handler(video, store))
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def run_label(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(prog="nhlcollector label",
                                     description="Označovanie hitov, bitiek a iných momentov na nahrávke.")
    parser.add_argument("video", type=Path)
    parser.add_argument("--config", type=Path, default=Path("config.toml"))
    parser.add_argument("--port", type=int, default=8788)
    parser.add_argument("--cut", action="store_true", help="Vystrihnúť krátky klip okolo každej značky a skončiť.")
    parser.add_argument("--run", type=Path, help="Priečinok behu Collectora (run-…): pridá jeho udalosti na kontrolu.")
    parser.add_argument("--report", action="store_true", help="Vypísať, ako si Collector viedol, a skončiť.")
    args = parser.parse_args(argv)

    if not args.video.is_file():
        sys.exit(f"Súbor {args.video} neexistuje.")
    cfg = load_config(args.config)
    store = LabelStore(cfg.data_dir / "labels" / f"{args.video.stem}.json")
    if args.run:
        events = args.run / "events.jsonl" if args.run.is_dir() else args.run
        if not events.is_file():
            sys.exit(f"V {args.run} nie je events.jsonl (výstup behu Collectora na videu).")
        print(f"Z behu {args.run.name if args.run.is_dir() else args.run}: {store.import_run(events)} nových udalostí na kontrolu.")
    if args.report:
        print(format_report(report(store.marks)))
        return

    if args.cut:
        if not shutil.which("ffmpeg"):
            sys.exit("Na strihanie treba ffmpeg.")
        out = cfg.data_dir / "labels" / args.video.stem
        clips = cut_clips(args.video, store.marks, out)
        print(f"{len(clips)} klipov v {out}")
        return

    server = start_label_server(args.video, store, args.port)
    url = f"http://localhost:{args.port}"
    print(f"Značkovanie: {url}   (značky: {store.path}, zatiaľ {len(store.marks)})")
    print("Klávesy: H hit, F bitka, G gól, P trest, O iné · 1–7 farba poslednej značky · Backspace zmaže poslednú")
    print("Kontrola behu: N ďalšia neskontrolovaná udalosť Collectora · Enter správne · X zle")
    print("Ukončíš Ctrl+C. Klipy na učenie potom: nhlcollector label <video> --cut")
    if args.video.suffix.lower() not in (".mp4", ".m4v", ".mov", ".webm"):
        print(f"Pozor: prehliadač nemusí vedieť prehrať {args.video.suffix}. Ak video nejde, prebaľ ho bez "
              f"prekódovania: ffmpeg -i {args.video.name} -c copy {args.video.stem}.mp4")
    try:
        webbrowser.open(url)
    except Exception:  # noqa: BLE001 - no browser available is fine
        pass
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        print()
    finally:
        server.shutdown()
