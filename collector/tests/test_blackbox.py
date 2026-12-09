import io
import shutil
import time

import pytest
from PIL import Image

from nhlcollector.blackbox import FrameBuffer


def jpeg(shade):
    buf = io.BytesIO()
    Image.new("RGB", (64, 36), (shade, shade, shade)).save(buf, "JPEG")
    return buf.getvalue()


def test_keeps_only_the_last_seconds():
    b = FrameBuffer(seconds=2, after_max=1, ffmpeg=None)
    for i in range(20):
        b.add(i * 0.5, jpeg(i))
    assert len(b) == 7  # 3 s window (2 before + 1 after) at 2 fps, both ends included


def test_clip_waits_for_the_after_part_and_saves_the_window(tmp_path):
    b = FrameBuffer(seconds=10, after_max=5, ffmpeg=None)
    for i in range(10):
        b.add(float(i), jpeg(i))
    b.clip(tmp_path / "goal", at=9.0, before=3, after=2)
    b.add(10.0, jpeg(10))
    assert not (tmp_path / "goal").exists()  # 11 s not reached yet
    b.add(11.0, jpeg(11))
    b.flush()  # make the background write finish deterministically: nothing pending is left
    for _ in range(50):
        if b.saved:
            break
        time.sleep(0.02)
    folder = b.saved[0]
    assert sorted(p.name for p in folder.iterdir()) == [f"{s:07.2f}.jpg" for s in (0, 1, 2, 3, 4, 5)]


def test_flush_writes_clips_still_waiting(tmp_path):
    b = FrameBuffer(seconds=10, ffmpeg=None)
    b.add(0.0, jpeg(0))
    b.add(1.0, jpeg(1))
    b.clip(tmp_path / "end", at=1.0, before=5, after=10)
    b.flush()
    assert len(list((tmp_path / "end").iterdir())) == 2


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg nie je nainštalovaný")
def test_clip_as_mp4(tmp_path):
    b = FrameBuffer(seconds=10)
    for i in range(6):
        b.add(i * 0.2, jpeg(40 * i))
    b.clip(tmp_path / "hit", at=0.6, before=1, after=0.2)
    b.flush()
    assert (tmp_path / "hit.mp4").stat().st_size > 0
