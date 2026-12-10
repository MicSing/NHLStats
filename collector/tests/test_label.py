import json
import shutil
import subprocess
import urllib.request

import pytest

from nhlcollector.label import LabelStore, cut_clips, start_label_server


def test_store_adds_updates_and_removes(tmp_path):
    store = LabelStore(tmp_path / "labels" / "game.json")
    b = store.add(20.5, "hit", "red")
    a = store.add(3.0, "fight")
    assert [m["t"] for m in store.marks] == [3.0, 20.5]  # kept in video order
    store.update(a["id"], color="blue", kind="hit")
    assert LabelStore(tmp_path / "labels" / "game.json").marks[0] == {**a, "color": "blue", "kind": "hit"}
    assert store.remove(b["id"]) and len(store.marks) == 1
    with pytest.raises(ValueError):
        store.add(1, "dance")
    with pytest.raises(ValueError):
        store.add(1, "hit", "purple-ish")


def call(base, path, body=None, headers=None):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(base + path, data=data, headers={"Content-Type": "application/json", **(headers or {})})
    with urllib.request.urlopen(req) as resp:
        return resp.status, dict(resp.headers), resp.read()


def test_server_serves_ranges_and_marks(tmp_path):
    video = tmp_path / "game.mp4"
    video.write_bytes(bytes(range(256)) * 4)
    store = LabelStore(tmp_path / "game.json")
    server = start_label_server(video, store, 0)
    base = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        status, headers, body = call(base, "/video", headers={"Range": "bytes=10-19"})
        assert status == 206 and body == bytes(range(10, 20)) and headers["Content-Range"] == "bytes 10-19/1024"
        assert call(base, "/")[0] == 200
        _, _, raw = call(base, "/api/marks", {"t": 12.34, "kind": "hit"})
        mark = json.loads(raw)
        call(base, f"/api/marks/{mark['id']}", {"color": "green"})
        marks = json.loads(call(base, "/api/marks")[2])["marks"]
        assert marks == [{**mark, "color": "green"}]
    finally:
        server.shutdown()


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg nie je nainštalovaný")
def test_cut_clips(tmp_path):
    video = tmp_path / "game.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=duration=12:size=320x180:rate=25",
                    "-f", "lavfi", "-i", "sine=duration=12", "-pix_fmt", "yuv420p", "-shortest", str(video)], check=True)
    clips = cut_clips(video, [{"id": "ab", "t": 8.0, "kind": "hit", "color": "red"}], tmp_path / "out")
    assert clips[0].name == "0-00-08-hit-red-ab.mp4" and clips[0].stat().st_size > 0


def test_run_events_are_added_for_checking_and_reported(tmp_path):
    from nhlcollector.label import format_report, report

    events = tmp_path / "events.jsonl"
    rows = [
        {"t": 100.0, "type": "Goal", "opponent": False, "display": "Michal (Nathan MacKinnon)", "period": 1,
         "clock": "14:58", "confidence": "High", "clientEventId": "aaaaaaaaaaaa"},
        {"t": 300.0, "type": "Penalty", "opponent": False, "display": "Peter", "clientEventId": "bbbbbbbbbbbb"},
        {"t": 400.0, "type": "PeriodChange", "subtype": "P2", "clientEventId": "cccccccccccc"},
    ]
    events.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    store = LabelStore(tmp_path / "game.json")
    assert store.import_run(events) == 2 and store.import_run(events) == 0  # period changes are not checked; no twice
    goal = store.marks[0]
    assert goal["source"] == "collector" and goal["status"] is None and "MacKinnon" in goal["note"]
    store.update(goal["id"], status="ok")
    store.update(store.marks[1]["id"], status="wrong")
    store.add(104.0, "goal")    # the same goal, marked by hand too: not a miss
    store.add(800.0, "goal")    # a goal the Collector missed
    store.add(50.0, "hit", "red")
    rep = report(store.marks)
    assert rep["goal"] == {"found": 1, "ok": 1, "wrong": 0, "unchecked": 0, "missed": 1, "marked": 2}
    assert rep["penalty"]["wrong"] == 1 and rep["hit"]["marked"] == 1
    assert "vynechal 1" in format_report(rep)
    with pytest.raises(ValueError):
        store.update(goal["id"], status="maybe")
