from nhlcollector.strength import Strength, game_seconds


def test_game_seconds_from_period_and_clock_left():
    assert game_seconds("P1", "20:00") == 0
    assert game_seconds("P2", "18:30") == 1290
    assert game_seconds("OT", "4:00") == 3660
    assert game_seconds("P1", None) is None and game_seconds("SO", "1:00") is None


def test_power_play_goal_ends_the_minor_and_frees_the_box():
    st = Strength()
    st.add(ours=False, user_id=None, label="súper", at=100)
    assert st.state(110) == "PP"
    assert st.on_goal(ours=True, at=130) == {"strength": "PP", "against": []}
    assert st.state(131) == "EV"  # the minor ended with the goal


def test_goal_against_on_our_penalty_kill_is_charged_to_the_user_in_the_box():
    st = Strength()
    st.add(ours=True, user_id=11, label="Peter (zelený, Cale Makar)", at=100)
    r = st.on_goal(ours=False, at=150)
    assert r["strength"] == "PP" and [p.user_id for p in r["against"]] == [11]
    assert st.state(151) == "EV"


def test_short_handed_goal_and_expired_penalty():
    st = Strength()
    st.add(ours=True, user_id=10, label="Michal", at=100)
    assert st.on_goal(ours=True, at=150) == {"strength": "SH", "against": []}
    assert st.state(150) == "PK"  # a short-handed goal doesn't free the box
    assert st.on_goal(ours=False, at=221)["strength"] == "EV"  # 2 minutes are over
