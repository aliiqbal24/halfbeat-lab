"""Offline consistency checks. No model, browser or provider required."""

import itertools
import json
from hashlib import sha256
from statistics import median

from calls import HOME, audio, catalog
from intent import intent


def require(ok, why):
    if not ok:
        raise ValueError(why)


def grade(choice, target):
    if choice == "review":
        return "review"
    if choice == target:
        return "right"
    return "blocked" if choice == "hold" else "wrong"


def verify_markers(events, decoded, decisions):
    """Rebuild the lifecycle from the speech and completion records alone."""
    expected = []
    pending = None
    committed = False
    last_start = 0
    first = decoded[0]
    immediate = decisions["immediate"]
    require(events.index(immediate) == events.index(first) + 1, "First tool timing")
    for event in events:
        kind, f, req = event["event"], event["frame"], event.get("request")
        if kind in ("draft", "stale", "revoke"):
            continue
        if kind == "voice":
            last_start = f
            if pending is not None:
                expected.append(("revoke", f, pending))
                pending = None
        expected.append((kind, f, req))
        if kind == "commit" and event["mode"] == "guard":
            pending = None
            committed = True
        # The immediate tool is logged between the first transcript and
        # the guard's decision. Later transcripts go to the guard directly.
        if committed or not (
            event is immediate or (kind == "decoded" and event is not first)
        ):
            continue
        if last_start > req:
            expected.append(("stale", f, req))
        else:
            expected.append(("draft", f, req))
            pending = req
    actual = [(e["event"], e["frame"], e.get("request")) for e in events]
    require(actual == expected, "Incomplete or duplicated draft history")


def verify(trace, pcm):
    """Reconstruct all VAD boundaries, input clocks and sandbox decisions."""
    require(set(trace) == {"audio", "ticks", "events", "duration"}, "Unexpected fields")
    require(sha256(pcm).hexdigest() == trace["audio"], "Wrong PCM")
    ticks = trace["ticks"]
    require(
        len(ticks) * 1024 == len(pcm) and all(type(t) is int and t >= 0 for t in ticks),
        "Frame clock",
    )
    wall = [0] + [i * 32000 + t for i, t in enumerate(ticks, 1)]
    require(all(a <= b for a, b in itertools.pairwise(wall)), "Clock reversal")
    require(
        type(trace["duration"]) is int and trace["duration"] >= wall[-1],
        "Incomplete playback",
    )
    events = trace["events"]
    require(isinstance(events, list) and events, "Missing events")
    last = prev = 0
    voiced = False
    edge = 0
    boundaries = []
    requested = []
    decoded = []
    active = None
    decisions = {}
    ended = set()
    requests = {}
    for e in events:
        kind, f, us = e["event"], e["frame"], e["us"]
        require(type(f) is int and 1 <= f <= len(ticks) and f >= prev, "Frame order")
        require(
            type(us) is int
            and max(last, wall[f])
            <= us
            <= (wall[f + 1] if f < len(ticks) else trace["duration"]),
            "Time outside received audio",
        )
        prev, last = f, us
        req = e.get("request")
        if kind in ("voice", "quiet"):
            require(voiced != (kind == "voice"), "Duplicate voice change")
            voiced = not voiced
            if voiced:
                if edge and f > edge + 16:
                    boundaries.append(edge + 16)
                edge = 0
            else:
                edge = f - 1
            continue
        require(type(req) is int and 1 <= req <= f, "Unseen input")
        if kind == "decode":
            require(
                edge > 0 and req == f == edge + 16 and e["edge"] == edge, "Endpoint"
            )
            requested.append(req)
            requests[req] = edge
        elif kind == "decoded":
            require(req in requests and req not in ended, "Missing decode")
            require(intent(e["text"]) == e["action"], "Transcript mismatch")
            decoded.append(e)
            ended.add(req)
        elif kind == "revoke":
            require(req == active and f > req, "No matching draft")
            active = None
        elif kind in ("stale", "draft", "commit"):
            require(req in ended, "Decision before recognition")
            if kind == "stale":
                require(requests[req] != edge, "Stale without interruption")
                continue
            matching = next(item for item in decoded if item["request"] == req)
            require(e["action"] == matching["action"], "Altered dispatch")
            if kind == "draft":
                require(requests[req] == edge and active is None, "Old draft")
                active = req
            else:
                mode = e["mode"]
                require(
                    mode in ("immediate", "guard") and mode not in decisions,
                    "Duplicate decision",
                )
                if mode == "guard":
                    require(
                        req == active and edge == requests[req] and f >= edge + 35,
                        "Premature dispatch",
                    )
                    active = None
                else:
                    require(
                        req == requested[0] and matching["frame"] == f,
                        "First decision omitted",
                    )
                decisions[mode] = e
        else:
            raise ValueError("Unknown event")
    if edge and len(ticks) >= edge + 16:
        boundaries.append(edge + 16)
    require(
        requested == boundaries == [e["request"] for e in decoded], "Endpoint sequence"
    )
    require(decoded and "immediate" in decisions, "Missing first action")
    verify_markers(events, decoded, decisions)
    eligible = []
    for e in decoded:
        due = max(e["frame"], requests[e["request"]] + 35)
        if due <= len(ticks) and not any(
            x["event"] == "voice" and e["request"] < x["frame"] <= due for x in events
        ):
            eligible.append((due, e["request"]))
    guard = decisions.get("guard")
    require(bool(guard) == bool(eligible), "Missing guarded action")
    if guard:
        require(
            (guard["frame"], guard["request"]) == eligible[0], "First guard omitted"
        )
    return decisions, decoded


def summarize(rows):
    counts = {}
    for m in ("immediate", "guard", "final"):
        labels = [grade(row[m], row["target"]) for row in rows]
        counts[m] = {
            k: labels.count(k) for k in ("right", "wrong", "blocked", "review")
        }
    hidden = lambda m: sum(
        grade(r[m], r["target"]) == "wrong" and r["final"] == r["target"] for r in rows
    )
    costs = [
        r["delay"] for r in rows if r["kind"] == "finished" and r["delay"] is not None
    ]
    # In single-request controls, the final quiet transition marks the end
    # of the last positive speech frame. Compare to its audio time in us.
    elapsed = []
    for row in rows:
        if row["kind"] != "finished" or row["delay"] is None:
            continue
        events = row["events"]
        edge = max(e["frame"] - 1 for e in events if e["event"] == "quiet")
        dispatched = next(
            e["us"]
            for e in events
            if e.get("mode") == "guard" and e["event"] == "commit"
        )
        elapsed.append((dispatched - edge * 32000) / 1000)
    return {
        "finishedGuardMs": round(median(elapsed), 1) if elapsed else None,
        "count": len(rows),
        "counts": counts,
        "hidden": {m: hidden(m) for m in ("immediate", "guard")},
        "maxLateUs": max(r["maxLateUs"] for r in rows),
        "finishedCostMs": round(median(costs), 2) if costs else None,
        "byKind": {
            kind: [
                sum(
                    grade(r[m], r["target"]) == "wrong"
                    for r in rows
                    if r["kind"] == kind
                )
                for m in ("immediate", "guard")
            ]
            for kind in dict.fromkeys(r["kind"] for r in rows)
        },
    }


def audit(folder):
    calls = catalog()
    require(
        {f.name for f in folder.glob("*.json")}
        == {f"{r['case']:03}.json" for r in calls},
        "Expected one trace per call",
    )
    output = []
    for row in calls:
        trace = json.loads((folder / f"{row['case']:03}.json").read_text())
        actions, decoded = verify(trace, audio(row))
        record = dict(
            row,
            maxLateUs=max(trace["ticks"]),
            events=trace["events"],
            duration=trace["duration"],
            audio=trace["audio"],
            frames=len(trace["ticks"]),
        )
        for key in ("immediate", "guard"):
            record[key] = actions.get(key, {}).get("action", "review")
        record["final"] = decoded[-1]["action"] if decoded else "review"
        record["delay"] = (
            (actions["guard"]["us"] - actions["immediate"]["us"]) / 1000
            if len(actions) == 2
            else None
        )
        output.append(record)
    return {"rows": output, "stats": summarize(output)}


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--tiny", action="store_true", help="Include faster tiny.en control"
    )
    ap.add_argument(
        "--bundle", action="store_true", help="Rebuild the static evidence file"
    )
    args = ap.parse_args()
    runs = {"small.en": audit(HOME / "proof")}
    if args.tiny:
        runs["tiny.en"] = audit(HOME / "faster")
    for k, v in runs.items():
        print(k, json.dumps(v["stats"], indent=2))
    if args.bundle:
        (HOME / "runs.js").write_text(
            "window.RUNS=" + json.dumps(runs, separators=(",", ":")) + ";\n"
        )
