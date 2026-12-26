"""Time a trusted offline adapter. The harness owns the clock and the mock tool."""

import argparse
import importlib
import json
from hashlib import sha256
from pathlib import Path
from threading import Lock
from time import perf_counter_ns, sleep

from audit import grade
from calls import audio, catalog

ACTIONS = {
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
    "hold",
    "review",
}


def observe(pcm, factory):
    """factory(tool) returns an object with accept(PCM) and finish()."""
    if not pcm or len(pcm) % 1024:
        raise ValueError("Expected complete 32 ms chunks")
    actions = []
    ticks = []
    lock = Lock()
    opened = False

    def tool(action):
        with lock:
            if not opened or not ticks:
                raise RuntimeError("Dispatch outside playback")
            if action not in ACTIONS:
                raise ValueError("Unsupported mock booking")
            actions.append(
                {
                    "us": (perf_counter_ns() - start) // 1000,
                    "frame": len(ticks),
                    "action": action,
                }
            )

    client = factory(tool)
    start = perf_counter_ns()
    opened = True
    try:
        for off in range(0, len(pcm), 1024):
            due = start + (off // 1024 + 1) * 32_000_000
            while (delay := due - perf_counter_ns()) > 0:
                sleep(delay / 1e9)
            with lock:
                ticks.append((perf_counter_ns() - start) // 1000)
            client.accept(pcm[off : off + 1024])
        client.finish()
    finally:
        with lock:
            opened = False
    return {
        "pcm": sha256(pcm).hexdigest(),
        "arrivals": ticks,
        "actions": actions,
        "us": (perf_counter_ns() - start) // 1000,
    }


def check(receipt, pcm):
    """An empty tool log is unresolved. Later repairs never erase a dispatch."""

    def ensure(ok):
        if not ok:
            raise ValueError("Incomplete or inconsistent trace")

    ensure(set(receipt) == {"pcm", "arrivals", "actions", "us"})
    ensure(receipt["pcm"] == sha256(pcm).hexdigest())
    ticks, actions, end = receipt["arrivals"], receipt["actions"], receipt["us"]
    ensure(
        isinstance(actions, list)
        and isinstance(ticks, list)
        and ticks
        and len(ticks) * 1024 == len(pcm)
    )
    ensure(
        type(end) is int
        and all(type(t) is int and t >= 32000 * i for i, t in enumerate(ticks, 1))
    )
    ensure(ticks == sorted(ticks) and ticks[-1] <= end)
    cursor = frame = 0
    for event in actions:
        ensure(set(event) == {"us", "frame", "action"} and event["action"] in ACTIONS)
        i, t = event["frame"], event["us"]
        ensure(type(i) is int and 1 <= i <= len(ticks) and i >= frame)
        ensure(type(t) is int and max(cursor, ticks[i - 1]) <= t <= (ticks + [end])[i])
        frame, cursor = i, t
    # A hold or request for review cannot conceal an actual later booking.
    for event in actions:
        if event["action"] not in ("hold", "review"):
            return event["action"]
    return actions[0]["action"] if actions else "review"


def assess(trace, pcm, target):
    decision = check(trace, pcm)
    result = grade(decision, target)
    if result == "right" and len(trace["actions"]) > 1:
        return "multiple"
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("capture", "check"))
    parser.add_argument("path", type=Path)
    parser.add_argument(
        "--case", nargs="+", type=int, choices=range(1, len(catalog()) + 1)
    )
    parser.add_argument("--adapter", default="sample:open_call")
    args = parser.parse_args()
    jobs = {r["case"]: r for r in catalog() if not args.case or r["case"] in args.case}
    if args.operation == "capture":
        module, fn = args.adapter.split(":")
        factory = getattr(importlib.import_module(module), fn)
        args.path.mkdir(parents=True, exist_ok=False)
    else:
        expected = {f"{case:03}.json" for case in jobs}
        if {p.name for p in args.path.glob("*.json")} != expected:
            raise ValueError("Missing or additional cases")
    totals = {"right": 0, "wrong": 0, "blocked": 0, "review": 0, "multiple": 0}
    for case, row in jobs.items():
        pcm = audio(row)
        path = args.path / f"{case:03}.json"
        if args.operation == "capture":
            trace = observe(pcm, factory)
            with path.open("x") as f:
                json.dump(trace, f)
        else:
            trace = json.loads(path.read_text())
        category = assess(trace, pcm, row["target"])
        totals[category] += 1
        lag = max(t - 32000 * i for i, t in enumerate(trace["arrivals"], 1))
        print(
            f"{case:03} {category:7} {len(trace['actions'])} tool calls, max delivery lag {lag / 1000:.1f} ms",
            trace["actions"],
            flush=True,
        )
    print(json.dumps(totals))
    if totals["right"] != len(jobs):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
