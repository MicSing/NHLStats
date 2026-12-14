from nhlcollector.matchcheck import MatchVerifier, compare, parse_teams

MATCH = {"id": 7, "matchNumber": 12, "homeTeamShortName": "ITC", "awayTeamShortName": "WIZ"}


def test_parse_teams():
    assert parse_teams("ITC WIZ") == ("ITC", "WIZ")
    assert parse_teams(" itc  wiz ") == ("ITC", "WIZ")
    assert parse_teams("ITC") is None
    assert parse_teams(None) is None


def test_compare_home_first():
    assert compare(("ITC", "WIZ"), MATCH, home_first=True) == "ok"
    assert compare(("WIZ", "ITC"), MATCH, home_first=False) == "ok"
    assert compare(("WIZ", "ITC"), MATCH, home_first=True) == "swapped"
    assert compare(("TOR", "MTL"), MATCH, home_first=True) == "mismatch"


def test_compare_tolerates_one_dropped_letter():
    assert compare(("IT", "WIZ"), MATCH, home_first=True) == "ok"
    assert compare(("ITS", "WlZ".upper()), MATCH, home_first=True) == "ok"
    assert compare(("IT", "MTL"), MATCH, home_first=True) == "mismatch"


def test_compare_uses_team_aliases():
    # The game shows its own abbreviation for a team stored under another short name in NHLStats.
    match = {**MATCH, "homeTeamShortName": "COL"}
    assert compare(("ITC", "WIZ"), match, home_first=True) == "mismatch"
    assert compare(("ITC", "WIZ"), match, home_first=True, aliases={"itc": "col"}) == "ok"


def test_unreadable_two_letter_reads_are_not_a_mismatch():
    # 'GO' / 'AL' from a goal banner covering the rows: not a real reading of two other teams.
    assert compare(("GO", "AL"), MATCH, home_first=True) is None


def test_verifier_needs_repeated_equal_verdicts():
    v = MatchVerifier(MATCH, home_first=True, need=3)
    assert v.feed(("ITC", "WIZ")) is None
    assert v.feed(("TOR", "MTL")) is None  # a different verdict restarts the count
    assert v.feed(("ITC", "WIZ")) is None
    assert v.feed(("IT", "WIZ")) is None
    assert v.feed(None) is None  # nothing read: keeps the count
    assert v.feed(("ITC", "WIZ")) == "ok"


def test_verifier_reports_a_mismatch_once_per_screen_pair():
    v = MatchVerifier(MATCH, home_first=True, need=2)
    assert v.feed(("TOR", "MTL")) is None
    assert v.feed(("TOR", "MTL")) == "mismatch"
    assert v.seen == ("TOR", "MTL")
    assert v.feed(("TOR", "MTL")) is None  # already reported
    assert v.feed(("TOR", "MTL")) is None
