"""Offline example release gate on the two saved Halfbeat studies. Python 3.11+.

python3 timing/release.py                           # blocked (1)
python3 timing/release.py --frames 51 --budget 1700 # replay within limits (0)
python3 timing/release.py --report                  # JSON evidence (0)
"""
import argparse
import json
from pathlib import Path
import sys

from crossing import check, embedded, require, sample, unique

ROOT = Path(__file__).resolve().parent
MODELS = {"tiny.en": "faster", "small.en": "proof"}
GRID = range(16, 61)
RECORDED = 35
TICK = 32_000
MARK = '<script id="study" type="application/json">'


def replay(record, frames):
    """Walk the recorded stream, applying voice transitions before same-frame results.

    No labels enter this function. Nominal silence starts at the last positive
    frame's audio boundary. A returned draft can be revoked until committed.
    """
    require(type(frames) is int and frames in GRID, "unsupported quiet interval")
    clock = [0] + [i * TICK + lag for i, lag in enumerate(record["ticks"], 1)]
    stop = len(clock)
    clock.append(record["duration"])
    transitions = {}
    results = {}
    for e in record["events"]:
        if e["event"] in ("quiet", "voice"):
            transitions[e["frame"]] = e["event"]
        elif e["event"] == "decoded":
            results[e["frame"]] = e
    edge = pending = None
    for i in range(1, stop):
        if transitions.get(i) == "voice":
            edge = pending = None
        if transitions.get(i) == "quiet":
            edge = i - 1
        event = results.get(i)
        if event and edge is not None and event["request"] == edge + 16:
            pending = event
        if pending and i - edge >= frames:
            # For a new policy we cannot know the exact microsecond at which a
            # tool would run. Preserve the observed schedule, including decoder
            # work draining after the final audio frame.
            return (pending["action"], i, pending["request"],
                    max(clock[i], pending["us"]), clock[i + 1])
    raise ValueError("no action in the recorded stream")


def p95(times):
    """Nearest rank. With 24 finished controls this is the 23rd observation."""
    require(bool(times), "no finished controls")
    return sorted(times)[(95 * len(times) - 1) // 100]


def load(root):
    paths = {f"{n:03}.json" for n in range(1, 145)}
    output = {name: [] for name in MODELS}
    for folder in MODELS.values():
        require({p.name for p in (root / folder).glob("*.json")} == paths, "receipt inventory")
    for i in range(1, 145):
        digest, size, kind, target, *_ = sample(root, i)
        pair = []
        for name, folder in MODELS.items():
            src = root / folder / f"{i:03}.json"
            rec = json.loads(src.read_text(), object_pairs_hook=unique)
            verified = check(rec, digest, size)
            pair.append([verified[k] for k in ("levels", "cuts", "actions")])
            observed = verified["commit"]
            choice, frame, request, lo, hi = replay(rec, RECORDED)
            require((choice, frame, request) ==
                    (observed["action"], observed["frame"], observed["request"]),
                    f"{name} {i:03} failed to reproduce recorded decision")
            require(lo <= observed["us"] <= hi, "observed booking outside its interval")
            final_edge = verified["levels"][-1][1] - 1
            item = (i, kind == "finished", target, final_edge * TICK, rec, observed)
            output[name].append(item)
        require(pair[0] == pair[1], f"unpaired inputs at {i:03}")
    return output


def measure(rows, frames):
    wrong, earliest, latest, shifts = [], [], [], []
    for case, finished, target, speech, rec, observed in rows:
        action, frame, _, lo, hi = replay(rec, frames)
        if action != target:
            wrong.append(case)
        if finished:
            if frames == RECORDED:
                lo = hi = observed["us"]
            earliest.append(lo - speech)
            latest.append(hi - speech)
            shifts.append(frame - observed["frame"])
    require(len(earliest) == 24, "finished sample size")
    return dict(frames=frames, wrong=wrong, lower=p95(earliest), upper=p95(latest),
                minShift=min(shifts), maxShift=max(shifts))


def report(root=ROOT):
    data = load(root)
    return {m: [measure(rows, f) for f in GRID] for m, rows in data.items()}


def verdict(point, budget_ms):
    if point["wrong"] or point["lower"] > budget_ms * 1000:
        return "BLOCK"
    if point["upper"] > budget_ms * 1000:
        return "UNCERTAIN"
    return "WITHIN LIMITS"


def page(results, write=False, path=ROOT.parent / "release.html"):
    before, marker, rest = path.read_text().partition(MARK)
    old, end, tail = rest.partition("</script>")
    require(marker and end and MARK not in rest, "missing or duplicated data block")
    packed = embedded(results)
    if write:
        path.write_text(before + marker + packed + end + tail)
    else:
        require(old == packed, "stale viewer data")


def latency(point):
    lo, hi = point["lower"], point["upper"]
    if lo == hi:
        return f"{lo/1000:.3f}"
    return f"{lo/1000:.3f}–{hi/1000:.3f}"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model", choices=MODELS, default="tiny.en")
    parser.add_argument("--frames", type=int, default=RECORDED, metavar="16..60",
                        help="minimum quiet frames at 32 ms per frame (default 35)")
    parser.add_argument("--budget", type=int, default=1200, help="absolute p95 ceiling in ms")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--report", action="store_true", help="export JSON instead of gating")
    output.add_argument("--refresh-page", action="store_true", help="regenerate viewer data only")
    args = parser.parse_args(argv)
    if args.frames not in GRID or args.budget < 1:
        parser.error("use 16..60 frames and a positive integer budget")
    study = report()
    if args.report:
        print(json.dumps({"unit": "microseconds", "frameMs": 32, "recordedFrames": 35,
                          "calls": 144, "finished": 24, "models": study}))
        return 0
    if args.refresh_page:
        page(study, write=True)
        return 0
    print("Halfbeat  /  Synthetic dispatch test")
    print("Reproduced all 288 recorded actions, requests and frames across two models.")
    print(f"Example limits: 0 wrong / 144, finished p95 <= {args.budget} ms (24 controls).")
    print("We measured 35 quiet frames. Other rows replay the saved schedule.")
    print("Model      Frames   Quiet     Wrong   p95 ms                  Decision")
    for name, pts in study.items():
        for k in sorted({32, RECORDED, 51, args.frames}):
            point = pts[k - GRID.start]
            selected = args.model == name and args.frames == k
            print(f"{'>' if selected else ' '} {name:8} {k:3}     {32*k:4} ms"
                  f"    {len(point['wrong']):2}     {latency(point):23} {verdict(point, args.budget)}")
    point = study[args.model][args.frames - GRID.start]
    decision = verdict(point, args.budget)
    print("Within limits:", sum(verdict(p, args.budget) == "WITHIN LIMITS"
                                for pts in study.values() for p in pts), "/ 90 settings")
    print(f"{decision}  {args.model}, {args.frames} quiet frames. Synthetic fixtures only.")
    if point["wrong"]:
        print("Wrong cases:", " ".join(f"{i:03}" for i in point["wrong"]))
    if args.frames != RECORDED:
        print("Calculated interval. Run the candidate on fresh data before drawing conclusions.")
    return 0 if decision == "WITHIN LIMITS" else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, TypeError, IndexError) as err:
        print(f"Invalid evidence: {err}", file=sys.stderr)
        sys.exit(2)
