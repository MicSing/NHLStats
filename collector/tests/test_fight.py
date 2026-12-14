from nhlcollector.fight import FightTracker, fight_outcome, parse_fight_names, ring_center


def test_parse_fight_names():
    assert parse_fight_names("MAKAR\nvs\nTKACHUK") == ["MAKAR", "TKACHUK"]
    assert parse_fight_names("Drop the gloves  #8 Makar") == ["MAKAR"]
    assert parse_fight_names("") == []


def test_ring_center_is_on_top_of_the_tag():
    assert ring_center((0.20, 0.30, 0.15, 0.04)) == (0.20 + 0.15 * 0.46, 0.30)


def fight(after):
    """Ring at the fight spot for 6 s (0.2 s frames, a little jitter), then `after` positions."""
    s = [(i * 0.2, 0.5 + (i % 2) * 0.003, 0.6) for i in range(30)]
    return s + [(6.0 + i * 0.2, x, y) for i, (x, y) in enumerate(after, 1)]


def test_winner_leaves_for_the_penalty_box():
    away = [(0.5 + 0.03 * i, 0.6 - 0.01 * i) for i in range(1, 16)]
    assert fight_outcome(fight(away)) == "Won"


def test_loser_stays_on_the_ice():
    assert fight_outcome(fight([(0.502, 0.605)] * 16), end=9.4) == "Lost"


def test_camera_cut_right_after_the_fight_is_unknown():
    assert fight_outcome(fight([]), end=20) is None  # ring gone long before the end
    assert fight_outcome([(0, 0.5, 0.5)]) is None


def test_tracker_needs_names_twice_and_picks_the_most_seen_ring():
    tr = FightTracker(window=8.5)
    assert not tr.announce(["MAKAR", "TKACHUK"], 100)
    assert tr.announce(["MAKAR", "TKACHUK"], 101)
    assert not tr.announce(["MAKAR", "TKACHUK"], 102)  # already tracking this one
    for i, (t, x, y) in enumerate(fight([(0.502, 0.605)] * 16)):
        tr.add_rings(101 + t, {11: (x, y)} if i % 5 else {11: (x, y), 10: (0.1, 0.2)})
    assert not tr.due(105) and tr.due(110)
    result = tr.decide()
    assert result["userId"] == 11 and result["outcome"] == "Lost" and result["names"] == ["MAKAR", "TKACHUK"]
    assert tr.current is None


def test_no_ring_seen_means_no_user():
    tr = FightTracker()
    tr.announce(["X"], 0) or tr.announce(["MAKAR"], 1) or tr.announce(["MAKAR"], 2)
    assert tr.decide()["userId"] is None


def test_same_names_right_after_a_decided_fight_do_not_start_another():
    t = FightTracker(window=10)
    t.announce(["MAKAR", "SMITH"], 0)
    t.announce(["MAKAR", "SMITH"], 1)
    t.decide()
    assert not t.announce(["MAKAR", "SMITH"], 20) and not t.announce(["MAKAR", "SMITH"], 21)
    t.announce(["MAKAR", "SMITH"], 200)
    assert t.announce(["MAKAR", "SMITH"], 201)


def test_line_change_panel_in_the_corner_is_not_a_fight():
    assert parse_fight_names("ANA\nLW C. GAUTHIER\nC L. CARLSSON\nRW T. TERRY\nFWD 1") == []
    assert parse_fight_names("COL\nR. COLTON\nG. LANDESKOG\nN. ROY\nFWD 3") == []
    assert parse_fight_names("COLTON GAUTHIER CARLSSON") == []
    # penalty-kill panel with two forwards, as read from the 2026-12-08 recording
    assert parse_fight_names("COL\nLW L. O'CONNOR\nC J. DRURY\nPKF 1") == []
    assert parse_fight_names("OL |\n'Y 2. OCONNGR\n\nJ. DRURY .\nSe") == []
    assert parse_fight_names("COL\nLD S. GIRARD\nRD C. MAKAR\nPPD 1") == []
