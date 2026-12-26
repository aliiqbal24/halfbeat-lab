"""Native-rate local replay. No network, labels or future audio in the agent."""

import argparse
import json
from hashlib import sha256
from pathlib import Path
from time import perf_counter_ns, sleep

from calls import audio, catalog


def run(pcm, create):
    events = []

    def now():
        return (perf_counter_ns() - start) // 1000

    def record(kind, **data):
        events.append(dict(us=now(), event=kind, **data))

    client = create(record)
    ticks = []
    start = perf_counter_ns()
    for offset in range(0, len(pcm), 1024):
        due = (offset // 1024 + 1) * 32000
        while (pause := due - now()) > 0:
            sleep(pause / 1e6)
        ticks.append(now() - due)
        client.accept(pcm[offset : offset + 1024])
    client.finish()
    return {
        "audio": sha256(pcm).hexdigest(),
        "ticks": ticks,
        "events": events,
        "duration": now(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--case", type=int, nargs="+", choices=range(1, len(catalog()) + 1)
    )
    parser.add_argument("--model", choices=["small.en", "tiny.en"], default="small.en")
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    if not 1 <= args.workers <= 8:
        parser.error("Use 1 to 8 workers")
    args.out.mkdir(parents=True, exist_ok=True)
    jobs = [row for row in catalog() if not args.case or row["case"] in args.case]
    from concurrent.futures import ProcessPoolExecutor

    with ProcessPoolExecutor(
        max_workers=args.workers, initializer=init, initargs=(args.model,)
    ) as pool:
        for case, trace in pool.map(replay, jobs):
            with open(args.out / f"{case:03}.json", "x") as f:
                json.dump(trace, f, separators=(",", ":"))
            print(
                case,
                [e["action"] for e in trace["events"] if e["event"] == "commit"],
                max(trace["ticks"]),
                flush=True,
            )


def init(model):
    global engine
    from agent import LocalASR

    engine = LocalASR(model)
    engine.transcribe(bytes(32000))


def replay(row):
    from agent import Agent

    return row["case"], run(audio(row), lambda record: Agent(engine, record))


if __name__ == "__main__":
    main()
