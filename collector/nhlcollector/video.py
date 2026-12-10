"""
A recorded match as the picture source, instead of OBS: ffmpeg decodes the file and hands over one
JPEG per `step` seconds of video. The watcher's clock follows the video, so the detectors behave as
in a live game whatever the playback speed.
"""
from __future__ import annotations

import json
import logging
import queue
import shutil
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path

log = logging.getLogger(__name__)

_SOI, _EOI = b"\xff\xd8", b"\xff\xd9"


def parse_time(text: str | float | int | None) -> float:
    """'1:02:03', '62:03', '3723' or 3723 → seconds."""
    if text is None or text == "":
        return 0.0
    if isinstance(text, (int, float)):
        return float(text)
    seconds = 0.0
    for part in str(text).strip().split(":"):
        seconds = seconds * 60 + float(part)
    return seconds


def format_time(seconds: float | None) -> str:
    if seconds is None:
        return "–"
    s = int(seconds)
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}"


def split_jpegs(buffer: bytearray) -> list[bytes]:
    """Cuts complete JPEGs off the front of an ffmpeg mjpeg stream; leaves the unfinished rest in `buffer`."""
    frames = []
    while True:
        start = buffer.find(_SOI)
        if start < 0:
            buffer.clear()
            return frames
        end = buffer.find(_EOI, start + 2)
        if end < 0:
            del buffer[:start]
            return frames
        frames.append(bytes(buffer[start:end + 2]))
        del buffer[:end + 2]


class VideoSource:
    """Frames of a video file, `step` seconds of video apart, starting at `start` seconds."""

    def __init__(self, path: Path, *, step: float = 1.0, start: float = 0.0, width: int = 1920, height: int = 1080,
                 ffmpeg: str = "ffmpeg"):
        self.path = Path(path)
        self.step = step
        self.start = start
        self.width, self.height = width, height
        self.ffmpeg = ffmpeg
        self.position: float | None = None  # video seconds of the last frame handed out
        self.duration: float | None = None
        self.finished = False
        self.error: str | None = None
        self._frames: queue.Queue[tuple[int, bytes | None]] = queue.Queue(maxsize=4)  # small: ffmpeg waits for us
        self._proc: subprocess.Popen | None = None
        self._index = 0
        self._wall_base = time.time() - start
        self._gen = 0  # ffmpeg run: frames of an earlier run (before a seek) are dropped
        self._lock = threading.Lock()
        self._running = threading.Event()  # cleared = paused
        self._running.set()
        self.on_seek = None  # called after a jump in the video (the watcher forgets the game state)

    def open(self) -> bool:
        if not self.path.is_file():
            self.error = f"súbor {self.path} neexistuje"
            return False
        if shutil.which(self.ffmpeg) is None:
            self.error = "ffmpeg nie je nainštalovaný (brew install ffmpeg, apt install ffmpeg, ffmpeg.org)"
            return False
        self.duration = probe_duration(self.path, self.ffmpeg)
        return self._spawn()

    def _spawn(self) -> bool:
        cmd = [self.ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin",
               "-ss", f"{self.start:.3f}", "-i", str(self.path),
               "-vf", f"fps=1/{self.step},scale={self.width}:{self.height}",
               "-f", "image2pipe", "-c:v", "mjpeg", "-q:v", "3", "-"]
        try:
            self._proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        except OSError as exc:
            self.error = str(exc)
            return False
        threading.Thread(target=self._pump, args=(self._proc, self._gen), daemon=True).start()
        return True

    def _pump(self, proc: subprocess.Popen, gen: int) -> None:
        buffer = bytearray()
        assert proc.stdout
        while True:
            chunk = proc.stdout.read(1 << 16)
            if not chunk:
                break
            buffer.extend(chunk)
            for jpeg in split_jpegs(buffer):
                if gen != self._gen:
                    return  # a seek started a new run
                self._frames.put((gen, jpeg))
        proc.wait()
        if gen != self._gen:
            return
        if proc.returncode not in (0, None):
            err = (proc.stderr.read() if proc.stderr else b"").decode(errors="replace").strip()
            self.error = err.splitlines()[-1] if err else f"ffmpeg skončil s kódom {proc.returncode}"
        self._frames.put((gen, None))

    # ─── controls (the local page: pause, jump) ───────────────────────────

    @property
    def paused(self) -> bool:
        return not self._running.is_set()

    def pause(self) -> None:
        self._running.clear()

    def play(self) -> None:
        self._running.set()

    def seek(self, seconds: float) -> None:
        """Jumps to `seconds` of the video. The watcher's clock keeps going forward (timers stay sane)."""
        seconds = max(0.0, min(seconds, (self.duration or seconds + 1) - 0.5))
        with self._lock:
            clock = self.now()
            self._gen += 1
            if self._proc and self._proc.poll() is None:
                self._proc.kill()
            while True:  # drop frames of the old run
                try:
                    self._frames.get_nowait()
                except queue.Empty:
                    break
            self.start, self._index, self.position, self.finished = seconds, 0, None, False
            self._wall_base = clock - seconds
            self._spawn()
        if self.on_seek:
            self.on_seek()

    def grab(self) -> bytes | None:
        """The next frame, or None at the end of the video (then `finished` is True)."""
        while True:
            self._running.wait()
            if self.finished or self._proc is None:
                return None
            try:
                gen, frame = self._frames.get(timeout=0.5)
            except queue.Empty:
                continue
            with self._lock:
                if gen != self._gen:
                    continue  # from before a seek
                if frame is None:
                    self.finished = True
                    return None
                self.position = self.start + self._index * self.step
                self._index += 1
                return frame

    def now(self) -> float:
        """The clock for the watcher: wall time when the run started, advanced by the video played."""
        return self._wall_base + (self.position if self.position is not None else self.start)

    def close(self) -> None:
        if self._proc and self._proc.poll() is None:
            self._proc.kill()


def probe_duration(path: Path, ffmpeg: str = "ffmpeg") -> float | None:
    ffprobe = shutil.which("ffprobe") or shutil.which(str(Path(ffmpeg).with_name("ffprobe")))
    if not ffprobe:
        return None
    try:
        out = subprocess.run([ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
                             capture_output=True, text=True, timeout=30).stdout
        return float(json.loads(out)["format"]["duration"])
    except (OSError, ValueError, KeyError, subprocess.TimeoutExpired):
        return None


class VideoBridge:
    """Stands in for ObsBridge when replaying a file: frames from the video, screenshots of the current frame."""

    def __init__(self, source: VideoSource, media_dir: Path):
        self.source = source
        self.media_dir = media_dir
        self.error: str | None = None
        self._latest: bytes | None = None

    def connect(self) -> bool:
        ok = self.source.open()
        self.error = self.source.error
        return ok

    @property
    def connected(self) -> bool:
        return self.source._proc is not None and not self.source.finished

    def grab_frame(self) -> bytes | None:
        self._latest = self.source.grab()
        return self._latest

    def capture(self, label: str) -> str | None:
        """Saves the current frame for an event; returns the file name."""
        if not self._latest:
            return None
        try:
            self.media_dir.mkdir(parents=True, exist_ok=True)
            pos = format_time(self.source.position).replace(":", "-")
            name = f"{datetime.now():%Y%m%d}-video-{pos}-{label}.jpg"
            (self.media_dir / name).write_bytes(self._latest)
            return name
        except OSError as exc:
            log.warning("frame not saved: %s", exc)
            return None
