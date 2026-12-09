"""
Marking hits, fights and other moments on a recording, to teach and check the detectors:

  nhlcollector label zapasy.mp4          page with the video, keys mark the current moment
  nhlcollector label zapasy.mp4 --cut    cuts a short clip around every mark (the training set)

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


class LabelStore:
    """Marks of one video: [{id, t, kind, color, note}], sorted by time, saved on every change."""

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
            self._save()
            return mark

    def remove(self, mark_id: str) -> bool:
        with self._lock:
            before = len(self.marks)
            self.marks = [m for m in self.marks if m["id"] != mark_id]
            if len(self.marks) != before:
                self._save()
            return len(self.marks) != before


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
                self._json({"video": video.name, "kinds": KINDS, "colors": COLORS, "marks": store.marks})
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
                    return self._json(store.update(m.group(1), **{k: body[k] for k in ("kind", "color", "note", "t")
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
    args = parser.parse_args(argv)

    if not args.video.is_file():
        sys.exit(f"Súbor {args.video} neexistuje.")
    cfg = load_config(args.config)
    store = LabelStore(cfg.data_dir / "labels" / f"{args.video.stem}.json")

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
