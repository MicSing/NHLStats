import shutil
import subprocess

import pytest

from nhlcollector.video import VideoBridge, VideoSource, format_time, parse_time, split_jpegs


def test_parse_and_format_time():
    assert parse_time("1:02:03") == 3723
    assert parse_time("12:30") == 750
    assert parse_time("90") == 90
    assert parse_time(None) == 0
    assert format_time(3723.4) == "1:02:03"


def test_split_jpegs_keeps_the_unfinished_rest():
    buf = bytearray(b"junk\xff\xd8AAA\xff\xd9\xff\xd8BB")
    assert split_jpegs(buf) == [b"\xff\xd8AAA\xff\xd9"]
    assert bytes(buf) == b"\xff\xd8BB"
    buf.extend(b"B\xff\xd9")
    assert split_jpegs(buf) == [b"\xff\xd8BBB\xff\xd9"]


def test_missing_file_is_reported(tmp_path):
    src = VideoSource(tmp_path / "nope.mp4")
    assert not src.open() and "neexistuje" in src.error


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg nie je nainštalovaný")
def test_frames_follow_video_time(tmp_path):
    video = tmp_path / "clip.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=duration=6:size=320x180:rate=25",
                    "-pix_fmt", "yuv420p", str(video)], check=True)
    src = VideoSource(video, step=2, start=1, width=160, height=90)
    bridge = VideoBridge(src, tmp_path / "media")
    assert bridge.connect(), src.error
    assert src.duration == pytest.approx(6, abs=0.2)

    frames, positions = [], []
    while (f := bridge.grab_frame()) is not None:
        frames.append(f)
        positions.append(src.position)
    assert positions == [1, 3, 5][:len(positions)] and len(frames) >= 2
    assert all(f.startswith(b"\xff\xd8") for f in frames)
    assert src.finished and not bridge.connected
    t0 = src.now()
    assert t0 - src._wall_base == positions[-1]  # the clock is video time
