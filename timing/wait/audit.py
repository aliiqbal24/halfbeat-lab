"""Reconstruct the fixed 35/51-frame comparison using Python's standard library."""
import argparse
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import median
import sys

from design import HERE, catalog, pcm
sys.path.insert(0, str(HERE.parent))
from intent import intent

TICK = 32000
GROUPS = ("finished", "310", "1280", "1850", "3200", "challenge")
TOOLS = ("guard", "candidate")
FROZEN = "2884d904a44b18e276da1d034e9d100d186cfedefe61cb67db2dfdc4e74f931b"
SCHEMA = {
    "voice": (), "quiet": (), "decode": ("edge", "request"),
    "decoded": ("request", "text", "action"), "draft": ("request", "action"),
    "revoke": ("request",), "stale": ("request",), "commit": ("mode", "request", "action"),
}


def need(ok, message):
    if not ok:
        raise ValueError(message)


def distinct(items):
    result = dict(items)
    need(len(items) == len(result), "repeated field")
    return result


def verify_files(saved=True):
    manifests = {"FROZEN.sha256": FROZEN,
                 "RUN.sha256": "ebe8b03c055802445e5752b8f098871b0200ed86dfa600973b2cd69e39736257",
                 "AUDIO.sha256": "21bd87b2e603c1a8fedb7df63b46c6305251a90f8a66f0388b9d1471a2a1b85f"}
    if saved:
        manifests["LOGS.sha256"] = "00472e7e2a1832a1012c7e1cf756b292baa104d1d4f09a46db3638925f196b50"
    for file, pin in manifests.items():
        need(sha256((HERE / file).read_bytes()).hexdigest() == pin, file)
        for entry in (HERE / file).read_text().splitlines():
            digest, name = entry.split("  ")
            need(sha256((HERE / name).read_bytes()).hexdigest() == digest, name)


def classify(value, want):
    if value is None or value == "review":
        return "unresolved"
    if value == want:
        return "correct"
    return "blocked" if value == "hold" else "wrong"


def decisions(starts, responses, k, last):
    """An answer can commit only before the next voice onset and by the end of input."""
    for result in responses:
        req = result["request"]
        release = max(result["frame"], req + k - 16)
        if release <= last and not any(req < s <= release for s in starts):
            return (release, req, result["action"])
    return None


def check(row, rec):
    need(set(rec) == {"audio", "ticks", "drain", "duration", "events"}, "receipt fields")
    raw = pcm(row)
    need(rec["audio"] == sha256(raw).hexdigest(), "audio hash")
    ticks = rec["ticks"]
    n = len(ticks)
    need(n * 1024 == len(raw) and all(type(x) is int and x >= 0 for x in ticks), "deliveries")
    clock = [0] + [i*TICK+t for i, t in enumerate(ticks, 1)] + [rec["duration"]]
    need(type(rec["drain"]) is int and type(rec["duration"]) is int and
         clock[-2] <= rec["drain"] <= clock[-1] and
         all(a < b for a, b in zip(clock, clock[1:])), "clock or drain")
    log = rec["events"]
    need(log, "empty log")
    prev = 0
    for e in log:
        kind = e["event"]
        need(kind in SCHEMA and set(e) == {"frame", "us", "event", *SCHEMA[kind]}, "event fields")
        f, us = e["frame"], e["us"]
        need(all(type(e[k]) is int for k in ("frame", "us", "request", "edge") if k in e), "time type")
        need(1 <= f <= n and clock[f] <= us <= clock[f+1] and us >= prev, "event clock")
        prev = us

    edges = [e for e in log if e["event"] in ("voice", "quiet")]
    need([e["event"] for e in edges] == ["voice", "quiet"] * (len(edges)//2), "speech sequence")
    need([e["frame"] for e in edges] == sorted({e["frame"] for e in edges}), "repeated transition")
    starts = [e["frame"] for e in edges[::2]]
    ends = [e["frame"]-1 for e in edges[1::2]]
    cuts = [(end+16, end) for end, resume in zip(ends, starts[1:]+[n+1]) if end+16 < resume]
    need([(e["frame"], e["edge"]) for e in log if e["event"] == "decode"] == cuts, "endpoint schedule")
    need(all(e["frame"] == e["request"] for e in log if e["event"] == "decode"), "prefix length")
    decoded = [e for e in log if e["event"] == "decoded"]
    need([e["request"] for e in decoded] == [a for a, _ in cuts], "decoder queue")
    for result in decoded:
        need(result["frame"] >= result["request"] and result["action"] == intent(result["text"]),
             "result ordering or changed rule")

    # Reconstruct draft, stale and revoke markers for the inherited 35-frame policy.
    labels = []
    for r in decoded:
        f, q = r["frame"], r["request"]
        start = next((s for s in starts if s > q), n+1)
        if f >= start:
            labels.append(("stale", f, q, None))
        else:
            labels.append(("draft", f, q, r["action"]))
            if max(q+19, f) < start:
                break
            if start <= n:
                labels.append(("revoke", start, q, None))
    need([(e["event"], e["frame"], e["request"], e.get("action"))
          for e in log if e["event"] in {"stale", "draft", "revoke"}] == labels, "draft lifecycle")
    actual = [e for e in log if e["event"] == "commit"]
    need(set(e["mode"] for e in actual) <= {"immediate", *TOOLS}, "unexpected tool")
    expected = {name: decisions(starts, decoded, f, n) for name, f in zip(TOOLS, (35, 51))}
    expected["immediate"] = (tuple(decoded[0][k] for k in ("frame", "request", "action"))
                             if decoded else None)
    tools = {}
    for name, decision in expected.items():
        saved = [e for e in actual if e["mode"] == name]
        need([(e["frame"], e["request"], e["action"]) for e in saved] ==
             ([] if decision is None else [decision]), f"{name} decision")
        if saved:
            e = saved[0]
            answer = next(a for a in decoded if a["request"] == e["request"])
            need(log.index(answer) < log.index(e), "tool before result")
            tools[name] = e
    for i, e in enumerate(log):
        if e["event"] == "voice":
            need(not any(x["frame"] == e["frame"] and x["event"] in ("decoded", "commit")
                         for x in log[:i]), "voice ordering")
    summary = {**row, "frames": n, "duration": rec["duration"], "drain": rec["duration"] - rec["drain"],
               "lag": max(ticks), "lastDelivery": clock[-2], "audio": rec["audio"],
               "speechEnd": ends[-1]*TICK if ends else None,
               "onsets": starts, "decoded": decoded,
               "speechDrain": any(e["us"] >= rec["drain"] for e in decoded),
               "final": decoded[-1]["action"] if decoded else None,
               "ideal": intent(" ".join(p["words"] for p in row["parts"])),
               "bucket": str(row["parts"][1]["gap"]) if row["group"] == "matched" else row["group"]}
    for name in TOOLS:
        choice = tools.get(name)
        summary[name] = choice
        summary[name+"Grade"] = classify(choice["action"] if choice else None, row["target"])
    return summary


def grouping(rows):
    out = {name: dict(Counter(r[name+"Grade"] for r in rows)) for name in TOOLS}
    pairs = Counter((r["guardGrade"] == "correct", r["candidateGrade"] == "correct") for r in rows)
    return dict(n=len(rows), **out, fixed=pairs[False, True], lost=pairs[True, False],
                both=pairs[True, True], neither=pairs[False, False])


def waits(rows, name):
    return [r[name]["us"] - r["speechEnd"] if r[name] else float("inf") for r in rows]


def summarize(rows):
    out = grouping(rows)
    out["groups"] = {key: grouping([r for r in rows if r["bucket"] == key]) for key in GROUPS}
    for name in ("ideal", "final"):
        out[name] = dict(Counter(classify(r[name], r["target"]) for r in rows))
    for name, key in (("lag", "lag"), ("drain", "drain")):
        out[name] = dict(total=sum(r[key] for r in rows), max=max(r[key] for r in rows))
    out["postAudioResults"] = [r["case"] for r in rows if r["speechDrain"]]
    out["wait"] = {}
    finished = [r for r in rows if r["bucket"] == "finished"]
    need(len(finished) == 32, "finished inventory")
    for name in TOOLS:
        sample = sorted(waits(finished, name))
        rank, mid = sample[30], median(sample)
        out["wait"][name] = dict(
            median=mid if math.isfinite(mid) else None, p95=rank if math.isfinite(rank) else None,
            primary=out[name].get("correct", 0) == 128 and rank <= 1_700_000,
            secondary=out[name].get("correct", 0) == 128 and rank <= 1_200_000,
            afterLast=[r["case"] for r in rows if r[name] and r[name]["us"] > r["lastDelivery"]])
    diffs = [b-a for a, b in zip(waits(finished, "guard"), waits(finished, "candidate"))]
    out["pairedMedianUs"] = median(diffs) if all(map(math.isfinite, diffs)) else None
    return out


def study(folder=HERE / "receipts"):
    verify_files(saved=folder.resolve() == HERE / "receipts")
    need({p.name for p in folder.glob("*.json")} == {f"{n:03}.json" for n in range(1,129)}, "inventory")
    rows = []
    for row in catalog():
        path = folder / f"{row['case']:03}.json"
        try:
            rows.append(check(row, json.loads(path.read_text(), object_pairs_hook=distinct)))
        except Exception as err:
            raise ValueError(f"case {row['case']} — {err}") from err
    return dict(microseconds=True, rows=rows, summary=summarize(rows))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=HERE / "receipts")
    parser.add_argument("--gate", action="store_true", help="exit 1 if 51 frames fails the primary test")
    parser.add_argument("--json", action="store_true", help="export every call")
    args = parser.parse_args()
    data = study(args.folder)
    print(json.dumps(data if args.json else data["summary"], indent=2, allow_nan=False))
    return 1 if args.gate and not data["summary"]["wait"]["candidate"]["primary"] else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, TypeError, KeyError, IndexError) as err:
        print(f"Invalid study: {err}", file=sys.stderr)
        sys.exit(2)
