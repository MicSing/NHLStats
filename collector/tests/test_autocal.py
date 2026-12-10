"""
Automatic calibration on screenshots of another recording, where the scoreboard sits a few pixels
higher and more to the left than in the frame the default regions were measured on.
"""
from pathlib import Path

import pytest
from PIL import Image

from nhlcollector.autocal import _shifted, calibrate
from nhlcollector.ocr import TesseractReader, parse_banner, parse_clock, parse_score
from nhlcollector.rings import NAMED_HUES, find_rings
from nhlcollector.vision import DEFAULT_REGIONS, FrameWatcher, QuestionQueue, RegionStore

FIXTURES = Path(__file__).parent / "fixtures"
DEFAULTS = {r.name: r for r in DEFAULT_REGIONS}


def frame(name):
    return Image.open(FIXTURES / name).convert("RGB").resize((1920, 1080))


class ShiftedReader:
    """Reads the scoreboard only when the region is moved 8 px left and 4 px up (like that recording)."""
    available = True

    def read(self, image, region, mode):
        d = DEFAULTS[region.name]
        right = abs(region.x - (d.x - 8 / 1920)) < 3 / 1920 and abs(region.y - (d.y - 4 / 1080)) < 3 / 1080
        return {"clock": "6:40", "score": "0 1"}.get(region.name) if right else None


def test_calibration_finds_the_shift_where_clock_and_score_read():
    regions, shift = calibrate(Image.new("RGB", (1920, 1080)), ShiftedReader())
    assert shift == (-8, -4)
    assert regions["banner"].x == pytest.approx(DEFAULTS["banner"].x - 8 / 1920)


def test_watcher_calibrates_itself_after_bad_reads(tmp_path):
    w = FrameWatcher(lambda: None, RegionStore(tmp_path / "r.json"), QuestionQueue(), reader=ShiftedReader())
    notes = []
    w.on_note = notes.append
    img = Image.new("RGB", (1920, 1080))
    for _ in range(w.autocal_after):
        w._check_calibration(img, False)
    assert w.regions.get("clock").x == pytest.approx(DEFAULTS["clock"].x - 8 / 1920)
    assert notes and "-8, -4" in notes[0]
    assert RegionStore(tmp_path / "r.json").get("score").y == pytest.approx(DEFAULTS["score"].y - 4 / 1080)  # saved


reader = TesseractReader()
real = pytest.mark.skipif(not reader.available, reason="Tesseract nie je nainštalovaný")


@real
def test_real_screenshot_scoreboard_after_calibration():
    img = frame("ea2_scoreboard.webp")
    assert parse_score(reader.read(img, DEFAULTS["score"], "score")) is None  # the default cuts the top digit
    regions, (dx, dy) = calibrate(img, reader)
    assert -12 <= dx <= -4 and -8 <= dy <= 0
    assert parse_score(reader.read(img, regions["score"], "score")) == (0, 1)
    assert parse_clock(reader.read(img, regions["clock"], "clock")) == "06:40"


@real
def test_real_goal_banner_with_the_scorers_photo():
    regions = {n: _shifted(r, -8 / 1920, -4 / 1080) for n, r in DEFAULTS.items()}
    banner = parse_banner(reader.read(frame("ea2_goal_banner.webp"), regions["banner"], "banner"))
    assert banner["type"] == "goal" and banner["names"][0].startswith("ROY")
    banner = parse_banner(reader.read(frame("ea2_assists_banner.webp"), regions["banner"], "banner"))
    assert banner["type"] == "assists" and banner["names"][0] == "LANDESKOG"


def test_real_rings_on_the_ice_not_in_the_crowd():
    spots = find_rings(frame("ea2_scoreboard.webp"), NAMED_HUES)
    # Makar green, Toews cyan: under the skaters, not in the stands. (Landeskog's yellow ring reads as
    # yellow or orange in this washed-out picture: users should not get both colours.)
    for color, (x, y) in {"green": (0.32, 0.75), "cyan": (0.67, 0.73)}.items():
        box = spots[color]
        assert abs(box[0] + box[2] / 2 - x) < 0.04 and abs(box[1] - y) < 0.04
    for box in spots.values():
        assert 0.15 < box[1] < 0.9  # nothing from the crowd at the top


@real
def test_real_team_abbreviations_on_coloured_rows():
    # White letters on orange (ANA) and burgundy (COL), washed out: read from the darkest channel.
    for name in ("ea2_rings.webp", "ea2_scoreboard.webp"):
        img = frame(name)
        regions, _ = calibrate(img, reader)
        assert reader.read(img, regions["teams"], "teams") == "ANA COL"


class TeamsCutReader:
    """Clock and score read 8 or 4 px to the left too, but only the true spot reads the team rows whole."""
    available = True

    def read(self, image, region, mode):
        d = DEFAULTS[region.name]
        dx, dy = round((region.x - d.x) * 1920), round((region.y - d.y) * 1080)
        if dy != 4 or dx not in (-8, -4, 0):
            return None
        if region.name == "teams":
            return "COL VAN" if dx == 0 else "CO VA"
        return {"clock": "13:20", "score": "1 1"}.get(region.name)


def test_calibration_prefers_the_shift_where_the_team_rows_read_whole():
    _, shift = calibrate(Image.new("RGB", (1920, 1080)), TeamsCutReader())
    assert shift == (0, 4)
