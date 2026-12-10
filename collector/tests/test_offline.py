import json

import pytest

from nhlcollector.offline import OfflineClient, load_or_template
from nhlcollector.outbox import Outbox
from nhlcollector.runlog import RunLog
from nhlcollector.runner import MatchRunner
from nhlcollector.vision import FrameWatcher, QuestionQueue, RegionStore

from test_runner import BOARD, FakeReader, NoCapture, jpeg

DATA = {
    "hosted": "ITC",
    "users": [{"userId": 10, "name": "Michal", "position": "C"}],
    "roster": [{"rosterPlayerId": 1, "firstName": "Nathan", "surname": "MacKinnon", "position": "C"}],
    "matches": [{"id": 1, "home": "ITC", "away": "WIZ"}, {"id": 2, "home": "WIZ", "away": "ITC"}],
}


def test_matches_users_and_roster_come_from_the_file(tmp_path):
    path = tmp_path / "offline.json"
    path.write_text(json.dumps(DATA), encoding="utf-8")
    c = OfflineClient(path)
    assert c.next_match()["homeTeamShortName"] == "ITC" and c.next_match([1])["id"] == 2
    assert c.next_match([1, 2]) is None
    assert c.context(1)["hostedIsHome"] and not c.context(2)["hostedIsHome"]
    assert c.context(2)["users"][0]["name"] == "Michal" and c.context(2)["roster"][0]["surname"] == "MacKinnon"
    r = c.submit_events(1, [{"clientEventId": "a"}], apply=True)
    assert r[0]["offline"] and not r[0]["applied"] and c.submitted == [(1, {"clientEventId": "a"})]


def test_exported_contexts_are_used_as_they_are(tmp_path):
    path = tmp_path / "offline.json"
    ctx = {"match": {"id": 105, "homeTeamShortName": "COL", "awayTeamShortName": "ANA"}, "hostedIsHome": True,
           "users": [], "roster": []}
    path.write_text(json.dumps({"contexts": [ctx]}), encoding="utf-8")
    assert OfflineClient(path).context(105) == ctx


def test_missing_file_writes_a_template(tmp_path):
    path = tmp_path / "offline.json"
    with pytest.raises(SystemExit):
        load_or_template(path)
    assert OfflineClient(path).next_match()["id"] == 1  # the template itself is usable


def test_a_run_without_backend_keeps_the_events_locally(tmp_path):
    path = tmp_path / "offline.json"
    path.write_text(json.dumps(DATA), encoding="utf-8")
    client = OfflineClient(path)
    script = [BOARD] * 5 + [{**BOARD, "score": "0 1"}] * 8
    frames = iter([jpeg(20) for _ in script])
    clock = {"t": 1000.0}
    watcher = FrameWatcher(lambda: next(frames, None), RegionStore(tmp_path / "r.json"),
                           QuestionQueue(clock=lambda: clock["t"]), reader=FakeReader(script))
    watcher.now = lambda: clock["t"]
    log = RunLog(tmp_path, echo=lambda m: None)
    runner = MatchRunner(client, watcher, NoCapture(), data_dir=tmp_path, log=log, apply=True, auto_after=5)
    runner.start()
    for _ in script:
        watcher.tick()
        clock["t"] += 1
    runner.flush_all()
    assert any(e["eventType"] == "Goal" and e["isOpponent"] for _, e in client.submitted)
    items = Outbox(tmp_path / "match-1" / "outbox.json").items
    assert items and all(i.get("offline") for i in items)
    runner._finish()
    assert "uložené lokálne" in (log.dir / "summary.txt").read_text(encoding="utf-8")
