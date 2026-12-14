from __future__ import annotations

import argparse
import os
import sys
import threading
from pathlib import Path

import httpx

from .api import ApiError, NhlStatsClient
from .blackbox import FrameBuffer
from .config import load_config
from .obs import ObsBridge
from .outbox import Outbox
from .session import CommandError
from .ocr import ParallelReader, TesseractReader
from .runlog import RunLog
from .runner import MatchRunner, configure_watcher
from .video import VideoBridge, VideoSource, format_time, parse_time
from .vision import FrameWatcher, QuestionQueue, RegionStore
from .web import WebApp, start_web

HELP = """
Príkazy (Enter potvrdí). Čas z obrazovky môžeš pridať ako @12:34 kamkoľvek.
  g 2 mack        náš gól: používateľ č. 2, hráč podľa časti mena   (g 2 mack pp / sh)
  g 2 mack a 1 kadri a 3 rant   gól s asistenciami (najviac 2)
  f 2 makar w     bitka: w vyhral, l prehral, d nerozhodne (hráč je nepovinný)
  g               náš gól, strelca doplníš pri potvrdení
  o               gól súpera                                         (o pp / o sh)
  p 3 kadri       náš trest
  po              trest súpera
  so 1 rantanen   gól v nájazdoch (soo = nájazd súpera)
  n               ďalšia perióda (P1 → P2 → P3 → OT)
  end | end ot | end so    koniec zápasu
  x               zrušiť poslednú ešte neodoslanú udalosť
  s               stav: odoslané, čakajúce, potvrdené
  u               zoznam používateľov a súpiska
  h               pomoc,   q   koniec
"""


def _print_users(ctx: dict) -> None:
    print("\nPoužívatelia:")
    for i, u in enumerate(ctx["users"], 1):
        print(f"  {i}. {u['name']}" + (f"  [{u['position']}]" if u.get("position") else ""))
    print(f"Súpiska: {len(ctx['roster'])} hráčov, napr. "
          + ", ".join(p["surname"] for p in ctx["roster"][:8]) + (" …" if len(ctx["roster"]) > 8 else ""))


def _status(client: NhlStatsClient, outbox: Outbox, match_id: int) -> None:
    items = outbox.items
    failed = [i for i in items if i["error"]]
    print(f"Lokálne: {len(items)} udalostí, čaká na odoslanie {outbox.pending_count}, odmietnuté pri odoslaní {len(failed)}")
    for i in failed:
        print(f"  ! {i['event']['eventType']}: {i['error']}")
    try:
        proposals = client.proposals(match_id)
    except (httpx.HTTPError, ApiError) as exc:
        print(f"Server nedostupný: {exc}")
        return
    counts: dict[str, int] = {}
    for p in proposals:
        counts[p["status"]] = counts.get(p["status"], 0) + 1
    print("Na serveri: " + (", ".join(f"{k} {v}" for k, v in counts.items()) or "nič"))


def _match_ids(text: str | None) -> list[int] | None:
    if not text:
        return None
    try:
        return [int(x) for x in text.replace(" ", "").split(",") if x]
    except ValueError:
        sys.exit(f"--match: zadaj čísla zápasov oddelené čiarkou, napr. --match 101,102 (nie '{text}').")


def _connect(cfg, args) -> NhlStatsClient:
    try:
        client = NhlStatsClient(cfg.api.url, cfg.api.key)
        who = client.whoami()
    except ValueError as exc:
        sys.exit(str(exc))
    except ApiError as exc:
        sys.exit(f"API kľúč nefunguje ({exc}). Skontroluj ho v NHLStats.")
    except httpx.HTTPError as exc:
        sys.exit(f"Server {cfg.api.url} nie je dostupný: {exc}")
    print(f"Pripojené k {cfg.api.url} ako '{who['name']}'.")
    if args.test:
        print("TESTOVACÍ REŽIM: udalosti idú iba ako návrhy, potvrdíš ich v detaile zápasu.")
    else:
        print("OSTRÝ REŽIM: udalosti sa zapisujú priamo do NHLStats (opraviť ich vieš v detaile zápasu).")
    return client


def run(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["label"]:
        from .label import run_label
        return run_label(argv[1:])
    if argv[:1] == ["offline-export"]:
        from .offline import run_export
        return run_export(argv[1:])
    parser = argparse.ArgumentParser(prog="nhlcollector", description="Zápis udalostí zápasu do NHLStats.",
                                     epilog="Označovanie hitov a bitiek na nahrávke: nhlcollector label <video>")
    parser.add_argument("--config", type=Path, default=Path("config.toml"))
    parser.add_argument("--match", help="Id zápasu alebo zoznam v poradí, ako idú za sebou (101,102,103). "
                                        "Inak sa ďalší zápas zistí z NHLStats.")
    parser.add_argument("--test", action="store_true",
                        help="Testovací režim: udalosti idú do NHLStats iba ako návrhy na potvrdenie.")
    parser.add_argument("--video", type=Path, help="Prehrať nahrávku namiesto obrazu z OBS (potrebuje ffmpeg).")
    parser.add_argument("--speed", type=float, default=1.0,
                        help="Rýchlosť prehrávania videa (1 = reálny čas, 4 = 4× rýchlejšie, 0 = čo najrýchlejšie).")
    parser.add_argument("--start", default="0", help="Začať video od času, napr. 1:23:45.")
    parser.add_argument("--step", type=float, default=1.0, help="Sekundy videa medzi analyzovanými snímkami (scoreboard).")
    parser.add_argument("--ring-fps", type=float, default=2.5,
                        help="Koľkokrát za sekundu videa čítať krúžky a mená pod nimi (0 = iba s scoreboardom).")
    parser.add_argument("--auto-after", type=float, default=20.0,
                        help="Po koľkých sekundách (hry) sa tip appky zapíše sám, ak ho nik neopraví (0 = nikdy).")
    parser.add_argument("--clip-fps", type=float, default=5.0,
                        help="Čierna skrinka: snímky za sekundu držané v pamäti pre klipy pri udalostiach (0 = vypnutá).")
    parser.add_argument("--clip-seconds", type=float, default=60.0,
                        help="Koľko sekúnd obrazu drží čierna skrinka (klip pri udalosti: 20 s pred, 10 s po).")
    parser.add_argument("--no-verify", action="store_true",
                        help="Neoverovať tímy na obrazovke (zapisovať do ďalšieho zápasu hneď).")
    parser.add_argument("--port", type=int, default=8787, help="Port lokálnej stránky (0 = vypnutá)")
    parser.add_argument("--auto-fights", action="store_true",
                        help="Zapisovať bitky automaticky (bez toho iba otázka na stránke; rozpoznávanie bitiek "
                             "ešte nie je overené).")
    parser.add_argument("--ocr-threads", type=int, default=4,
                        help="Koľko čítaní textu naraz (jadrá procesora); 1 = jedno po druhom. OBS potrebuje "
                             "zvyšok, takže nedávaj viac ako polovicu jadier.")
    parser.add_argument("--offline", nargs="?", const="", default=None, metavar="SUBOR",
                        help="Bez NHLStats: všetko sa zistí z videa (tímy, krúžky, hráči), udalosti iba do výstupu "
                             "behu. Voliteľný súbor (JSON) môže doplniť používateľov a súpisku.")
    args = parser.parse_args(argv)

    cfg = load_config(args.config)
    if args.offline is not None:
        from .offline import load_or_template
        client = load_or_template(Path(args.offline) if args.offline else None)
        source = f"zo súboru {args.offline}" if args.offline else "z videa (krúžok = používateľ, hráči spod krúžkov)"
        print(f"BEZ BACKENDU: používatelia a hráči {source}; zápasy podľa tímov na scoreboarde"
              f"{' (v poradí z --match)' if args.match else ''}. Udalosti sa ukladajú iba do výstupu behu "
              "(summary.txt, events.jsonl).")
    else:
        client = _connect(cfg, args)

    # With the black box, frames come in at --clip-fps and every n-th is analysed (--step seconds apart).
    frame_step = 1 / args.clip_fps if args.clip_fps > 0 else args.step
    analyze_every = max(1, round(args.step / frame_step))
    video = None
    if args.video:
        video = VideoSource(args.video, step=frame_step, start=parse_time(args.start))
        bridge = VideoBridge(video, cfg.data_dir)
        if not bridge.connect():
            sys.exit(f"Video sa nedá otvoriť: {bridge.error}")
        print(f"Video {args.video.name}: {format_time(video.duration)}, od {format_time(video.start)}, "
              f"rýchlosť {'čo najvyššia' if args.speed <= 0 else f'{args.speed:g}×'}.")
    else:
        bridge = ObsBridge(cfg.obs, cfg.data_dir)
        if bridge.connect():
            print("OBS pripojené: obraz pre rozpoznávanie a screenshot pri každej udalosti.")
        else:
            print(f"OBS nepripojené ({bridge.error}), bez obrazu sa dá zapisovať iba ručne.")

    # Each Tesseract on one core: several run at once (--ocr-threads) and the rest stays free for OBS.
    os.environ.setdefault("OMP_THREAD_LIMIT", "1")
    reader = ParallelReader(TesseractReader(), threads=args.ocr_threads)
    questions = QuestionQueue()
    watcher = FrameWatcher(bridge.grab_frame, RegionStore(cfg.data_dir / "regions.json"), questions, reader=reader)
    watcher.count_goals = True  # the score by counting goals (digit pictures), not by reading the digits
    watcher.analyze_every = analyze_every
    if args.ring_fps > 0 and args.clip_fps > 0:
        # Names under the rings need many looks: read the rings on in-between frames too.
        watcher.ring_frames = max(1, round(args.clip_fps / args.ring_fps))
        watcher.ring_every = 1
    watcher.interval = frame_step
    if args.clip_fps > 0:
        watcher.buffer = FrameBuffer(seconds=args.clip_seconds)
    if video:
        watcher.now = video.now
        questions.clock = video.now
        watcher.interval = 0 if args.speed <= 0 else frame_step / args.speed
        video.on_seek = watcher.forget_game
    log = RunLog(cfg.data_dir, position=(lambda: video.position) if video else (lambda: None))
    # A replay keeps its outboxes in the run folder: re-running a recording starts clean.
    data_dir = log.dir if video else cfg.data_dir
    runner = MatchRunner(client, watcher, bridge, data_dir=data_dir, log=log, apply=not args.test,
                         match_ids=_match_ids(args.match), verify=not args.no_verify, auto_after=args.auto_after,
                         home_first=cfg.vision.home_first, team_aliases=cfg.teams,
                         configure=lambda w, ctx: configure_watcher(w, ctx, cfg, log.say), video=video)
    runner.auto_fights = args.auto_fights
    if reader.available:
        print("Čítanie scoreboardu (OCR) zapnuté.")
    else:
        print(f"Čítanie scoreboardu vypnuté ({reader.error}). Pozri README, časť OCR.")
    if not watcher.pillow:
        print("Rozpoznávanie z obrazu je vypnuté: chýba Pillow (pip install -e \".[vision]\").")
    print(f"Výstup behu (log, čítania OCR, snímky): {log.dir}")
    try:
        runner.start()
    except (httpx.HTTPError, ApiError) as exc:
        sys.exit(f"Ďalší zápas sa nepodarilo zistiť: {exc}")

    stop = threading.Event()

    def background_flush() -> None:
        while not stop.wait(15):
            runner.flush_all()

    threading.Thread(target=background_flush, daemon=True).start()
    watcher.start()
    server = None
    if args.port:
        try:
            server = start_web(WebApp(None, watcher, runner, speed=args.speed), args.port)
            print(f"Lokálna stránka: http://localhost:{args.port}  (obraz, sledované oblasti, stav)")
        except OSError as exc:
            print(f"Lokálnu stránku sa nepodarilo spustiť na porte {args.port}: {exc}")
    print(HELP)

    try:
        while not runner.ended.is_set():
            try:
                line = input(f"[{runner.recorder.session.period_label if runner.recorder else runner.state}] > ").strip()
            except EOFError:
                # No keyboard (e.g. started from a script): keep going until the video or the matches end.
                runner.ended.wait()
                break
            cmd = line.split()[0].lower() if line else ""
            if cmd in ("q", "quit", "exit"):
                break
            if cmd in ("h", "?", "help"):
                print(HELP)
                continue
            recorder = runner.recorder
            if recorder is None:
                if line:
                    print(f"  {runner.error or 'Zápas ešte nezačal: čakám, kým sa objaví na obrazovke.'}")
                continue
            if cmd == "u":
                _print_users(recorder.ctx)
                continue
            if cmd == "s":
                recorder.flush()
                _status(client, recorder.outbox, recorder.match_id)
                continue
            if cmd == "x":
                pending = [i for i in recorder.outbox.items if not i["sent"]]
                if pending and recorder.outbox.remove_unsent(pending[-1]["event"]["clientEventId"]):
                    print("  zrušené")
                else:
                    print("  nič na zrušenie (odoslané udalosti oprav v NHLStats)")
                continue
            try:
                event, display = recorder.record(line)
            except CommandError as exc:
                print(f"  {exc}")
                continue
            if event is None:
                continue
            print(f"  ✓ {event['eventType']}" + (" súpera" if event["isOpponent"] else "")
                  + (f" – {display}" if display else "")
                  + (f" ({event['eventSubtype']})" if event.get("eventSubtype") else ""))
            if recorder.last_flush_error:
                print(f"  (neodoslané, skúsim znova: {recorder.last_flush_error})")
    finally:
        stop.set()
        watcher.stop()
        if watcher.buffer is not None:
            watcher.buffer.flush()
        if video:
            video.close()
        if server:
            server.shutdown()
        runner.flush_all()
        if runner.pending_count:
            print(f"Pozor: {runner.pending_count} udalostí ešte nie je odoslaných. "
                  "Pri živom zápase sa odošlú pri ďalšom spustení.")
        print(f"Výstup behu: {log.dir}")
        client.close()


def main() -> None:
    try:
        run()
    except KeyboardInterrupt:
        print()


if __name__ == "__main__":
    main()
