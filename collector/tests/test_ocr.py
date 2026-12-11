from nhlcollector.gamestate import GameState
from nhlcollector.ocr import (banner_outcome, find_players, parse_clock, parse_period, parse_score)

ROSTER = [
    {"rosterPlayerId": 1, "firstName": "Nathan", "surname": "MacKinnon", "position": "C"},
    {"rosterPlayerId": 2, "firstName": "Cale", "surname": "Makar", "position": "D"},
    {"rosterPlayerId": 3, "firstName": "Mikko", "surname": "Rantanen", "position": "RW"},
    {"rosterPlayerId": 4, "firstName": "Tim", "surname": "Stützle", "position": "C, LW"},
]
USERS = [{"userId": 10, "name": "Michal", "position": "C"}, {"userId": 11, "name": "Peter", "position": "LD"},
         {"userId": 12, "name": "Jano", "position": "RW"}]


def test_parse_clock():
    assert parse_clock("12:34") == "12:34"
    assert parse_clock(" 5.07 ") == "05:07"
    assert parse_clock("1234") == "12:34"
    assert parse_clock("O:45") == "00:45"
    assert parse_clock("25:00") is None
    assert parse_clock("PP") is None


def test_parse_period():
    assert parse_period("1st") == "P1"
    assert parse_period("2ND") == "P2"
    assert parse_period("3rd") == "P3"
    assert parse_period("OT") == "OT"
    assert parse_period("Shootout") == "SO"
    assert parse_period("FINAL/OT") == "FINAL"
    assert parse_period("IND") == "P2" and parse_period("aND") == "P2" and parse_period("D") is None
    assert parse_period("") is None


def test_parse_score():
    assert parse_score("2 1") == (2, 1)
    assert parse_score("3-0") == (3, 0)
    assert parse_score("21") == (2, 1)
    assert parse_score("x") is None


def test_find_players_in_reading_order_with_typos_and_diacritics():
    found = find_players("GOAL! RANTANEN (12) Assists: MAKAR, MACKINNQN", ROSTER)
    assert [p["rosterPlayerId"] for p in found] == [3, 2, 1]
    assert find_players("STUTZLE scores", ROSTER)[0]["rosterPlayerId"] == 4


def test_banner_outcome():
    assert banner_outcome("MacKinnon SCORES!") == "goal"
    assert banner_outcome("SAVE by Oettinger") == "miss"
    assert banner_outcome("Line change") is None


def test_game_state_needs_two_reads_and_never_goes_back():
    g = GameState()
    assert g.feed(period="P1") == []
    assert g.feed(period="P1") == [("period", "P1")]
    g.feed(period="P2"); assert g.period == "P1"   # one read is not enough
    assert g.feed(period="P2") == [("period", "P2")]
    g.feed(period="P1"); g.feed(period="P1")        # replay of an earlier period
    assert g.period == "P2"
    g.feed(period="SO")
    assert g.feed(period="SO") == [("period", "SO")]
    g.feed(period="FINAL")
    assert g.feed(period="FINAL") == [("final", "SO")]


def test_game_state_score_change():
    g = GameState()
    g.feed(score=(0, 0)); g.feed(score=(0, 0))
    g.feed(score=(1, 0))
    assert g.feed(score=(1, 0)) == [("score", ((0, 0), (1, 0)))]


# ─── EA NHL banners and aliases ─────────────────────────────────────────────

from nhlcollector.ocr import match_alias, parse_banner, resolve_aliases  # noqa: E402


def test_parse_banner_ea_goal_and_assists():
    assert parse_banner("PIŤŤŠY\nGOAL[1]") == {"type": "goal", "names": ["PIŤŤŠY"]}
    # as Tesseract actually read it from the screenshot
    assert parse_banner("PITTS]\nGOAL IT]") == {"type": "goal", "names": ["PITTS"]}
    assert parse_banner("WZRD, GOGUEN\nASSISTS") == {"type": "assists", "names": ["WZRD", "GOGUEN"]}
    assert parse_banner("UNASSISTED") == {"type": "assists", "names": [], "unassisted": True}
    # another recording: GOAL[3] read as GOALS), a mark of the scorer's photo after the name
    assert parse_banner("ROY r\nGOALS)") == {"type": "goal", "names": ["ROY"]}


def test_parse_banner_one_line_goal_lists_scorer_first():
    assert parse_banner("GOAL MACKINNON  Assist: MAKAR") == {"type": "goal", "names": ["MACKINNON", "MAKAR"]}
    assert parse_banner("ITC 2 SOG 9 WIZ 3") is None


ALIAS_USERS = [{"userId": 10, "name": "Michal Singer", "position": "C"}, {"userId": 11, "name": "Peter", "position": "LD"}]
ALIAS_ROSTER = [{"rosterPlayerId": 2, "firstName": "Cale", "surname": "Makar", "position": "D"}]


def test_resolve_aliases_and_fuzzy_match():
    entries, warnings = resolve_aliases(
        {"PIŤŤŠY": "Michal", "WZRD": {"user": "Peter", "player": "Makar"}, "X": "Nobody"}, ALIAS_USERS, ALIAS_ROSTER)
    assert warnings == ["Alias 'X': používateľ 'Nobody' nie je v sezóne."]
    assert match_alias("PITTS", entries)["userId"] == 10      # one letter dropped by OCR
    assert match_alias("PITTSY", entries)["userId"] == 10
    wzrd = match_alias("wzrd", entries)
    assert wzrd["userId"] == 11 and wzrd["rosterPlayerId"] == 2
    assert match_alias("WZRO", entries) is None              # short names must match exactly
    assert match_alias("GOGUEN", entries) is None


def test_goal_banner_with_misread_keyword():
    # Read on a full-HD frame of a recording: 'GOAL[1]' came out as 'GQOALI1)'.
    assert parse_banner("PITTSY\nGQOALI1)") == {"type": "goal", "names": ["PITTSY"]}


from nhlcollector.ocr import parse_strip  # noqa: E402


def test_parse_power_play_strip():
    assert parse_strip("POWER PLAY 2:00") == ("pp", 120)
    assert parse_strip("P0WER PLAY 1:58") == ("pp", 118)
    assert parse_strip("POWERPLAY 4:59") == ("pp", 299)
    assert parse_strip("DELAYED PENALTY") == ("delayed", None)
    assert parse_strip("POWER PLAY") == ("pp", None)
    assert parse_strip("2 POUEBPLAY 2:00") == ("pp", 120)   # hazy video
    assert parse_strip("2 POUEBPLAY 200") == ("pp", 120)
    assert parse_strip("~ a .") is None
    assert parse_strip(None) is None


from nhlcollector.ocr import parse_pause  # noqa: E402


def test_parse_pause_header_as_read_from_the_recording():
    assert parse_pause("| PAUSE COL 3 - VAN 1/ 1ST INTERMISSION") == {"teams": ("COL", "VAN"), "score": (3, 1), "period": "P1", "intermission": True, "clock": None}
    assert parse_pause("| PAUSE COL 3~- VAN 2/ 17:25 / 2ND PERIOD") == {"teams": ("COL", "VAN"), "score": (3, 2), "period": "P2", "intermission": False, "clock": "17:25"}
    assert parse_pause("| PAUSE COL 5~- VAN 4/ 2NO INTERMISSION")["period"] == "P2"
    assert parse_pause("| PAUSE ANA O-COL1/ 2ND INTERMISSION")["score"] == (0, 1)
    assert parse_pause("| PAUSE NY! 0 -COL1/ 1ST INTERMISSION")["teams"] == ("NYI", "COL")
    assert parse_pause("| PAUSE NYI0-COL3/ 12:06 / 3RD PERIOD")["score"] == (0, 3)
    assert parse_pause("| PAUSE COLO - NSH 0 / 20:00 / IST PERIOD") == {"teams": ("COL", "NSH"), "score": (0, 0), "period": "P1", "intermission": False, "clock": "20:00"}
    assert parse_pause("| PAUSE NYR 5 -COL1/ 00:00 / 3RD PERIOD")["score"] == (5, 1)
    assert parse_pause("| PAUSE COLO - NSH / 20:00 / 1ST PERIOD") is None  # a score missing
    assert parse_pause("T PAUSE COL 3- VAN1/ 18ST INTERMISSION")["period"] == "P1"
    assert parse_pause("| PAUSE ACTION TRACKER") is None
    assert parse_pause("| PAUSE SELECT SIDES") is None


def test_parse_end_of_game_header():
    assert parse_pause("| END OF GAME NYI 0 - COL 5") == {"teams": ("NYI", "COL"), "score": (0, 5), "period": "FINAL", "intermission": True, "clock": None}
    assert parse_pause("AME NYI0-COLS")["score"] == (0, 5)  # cut at the start, 5 read as S
    assert parse_pause("J ENO OF GAME COL 8- VANS")["score"] == (8, 5)
    assert parse_pause("J END OF GAME NYR5~-COL1")["teams"] == ("NYR", "COL")
    assert parse_pause("| END OF GAME ANA O-COL4")["score"] == (0, 4)


def test_parse_clock_last_minute_with_tenths():
    # In the last minute EA NHL shows seconds and tenths: '33.2', read as ':293' or '21.4'.
    assert parse_clock("33.2") == "00:33"
    assert parse_clock("21.4\n") == "00:21"
    assert parse_clock(":29.3") == "00:29"
    assert parse_clock("0.4") == "00:00"
    assert parse_clock("91.2") is None  # no minute has 91 seconds
    assert parse_clock("12:34") == "12:34"
    assert parse_clock("1234") == "12:34"


def test_find_players_with_a_name_cut_at_the_end_of_the_banner():
    roster = [{"rosterPlayerId": 7, "firstName": "Artturi", "surname": "Lehkonen"},
              {"rosterPlayerId": 74, "firstName": "Nick", "surname": "Blankenburg"},
              {"rosterPlayerId": 3, "firstName": "Nathan", "surname": "MacKinnon"},
              {"rosterPlayerId": 73, "firstName": "Nazem", "surname": "Kadri"}]
    assert [p["rosterPlayerId"] for p in find_players("MACKINNON, LEHKONE", roster)] == [3, 7]
    assert [p["rosterPlayerId"] for p in find_players("NELSON, BLANKENBUF", roster)] == [74]
    assert find_players("BURNS, KAD", roster) == []  # three letters are too few to tell


from nhlcollector.ocr import parse_panel  # noqa: E402


def test_parse_line_panel_as_read_from_the_recording():
    assert parse_panel("COL\n\nLW B.NELSON\n\nC  N.KADRI b\nRW V.NICHUSHKIN. ~\nWO? Ey") == \
        {"LW": ("B", "NELSON"), "C": ("N", "KADRI"), "RW": ("V", "NICHUSHKIN")}
    assert parse_panel("che\nLW 8. NELSON\n\nC WN.KADRI\n\nRW V. NICHUSHKIN\n\nWw") == \
        {"LW": ("B", "NELSON"), "C": ("N", "KADRI"), "RW": ("V", "NICHUSHKIN")}
    assert parse_panel("COL\nLD S. GIRARD\nRD C. MAKAR\nDEF 1") == {"LD": ("S", "GIRARD"), "RD": ("C", "MAKAR")}
    # a penalty-kill unit with two forwards: no complete line
    assert parse_panel("COL\nLW L. O'CONNOR\nC J. DRURY\nPKF 1") == {"LW": ("L", "O'CONNOR"), "C": ("J", "DRURY")}
    assert parse_panel("STAGGERED ~\n080 an ad\nDEFENSIVE PRESSURE") == {}


import threading  # noqa: E402
import time  # noqa: E402

from nhlcollector.ocr import ParallelReader  # noqa: E402


class SlowReader:
    available = True
    error = None

    def __init__(self):
        self.threads = set()

    def read(self, image, region, mode):
        self.threads.add(threading.get_ident())
        time.sleep(0.05)
        return f"{region.name}:{mode}"


def test_parallel_reader_reads_prefetched_regions_at_once_with_the_same_results():
    from PIL import Image

    from nhlcollector.vision import Region
    slow = SlowReader()
    r = ParallelReader(slow, threads=4)
    img = Image.new("RGB", (64, 64))
    regions = [Region(n, "", 0.1 * i, 0.1, 0.1, 0.1) for i, n in enumerate(("period", "clock", "score", "teams"))]
    start = time.monotonic()
    r.prefetch(img, [(g, "line") for g in regions])
    results = [r.read(img, g, "line") for g in regions]
    assert results == ["period:line", "clock:line", "score:line", "teams:line"]
    assert time.monotonic() - start < 0.15  # four 50 ms reads at once, not 200 ms
    assert len(slow.threads) > 1
    # not prefetched, or another frame: read right away
    assert r.read(Image.new("RGB", (64, 64)), regions[0], "line") == "period:line"
    r.close()


def test_parse_five_on_three_strip():
    assert parse_strip("5ON3 1:02") == ("pp2", 62)
    assert parse_strip("5 ON 3 1:45") == ("pp2", 105)


def test_goal_banner_with_goal_misread_as_qoal():
    assert parse_banner("NECAS\nQOALItH") == {"type": "goal", "names": ["NECAS"]}


def test_parse_panel_without_position_labels_uses_the_order():
    # the home panel bottom right: names right-aligned, the faint LW/C/RW not read
    assert parse_panel("COL\n'  &. COLTON\n6. LANDESKOG\nN. ROY\nFWO 3") == \
        {"LW": ("", "COLTON"), "C": ("G", "LANDESKOG"), "RW": ("N", "ROY")}
    assert parse_panel("col\n'  &. COLTON\n&. LANDESKOG") == {}  # two of three: which one is missing?
    # two reads of the same panel (two ways of cleaning it), separated by '#'
    assert parse_panel("nv\nLW P. ENGVALL\nRW A. DOGLAIR\n#\nLW P. ENGVALL\nC  €.CIZIKAS\nRW A. DUCLAIR") == \
        {"LW": ("P", "ENGVALL"), "C": ("C", "CIZIKAS"), "RW": ("A", "DOGLAIR")}
