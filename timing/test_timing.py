"""Offline checks against both original CPU runs. Standard library only."""

import json
import unittest
from copy import deepcopy

import audit
import bridge
from calls import HOME, audio, catalog
from intent import intent


class Traces(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.calls = catalog()
        cls.runs = {
            m: audit.audit(HOME / d)
            for m, d in (("small.en", "proof"), ("tiny.en", "faster"))
        }

    def test_ui_matches_both_full_runs(self):
        bundle = (HOME / "runs.js").read_text()
        self.assertEqual(
            json.loads(bundle.removeprefix("window.RUNS=").strip().removesuffix(";")),
            self.runs,
        )
        self.assertEqual(len(self.calls), 144)
        for model, run in self.runs.items():
            with self.subTest(model=model):
                self.assertEqual(len({r["audio"] for r in run["rows"]}), 144)
                self.assertEqual(
                    sum(
                        e["event"] == "decoded"
                        for r in run["rows"]
                        for e in r["events"]
                    ),
                    288,
                )
                self.assertEqual(run["stats"]["counts"]["final"]["right"], 144)
                self.assertEqual(run["stats"]["hidden"]["immediate"], 96)
                self.assertEqual(
                    run["stats"]["counts"]["guard"]["wrong"],
                    3 if model == "small.en" else 24,
                )
                for r in run["rows"]:
                    if r["target"] != r["guard"]:
                        self.assertEqual(r["kind"], "late")

    def test_exact_same_audio_across_models(self):
        a, b = (v["rows"] for v in self.runs.values())
        for s, t in zip(a, b, strict=True):
            self.assertEqual(
                (s["case"], s["audio"], s["target"]),
                (t["case"], t["audio"], t["target"]),
            )
        self.assertEqual(a[20]["guard"], "Monday")
        self.assertEqual(b[20]["guard"], "Saturday")

    def test_prefix_unaware_of_the_future(self):
        # A difference at the second word group must not leak through the audio.
        variants = self.runs["small.en"]["rows"][:12]
        for noisy in (True, False):
            calls = [r for r in variants if r["noise"] == noisy]
            first = [
                next(e for e in r["events"] if e["event"] == "decode") for r in calls
            ]
            self.assertEqual({e["request"] for e in first}, {61})
            prefixes = {audio(r)[: 61 * 1024] for r in calls}
            self.assertEqual(len(prefixes), 1)
            self.assertEqual({r["immediate"] for r in calls}, {"Tuesday"})
            self.assertEqual(len({r["target"] for r in calls}), 4)

    def test_guard_latency_from_end_of_last_speech_frame(self):
        self.assertEqual(self.runs["small.en"]["stats"]["finishedGuardMs"], 1744.4)
        self.assertEqual(self.runs["tiny.en"]["stats"]["finishedGuardMs"], 1120.2)

    def test_missing_or_duplicated_lifecycle_events(self):
        pcm = audio(self.calls[0])
        for folder, markers in (
            ("proof", ("stale", "draft")),
            ("faster", ("draft", "revoke")),
        ):
            original = json.loads((HOME / folder / "001.json").read_text())
            for marker in markers:
                for delta in ("missing", "duplicate"):
                    bad = deepcopy(original)
                    events = bad["events"]
                    index = next(
                        i for i, e in enumerate(events) if e["event"] == marker
                    )
                    if delta == "missing":
                        events.pop(index)
                    else:
                        events.insert(index, dict(events[index]))
                    with (
                        self.subTest(folder=folder, marker=marker, delta=delta),
                        self.assertRaises(ValueError),
                    ):
                        audit.verify(bad, pcm)

    def test_no_clock_or_action_substitution(self):
        original = json.loads((HOME / "proof/001.json").read_text())
        pcm = audio(self.calls[0])
        operations = (
            lambda t: t.update(audio="wrong"),
            lambda t: t.update(events=[]),
            lambda t: t["ticks"].pop(),
            lambda t: t["ticks"].__setitem__(0, -1),
            lambda t: t.update(duration=0),
            lambda t: t["events"][1].update(us=0),
            lambda t: next(e for e in t["events"] if e["event"] == "decode").update(
                edge=0
            ),
            lambda t: next(e for e in t["events"] if e["event"] == "decoded").update(
                text="Friday."
            ),
            lambda t: next(e for e in t["events"] if e["event"] == "commit").update(
                action="Thursday"
            ),
            lambda t: next(e for e in t["events"] if e["event"] == "commit").update(
                us=90000000
            ),
            lambda t: t["events"].remove(
                next(e for e in t["events"] if e["event"] == "commit")
            ),
            lambda t: t["events"].pop(),
            lambda t: t["events"].append(dict(t["events"][-1])),
        )
        for i, change in enumerate(operations):
            bad = deepcopy(original)
            change(bad)
            with self.subTest(index=i), self.assertRaises(ValueError):
                audit.verify(bad, pcm)

    def test_paired_controls_and_labels(self):
        for i in range(0, len(self.calls), 2):
            a, b = self.calls[i : i + 2]
            self.assertFalse(a["noise"])
            self.assertTrue(b["noise"])
            self.assertEqual(a["target"], b["target"])
            self.assertEqual(a["parts"], b["parts"])
        self.assertEqual(intent("Friday. No, sorry. Wednesday."), "Wednesday")
        self.assertEqual(intent("Tuesday, please cancel the ride."), "hold")
        self.assertEqual(intent("I can't tell."), "review")


class MockTool(unittest.TestCase):
    def setUp(self):
        self.pcm = audio(catalog()[0])
        self.trace = json.loads((HOME / "example/001.json").read_text())

    def test_late_correction_cannot_rewrite_first_booking(self):
        self.assertEqual(
            [a["action"] for a in self.trace["actions"]], ["Tuesday", "Thursday"]
        )
        self.assertEqual(bridge.assess(self.trace, self.pcm, "Thursday"), "wrong")
        self.assertEqual(bridge.assess(self.trace, self.pcm, "Tuesday"), "multiple")
        self.trace["actions"][0]["action"] = "hold"
        self.assertEqual(bridge.assess(self.trace, self.pcm, "hold"), "wrong")
        self.trace["actions"] = []
        self.assertEqual(bridge.assess(self.trace, self.pcm, "Thursday"), "review")

    def test_extra_dispatch_fails_even_if_the_first_booking_was_right(self):
        self.trace["actions"][0]["action"] = "Thursday"
        for action in ("Thursday", "Tuesday", "hold", "review"):
            self.trace["actions"][1]["action"] = action
            with self.subTest(extra=action):
                self.assertEqual(
                    bridge.assess(self.trace, self.pcm, "Thursday"), "multiple"
                )
        self.trace["actions"].pop()
        self.assertEqual(bridge.assess(self.trace, self.pcm, "Thursday"), "right")

    def test_bad_tool_stamps_fail_closed(self):
        for key, value in (
            ("frame", 0),
            ("us", 0),
            ("us", 90000000),
            ("us", True),
            ("action", "Unknown"),
        ):
            bad = deepcopy(self.trace)
            bad["actions"][0][key] = value
            with self.subTest(change=key, value=value), self.assertRaises(ValueError):
                bridge.check(bad, self.pcm)
        self.trace["actions"].reverse()
        with self.assertRaises(ValueError):
            bridge.check(self.trace, self.pcm)

    def test_adapter_sees_only_current_frame_and_cannot_supply_time(self):
        seen = []

        class Adapter:
            def __init__(self, tool):
                self.tool = tool

            def accept(self, frame):
                seen.append(frame)
                if len(seen) == 1:
                    self.tool("Tuesday")

            def finish(self):
                self.tool("Friday")

        pcm = bytes(1024) + bytes([1]) * 1024
        result = bridge.observe(pcm, Adapter)
        self.assertEqual(seen, [pcm[:1024], pcm[1024:]])
        self.assertEqual([e["frame"] for e in result["actions"]], [1, 2])
        self.assertEqual(bridge.check(result, pcm), "Tuesday")
        with self.assertRaises(RuntimeError):
            bridge.observe(pcm, lambda tool: tool("Friday"))


if __name__ == "__main__":
    unittest.main()
