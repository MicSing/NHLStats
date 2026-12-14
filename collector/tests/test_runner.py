import io

from PIL import Image

from nhlcollector.runlog import RunLog
from nhlcollector.runner import MatchRunner, confidence, describe_event, local_details
from nhlcollector.vision import FrameWatcher, QuestionQueue, RegionStore

USERS = [{"userId": 10, "name": "Michal", "position": "C"}, {"userId": 11, "name": "Peter", "position": "LD"}]
ROSTER = [{"rosterPlayerId": 1, "firstName": "Nathan", "surname": "MacKinnon", "position": "C"},
          {"rosterPlayerId": 2, "firstName": "Cale", "surname": "Makar", "position": "D"}]
MATCHES = {
    101: {"id": 101, "matchNumber": 1, "homeTeamShortName": "ITC", "awayTeamShortName": "WIZ"},
    102: {"id": 102, "matchNumber": 2, "homeTeamShortName": "WIZ", "awayTeamShortName": "ITC"},
}


class FakeClient:
    def __init__(self):
        self.submitted: list[tuple[int, dict, bool]] = []

    def next_match(self, exclude=None):
        return next((m for i, m in MATCHES.items() if i not in (exclude or [])), None)

    def context(self, match_id):
        return {"match": MATCHES[match_id], "hostedIsHome": True, "users": USERS, "roster": ROSTER}

    def submit_events(self, match_id, events, *, apply=False):
        self.submitted += [(match_id, e, apply) for e in events]
        return [{"clientEventId": e["clientEventId"], "proposalId": i, "duplicate": False, "error": None,
                 "applied": apply} for i, e in enumerate(events)]


class NoCapture:
    media_dir = None

    def capture(self, label):
        return None


class FakeReader:
    available = True

    def __init__(self, script):
        self.script = iter(script)
        self.current = {}

    def read(self, image, region, mode):
        if region.name == "period":
            self.current = next(self.script, {})
        return self.current.get(region.name)


def jpeg(shade):
    buf = io.BytesIO()
    Image.new("RGB", (320, 180), (shade, shade, shade)).save(buf, "JPEG")
    return buf.getvalue()


def run(script, tmp_path, **kw):
    frames = iter([jpeg(20 + 40 * bool(s.get("banner"))) for s in script])
    clock = {"t": 1000.0}
    watcher = FrameWatcher(lambda: next(frames, None), RegionStore(tmp_path / "r.json"),
                           QuestionQueue(clock=lambda: clock["t"]), reader=FakeReader(script))
    watcher.now = lambda: clock["t"]
    watcher.teams_every = 1
    client = FakeClient()
    said = []
    log = RunLog(tmp_path, echo=said.append)
    runner = MatchRunner(client, watcher, bridge=NoCapture(), data_dir=tmp_path, log=log, apply=kw.pop("apply", True),
                         auto_after=kw.pop("auto_after", 5), **kw)
    runner.start()
    for _ in script:
        watcher.tick()
        clock["t"] += 1
    return runner, client, said


BOARD = {"teams": "ITC WIZ", "period": "1st", "clock": "20:00", "score": "0 0"}


def test_other_teams_on_screen_are_an_error_and_nothing_is_recorded(tmp_path):
    script = [{**BOARD, "teams": "TOR MTL"}] * 10
    runner, client, said = run(script, tmp_path)
    assert runner.state == "waiting"
    assert runner.error and "TOR – MTL" in runner.error and "#1 ITC – WIZ" in runner.error
    assert sum("CHYBA" in s for s in said) == 1  # reported once, not every second
    assert client.submitted == []


def test_away_team_on_top_is_read_from_the_abbreviations(tmp_path):
    # Match 101 is ITC (home) – WIZ; the scoreboard shows WIZ on top: the top score is WIZ's.
    swapped = {**BOARD, "teams": "WIZ ITC"}
    script = [swapped] * 12 + [{**swapped, "score": "1 0"}] * 12  # swapped needs 8 reads to be sure
    runner, client, said = run(script, tmp_path)
    assert runner.state == "active" and runner.recorder.match_id == 101 and runner.watcher.home_first is False
    assert any("WIZ hore" in s for s in said)
    goals = [e for _, e, _ in client.submitted if e["eventType"] == "Goal"]
    assert len(goals) == 1 and goals[0]["isOpponent"]


def test_matching_teams_start_the_match_and_goals_are_written_automatically(tmp_path):
    script = [BOARD] * 3 + [
        {**BOARD, "clock": "15:00"},
        {**BOARD, "clock": "14:59"},
        {**BOARD, "clock": "14:58", "score": "1 0"},
        {**BOARD, "clock": "14:58", "score": "1 0"},
        {**BOARD, "clock": "14:57", "score": "1 0", "banner": "GOAL MACKINNON  Assist: MAKAR"},
    ] + [{**BOARD, "clock": "14:50", "score": "1 0"}] * 6
    runner, client, said = run(script, tmp_path)
    assert runner.state == "active" and runner.recorder.match_id == 101
    goals = [e for _, e, _ in client.submitted if e["eventType"] == "Goal"]
    assert len(goals) == 1
    goal = goals[0]
    # No ring was seen with MacKinnon or Makar, so no user is guessed (not by position either): they are
    # computer-controlled teammates, the goal and the assist are written as AI (player, no user).
    assert goal["userId"] is None and goal["rosterPlayerId"] == 1
    assert goal["assists"] == [{"userId": None, "rosterPlayerId": 2}]
    assert goal["gameClock"] == "14:58" and goal["confidence"] == "Low"
    summary_line = next(s for s in said if "Gól" in s and "✓" in s)
    assert "Nathan MacKinnon" in summary_line and "Cale Makar" in summary_line
    assert all(apply for _, _, apply in client.submitted)  # live mode writes directly
    assert any("Začal sa zápas #1" in s for s in said)


def test_test_mode_only_proposes(tmp_path):
    script = [BOARD] * 5 + [{**BOARD, "score": "0 1"}] * 8
    _, client, _ = run(script, tmp_path, apply=False)
    assert client.submitted and not any(apply for _, _, apply in client.submitted)
    assert any(e["eventType"] == "Goal" and e["isOpponent"] for _, e, _ in client.submitted)


def test_final_moves_on_to_the_next_match(tmp_path):
    script = [BOARD] * 3 + [{**BOARD, "period": "3rd", "clock": "0:01"}] * 2 \
        + [{**BOARD, "period": "Final", "clock": ""}] * 4 \
        + [{**BOARD, "teams": "WIZ ITC", "period": "1st", "clock": "20:00"}] * 4
    runner, client, said = run(script, tmp_path)
    assert runner.finished_ids == [101]
    assert any(e["eventType"] == "MatchEnd" and m == 101 for m, e, _ in client.submitted)
    assert runner.state == "active" and runner.recorder.match_id == 102
    assert (runner.log.dir / "summary.txt").read_text(encoding="utf-8").startswith("Zápas #1 ITC – WIZ")


def test_explicit_match_list_and_end_of_list(tmp_path):
    script = [{**BOARD, "teams": "WIZ ITC"}] * 3
    runner, _, said = run(script, tmp_path, match_ids=[102])
    assert runner.recorder.match_id == 102
    runner.finished_ids.append(102)
    runner._advance()
    assert runner.state == "done" and runner.ended.is_set()


def test_readings_and_frames_are_logged_for_tuning(tmp_path):
    runner, _, _ = run([BOARD] * 3, tmp_path)
    lines = (runner.log.dir / "readings.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 3 and '"teams": "ITC WIZ"' in lines[0]
    assert any(p.name.endswith("teams-sample.jpg") or "teams" in p.name for p in runner.log.frames.iterdir())


def test_recorded_events_get_a_black_box_clip(tmp_path):
    from nhlcollector.blackbox import FrameBuffer

    script = [BOARD] * 5 + [{**BOARD, "score": "0 1"}] * 8
    frames = iter([jpeg(20) for _ in script])
    clock = {"t": 1000.0}
    watcher = FrameWatcher(lambda: next(frames, None), RegionStore(tmp_path / "r.json"),
                           QuestionQueue(clock=lambda: clock["t"]), reader=FakeReader(script))
    watcher.now = lambda: clock["t"]
    watcher.buffer = FrameBuffer(seconds=30, ffmpeg=None)
    runner = MatchRunner(FakeClient(), watcher, NoCapture(), data_dir=tmp_path, log=RunLog(tmp_path, echo=lambda m: None),
                         apply=True, auto_after=5)
    runner.start()
    for _ in script:
        watcher.tick()
        clock["t"] += 1
    watcher.buffer.flush()
    clips = sorted(p.name for p in (tmp_path / "match-101" / "clips").iterdir())
    assert any(name.endswith("-goal") for name in clips)


def test_confidence():
    assert confidence({"kind": "opp_goal"}) == "High"
    assert confidence({"kind": "goal", "userId": 1, "rosterPlayerId": 2, "userSure": True}) == "High"
    assert confidence({"kind": "goal", "userId": 1, "rosterPlayerId": 2, "userSure": False}) == "Medium"
    assert confidence({"kind": "goal"}) == "Low"


def test_fight_confidence_is_never_high():
    from nhlcollector.runner import confidence
    assert confidence({"kind": "fight", "userId": 1, "rosterPlayerId": 2, "fightOutcome": "Won", "userSure": True}) == "Medium"
    assert confidence({"kind": "fight", "userId": 1, "fightOutcome": "Lost", "userSure": False}) == "Low"


class FakeVideo:
    """Video position follows the test clock: second 0 of the file is clock 1000."""
    error, finished = None, False

    def __init__(self, clock):
        self.clock = clock

    @property
    def position(self):
        return self.clock["t"] - 1000.0


def test_written_events_are_kept_with_the_video_time_they_were_seen(tmp_path):
    import json

    script = [BOARD] * 5 + [{**BOARD, "score": "0 1"}] * 8
    frames = iter([jpeg(20) for _ in script])
    clock = {"t": 1000.0}
    watcher = FrameWatcher(lambda: next(frames, None), RegionStore(tmp_path / "r.json"),
                           QuestionQueue(clock=lambda: clock["t"]), reader=FakeReader(script))
    watcher.now = lambda: clock["t"]
    runner = MatchRunner(FakeClient(), watcher, NoCapture(), data_dir=tmp_path, log=RunLog(tmp_path, echo=lambda m: None),
                         apply=True, auto_after=5, video=FakeVideo(clock))
    runner.start()
    for _ in script:
        watcher.tick()
        clock["t"] += 1
    rows = [json.loads(x) for x in (runner.log.dir / "events.jsonl").read_text(encoding="utf-8").splitlines()]
    goal = next(r for r in rows if r["type"] == "Goal")
    # The score changed at second 5–6 of the video; it was written 5 s later, but kept with the moment it was seen.
    assert 5 <= goal["t"] <= 7 and goal["opponent"] and goal["match"] == 101


def test_the_event_text_names_users_with_ring_colours_strength_and_minus():
    goal = {"kind": "goal", "whoLabel": "Michal (žltý, Nathan Roy)", "assistWho": ["Jano (zelený, Cale Makar)"],
            "strength": "PP"}
    assert describe_event(goal) == "Michal (žltý, Nathan Roy), asist. Jano (zelený, Cale Makar) · v presilovke"
    against = {"kind": "opp_goal", "strength": "PP", "minusFor": [11], "minusLabels": ["Peter (modrý, Cale Makar)"]}
    assert describe_event(against) == "súper v presilovke · mínus: Peter (modrý, Cale Makar)"
    fight = {"kind": "fight", "whoLabel": "Michal (žltý, Nathan Roy)", "fightOutcome": "Won", "opponentLabel": "KADRI"}
    assert describe_event(fight) == "Michal (žltý, Nathan Roy): vyhral (proti KADRI)"
    assert describe_event({"kind": "opp_goal", "strength": "EV"}) is None
    assert local_details(against) == {"_strength": "PP", "_minusFor": [11], "_minus": ["Peter (modrý, Cale Makar)"]}


def test_events_jsonl_keeps_who_colours_and_minus(tmp_path):
    import json

    log = RunLog(tmp_path, echo=lambda m: None)
    log.event(1, {"eventType": "Goal", "isOpponent": True, "goalType": "PowerPlay", "_strength": "PP",
                  "_minusFor": [11], "_minus": ["Peter (modrý, Cale Makar)"]}, 12.5)
    row = json.loads((log.dir / "events.jsonl").read_text().splitlines()[0])
    assert row["strength"] == "PP" and row["minusFor"] == [11] and row["minus"] == ["Peter (modrý, Cale Makar)"]


def test_a_fight_without_a_winner_is_kept_in_events_jsonl_at_the_match_end(tmp_path):
    import json

    runner, client, said = run([BOARD] * 3, tmp_path)
    assert runner.state == "active"
    runner.watcher.questions.ask("fight", "Bitka?", b"", {"kind": "fight", "userId": 10, "fightOutcome": None,
                                                          "whoLabel": "Michal (žltý, Nathan MacKinnon)", "clock": "12:00"})
    runner._finish()
    assert not [e for _, e, _ in client.submitted if e["eventType"] == "Fight"]  # no outcome: not written
    rows = [json.loads(x) for x in (runner.log.dir / "events.jsonl").read_text().splitlines()]
    fight = next(r for r in rows if r["type"] == "Fight")
    assert fight["fightOutcome"] is None and fight["who"] == "Michal (žltý, Nathan MacKinnon)"
    assert any("Bitka bez výsledku" in s for s in said)


def test_first_period_starts_when_the_match_is_recognised(tmp_path):
    # The period label never reads: the match recognised from the start is in the 1st period.
    script = [{"teams": "ITC WIZ", "clock": "20:00", "score": "0 0"}] * 6
    _, client, _ = run(script, tmp_path)
    assert any(e["eventType"] == "PeriodChange" and e["eventSubtype"] == "P1" for _, e, _ in client.submitted)


def test_fights_are_not_written_automatically_until_fight_detection_is_checked(tmp_path):
    import json

    runner, client, said = run([BOARD] * 3, tmp_path)
    runner.watcher.questions.ask("fight", "Bitka?", b"", {"kind": "fight", "userId": 10, "rosterPlayerId": 1,
                                                          "fightOutcome": "Won", "whoLabel": "Michal", "clock": "12:00"})
    runner._auto_answer(force=False)
    runner._finish()
    assert not [e for _, e, _ in client.submitted if e["eventType"] == "Fight"]
    rows = [json.loads(x) for x in (runner.log.dir / "events.jsonl").read_text().splitlines()]
    assert any(r["type"] == "Fight" for r in rows)  # kept in the run output for checking
