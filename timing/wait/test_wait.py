"""Reconstruction and negative controls. No inference or network access."""
from copy import deepcopy
from pathlib import Path
import unittest

from audit import *
from viewer import PAGE, update


class TestWait(unittest.TestCase):
    def setUp(self):
        self.call = catalog()[9]
        self.receipt = json.loads((HERE / "receipts" / "010.json").read_text())

    def test_study_viewer(self):
        self.assertEqual(PAGE.read_text(), update(PAGE.read_text()))

    def test_inventory(self):
        self.assertEqual(len(catalog()), 128)
        self.assertEqual(Counter(r["group"] for r in catalog()),
                         {"finished": 32, "matched": 64, "challenge": 32})
        self.assertEqual(len({r["voice"] for r in catalog()}), 4)
        for idx in range(4):
            group = catalog()[idx*32:idx*32+32]
            for script in range(4):
                clips = [r["parts"][0]["clip"] for r in group
                         if r["start"] == script and r["group"] == "matched"]
                self.assertEqual(len(clips), 4)
                self.assertEqual(len(set(clips)), 1)

    def test_mismatched_audio(self):
        with self.assertRaisesRegex(ValueError, "audio hash"):
            check(catalog()[8], self.receipt)

    def test_drain_order(self):
        self.receipt["drain"] = 0
        with self.assertRaisesRegex(ValueError, "clock or drain"):
            check(self.call, self.receipt)

    def test_wrong_decision_frame(self):
        event = next(e for e in self.receipt["events"] if e.get("mode") == "candidate")
        event["frame"] -= 1
        with self.assertRaises(ValueError):
            check(self.call, self.receipt)

    def test_tool_omission(self):
        self.receipt["events"] = [e for e in self.receipt["events"] if e.get("mode") != "candidate"]
        with self.assertRaisesRegex(ValueError, "candidate decision"):
            check(self.call, self.receipt)

    def test_duplicate_commit(self):
        log = self.receipt["events"]
        idx = next(i for i, e in enumerate(log) if e.get("mode") == "guard")
        log.insert(idx, deepcopy(log[idx]))
        with self.assertRaisesRegex(ValueError, "guard decision"):
            check(self.call, self.receipt)

    def test_altered_intent(self):
        event = next(e for e in self.receipt["events"] if e["event"] == "decoded")
        event["action"] = "changed"
        with self.assertRaisesRegex(ValueError, "changed rule"):
            check(self.call, self.receipt)

    def test_equal_frame_voice_first(self):
        first = dict(request=20, frame=31, action="Monday")
        self.assertEqual(decisions([1, 40], [first], 35, 100), (39, 20, "Monday"))
        self.assertIsNone(decisions([1, 39], [first], 35, 100))
        self.assertIsNone(decisions([1, 55], [first], 51, 100))
        self.assertEqual(decisions([1, 56], [first], 51, 100), (55, 20, "Monday"))

    def test_last_frame_cutoff(self):
        r = dict(request=20, frame=31, action="Monday")
        self.assertIsNone(decisions([1], [r], 51, 54))
        self.assertEqual(decisions([1], [r], 51, 55), (55, 20, "Monday"))

    def test_repeated_json_field(self):
        with self.assertRaisesRegex(ValueError, "repeated field"):
            json.loads('{"us": 1, "us": 2}', object_pairs_hook=distinct)

    def test_manifest(self):
        verify_files()
        with self.assertRaisesRegex(ValueError, "inventory"):
            study(HERE / "clips")

    def test_zero_tolerance_and_clock(self):
        rows = study()["rows"]
        for r in rows:
            r["guardGrade"] = r["candidateGrade"] = "correct"
        controls = [r for r in rows if r["bucket"] == "finished"]
        for n, r in enumerate(controls):
            r["candidate"] = dict(us=r["speechEnd"] + 1_699_970 + n)
        self.assertTrue(summarize(rows)["wait"]["candidate"]["primary"])
        controls[30]["candidate"]["us"] += 1
        self.assertFalse(summarize(rows)["wait"]["candidate"]["primary"])
        controls[30]["candidate"]["us"] -= 1
        rows[-1]["candidateGrade"] = "blocked"
        self.assertFalse(summarize(rows)["wait"]["candidate"]["primary"])


if __name__ == "__main__":
    unittest.main()
