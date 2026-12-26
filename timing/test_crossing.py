"""Negative controls for the timing comparison. No application imports or writes."""
import json
import os
from pathlib import Path
import unittest

import crossing as study

ROOT = Path(os.environ.get("CROSSING_TIMING", study.ROOT))


def read(case, group):
    return json.loads((ROOT / group / f"{case:03d}.json").read_text())


class TestCrossing(unittest.TestCase):
    def setUp(self):
        self.source = study.sample(ROOT, 21)
        self.slow = read(21, "proof")
        self.fast = read(21, "faster")

    def check_pair(self):
        return study.compare(21, self.source, self.slow, self.fast)

    def event(self, kind):
        return next(e for e in self.slow["events"] if e["event"] == kind)

    def test_published_evidence(self):
        result = study.audit(ROOT)
        study.validate_page(study.ROOT.parent / "crossing.html", result)
        self.assertEqual(result["counts"]["changed"], 21)
        self.assertEqual([r["case"] for r in result["rows"] if not r["changed"]], [9, 10, 141])

    def test_swap_uses_arrival_frames(self):
        row, _ = self.check_pair()
        self.assertEqual((row["tiny"]["action"], row["small"]["action"]), ("Saturday", "Monday"))
        self.assertEqual((row["swapTiny"], row["swapSmall"]), ("Monday", "Saturday"))
        self.assertEqual(row["tiny"]["commit"] - row["tiny"]["resume"], -479983)
        self.assertEqual(row["small"]["first"] - row["small"]["resume"], 128051)

    def test_overlapping_frame(self):
        row, _ = study.compare(33, study.sample(ROOT, 33), read(33, "proof"), read(33, "faster"))
        self.assertEqual(row["frame"], row["small"]["firstFrame"])
        self.assertEqual(row["small"]["first"] - row["small"]["resume"], 69)

    def test_decision_boundary(self):
        # Requests at 20 and 65. Quiet threshold for the first is 39.
        def decision(voice, first):
            return study.policy([(20, voice), (65, 100)], ["Friday", "Sunday"], [first, 77])[0]
        self.assertEqual(decision(39, 30), "Sunday")
        self.assertEqual(decision(40, 30), "Friday")
        self.assertEqual(decision(45, 45), "Sunday")
        self.assertEqual(decision(45, 44), "Friday")

    def test_agreed_miss_allows_word_difference(self):
        r, _ = study.compare(10, study.sample(ROOT, 10), read(10, "proof"), read(10, "faster"))
        self.assertFalse(r["changed"])
        self.assertNotEqual(r["tiny"]["text"], r["small"]["text"])

    def test_matching_but_wrong_hash(self):
        self.slow["audio"] = self.fast["audio"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "audio mismatch"):
            self.check_pair()

    def test_wrong_noise_case(self):
        self.source = study.sample(ROOT, 22)
        with self.assertRaisesRegex(ValueError, "audio mismatch"):
            self.check_pair()

    def test_missing_events(self):
        self.slow["events"].clear()
        with self.assertRaisesRegex(ValueError, "empty trace"):
            self.check_pair()

    def test_bad_clock(self):
        self.event("decoded")["us"] += 32_001
        with self.assertRaisesRegex(ValueError, "event clock"):
            self.check_pair()

    def test_missing_stale(self):
        self.slow["events"].remove(self.event("stale"))
        with self.assertRaisesRegex(ValueError, "decision sequence"):
            self.check_pair()

    def test_duplicate_draft(self):
        draft = self.event("draft")
        self.slow["events"].insert(self.slow["events"].index(draft), draft)
        with self.assertRaisesRegex(ValueError, "decision sequence"):
            self.check_pair()

    def test_changed_first_transcript_same_intent(self):
        self.event("decoded")["text"] += " Please."
        with self.assertRaisesRegex(ValueError, "different first transcript"):
            self.check_pair()

    def test_changed_first_intent(self):
        self.event("decoded")["action"] = "Friday"
        with self.assertRaisesRegex(ValueError, "transcript action"):
            self.check_pair()

    def test_changed_guard(self):
        next(e for e in self.fast["events"] if e.get("mode") == "guard")["action"] = "Monday"
        with self.assertRaisesRegex(ValueError, "decision sequence"):
            self.check_pair()

    def test_different_speech_transitions(self):
        event = self.event("voice")
        event["frame"] += 1
        event["us"] += study.TICK
        with self.assertRaisesRegex(ValueError, "different levels"):
            self.check_pair()

    def test_stale_page(self):
        with self.assertRaisesRegex(ValueError, "stale data"):
            study.validate_page(study.ROOT.parent / "crossing.html", {"rows": []})

    def test_duplicate_json_field(self):
        with self.assertRaisesRegex(ValueError, "duplicate key"):
            json.loads('{"events":[],"events":[]}', object_pairs_hook=study.unique)


if __name__ == "__main__":
    unittest.main()
