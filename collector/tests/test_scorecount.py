from nhlcollector.scorecount import ScoreCounter

ZERO, FIVE, SIX = [0] * 64, [40] * 64, [80] * 64
NOISE = [2] * 64


def run(counter, frames, agrees=False):
    return [counter.feed(f, agrees) for f in frames]


def test_one_side_changing_and_holding_is_a_goal_for_that_side():
    c = ScoreCounter()
    run(c, [(ZERO, ZERO)] * 3)
    assert run(c, [(ZERO, FIVE)] * 3) == [None, None, 1]
    assert run(c, [(ZERO, FIVE)] * 5) == [None] * 5  # the new digit stays: nothing more


def test_the_value_does_not_matter_only_the_change():
    # the digit reads as 6 whatever it is: the next goal is the next change of the picture
    c = ScoreCounter()
    run(c, [(ZERO, ZERO)] * 3)
    run(c, [(ZERO, FIVE)] * 3)
    assert run(c, [(ZERO, SIX)] * 3) == [None, None, 1]


def test_noise_and_a_short_flash_are_no_goal():
    c = ScoreCounter()
    run(c, [(ZERO, ZERO)] * 3)
    assert run(c, [(NOISE, NOISE), (ZERO, FIVE), (ZERO, FIVE), (ZERO, ZERO), (NOISE, ZERO)]) == [None] * 5


def test_both_sides_changing_is_no_goal_and_rebases_when_the_read_agrees():
    c = ScoreCounter()
    run(c, [(ZERO, ZERO)] * 3)
    assert run(c, [(FIVE, FIVE)] * 6) == [None] * 6
    run(c, [(FIVE, FIVE)] * 5, agrees=True)
    assert c.base == [FIVE, FIVE]


def test_a_goal_already_counted_from_a_pause_header_is_absorbed():
    c = ScoreCounter()
    run(c, [(ZERO, ZERO)] * 3)
    c.absorb[0] += 1
    assert run(c, [(FIVE, ZERO)] * 3) == [None] * 3
    assert run(c, [(SIX, ZERO)] * 3) == [None, None, 0]
