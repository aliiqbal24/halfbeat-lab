"""Independently reconstruct the paired Halfbeat timing claim with Python 3.11+.

Run beside proof/, faster/ and voice/. No app imports, ML, network, or GPU.
This verifies recorded events and the deterministic policy, not model accuracy
or the original computer's timestamps. See also test_crossing.py.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
from statistics import median
import struct
import wave

ROOT = Path(__file__).resolve().parent
ROUTES = (
    ("Tuesday", "Thursday", "Friday"),
    ("Saturday", "Monday", "Wednesday"),
    ("Friday", "Sunday", "Tuesday"),
)
# Per-ending reference fixture, independent of the app's catalog function.
TAILS = {
    "change": ((875, 1),),
    "cancel": ((760, 2),),
    "finished": (),
    "same": ((860, 3),),
    "late": ((1500, 1),),
    "twice": ((775, 1), (825, 4)),
}
TICK = 32_000  # microseconds
MARK = '<script id="pairData" type="application/json">'


def require(condition, why):
    if not condition:
        raise ValueError(why)


def unique(pairs):
    record = dict(pairs)
    require(len(pairs) == len(record), "duplicate key in receipt")
    return record


def sample(root, number):
    """Assemble the scheduled PCM independently from mono 16 kHz clips."""
    require(1 <= number <= 144, "case number")
    voice, j = divmod(number - 1, 36)
    route, j = divmod(j, 12)
    kind, noise = divmod(j, 2)
    name = tuple(TAILS)[kind]
    a, b, c = ROUTES[route]
    expected = (b, "hold", a, a, b, c)[kind]
    pcm = bytearray()
    for gap, clip in ((256, 0), *TAILS[name]):
        pcm += bytes(32 * gap)
        with wave.open(str(root / "voice" / f"{route}{voice}-{clip}.wav"), "rb") as wav:
            require(wav.getparams()[:3] == (1, 2, 16000), "wrong source format")
            part = wav.readframes(wav.getnframes())
            require(len(part) == wav.getnframes() * 2 > 0, "incomplete clip")
            pcm += part
    pcm += bytes(64_000)
    pcm += bytes(-len(pcm) % 1024)
    if noise:
        state = 1
        for i, (v,) in enumerate(struct.iter_unpack("<h", pcm)):
            state = (1_664_525 * state + 1_013_904_223) % 2**32
            delta = (state // 65536) * 1536 // 65536 - 768
            struct.pack_into("<h", pcm, 2 * i, min(32767, max(-32768, v + delta)))
    return (sha256(pcm).hexdigest(), len(pcm) // 1024, name, expected,
            ("Bella", "Adam", "Isabella", "George")[voice], bool(noise))


def interpret(text):
    """Only this fixed study's cancellation phrases and weekday grammar."""
    require(isinstance(text, str) and text.strip(), "blank transcript")
    words = re.findall("[a-z]+", text.lower())
    if "cancel" in words or "do not book" in " ".join(words):
        return "hold"
    return next((w.title() for w in reversed(words) if w.title() in
                 ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")), "review")


def policy(cuts, results, frames):
    """Derive actions by interval arithmetic instead of executing the agent.

    Each sufficiently long silence [begin, next voice) generates one request
    after 16 quiet frames. A returned prefix expires as the next voice frame
    is processed. The earliest possible release is the later of its result
    frame and quiet frame 35. Expiry in that very frame wins the tie.
    """
    require(len(cuts) == len(results) == len(frames) > 0, "prefix count")
    labels = []
    chosen = None
    for i, ((req, voice), action, arrival) in enumerate(zip(cuts, results, frames)):
        require(arrival >= req, "result precedes request")
        if not i:
            labels.append((arrival, "commit", req, action, "immediate"))
        if chosen is not None:
            continue
        if arrival >= voice:
            labels.append((arrival, "stale", req, None, None))
            continue
        labels.append((arrival, "draft", req, action, None))
        release = max(arrival, req + 19)
        if release >= voice:
            labels.append((voice, "revoke", req, None, None))
        else:
            labels.append((release, "commit", req, action, "guard"))
            chosen = action
    require(chosen is not None, "no guarded decision")
    return chosen, labels


def check(record, sample_id, n):
    require(set(record) == {"audio", "ticks", "events", "duration"}, "receipt shape")
    require(record["audio"] == sample_id, "audio mismatch")
    ticks, log, end = (record[k] for k in ("ticks", "events", "duration"))
    require(isinstance(ticks, list) and len(ticks) == n and
            all(type(x) is int and x >= 0 for x in ticks), "frame clock")
    clock = [i * TICK + delay for i, delay in enumerate(ticks, start=1)] + [end]
    require(type(end) is int and all(a < b for a, b in zip(clock, clock[1:])), "frame order")
    require(isinstance(log, list) and log, "empty trace")
    schemas = {
        "voice": (), "quiet": (), "decode": ("request", "edge"),
        "decoded": ("request", "text", "action"), "draft": ("request", "action"),
        "revoke": ("request",), "stale": ("request",), "commit": ("request", "action", "mode"),
    }
    prev = -1
    for e in log:
        kind = e["event"]
        require(kind in schemas and set(e) == {"event", "frame", "us", *schemas[kind]}, "event shape")
        require(all(type(e[k]) is int for k in ("us", "frame", "edge", "request") if k in e),
                "event integer")
        t, f = e["us"], e["frame"]
        require(1 <= f <= n and clock[f-1] <= t <= clock[f] and prev <= t, "event clock")
        prev = t
    levels = [(e["event"], e["frame"]) for e in log if e["event"] in ("voice", "quiet")]
    require(levels and len(levels) % 2 == 0 and
            [k for k, _ in levels] == ["voice", "quiet"] * (len(levels)//2), "voice alternation")
    transitions = [t for _, t in levels]
    require(transitions == sorted(set(transitions)), "voice frame order")
    returns = [e for e in log if e["event"] == "decoded"]
    quiet = transitions[1::2]
    resume = transitions[2::2] + [n + 1]
    cuts = [(q + 15, v) for q, v in zip(quiet, resume) if v >= q + 16]
    require([(e["frame"], e["request"], e["edge"]) for e in log if e["event"] == "decode"] ==
            [(q, q, q - 16) for q, _ in cuts], "request schedule")
    require([e["request"] for e in returns] == [q for q, _ in cuts], "prefix results")
    actions = [interpret(e["text"]) for e in returns]
    require(actions == [e["action"] for e in returns], "transcript action")
    frames = [e["frame"] for e in returns]
    guard, labels = policy(cuts, actions, frames)
    require([(e["frame"], e["event"], e["request"], e.get("action"), e.get("mode"))
             for e in log if e["event"] in ("draft", "revoke", "stale", "commit")] == labels,
            "decision sequence")
    # The recorded experiment has one worker, at most one result per frame.
    # Require VAD before result collection, then the sandbox side effects.
    rank = {"revoke":0, "voice":1, "quiet":1, "decode":2, "decoded":3, "stale":5, "draft":5}
    order = [(e["frame"], rank.get(e["event"], 4 if e.get("mode") == "immediate" else 6)) for e in log]
    require(order == sorted(set(order)), "in-frame ordering")
    commitment = next(e for e in log if e.get("mode") == "guard")
    return dict(levels=levels, cuts=cuts, frames=frames, actions=actions, guard=guard,
                commit=commitment, returns=returns, events=log)


def compact(run):
    first = run["returns"][0]
    request, resumed = run["cuts"][0]
    voice = next(e for e in run["events"] if e["event"] == "voice" and e["frame"] == resumed)
    commit = run["commit"]
    require((first["us"] > voice["us"]) == (first["frame"] >= resumed), "voice order")
    require((commit["us"] < voice["us"]) == (commit["frame"] < resumed), "commit order")
    return dict(first=first["us"], firstFrame=first["frame"], resume=voice["us"],
                action=run["guard"], commit=commit["us"], commitFrame=commit["frame"],
                text=first["text"], final=run["returns"][-1]["text"], used=commit["request"])


def compare(number, sample_info, slow, fast):
    digest, n, kind, target, voice, noisy = sample_info
    a, b = check(slow, digest, n), check(fast, digest, n)
    for key in ("levels", "cuts", "actions"):
        require(a[key] == b[key], f"different {key}")
    require(a["actions"][-1] == target, "wrong final action")
    changed = a["guard"] != b["guard"]
    swap_a = policy(a["cuts"], a["actions"], b["frames"])[0]
    swap_b = policy(b["cuts"], b["actions"], a["frames"])[0]
    require((swap_a, swap_b) == (b["guard"], a["guard"]), "arrival swap")
    same = [e["text"] for e in a["returns"]] == [e["text"] for e in b["returns"]]
    row = None
    if kind == "late":
        large, tiny = compact(a), compact(b)
        require(not changed or large["text"] == tiny["text"], "different first transcript")
        require(tiny["commit"] < tiny["resume"] and tiny["action"] != target, "tiny timing")
        require((large["first"] > large["resume"]) == changed, "small timing")
        if changed:
            require(large["action"] == target and large["used"] != tiny["used"], "unexpected repair")
        else:
            require(large["commit"] < large["resume"], "unexplained match")
        row = dict(case=number, voice=voice, noisy=noisy, target=target, start=a["actions"][0],
                   frame=a["cuts"][0][1], request=a["cuts"][0][0], changed=changed,
                   tiny=tiny, small=large, swapSmall=swap_a, swapTiny=swap_b)
    return row, dict(pairs=1, requests=len(a["actions"]), exactTexts=int(same),
                     changed=int(changed), changedOutsideLate=int(changed and row is None),
                     fastErrors=int(b["guard"] != target), slowErrors=int(a["guard"] != target),
                     immediateErrors=int(a["actions"][0] != target))


def audit(root):
    root = Path(root)
    rows, counts = [], Counter()
    for d in ("proof", "faster"):
        require({s.name for s in (root / d).glob("*.json")} ==
                {f"{i:03d}.json" for i in range(1, 145)}, f"{d} file inventory")
    for i in range(1, 145):
        try:
            rec = [json.loads((root / d / f"{i:03}.json").read_text(), object_pairs_hook=unique)
                   for d in ("proof", "faster")]
            row, scores = compare(i, sample(root, i), *rec)
            if row:
                rows.append(row)
            counts.update(scores)
        except Exception as err:
            raise ValueError(f"call {i:03d} — {err}") from err
    require(len(rows) == 24 and counts == dict(pairs=144, requests=288, exactTexts=112,
            changed=21, changedOutsideLate=0, fastErrors=24, slowErrors=3, immediateErrors=96),
            f"published claim changed {dict(counts)}")
    return dict(counts=dict(counts), rows=rows)


def embedded(result):
    return json.dumps(result, separators=(",", ":"), sort_keys=True).replace("<", r"\u003c")


def validate_page(path, result, write=False):
    html = path.read_text()
    before, marker, rest = html.partition(MARK)
    old, end, after = rest.partition("</script>")
    require(marker and end and MARK not in rest, "missing or duplicate data location")
    data = embedded(result)
    if write:
        path.write_text(before + marker + data + end + after)
    else:
        require(old == data, "viewer contains stale data")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--timing", type=Path, default=ROOT)
    ap.add_argument("--page", type=Path, default=ROOT.parent / "crossing.html")
    ap.add_argument("--write", action="store_true", help="refresh the HTML data block")
    args = ap.parse_args()
    result = audit(args.timing)
    print("Each pair matches audio, voice transitions, requested frames and decoded actions.")
    print(result["counts"])
    for flag in (True, False):
        group = [r for r in result["rows"] if r["changed"] == flag]
        print("Differ" if flag else "Both wrong", " ".join(f'{r["case"]:03d}' for r in group))
        for m, k in (("tiny", "commit"), ("small", "first")):
            offsets = [r[m][k] - r[m]["resume"] for r in group]
            print(m, k, "relative to resumed voice in microseconds (min, median, max)",
                  min(offsets), median(offsets), max(offsets))
    print("Swapping only result arrival frames exchanges all 21 disagreements.")
    validate_page(args.page, result, args.write)
    print("Viewer data updated." if args.write else "Viewer data verified.")
