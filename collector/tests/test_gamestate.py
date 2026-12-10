"""
GameState on readings as they come from a real recording (EA NHL, 2026-12-08): the period label is tiny
and misreads now and then ('28T' for 1ST), pause screens put other numbers where the score is, and the
game clock runs about five times faster than the video.
"""
from nhlcollector.gamestate import GameState


def feed_all(g, rows):
    out = []
    for row in rows:
        out += g.feed(*row)
    return out


def test_misread_period_mid_period_is_ignored():
    g = GameState()
    feed_all(g, [("P1", "11:40", (1, 1)), ("P1", "11:35", (1, 1))])
    # '28T' read twice in a row while the clock keeps running in the 1st period
    changes = feed_all(g, [("P2", "11:30", (1, 1)), ("P2", "11:25", (1, 1)), ("P1", "11:20", (1, 1))])
    assert g.period == "P1"
    assert changes == []


def test_next_period_counts_after_the_clock_ran_out():
    g = GameState()
    feed_all(g, [("P1", "00:40", (1, 1)), ("P1", "00:35", (1, 1)), (None, "00:00", (1, 1)), (None, "00:00", (1, 1))])
    changes = feed_all(g, [("P2", "20:00", (1, 1)), ("P2", "20:00", (1, 1))])
    assert changes == [("period", "P2")]


def test_new_period_from_the_clock_reset_when_the_label_does_not_read():
    g = GameState()
    feed_all(g, [("P1", "05:00", (0, 0)), ("P1", "04:55", (0, 0))])
    feed_all(g, [(None, "00:20", (0, 0)), (None, "00:05", (0, 0))])
    changes = feed_all(g, [(None, "20:00", (0, 0)), (None, "19:55", (0, 0))])
    assert changes == [("period", "P2")]
    assert g.period == "P2"


def test_periods_move_one_step_at_a_time():
    g = GameState()
    feed_all(g, [("P1", "00:30", (0, 0)), ("P1", "00:10", (0, 0))])
    changes = feed_all(g, [("P3", "20:00", (0, 0)), ("P3", "20:00", (0, 0))])
    assert g.period == "P2"  # P3 misread at the start of the 2nd: the reset still counts as the next period
    assert changes == [("period", "P2")]


def test_overtime_only_when_tied():
    g = GameState()
    feed_all(g, [("P3", "00:30", (2, 1)), ("P3", "00:10", (2, 1)), (None, "00:00", (2, 1)), (None, "00:00", (2, 1))])
    assert feed_all(g, [(None, "05:00", (2, 1)), (None, "05:00", (2, 1))]) == []
    g = GameState()
    feed_all(g, [("P3", "00:30", (2, 2)), ("P3", "00:10", (2, 2)), (None, "00:00", (2, 2)), (None, "00:00", (2, 2))])
    assert feed_all(g, [(None, "05:00", (2, 2)), (None, "04:58", (2, 2))]) == [("period", "OT")]


def test_final_needs_the_end_of_the_period():
    g = GameState()
    feed_all(g, [("P2", "10:00", (1, 0)), ("P2", "09:55", (1, 0))])
    assert feed_all(g, [("FINAL", None, None), ("FINAL", None, None), ("FINAL", None, None)]) == []
    feed_all(g, [("P3", "00:20", (1, 0))])
    g2 = GameState()
    feed_all(g2, [("P3", "00:20", (1, 0)), ("P3", "00:05", (1, 0))])
    assert feed_all(g2, [("FINAL", None, None), ("FINAL", None, None)]) == [("final", "P3")]


def test_overtime_goal_ends_the_game_without_the_clock_running_out():
    g = GameState()
    feed_all(g, [("OT", "04:00", (2, 2)), ("OT", "03:55", (2, 2)), ("OT", "03:10", (2, 3)), ("OT", "03:10", (2, 3))])
    assert feed_all(g, [("FINAL", None, None), ("FINAL", None, None)]) == [("final", "OT")]


def test_a_goal_is_one_side_plus_one():
    g = GameState()
    feed_all(g, [("P1", "10:00", (3, 1)), ("P1", "09:55", (3, 1))])
    assert feed_all(g, [("P1", "09:50", (4, 1)), ("P1", "09:45", (4, 1))]) == [("score", ((3, 1), (4, 1)))]


def test_a_pause_screen_number_is_not_a_goal():
    g = GameState()
    feed_all(g, [("P2", "02:10", (3, 1)), ("P2", "02:10", (3, 1))])
    # the pause menu's stats sit where the score is: 7 7 for a few seconds
    changes = feed_all(g, [("P2", "02:10", (7, 7))] * 4 + [("P2", "02:10", (3, 1))] * 2)
    assert changes == []
    assert g.score == (3, 1)


def test_a_jump_that_stays_is_taken_without_goals():
    g = GameState()
    feed_all(g, [("P2", "10:00", (1, 0)), ("P2", "09:55", (1, 0))])
    changes = feed_all(g, [("P2", "09:00", (3, 0))] * 8)
    assert g.score == (3, 0)
    assert [c[0] for c in changes] == ["resync"]


def test_first_score_of_a_match_is_the_baseline():
    g = GameState()
    assert feed_all(g, [("P2", "13:20", (1, 1)), ("P2", "13:15", (1, 1))]) == [("period", "P2")]
    assert g.score == (1, 1)


def test_a_goal_before_the_match_was_recognised_is_still_a_goal():
    g = GameState()
    changes = feed_all(g, [("P1", "17:19", (1, 0)), ("P1", "17:14", (1, 0))])
    assert changes == [("period", "P1"), ("score", ((0, 0), (1, 0)))]
    g = GameState()
    changes = feed_all(g, [("P1", "13:20", (1, 1)), ("P1", "13:15", (1, 1))])
    assert changes == [("period", "P1"), ("resync", ((0, 0), (1, 1)))]  # two goals missed: only noted


def test_intermission_header_ends_the_period_and_fixes_a_missed_goal():
    g = GameState()
    feed_all(g, [("P1", "05:00", (2, 1)), ("P1", "04:55", (2, 1))])
    changes = g.checkpoint("P1", True, (3, 1))
    assert changes == [("score", ((2, 1), (3, 1)))]
    # the period is over: the next 20:00 starts the 2nd even without the label
    assert feed_all(g, [(None, "20:00", (3, 1)), (None, "19:58", (3, 1))]) == [("period", "P2")]


def test_pause_header_of_a_later_period_moves_the_period_on():
    g = GameState()
    feed_all(g, [("P1", "05:00", (0, 0)), ("P1", "04:55", (0, 0))])
    assert g.checkpoint("P2", False, (0, 0)) == [("period", "P2")]
    assert g.checkpoint("P2", True, (1, 3)) == [("resync", ((0, 0), (1, 3)))]


def test_a_second_plus_one_at_the_same_stopped_clock_is_a_misread():
    g = GameState()
    feed_all(g, [("P3", "01:20", (0, 4)), ("P3", "01:17", (0, 4))])
    assert feed_all(g, [("P3", "01:17", (0, 5))] * 2) == [("score", ((0, 4), (0, 5)))]
    assert feed_all(g, [("P3", "01:17", (0, 6))] * 3) == []  # the 5 read as 6 a moment later
    assert g.score == (0, 5)


def test_next_period_when_the_last_minute_was_not_seen():
    # the last reads of the 1st were at 2:30 (a goal, replays, the intermission), then 20:00 again
    g = GameState()
    feed_all(g, [("P1", "02:40", (0, 0)), ("P1", "02:35", (0, 0)), ("P1", "02:30", (0, 0))])
    assert feed_all(g, [(None, "20:00", (0, 0)), (None, "19:56", (0, 0))]) == [("period", "P2")]


def test_a_stray_low_clock_read_does_not_end_the_period():
    g = GameState()
    feed_all(g, [("P1", "15:00", (0, 0)), ("P1", "14:55", (0, 0)), ("P1", "01:31", (0, 0)), ("P1", "14:45", (0, 0))])
    assert feed_all(g, [(None, "19:30", (0, 0)), (None, "19:25", (0, 0))]) == []


def test_end_of_game_header_ends_the_match_and_fixes_the_score():
    g = GameState()
    feed_all(g, [("P3", "01:20", (0, 6)), ("P3", "01:17", (0, 6))])
    assert g.checkpoint("FINAL", True, (0, 5)) == [("final", "P3"), ("mismatch", ((0, 6), (0, 5)))]
    assert g.period == "FINAL"


def test_ot_label_after_a_decided_third_is_ignored():
    g = GameState()
    feed_all(g, [("P3", "00:30", (3, 2)), ("P3", "00:10", (3, 2))])
    assert feed_all(g, [("OT", None, None), ("OT", None, None)]) == []
    assert g.period == "P3"
