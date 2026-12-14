import io

from PIL import Image, ImageDraw

from nhlcollector.vision import (ChangeDetector, FrameWatcher, QuestionQueue, Region, RegionStore,
                                 difference, signature)

# Score digits sit at x 40–100 px, y 4–34 px of a 320x180 frame; the clock is to their right.
BOARD = Region("score", "Skóre", 40 / 320, 4 / 180, 60 / 320, 30 / 180)


def frame(score: str, clock: str = "12:00") -> Image.Image:
    img = Image.new("RGB", (320, 180), (20, 40, 60))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, 200, 38), fill=(10, 10, 10))
    # Render the score large, like on a real broadcast scoreboard.
    txt = Image.new("L", (30, 10), 0)
    ImageDraw.Draw(txt).text((0, -1), score, fill=255)
    img.paste((255, 255, 255), (40, 4), txt.resize((60, 30)))
    d.text((120, 14), clock, fill=(255, 255, 255))  # ticking clock outside the score region
    d.ellipse((200, 100, 260, 160), fill=(200, 0, 0))
    return img


def jpeg(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=80)
    return buf.getvalue()


def test_clock_and_play_outside_the_region_are_ignored():
    a, b = frame("1:0", "12:00"), frame("1:0", "11:59")
    ImageDraw.Draw(b).rectangle((200, 100, 300, 170), fill=(0, 255, 0))
    assert difference(signature(a, BOARD), signature(b, BOARD)) < 1


def test_score_change_clears_default_threshold():
    diff = difference(signature(frame("1:0"), BOARD), signature(frame("2:0"), BOARD))
    assert diff > ChangeDetector().threshold


class Clock:
    t = 0.0

    def __call__(self):
        return self.t


def test_detector_needs_two_changed_frames_and_ignores_flicker():
    det = ChangeDetector(threshold=1.0, confirm_frames=2, cooldown=5, clock=Clock())
    same, changed = signature(frame("1:0"), BOARD), signature(frame("2:0"), BOARD)
    assert det.feed(same) is False          # baseline
    assert det.feed(changed) is False       # one frame: could be a camera cut
    assert det.feed(same) is False          # back to normal → reset
    assert det.feed(changed) is False
    assert det.feed(changed) is True        # stayed changed → fire
    assert det.feed(changed) is False       # new baseline, no repeat


def test_detector_cooldown_follows_animation():
    clock = Clock()
    det = ChangeDetector(threshold=1.0, confirm_frames=1, cooldown=5, clock=clock)
    a, b, c = (signature(frame(s), BOARD) for s in ("0:0", "1:0", "1:1"))
    det.feed(a)
    assert det.feed(b) is True
    clock.t = 2
    assert det.feed(c) is False             # inside cooldown, just follows
    clock.t = 10
    assert det.feed(c) is False             # settled look is the baseline now


def test_region_store_persists_and_clamps(tmp_path):
    store = RegionStore(tmp_path / "regions.json")
    store.update("score", 0.9, 0.1, 0.5, 0.1)
    reopened = RegionStore(tmp_path / "regions.json")
    r = reopened.get("score")
    assert (round(r.x, 2), r.w) == (0.5, 0.5)  # pulled back inside the frame


def test_watcher_asks_a_question_when_scoreboard_changes(tmp_path):
    frames = iter([jpeg(frame("0:0", f"12:0{i}")) for i in range(3)] + [jpeg(frame("1:0"))] * 3)
    store = RegionStore(tmp_path / "r.json")
    store.update("score", BOARD.x, BOARD.y, BOARD.w, BOARD.h)
    q = QuestionQueue()
    w = FrameWatcher(lambda: next(frames), store, q, detector=ChangeDetector(cooldown=0))
    for _ in range(6):
        w.tick()
    assert w.latest is not None
    open_qs = q.open()
    assert len(open_qs) == 1 and open_qs[0].kind == "score_change" and open_qs[0].frame


def test_watcher_survives_grab_errors(tmp_path):
    def boom():
        raise RuntimeError("OBS closed")

    w = FrameWatcher(boom, RegionStore(tmp_path / "r.json"), QuestionQueue())
    w.tick()
    assert w.error == "OBS closed"


def test_question_queue_resolve_once():
    q = QuestionQueue()
    a = q.ask("manual", "?", None)
    assert q.resolve(a.id, "answered", "Goal") is not None
    assert q.resolve(a.id, "dismissed") is None
    assert q.open() == []


class FakeReader:
    """Stands in for Tesseract: returns scripted text per region for each frame."""
    available = True

    def __init__(self, script):
        self.script = iter(script)
        self.current = {}

    def read(self, image, region, mode):
        if region.name == "period":  # period is read first on every tick
            self.current = next(self.script)
        return self.current.get(region.name)


CTX = {
    "hostedIsHome": True,
    "users": [{"userId": 10, "name": "Michal", "position": "C"}, {"userId": 11, "name": "Peter", "position": "LD"}],
    "roster": [{"rosterPlayerId": 1, "firstName": "Nathan", "surname": "MacKinnon", "position": "C"},
               {"rosterPlayerId": 2, "firstName": "Cale", "surname": "Makar", "position": "D"}],
}


def frame_for(step, i):
    img = frame("0:0", f"12:{i:02d}")
    if step.get("banner"):  # a banner covers the scoreboard box, top left
        shade = 240 - 60 * ("ASSIST" in step["banner"])  # a different banner looks different
        ImageDraw.Draw(img).rectangle((19, 5, 68, 19), fill=(shade, shade, shade))
    return jpeg(img)


# The rings seen before the script starts: Michal (10) skated with MacKinnon (1), Peter (11) with Makar (2).
SEEN = {10: 1, 11: 2}


def watcher_with(script, tmp_path, seen=SEEN):
    frames = iter([frame_for(step, i) for i, step in enumerate(script)])
    w = FrameWatcher(lambda: next(frames), RegionStore(tmp_path / "r.json"), QuestionQueue(), reader=FakeReader(script))
    w.context = CTX
    names = {p["rosterPlayerId"]: f"{p['firstName']} {p['surname']}" for p in CTX["roster"]}
    w.user_players = {uid: {"rosterPlayerId": pid, "label": names[pid], "at": 0.0} for uid, pid in (seen or {}).items()}
    changes = []
    w.on_game_change = lambda kind, value: changes.append((kind, value))
    return w, changes


def test_ocr_score_change_suggests_scorer_and_assist_from_banner(tmp_path):
    script = [
        {"period": "1st", "clock": "15:00", "score": "0 0"},
        {"period": "1st", "clock": "14:59", "score": "0 0"},
        {"period": "1st", "clock": "14:58", "score": "1 0"},
        {"period": "1st", "clock": "14:58", "score": "1 0", "banner": "GOAL MACKINNON  Assist: MAKAR"},
    ]
    w, changes = watcher_with(script, tmp_path)
    for _ in script:
        w.tick()
    assert changes == [("period", "P1")]
    assert w.game.clock == "14:58"
    q = w.questions.open()[0]
    assert q.suggestion["kind"] == "goal"
    assert q.suggestion["rosterPlayerId"] == 1 and q.suggestion["userId"] == 10
    assert q.suggestion["assists"] == [{"userId": 11, "rosterPlayerId": 2}]
    assert "MacKinnon" in q.text


def test_assist_by_player_under_no_ring_is_an_ai_assist(tmp_path):
    # Only MacKinnon was seen under a ring: Makar is a computer-controlled teammate.
    script = [
        {"period": "1st", "clock": "15:00", "score": "0 0"},
        {"period": "1st", "clock": "14:59", "score": "0 0"},
        {"period": "1st", "clock": "14:58", "score": "1 0"},
        {"period": "1st", "clock": "14:58", "score": "1 0", "banner": "GOAL MACKINNON  Assist: MAKAR"},
    ]
    w, _ = watcher_with(script, tmp_path, seen={10: 1})
    for _ in script:
        w.tick()
    s = w.questions.open()[0].suggestion
    assert s["userId"] == 10 and s["rosterPlayerId"] == 1
    assert s["assists"] == [{"userId": None, "rosterPlayerId": 2}]
    assert s["assistWho"] == ["Cale Makar (AI)"]


def test_goal_by_player_under_no_ring_is_an_ai_goal(tmp_path):
    # Only Makar was seen under a ring: MacKinnon is a computer-controlled teammate.
    script = [
        {"period": "1st", "clock": "15:00", "score": "0 0"},
        {"period": "1st", "clock": "14:59", "score": "0 0"},
        {"period": "1st", "clock": "14:58", "score": "1 0"},
        {"period": "1st", "clock": "14:58", "score": "1 0", "banner": "GOAL MACKINNON  Assist: MAKAR"},
    ]
    w, _ = watcher_with(script, tmp_path, seen={11: 2})
    for _ in script:
        w.tick()
    q = w.questions.open()[0]
    s = q.suggestion
    assert s["userId"] is None and s["rosterPlayerId"] == 1
    assert s["whoLabel"] == "Nathan MacKinnon (AI)"
    assert s["assists"] == [{"userId": 11, "rosterPlayerId": 2}]
    assert "(AI)" in q.text


def test_ocr_opponent_goal_and_final(tmp_path):
    script = [
        {"period": "OT", "clock": "4:00", "score": "2 2"},
        {"period": "OT", "clock": "3:59", "score": "2 2"},
        {"period": "OT", "clock": "3:10", "score": "2 3"},
        {"period": "OT", "clock": "3:10", "score": "2 3"},
        {"period": "FINAL", "clock": "", "score": "2 3"},
        {"period": "FINAL", "clock": "", "score": "2 3"},
    ]
    w, changes = watcher_with(script, tmp_path)
    for _ in script:
        w.tick()
    assert w.questions.open()[0].suggestion == {"kind": "opp_goal", "clock": "03:10", "strength": "EV", "periodLabel": "OT"}
    assert changes == [("period", "OT"), ("final", "OT")]


def test_shootout_goal_banner_asks_with_shooter(tmp_path):
    script = [
        {"period": "SO", "clock": "", "score": "2 2"},
        {"period": "SO", "clock": "", "score": "2 2"},
        {"period": "SO", "clock": "", "score": "2 2", "banner": "MAKAR SCORES"},
    ]
    w, changes = watcher_with(script, tmp_path)
    for _ in script:
        w.tick()
    q = w.questions.open()[-1]
    assert q.kind == "shootout"
    assert q.suggestion["kind"] == "so_goal" and q.suggestion["rosterPlayerId"] == 2 and q.suggestion["userId"] == 11


def test_ea_style_goal_then_assists_banner_then_score(tmp_path):
    # EA NHL: the goal banner covers the score, then an assists banner, then the new score shows.
    script = [
        {"period": "1st", "clock": "15:00", "score": "0 0"},
        {"period": "1st", "clock": "14:59", "score": "0 0"},
        {"period": "1st", "clock": "14:40", "score": None, "banner": "MACKINNON\nGOAL[1]"},
        {"period": "1st", "clock": "14:40", "score": None, "banner": "MAKAR\nASSISTS"},
        {"period": "1st", "clock": "14:40", "score": "1 0"},
        {"period": "1st", "clock": "14:40", "score": "1 0"},
    ]
    w, changes = watcher_with(script, tmp_path)
    w.banner_detector.cooldown = 0  # frames come every second in reality, here all at once
    for _ in script:
        w.tick()
    q = w.questions.open()[0]
    assert q.suggestion["kind"] == "goal"
    assert q.suggestion["rosterPlayerId"] == 1 and q.suggestion["userId"] == 10
    assert q.suggestion["assists"] == [{"userId": 11, "rosterPlayerId": 2}]
    # The banner shows the time elapsed (14:40 here), not the time left: the last clock read with the
    # scoreboard visible is the goal time (the clock stops at a goal).
    assert q.suggestion["clock"] == "14:59"


def test_away_first_scoreboard_and_alias_scorer(tmp_path):
    from nhlcollector.ocr import resolve_aliases

    script = [
        {"period": "2nd", "clock": "10:00", "score": "0 0"},
        {"period": "2nd", "clock": "09:59", "score": "0 0"},
        {"period": "2nd", "clock": "09:30", "score": None, "banner": "PITTS]\nGOAL IT]"},
        {"period": "2nd", "clock": "09:30", "score": "0 1"},
        {"period": "2nd", "clock": "09:30", "score": "0 1"},
    ]
    w, _ = watcher_with(script, tmp_path)
    w.home_first = False  # bottom row is the home team, and we are home
    w.aliases, _ = resolve_aliases({"PIŤŤŠY": "Michal"}, CTX["users"], CTX["roster"])
    for _ in script:
        w.tick()
    q = w.questions.open()[0]
    assert q.suggestion["kind"] == "goal" and q.suggestion["userId"] == 10
    assert q.text.startswith("Skóre 1:0")


def test_ring_colour_memory_decides_the_scorers_user(tmp_path):
    # By position Makar (D) would be Peter (LD); the green ring shows Michal skating with him.
    script = [
        {"period": "1st", "clock": "10:00", "score": "0 0", "tag:green": "X MAKAR"},
        {"period": "1st", "clock": "09:59", "score": "0 0", "tag:green": "X MAKAR"},
        {"period": "1st", "clock": "09:58", "score": "0 0", "tag:green": "X MAKAR"},
        {"period": "1st", "clock": "09:50", "score": None, "banner": "MAKAR\nGOAL[3]"},
        {"period": "1st", "clock": "09:50", "score": "1 0"},
        {"period": "1st", "clock": "09:50", "score": "1 0"},
    ]
    frames = []
    for i, step in enumerate(script):
        img = Image.open(io.BytesIO(frame_for(step, i)))
        ImageDraw.Draw(img).rectangle((110, 70, 200, 125), fill=(225, 228, 232))  # ice around the skater
        ImageDraw.Draw(img).ellipse((140, 90, 165, 100), outline=(40, 200, 60), width=1)
        frames.append(jpeg(img))
    it = iter(frames)
    w = FrameWatcher(lambda: next(it), RegionStore(tmp_path / "r.json"), QuestionQueue(), reader=FakeReader(script))
    w.context = CTX
    w.user_colors = {10: "green"}
    w.ring_every = 1  # read the rings on every frame of this short script
    for _ in script:
        w.tick()
    assert w.user_players[10]["rosterPlayerId"] == 2
    q = w.questions.open()[0]
    assert q.suggestion["rosterPlayerId"] == 2 and q.suggestion["userId"] == 10 and q.suggestion["userSure"]


def test_controlled_player_is_the_scorer_when_no_banner(tmp_path):
    script = [
        {"period": "2nd", "clock": "08:00", "score": "1 1", "controlled": "> 29 N. MACKINNON"},
        {"period": "2nd", "clock": "07:59", "score": "1 1", "controlled": "29 N. MACKINNON"},
        {"period": "2nd", "clock": "07:40", "score": None},
        {"period": "2nd", "clock": "07:40", "score": "2 1"},
        {"period": "2nd", "clock": "07:40", "score": "2 1"},
    ]
    w, _ = watcher_with(script, tmp_path)
    w.controlled_box = True
    for _ in script:
        w.tick()
    q = w.questions.open()[0]
    assert q.suggestion["rosterPlayerId"] == 1 and q.suggestion["userId"] == 10
    assert "ovládaného" in q.text


def test_without_a_ring_the_user_is_not_guessed_by_position(tmp_path):
    # MacKinnon is a centre and Michal plays C, but users swap players: only the ring tells who it was.
    script = [
        {"period": "1st", "clock": "15:00", "score": "0 0"},
        {"period": "1st", "clock": "14:59", "score": "0 0"},
        {"period": "1st", "clock": "14:40", "score": None, "banner": "MACKINNON\nGOAL[1]"},
        {"period": "1st", "clock": "14:40", "score": "1 0"},
        {"period": "1st", "clock": "14:40", "score": "1 0"},
    ]
    w, _ = watcher_with(script, tmp_path, seen=None)
    w.banner_detector.cooldown = 0
    for _ in script:
        w.tick()
    s = w.questions.open()[0].suggestion
    assert s["rosterPlayerId"] == 1 and s["userId"] is None and not s.get("userSure")


def test_assist_named_twice_counts_once(tmp_path):
    script = [
        {"period": "1st", "clock": "15:00", "score": "0 0"},
        {"period": "1st", "clock": "14:59", "score": "0 0"},
        {"period": "1st", "clock": "14:58", "score": "1 0"},
        {"period": "1st", "clock": "14:58", "score": "1 0", "banner": "GOAL MACKINNON  Assist: MAKAR, MAKAR"},
    ]
    w, _ = watcher_with(script, tmp_path)
    for _ in script:
        w.tick()
    assert w.questions.open()[0].suggestion["assists"] == [{"userId": 11, "rosterPlayerId": 2}]


def test_fight_names_then_ring_decide_a_won_fight(tmp_path):
    # Names in the fight corner, then Michal's green ring stands still (the fight) and skates off (to the box).
    script = [{"period": "2nd", "clock": "08:00", "score": "0 0", "fight": "MAKAR VS SMITH"} for _ in range(4)]
    script += [{"period": "2nd", "clock": "08:00", "score": "0 0"} for _ in range(12)]
    xs = [150] * 10 + [150, 175, 200, 225, 250, 275]
    frames = []
    for i, (step, x) in enumerate(zip(script, xs)):
        img = Image.open(io.BytesIO(frame_for(step, i)))
        if step.get("fight"):
            ImageDraw.Draw(img).rectangle((5, 145, 90, 160), fill=(230, 230, 230))
        ImageDraw.Draw(img).rectangle((100, 60, 319, 115), fill=(225, 228, 232))  # ice
        ImageDraw.Draw(img).ellipse((x - 12, 80, x + 12, 90), outline=(40, 200, 60), width=2)
        frames.append(jpeg(img))
    it, clock = iter(frames), Clock()
    w = FrameWatcher(lambda: next(it), RegionStore(tmp_path / "r.json"), QuestionQueue(clock=clock),
                     reader=FakeReader(script))
    w.now = clock
    w.context = CTX
    w.user_colors = {10: "green"}
    w.fights.window = 12
    moments = []
    w.on_moment = lambda label, before, after: moments.append(label)
    for i in range(len(script)):
        clock.t = float(i)
        w.tick()
    q = next(q for q in w.questions.open() if q.kind == "fight")
    s = q.suggestion
    assert s["userId"] == 10 and s["rosterPlayerId"] == 2 and s["userSure"] and s["fightOutcome"] == "Won"
    assert moments == ["fight"]


def test_our_penalty_then_opponent_goal_gives_the_minus_to_the_ring_in_the_box(tmp_path):
    script = [
        {"period": "1st", "clock": "15:00", "score": "0 0"},
        {"period": "1st", "clock": "14:59", "score": "0 0"},
        {"period": "1st", "clock": "14:58", "score": "0 0", "banner": "MAKAR TRIPPING 2 MIN"},
        {"period": "1st", "clock": "14:00", "score": "0 0"},
        {"period": "1st", "clock": "13:50", "score": "0 1"},
        {"period": "1st", "clock": "13:50", "score": "0 1"},
    ]
    w, _ = watcher_with(script, tmp_path)
    w.user_colors = {11: "green"}
    for _ in script:
        w.tick()
    penalty, goal = w.questions.open()
    assert penalty.suggestion["kind"] == "penalty" and penalty.suggestion["userId"] == 11
    assert penalty.suggestion["whoLabel"] == "Peter (zelený, Cale Makar)"
    assert goal.suggestion["strength"] == "PP" and goal.suggestion["goalType"] == "PowerPlay"
    assert goal.suggestion["minusFor"] == [11]
    assert "mínus: Peter (zelený, Cale Makar)" in goal.text


def test_opponent_penalty_makes_our_goal_a_power_play_goal(tmp_path):
    script = [
        {"period": "2nd", "clock": "10:00", "score": "0 0"},
        {"period": "2nd", "clock": "9:58", "score": "0 0"},
        {"period": "2nd", "clock": "9:00", "score": "0 0"},
        {"period": "2nd", "clock": "8:40", "score": "1 0"},
        {"period": "2nd", "clock": "8:40", "score": "1 0", "banner": "GOAL MACKINNON  Assist: MAKAR"},
    ]
    w, _ = watcher_with(script, tmp_path)
    w.user_colors = {10: "yellow", 11: "green"}
    w.tick(), w.tick()
    w._on_banner("SMITH\nHOOKING 2 MIN", b"")  # (a second banner within seconds isn't read again by the test frames)
    for _ in script[2:]:
        w.tick()
    penalty, goal = w.questions.open()
    assert penalty.suggestion["kind"] == "opp_penalty" and penalty.suggestion["whoLabel"] == "SMITH"
    s = goal.suggestion
    assert s["strength"] == "PP" and s["goalType"] == "PowerPlay"
    assert s["whoLabel"] == "Michal (žltý, Nathan MacKinnon)"
    assert s["assistWho"] == ["Peter (zelený, Cale Makar)"]
    assert "presilovke" in goal.text


def test_offline_learns_the_player_under_a_ring_and_our_team_from_his_goal(tmp_path):
    # No roster and no idea which team is ours: the green ring's name becomes a player, and when he
    # scores (the bottom row, away team on top) the bottom team is ours.
    script = [
        {"period": "1st", "clock": "10:00", "score": "0 0", "tag:green": "X ROY"},
        {"period": "1st", "clock": "09:59", "score": "0 0", "tag:green": "X ROY"},
        {"period": "1st", "clock": "09:58", "score": "0 0", "tag:green": "X ROY"},
        {"period": "1st", "clock": "09:57", "score": "0 0", "tag:green": "X ROY"},
        {"period": "1st", "clock": "09:56", "score": "0 0", "tag:green": "X ROY"},
        {"period": "1st", "clock": "09:50", "score": None, "banner": "ROY\nGOAL[3]"},
        {"period": "1st", "clock": "09:50", "score": "0 1"},
        {"period": "1st", "clock": "09:50", "score": "0 1"},
    ]
    frames = []
    for i, step in enumerate(script):
        img = Image.open(io.BytesIO(frame_for(step, i)))
        ImageDraw.Draw(img).rectangle((110, 70, 200, 125), fill=(225, 228, 232))
        ImageDraw.Draw(img).ellipse((140, 90, 165, 100), outline=(40, 200, 60), width=1)
        frames.append(jpeg(img))
    it = iter(frames)
    w = FrameWatcher(lambda: next(it), RegionStore(tmp_path / "r.json"), QuestionQueue(), reader=FakeReader(script))
    w.context = {"match": {"homeTeamShortName": "COL", "awayTeamShortName": "ANA"}, "hostedIsHome": True,
                 "hostedKnown": False, "learnRoster": True, "roster": [],
                 "users": [{"userId": 4, "name": "zelený", "color": "green"}]}
    w.home_first = False
    w.user_colors = {4: "green"}
    w.ring_every = 1
    notes = []
    w.on_note = notes.append
    for _ in script:
        w.tick()
    assert [p["surname"] for p in w.context["roster"]] == ["Roy"] and w.ring_history == {4: ["Roy"]}
    assert w.context["hostedKnown"] and w.context["hostedIsHome"]  # bottom row = home = COL
    assert "náš tím COL" in w.side_note
    q = w.questions.open()[0]
    assert q.suggestion["kind"] == "goal" and q.suggestion["userId"] == 4
    assert q.suggestion["whoLabel"] == "zelený (Roy)"


def test_pause_screen_numbers_are_not_a_goal_when_the_team_rows_are_gone(tmp_path):
    board = {"period": "1st", "teams": "COL VAN"}
    script = [{**board, "clock": f"10:{59 - i:02d}", "score": "3 1"} for i in range(6)] \
        + [{"period": "1st", "clock": "02:10", "score": "4 1", "teams": "VAN SS"}] * 4 \
        + [{**board, "clock": "10:50", "score": "3 1"}] * 2
    w, _ = watcher_with(script, tmp_path)
    w.on_teams = lambda teams, period: None
    w.teams_every = 1
    w.context = {**CTX, "match": {"homeTeamShortName": "VAN", "awayTeamShortName": "COL"}}
    for _ in script:
        w.tick()
    assert w.questions.open() == []
    assert w.game.score == (3, 1)


def test_goal_banner_from_before_the_replay_still_names_the_scorer(tmp_path):
    # The banner shows, then a minute of celebration and replays (no scoreboard), then the new score.
    script = [{"period": "1st", "clock": "11:30", "score": "1 1"}, {"period": "1st", "clock": "11:23", "score": "1 1"},
              {"period": "1st", "clock": "11:23", "score": "1 1", "banner": "GOAL MACKINNON  Assist: MAKAR"}] \
        + [{"period": "1st"}] * 55 \
        + [{"period": "1st", "clock": "11:23", "score": "2 1"}] * 2
    w, _ = watcher_with(script, tmp_path)
    clock = [0.0]
    w.now = lambda: clock[0]  # one second of video per frame
    for _ in script:
        w.tick()
        clock[0] += 1
    q = w.questions.open()[0]
    assert q.suggestion["rosterPlayerId"] == 1 and q.suggestion["userId"] == 10


def ring_watcher(tags, tmp_path):
    """Offline watcher with one green ring on every frame, its name tag read as `tags` say."""
    script = [{"period": "1st", "clock": f"10:{59 - i % 60:02d}", "score": "0 0", "tag:green": t}
              for i, t in enumerate(tags)]
    frames = []
    for i, step in enumerate(script):
        img = Image.open(io.BytesIO(frame_for(step, i)))
        ImageDraw.Draw(img).rectangle((110, 70, 200, 125), fill=(225, 228, 232))
        ImageDraw.Draw(img).ellipse((140, 90, 165, 100), outline=(40, 200, 60), width=1)
        frames.append(jpeg(img))
    it = iter(frames)
    w = FrameWatcher(lambda: next(it), RegionStore(tmp_path / "r.json"), QuestionQueue(), reader=FakeReader(script))
    w.context = {"match": {"homeTeamShortName": "COL", "awayTeamShortName": "VAN"}, "hostedIsHome": True,
                 "hostedKnown": False, "learnRoster": True, "roster": [],
                 "users": [{"userId": 4, "name": "zelený", "color": "green"}]}
    w.user_colors = {4: "green"}
    w.ring_every = 1
    for _ in script:
        w.tick()
    return w


def test_ring_names_cut_short_or_misread_are_the_same_player(tmp_path):
    w = ring_watcher(["X LEHKONEN"] * 3 + ["LEHK"] * 3 + ["X EHKONEN"] * 3 + ["LEHKONFN"] * 3, tmp_path)
    assert [p["surname"] for p in w.context["roster"]] == ["Lehkonen"]


def test_a_longer_read_of_a_learnt_name_completes_it(tmp_path):
    w = ring_watcher(["LANDE"] * 3 + ["LANDESKOG"] * 3, tmp_path)
    assert [p["surname"] for p in w.context["roster"]] == ["Landeskog"]
    assert w.user_players[4]["label"] == "Landeskog"


def test_words_painted_on_the_ice_and_short_scraps_are_not_players(tmp_path):
    w = ring_watcher(["PRESSURE"] * 3 + ["FWD"] * 3 + ["DEF"] * 3 + ["EEE"] * 3 + ["X DISCOVER"] * 3, tmp_path)
    assert w.context["roster"] == []


def test_a_real_three_letter_name_needs_more_reads(tmp_path):
    w = ring_watcher(["X ROY"] * 3, tmp_path)
    assert w.context["roster"] == []
    w = ring_watcher(["X ROY"] * 5, tmp_path)
    assert [p["surname"] for p in w.context["roster"]] == ["Roy"]


def test_an_initial_read_into_the_tag_does_not_rename_the_player(tmp_path):
    w = ring_watcher(["X TOEWS"] * 3 + ["JTOEWS"] * 3 + ["COCONNOR"] * 1, tmp_path)
    assert [p["surname"] for p in w.context["roster"]] == ["Toews"]


def test_goal_banner_waits_for_a_score_read_late_after_the_faceoff(tmp_path):
    # The score row wasn't readable after the replay: the 1:0 is first read with the clock running again.
    script = [{"period": "1st", "clock": "19:40", "score": "0 0"}, {"period": "1st", "clock": "19:35", "score": "0 0"},
              {"period": "1st", "clock": "19:29", "score": None, "banner": "GOAL MACKINNON  Assist: MAKAR"}] \
        + [{"period": "1st"}] * 60 \
        + [{"period": "1st", "clock": "18:24", "score": "1 0"}] * 2
    w, _ = watcher_with(script, tmp_path)
    clock = [0.0]
    w.now = lambda: clock[0]
    for _ in script:
        w.tick()
        clock[0] += 1
    q = w.questions.open()[0]
    assert q.suggestion["rosterPlayerId"] == 1


def test_a_used_goal_banner_does_not_name_the_next_goal(tmp_path):
    script = [{"period": "1st", "clock": "19:40", "score": "0 0"}, {"period": "1st", "clock": "19:35", "score": "0 0"},
              {"period": "1st", "clock": "19:29", "score": None, "banner": "GOAL MACKINNON  Assist: MAKAR"}] \
        + [{"period": "1st", "clock": "19:29", "score": "1 0"}] * 2 \
        + [{"period": "1st", "clock": f"18:{50 - i:02d}", "score": "1 0"} for i in range(50)] \
        + [{"period": "1st", "clock": "18:00", "score": "2 0"}] * 2
    w, _ = watcher_with(script, tmp_path)
    clock = [0.0]
    w.now = lambda: clock[0]
    for _ in script:
        w.tick()
        clock[0] += 1
    second = w.questions.open()[-1]
    assert not second.suggestion.get("rosterPlayerId")


def test_a_stray_read_under_another_ring_does_not_move_the_player(tmp_path):
    w = FrameWatcher(lambda: None, RegionStore(tmp_path / "r.json"), QuestionQueue())
    w.now = lambda: 100.0
    w._ring_reads = [(90.0, 3, 7)] * 5 + [(98.0, 4, 7)]  # yellow (3) read Kadri five times, green (4) once
    w.user_players = {4: {"rosterPlayerId": 7, "label": "Kadri", "at": 98.0}}
    assert w._user_by_memory(7) == 3
    w.now = lambda: 1000.0  # long after those reads: the last ring that counted wins
    assert w._user_by_memory(7) == 4


def test_power_play_strip_next_to_a_row_is_a_penalty_of_the_other_team(tmp_path):
    board = {"period": "2nd", "score": "1 0"}  # 2nd: a 1:0 first read isn't taken as a goal just missed
    script = [{**board, "clock": "16:14"}, {**board, "clock": "16:11", "pp_top": "DELAYED PENALTY"}] \
        + [{**board, "clock": "16:08", "pp_bottom": "POWER PLAY 2:00"}] * 3 \
        + [{**board, "clock": f"15:{50 - i:02d}", "pp_bottom": f"POWER PLAY 1:{40 - i:02d}"} for i in range(10)]
    w, _ = watcher_with(script, tmp_path)
    for _ in script:
        w.tick()
    qs = w.questions.open()
    assert len(qs) == 1
    s = qs[0].suggestion
    assert s["kind"] == "penalty" and s["minutes"] == 2 and s["clock"] == "16:08"  # top row = home = ours


def test_power_play_strip_and_a_penalty_banner_are_one_penalty(tmp_path):
    board = {"period": "2nd", "score": "1 0"}  # 2nd: a 1:0 first read isn't taken as a goal just missed
    script = [{**board, "clock": "16:14"}, {**board, "clock": "16:08", "banner": "MAKAR\nTRIPPING 2 MIN"}] \
        + [{**board, "clock": "16:08", "pp_bottom": "POWER PLAY 2:00"}] * 3
    w, _ = watcher_with(script, tmp_path)
    for _ in script:
        w.tick()
    qs = w.questions.open()
    assert len(qs) == 1 and qs[0].suggestion["rosterPlayerId"] == 2


def test_opponent_power_play_is_our_power_play_later(tmp_path):
    board = {"period": "2nd", "score": "1 0"}  # 2nd: a 1:0 first read isn't taken as a goal just missed
    script = [{**board, "clock": "16:14"}] + [{**board, "clock": "16:08", "pp_top": "POWER PLAY 2:00"}] * 3
    w, _ = watcher_with(script, tmp_path)
    for _ in script:
        w.tick()
    s = w.questions.open()[0].suggestion
    assert s["kind"] == "opp_penalty"


def test_intermission_header_is_a_checkpoint_for_the_score(tmp_path):
    script = [{"period": "1st", "clock": f"00:{40 - i:02d}", "score": "2 1"} for i in range(4)] \
        + [{"pause": "| PAUSE COL 3 - VAN 1/ 1ST INTERMISSION"}] * 3
    w, changes = watcher_with(script, tmp_path)
    w.context = {**CTX, "match": {"homeTeamShortName": "VAN", "awayTeamShortName": "COL"}, "hostedIsHome": False}
    w.home_first = False  # COL (away) is the top row
    notes = []
    w.on_note = notes.append
    for _ in script:
        w.tick()
    assert w.game.score == (3, 1)
    q = w.questions.open()[0]
    assert q.suggestion["kind"] == "goal"
    assert any("prestávk" in n for n in notes)


def test_stray_words_in_the_fight_corner_are_no_fight(tmp_path):
    w = FrameWatcher(lambda: None, RegionStore(tmp_path / "r.json"), QuestionQueue(), reader=FakeReader([]))
    w.context = CTX
    w.reader = type("R", (), {"available": True, "read": lambda self, image, region, mode: "SHOOTING\nTHREAT"})()
    w._read_fight_corner(Image.new("RGB", (320, 180)), 1.0)
    assert w.fights.current is None
    w.reader = type("R", (), {"available": True, "read": lambda self, image, region, mode: "MAKAR\nvs\nTKACHUK"})()
    for t in (5.0, 7.0):
        w.fight_detector.baseline = None  # the corner changed: read it
        w._read_fight_corner(Image.new("RGB", (320, 180)), t)
    assert w.fights.current is not None


def test_power_play_strip_back_after_a_replay_is_the_same_penalty(tmp_path):
    board = {"period": "2nd", "score": "1 0"}
    script = [{**board, "clock": "16:14"}] + [{**board, "clock": "16:08", "pp_top": "POWER PLAY 2:00"}] * 3 \
        + [{**board, "clock": "15:30"}] * 30 \
        + [{**board, "clock": "15:20", "pp_top": "POWER PLAY 1:30"}] * 3
    w, _ = watcher_with(script, tmp_path)
    clock = [0.0]
    w.now = lambda: clock[0]
    for _ in script:
        w.tick()
        clock[0] += 1
    assert len(w.questions.open()) == 1


def test_checkpoint_does_not_take_goals_back():
    from nhlcollector.gamestate import GameState
    g = GameState()
    g.feed("P3", "05:00", (8, 4)); g.feed("P3", "04:55", (8, 4))
    assert g.checkpoint("FINAL", True, (6, 5)) == [("final", "P3"), ("mismatch", ((8, 4), (6, 5)))]
    assert g.score == (8, 4)


def test_assists_banner_alone_never_names_the_scorer(tmp_path):
    # The scorer's banner slid by unread; only 'MAKAR / ASSISTS' was read: Makar assisted, the scorer is unknown.
    script = [{"period": "2nd", "clock": "06:51", "score": "0 0"}, {"period": "2nd", "clock": "06:51", "score": "0 0"},
              {"period": "2nd", "clock": "06:47", "score": "1 0"}, {"period": "2nd", "clock": "06:47", "score": "1 0"},
              {"period": "2nd", "clock": "06:47", "score": None, "banner": "MAKAR\nASSISTS"}]
    w, _ = watcher_with(script, tmp_path)
    for _ in script:
        w.tick()
    s = w.questions.open()[0].suggestion
    assert not s.get("rosterPlayerId")
    assert s.get("assists") == [{"userId": 11, "rosterPlayerId": 2}]


def test_goals_are_counted_from_the_digit_picture_not_its_reading(tmp_path):
    # The bottom digit's picture changes once (a goal) but reads as 6 instead of 1: the score is 0:1.
    script = [{"period": "2nd", "clock": f"10:{50 - i:02d}", "score": "0 0"} for i in range(5)] \
        + [{"period": "2nd", "clock": f"09:{50 - i:02d}", "score": "0 6", "digit": "1"} for i in range(5)]
    frames = []
    for i, step in enumerate(script):
        img = Image.open(io.BytesIO(frame_for(step, i)))
        if step.get("digit"):
            ImageDraw.Draw(img).rectangle((40, 22, 100, 34), fill=(255, 255, 255))  # the bottom digit changed
        frames.append(jpeg(img))
    it = iter(frames)
    w = FrameWatcher(lambda: next(it), RegionStore(tmp_path / "r.json"), QuestionQueue(), reader=FakeReader(script))
    w.regions.update("score", *[BOARD.x, BOARD.y, BOARD.w, BOARD.h])
    w.context = CTX
    w.count_goals = True
    for _ in script:
        w.tick()
    assert w.game.score == (0, 1)
    assert len(w.questions.open()) == 1


def test_end_of_game_header_read_a_little_differently_each_time_still_counts(tmp_path):
    script = [{"period": "3rd", "clock": f"00:{40 - i:02d}", "score": "0 5"} for i in range(4)] \
        + [{"pause": "T ENO OF GAME WYI0-COLS"}, {"pause": "T ENO OF GAME WYI0-COLS5"}, {"pause": "T ENO OF GAME WYI0-COLS"}]
    w, changes = watcher_with(script, tmp_path)
    w.context = {**CTX, "match": {"homeTeamShortName": "COL", "awayTeamShortName": "NYI"}}
    w.home_first = False
    for _ in script:
        w.tick()
    assert ("final", "P3") in changes


def test_stray_power_play_times_are_not_new_penalties(tmp_path):
    board = {"period": "2nd", "score": "1 0"}
    times = ["2:00", "2:00", "1:58", "4:33", "1:56", "1:54", "2:18", "1:50", "6:22", "1:47", "1:60", "1:45"]
    script = [{**board, "clock": "16:14"}] + [{**board, "clock": "16:08", "pp_top": f"POWER PLAY {t}"} for t in times]
    w, _ = watcher_with(script, tmp_path)
    clock = [0.0]
    w.now = lambda: clock[0]
    for _ in script:
        w.tick()
        clock[0] += 1
    assert len(w.questions.open()) == 1


def test_a_second_penalty_during_a_power_play_counts(tmp_path):
    board = {"period": "2nd", "score": "1 0"}
    times = ["2:00", "2:00"] + [f"1:{50 - i * 5:02d}" for i in range(8)] + ["2:00", "1:59", "1:58"]
    script = [{**board, "clock": "16:14"}] + [{**board, "clock": "16:08", "pp_top": f"POWER PLAY {t}"} for t in times]
    w, _ = watcher_with(script, tmp_path)
    clock = [0.0]
    w.now = lambda: clock[0]
    for _ in script:
        w.tick()
        clock[0] += 1
    assert len(w.questions.open()) == 2


def test_a_short_end_screen_read_once_ends_the_match_when_it_agrees(tmp_path):
    script = [{"period": "3rd", "clock": f"00:{40 - i:02d}", "score": "3 2"} for i in range(4)] \
        + [{"pause": "T ENO OF GAME GUF3-COL2"}, {"pause": "| SEASON SELECT TEAM"}]
    w, changes = watcher_with(script, tmp_path)
    w.context = {**CTX, "match": {"homeTeamShortName": "COL", "awayTeamShortName": "BUF"}}
    w.home_first = False
    for _ in script:
        w.tick()
    assert ("final", "P3") in changes


def test_line_panel_at_a_faceoff_puts_the_players_under_the_position_rings(tmp_path):
    roster = [{"rosterPlayerId": 6, "firstName": "Brock", "surname": "Nelson", "position": "C"},
              {"rosterPlayerId": 73, "firstName": "Nazem", "surname": "Kadri", "position": "C"},
              {"rosterPlayerId": 8, "firstName": "Valeri", "surname": "Nichushkin", "position": "RW"},
              {"rosterPlayerId": 5, "firstName": "Cale", "surname": "Makar", "position": "D"},
              {"rosterPlayerId": 33, "firstName": "Taylor", "surname": "Makar", "position": "LW"}]
    users = [{"userId": 1, "name": "Tommy", "color": "red"}, {"userId": 2, "name": "Janko", "color": "yellow"},
             {"userId": 3, "name": "Majlo", "color": "blue"}, {"userId": 5, "name": "Miso", "color": "green"}]
    script = [{"period": "1st", "clock": "13:20", "score": "1 1", "panel": "COL\n\nLW B.NELSON\n\nC  N.KADRI b\nRW V.NICHUSHKIN. ~"},
              {"period": "1st", "clock": "13:20", "score": "1 1"}]
    w, _ = watcher_with(script, tmp_path, seen=None)
    w.context = {"users": users, "roster": roster, "hostedIsHome": True}
    w.user_colors = {u["userId"]: u["color"] for u in users}
    for _ in script:
        w.tick()
    assert {uid: m["rosterPlayerId"] for uid, m in w.user_players.items()} == {3: 6, 2: 73, 1: 8}
    assert w._user_by_memory(73) == 2


def test_an_incomplete_panel_assigns_nobody(tmp_path):
    roster = [{"rosterPlayerId": 35, "firstName": "Logan", "surname": "O'Connor", "position": "RW"},
              {"rosterPlayerId": 16, "firstName": "Jack", "surname": "Drury", "position": "C"}]
    users = [{"userId": 1, "name": "Tommy", "color": "red"}, {"userId": 2, "name": "Janko", "color": "yellow"},
             {"userId": 3, "name": "Majlo", "color": "blue"}]
    script = [{"period": "1st", "clock": "16:08", "score": "1 0", "panel": "COL\nLW L. O'CONNOR\nC J. DRURY\nPKF 1"}]
    w, _ = watcher_with(script, tmp_path, seen=None)
    w.context = {"users": users, "roster": roster, "hostedIsHome": True}
    w.user_colors = {u["userId"]: u["color"] for u in users}
    w.tick()
    assert w.user_players == {}


def test_goal_card_over_the_scorer_names_him_when_the_banner_is_missed(tmp_path):
    # The big GOAL banner top left, then the card floating over the scorer ('GOAL N. MACKINNON C#29'),
    # replays, and the new score; the banner with the scorer's name was never read.
    script = [{"period": "2nd", "clock": "11:30", "score": "1 1"}, {"period": "2nd", "clock": "11:23", "score": "1 1"},
              {"period": "2nd", "banner": "GOAL"}, {"period": "2nd", "card": "aie nen"},
              {"period": "2nd", "card": "GOAL N. MACKINNON C#29 Mae"}] \
        + [{"period": "2nd"}] * 30 + [{"period": "2nd", "clock": "11:23", "score": "2 1"}] * 2
    w, _ = watcher_with(script, tmp_path)
    clock = [0.0]
    w.now = lambda: clock[0]
    for _ in script:
        w.tick()
        clock[0] += 1
    s = w.questions.open()[0].suggestion
    assert s["rosterPlayerId"] == 1 and s["userId"] == 10


def test_an_assist_cut_to_three_letters_is_the_only_player_starting_so(tmp_path):
    w = FrameWatcher(lambda: None, RegionStore(tmp_path / "r.json"), QuestionQueue())
    w.context = {"users": [], "roster": [{"rosterPlayerId": 73, "firstName": "Nazem", "surname": "Kadri"},
                                         {"rosterPlayerId": 31, "firstName": "Brett", "surname": "Kulak"}]}
    assert w._resolve("KAD")["rosterPlayerId"] == 73
    assert w._resolve("K") is None


def test_assists_banner_read_on_the_frames_between(tmp_path):
    # Analysed once a second, five frames a second come in: the one-second assists banner is read in between.
    script = [{"period": "2nd", "clock": "15:45", "score": "0 0"}, {"period": "2nd", "clock": "15:40", "score": "0 0"},
              {"period": "2nd", "clock": "15:40", "score": "1 0"}, {"period": "2nd", "clock": "15:40", "score": "1 0"},
              {"period": "2nd", "banner": "MACKINNON\nGOAL[3]"}, {"period": "2nd", "banner": "ASSIST"}]
    w, _ = watcher_with(script, tmp_path)
    clock = [0.0]
    w.now = lambda: clock[0]
    for _ in script:
        w.tick()
        clock[0] += 1
    w.reader.current = {"banner": "MAKAR\nASSISTS"}
    w._burst_banner(frame_for({"banner": "x ASSIST"}, 9))
    s = w.questions.open()[0].suggestion
    assert s["rosterPlayerId"] == 1 and s["assists"] == [{"userId": 11, "rosterPlayerId": 2}]


def test_a_name_tag_under_a_ring_is_not_the_goal_card(tmp_path):
    script = [{"period": "2nd", "clock": "11:30", "score": "1 1"}, {"period": "2nd", "clock": "11:23", "score": "1 1"},
              {"period": "2nd", "banner": "GOAL"}, {"period": "2nd", "card": "PRESSURE MAKAR aie"}]
    w, _ = watcher_with(script, tmp_path)
    for _ in script:
        w.tick()
    assert not any(b.get("card") for b in w.parsed_banners)


def test_a_worse_later_read_of_the_goal_banner_does_not_hide_the_scorer(tmp_path):
    script = [{"period": "2nd", "clock": "12:30", "score": "0 0"}, {"period": "2nd", "clock": "12:26", "score": "0 0"},
              {"period": "2nd", "clock": "12:26", "score": "1 0"}, {"period": "2nd", "clock": "12:26", "score": "1 0"},
              {"period": "2nd", "banner": "MACKINNON AS\nGOAL[3]"}, {"period": "2nd", "banner": "M .\nGOAL"}]
    w, _ = watcher_with(script, tmp_path)
    for _ in script:
        w.tick()
    assert w.questions.open()[0].suggestion["rosterPlayerId"] == 1


def test_our_penalty_gets_the_player_from_the_penalty_screens(tmp_path):
    roster = [{"rosterPlayerId": 73, "firstName": "Nazem", "surname": "Kadri"},
              {"rosterPlayerId": 6, "firstName": "Brock", "surname": "Nelson"}]
    users = [{"userId": 2, "name": "Janko", "color": "yellow"}]
    board = {"period": "2nd", "score": "1 0"}
    script = [{**board, "clock": "16:14"}] + [{**board, "clock": "16:08", "pp_bottom": "POWER PLAY 2:00"}] * 2 \
        + [{"period": "2nd", "card": "ae KADR coLoRAPO"}, {"period": "2nd", "card": "TRI pPi 3:52 NAZEM"}]
    w, _ = watcher_with(script, tmp_path, seen=None)
    w.context = {"users": users, "roster": roster, "hostedIsHome": True}
    w.user_colors = {2: "yellow"}
    w.user_players = {2: {"rosterPlayerId": 73, "label": "Nazem Kadri", "at": 0.0}}
    for _ in script:
        w.tick()
    s = w.questions.open()[0].suggestion
    assert s["kind"] == "penalty" and s["rosterPlayerId"] == 73 and s["userId"] == 2


def test_five_on_three_during_a_power_play_is_a_second_penalty(tmp_path):
    board = {"period": "2nd", "score": "2 0"}
    script = [{**board, "clock": "18:50"}] + [{**board, "clock": "18:43", "pp_top": "POWER PLAY 2:00"}] * 3 \
        + [{**board, "clock": f"18:{30 - i:02d}", "pp_top": f"POWER PLAY 1:{45 - i:02d}"} for i in range(5)] \
        + [{**board, "clock": "17:45", "pp_top": "5ON3 1:02"}] * 3
    w, _ = watcher_with(script, tmp_path)
    clock = [0.0]
    w.now = lambda: clock[0]
    for _ in script:
        w.tick()
        clock[0] += 1
    assert [q.suggestion["kind"] for q in w.questions.open()] == ["opp_penalty", "opp_penalty"]


def test_end_screen_with_a_misread_digit_ends_the_match_without_a_goal(tmp_path):
    script = [{"period": "3rd", "clock": f"00:{40 - i:02d}", "score": "5 1"} for i in range(4)] \
        + [{"pause": "TENO OF GAME NYR 6 -COL1"}]
    w, changes = watcher_with(script, tmp_path)
    w.context = {**CTX, "match": {"homeTeamShortName": "COL", "awayTeamShortName": "NYR"}}
    w.home_first = False
    for _ in script:
        w.tick()
    assert ("final", "P3") in changes
    assert w.game.score == (5, 1) and w.questions.open() == []


def test_the_line_panel_outweighs_name_tags_read_later(tmp_path):
    w = FrameWatcher(lambda: None, RegionStore(tmp_path / "r.json"), QuestionQueue())
    w.context = {"users": [], "roster": []}
    w._panel_owner = {73: 2}                 # the panel put Kadri at C: yellow (Janko)
    w.now = lambda: 400.0
    w._ring_reads = [(390.0, 5, 73)] * 6     # later, green's tag was read as KADRI six times
    assert w._user_by_memory(73) == 2


def test_a_bare_surname_on_the_ice_is_not_the_penalised_player(tmp_path):
    # Name tags under the rings show bare surnames ('TOEWS'); the penalty screens show 'N. KADRI', '91 N. KADRI',
    # 'NAZEM KADRI' or 'KADRI C91'.
    roster = [{"rosterPlayerId": 73, "firstName": "Nazem", "surname": "Kadri"},
              {"rosterPlayerId": 17, "firstName": "Devon", "surname": "Toews"}]
    board = {"period": "2nd", "score": "1 0"}
    script = [{**board, "clock": "16:14"}] + [{**board, "clock": "16:08", "pp_bottom": "POWER PLAY 2:00"}] * 2 \
        + [{"period": "2nd", "card": "TOEWS MANSON"}, {"period": "2nd", "card": "TRIPPING 91 N. KADRI PENALTY 2:00"}]
    w, _ = watcher_with(script, tmp_path, seen=None)
    w.context = {"users": [], "roster": roster, "hostedIsHome": True}
    for _ in script:
        w.tick()
    assert w.questions.open()[0].suggestion["rosterPlayerId"] == 73
