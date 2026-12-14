"""
Black box: the last seconds of picture kept in memory (a few frames per second), so that when
something happens (a goal, a penalty, a hit marked on the page) the moments *before* it can be
saved as a clip: who skated with which ring colour, where the puck was.
"""
from __future__ import annotations

import logging
import shutil
import subprocess
import threading
from collections import deque
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)


@dataclass
class _Pending:
    stem: Path
    start: float
    end: float


class FrameBuffer:
    """Frames of the last `seconds` (time, jpeg). `clip()` saves a window around a moment."""

    def __init__(self, seconds: float = 30.0, *, after_max: float = 15.0, ffmpeg: str | None = "ffmpeg"):
        self.seconds = seconds
        self.after_max = after_max
        self.ffmpeg = shutil.which(ffmpeg) if ffmpeg else None
        self._frames: deque[tuple[float, bytes]] = deque()
        self._pending: list[_Pending] = []
        self._lock = threading.Lock()
        self.saved: list[Path] = []  # clips written, newest last

    def add(self, t: float, frame: bytes) -> None:
        with self._lock:
            self._frames.append((t, frame))
            keep = self.seconds + self.after_max
            while self._frames and t - self._frames[0][0] > keep:
                self._frames.popleft()
            due = [p for p in self._pending if t >= p.end]
            self._pending = [p for p in self._pending if t < p.end]
            jobs = [(p.stem, self._window(p)) for p in due]
        for stem, frames in jobs:
            self._write_async(stem, frames)

    def _window(self, p: _Pending) -> list[tuple[float, bytes]]:
        return [(t, f) for t, f in self._frames if p.start <= t <= p.end]

    def clip(self, stem: Path, at: float, *, before: float = 20.0, after: float = 10.0) -> None:
        """Saves the frames from `before` seconds before `at` to `after` seconds after it, once they exist."""
        before = min(before, self.seconds)
        after = min(after, self.after_max)
        with self._lock:
            self._pending.append(_Pending(stem, at - before, at + after))

    def flush(self) -> None:
        """Writes the clips still waiting for their 'after' part with what there is (end of the run)."""
        with self._lock:
            jobs = [(p.stem, self._window(p)) for p in self._pending]
            self._pending = []
        for stem, frames in jobs:
            self._write(stem, frames)

    def __len__(self) -> int:
        return len(self._frames)

    # ─── writing ──────────────────────────────────────────────────────────

    def _write_async(self, stem: Path, frames: list[tuple[float, bytes]]) -> None:
        threading.Thread(target=self._write, args=(stem, frames), daemon=True).start()

    def _write(self, stem: Path, frames: list[tuple[float, bytes]]) -> Path | None:
        if not frames:
            return None
        stem.parent.mkdir(parents=True, exist_ok=True)
        span = frames[-1][0] - frames[0][0]
        fps = max(1.0, round((len(frames) - 1) / span, 2)) if span > 0 else 1.0
        if self.ffmpeg:
            out = stem.with_suffix(".mp4")
            cmd = [self.ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "image2pipe", "-framerate", str(fps),
                   "-c:v", "mjpeg", "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "26", str(out)]
            try:
                subprocess.run(cmd, input=b"".join(f for _, f in frames), check=True, capture_output=True, timeout=120)
                self.saved.append(out)
                return out
            except (OSError, subprocess.SubprocessError) as exc:
                log.warning("clip as video failed (%s), saving frames", exc)
        folder = stem
        folder.mkdir(parents=True, exist_ok=True)
        t0 = frames[0][0]
        for t, f in frames:
            (folder / f"{t - t0:07.2f}.jpg").write_bytes(f)
        self.saved.append(folder)
        return folder
