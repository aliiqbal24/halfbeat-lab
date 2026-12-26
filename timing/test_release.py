"""Controls for the offline release check and its published viewer."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import unittest
from unittest.mock import patch

import release as gate


class ReleaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = gate.load(gate.ROOT)
        cls.study = {m: [gate.measure(rows, f) for f in gate.GRID]
                     for m, rows in cls.data.items()}

    def point(self, model, frames):
        return self.study[model][frames - 16]

    def test_viewer_current(self):
        gate.page(self.study)

    def test_reproduction_against_288_recorded_commits(self):
        for name, rows in self.data.items():
            self.assertEqual(len(rows), 144)
            for case, _, _, _, rec, event in rows:
                action, frame, req, lo, hi = gate.replay(rec, 35)
                self.assertEqual((action, frame, req), tuple(event[k] for k in
                                 ("action", "frame", "request")), (name, case))
                self.assertLessEqual(lo, event["us"])
                self.assertGreaterEqual(hi, event["us"])

    def test_same_frame_voice_wins(self):
        # A delayed result and renewed speech both arrive on this frame.
        rec = self.data["small.en"][32][4]
        voice = [e["frame"] for e in rec["events"] if e["event"] == "voice"][1]
        first = next(e for e in rec["events"] if e["event"] == "decoded")
        self.assertEqual(first["frame"], voice)
        self.assertNotEqual(gate.replay(rec, 16)[0], first["action"])

    def test_drain_after_last_frame_is_included(self):
        rec = self.data["small.en"][100][4]
        last_audio = len(rec["ticks"]) * gate.TICK
        _, frame, _, lower, upper = gate.replay(rec, 35)
        self.assertEqual(frame, len(rec["ticks"]))
        self.assertGreater(lower, last_audio + 900_000)
        self.assertLessEqual(lower, upper)
        self.assertEqual(self.point("small.en", 35)["lower"], 2_944_333)

    def test_nearest_rank_and_measured_tiny_p95(self):
        self.assertEqual(gate.p95(list(range(24, 0, -1))), 23)
        p = self.point("tiny.en", 35)
        self.assertEqual((p["lower"], p["upper"]), (1_120_365, 1_120_365))

    def test_three_frames(self):
        base, earlier = (self.point("tiny.en", k) for k in (35, 32))
        self.assertEqual(len(base["wrong"]), 24)
        self.assertEqual(base["wrong"], earlier["wrong"])
        self.assertEqual(earlier["minShift"], -3)
        self.assertEqual(earlier["maxShift"], -3)
        for _, _, _, _, rec, event in self.data["tiny.en"]:
            self.assertEqual(gate.replay(rec, 32)[0], event["action"])

    def test_no_strict_fit_and_only_two_relaxed_fits(self):
        for model, points in self.study.items():
            self.assertEqual(len(points), 45)
            self.assertEqual(min(p["frames"] for p in points if not p["wrong"]), 51)
            self.assertTrue(all(gate.verdict(p, 1200) == "BLOCK" for p in points))
            fits = [p["frames"] for p in points if gate.verdict(p, 1700) == "WITHIN LIMITS"]
            self.assertEqual(fits, [51, 52] if model == "tiny.en" else [])

    def test_range_straddling_limit_cannot_pass(self):
        p = self.point("tiny.en", 53)
        self.assertEqual(gate.verdict(p, 1700), "UNCERTAIN")
        self.assertEqual(gate.verdict(dict(lower=5_000, upper=5_001, wrong=[]), 5),
                         "UNCERTAIN")
        self.assertEqual(gate.verdict(dict(lower=4_000, upper=5_000, wrong=[]), 5),
                         "WITHIN LIMITS")

    def test_no_phantom_action_past_end_of_audio(self):
        rec = dict(ticks=[0] * 20, duration=650_000,
                   events=[dict(event="quiet", frame=2),
                           dict(event="decoded", frame=19, request=17,
                                action="Friday", us=609_101)])
        with self.assertRaisesRegex(ValueError, "no action"):
            gate.replay(rec, 35)

    def test_missing_data_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "inventory"):
            gate.load(Path(__file__).parent / "voice")

    def test_exit_codes(self):
        with patch.object(gate, "report", return_value=self.study), redirect_stdout(StringIO()):
            self.assertEqual(gate.main([]), 1)
            self.assertEqual(gate.main(["--frames", "51"]), 1)
            self.assertEqual(gate.main(["--frames", "51", "--budget", "1700"]), 0)
            self.assertEqual(gate.main(["--frames", "53", "--budget", "1700"]), 1)
            self.assertEqual(gate.main(["--frames", "51", "--budget", "1700",
                                        "--model", "small.en"]), 1)


if __name__ == "__main__":
    unittest.main()
