"""Synthetic performance regressions. No private media or pose model required."""

import json
import shutil
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from test_motion import performer
from test_interchange import fixture
from source import load, digest
from solve import solve, norm
from constraints import validate, measure, no_regression
import quality
import performance
import gestures
import preview
import recrop


class GestureTest(unittest.TestCase):
    def setUp(self):
        self.p, self.b = performer(72)

    def test_consistent_stretch_and_sliding_socket(self):
        keys = solve(self.p, self.b, 30, False)
        self.assertTrue(performance.rest_check(keys)["ok"])
        before = measure(keys, self.p, self.b[:, 2], 30, profile=performance.ROBOT)
        for joint in ("fore1", "hand1"):
            a = keys["arm1"][:, :3]
            v = keys[joint][:, :3]
            v[:] = a + 1.27 * (v - a)
        self.assertFalse(performance.rest_check(keys)["ok"])
        after = measure(keys, self.p, self.b[:, 2], 30, profile=performance.ROBOT)
        self.assertFalse(no_regression(after, before))
        self.assertFalse(
            no_regression({k: v for k, v in before.items() if k != "rest"}, before)
        )
        with self.assertRaisesRegex(ValueError, "rest profile"):
            performance.propose(keys, self.p, self.b, 30)
        keys = solve(self.p, self.b, 30, False)
        for name in ("arm1", "fore1", "hand1"):
            keys[name][0, 0] += 0.02
        self.assertFalse(performance.rest_check(keys)["ok"])
        self.assertTrue(
            performance.rest_check(keys, performance.Profile(socket_travel=0.03))["ok"]
        )

    def test_independent_body_scale_and_short_forearms(self):
        p, b = self.p, self.b
        p[15:38, 15, 1] = p[15:38, 2, 1] - 30
        keys = solve(p, b, 30, False)
        for s in ("1", "-1"):
            keys["hand" + s][:, :3] = (
                0.65 * keys["hand" + s][:, :3] + 0.35 * keys["fore" + s][:, :3]
            )
        model = performance.Profile(lower=0.223 * 0.65)
        old = {k: v.copy() for k, v in keys.items()}
        proposal, fit = performance.propose(keys, p, b, 30, model)
        validate(proposal, len(p))
        self.assertTrue(performance.rest_check(proposal, model)["ok"])
        self.assertGreater(fit["iterations"], 0)
        for k in old:
            np.testing.assert_array_equal(keys[k], old[k])
        for k in ("pelvis", "boot1", "thigh-1", "shin1"):
            np.testing.assert_array_equal(keys[k], proposal[k])
        self.assertGreater(
            norm(keys["chest"][:, :3] - proposal["chest"][:, :3]).max(), 0.01
        )
        self.assertGreater(
            np.mean(proposal["hand1"][18:34, 1] - proposal["head"][18:34, 1]), 0.0
        )

    def test_contact_and_peak_are_separate(self):
        p, b = self.p, self.b
        p[23:27, 15:17, :2] = [[365, 208], [355, 208]]
        p[48:52, 15, 1] = [140, 123, 129, 136]
        events = gestures.observations(p, b, 30)
        self.assertEqual([e["peak"] for e in events if e["kind"] == "lift"], [49])
        event = next(e for e in events if e["kind"] == "contact")
        self.assertEqual((event["start"], event["end"]), (23, 26))
        self.assertTrue(
            {22, 23, 26, 27, 48, 49, 51} <= set(gestures.sample_frames(events, len(p)))
        )
        self.assertFalse(recrop.retry_mask(p, b, 30).any())
        keys = solve(p, b, 30, False)
        # A high but separated pair must still fail contact.
        for k in ("hand1", "hand-1"):
            keys[k][:, 1] = keys["head"][:, 1] + 0.1
        keys["hand1"][:, 0] = 0.5
        keys["hand-1"][:, 0] = -0.5
        result = gestures.assess(keys, events, performance.ROBOT, 30, source_pose=p)
        self.assertEqual(result["matched_lifts"], 4)
        self.assertIn("contact", [e["kind"] for e in result["missed"]])
        self.assertGreater(result["extra_lift_frames"], 0)
        p[:, :, 3] = 0
        self.assertEqual(
            gestures.assess(keys, [], performance.ROBOT, 30, source_pose=p)[
                "extra_lift_frames"
            ],
            0,
        )

    def test_peak_delay_reported_in_time(self):
        p, b = self.p, self.b
        keys = solve(p, b, 30, False)
        keys["hand1"][:, 1] = keys["head"][:, 1] - 0.3
        keys["hand1"][33, 1] += 1
        e = dict(start=30, end=31, peak=30, kind="lift", side=0)
        check = gestures.assess(keys, [e], performance.ROBOT, 30)["events"][0]
        self.assertFalse(check["matched"])
        self.assertEqual(check["offset_ms"], 100.0)

    def test_ambiguous_sleeve_and_turn_control(self):
        p, b = self.p, self.b
        p[32:35, [11, 12, 23, 24]] = p[32:35, [12, 11, 24, 23]]
        p[33, 13] = p[33, 14]
        p[33, 15] = p[33, 16]
        self.assertTrue(recrop.retry_mask(p, b, 30)[33, 13:17].all())
        self.assertTrue(recrop.ambiguity(p, b, 30)[1][32:35].all())
        p, b = performer(120, turn=True)
        self.assertFalse(recrop.ambiguity(p, b, 30)[1].any())
        kinds = [e["kind"] for e in gestures.observations(p, b, 30)]
        self.assertIn("turn", kinds)
        self.assertNotIn("contact", kinds)

    def test_transport_does_not_reverse_forearm_on_release(self):
        from scipy.spatial.transform import Rotation

        # A reference rolled almost half a turn must not suddenly lose it.
        basis = Rotation.from_rotvec(np.tile([0, 3.10, 0], (72, 1))).as_matrix()
        arm = performance.follow_twist(
            basis[:, :, 1], np.tile([1.0, 0, 0], (72, 1)), basis, 30
        )
        np.testing.assert_allclose(arm, basis, atol=1e-7)

    def test_higher_gain_only_when_fast_and_confident(self):
        for rate in (24, 30, 60):
            x = np.zeros((rate, 2))
            x[rate // 2, 0] = 0.27
            filtered, fast = performance.adaptive(x, np.ones(rate), rate)
            uncertain, slow = performance.adaptive(x, np.zeros(rate), rate)
            self.assertGreater(fast.max(), slow.max())
            self.assertGreater(filtered[:, 0].max(), uncertain[:, 0].max())

    def test_crop_consensus_resists_other_actor_and_sparse_votes(self):
        p, b = self.p[0], self.b[:1]
        alternatives = np.tile(p, (5, 1, 1))
        alternatives[-1, :, :2] += 1000
        q = recrop.consensus(alternatives, b[0])
        np.testing.assert_allclose(q[:, :2], p[:, :2], atol=0.001)
        image = np.empty((720, 720, 3), np.uint8)
        repeated = p.copy()
        repeated[13] = p[14]
        repeated[15] = p[16]
        with patch("recrop.alternatives", return_value=alternatives):
            _, keep = recrop.retry(image, b, 0, None, repeated)
            self.assertTrue(keep[[13, 15]].all())
            alternatives[1:, :, 3] = 0
            _, keep = recrop.retry(image, b, 0, None, repeated)
            self.assertFalse(keep.any())

    def test_multicrop_backprojection(self):
        p, b = self.p[0], self.b[:1]

        def center(crop, box, mirror):
            z = p.copy()
            z[:, :2] = box[:2]
            return z

        result = recrop.alternatives(np.zeros((720, 720, 3), np.uint8), b, 0, center)
        self.assertEqual(result.shape, (5, 33, 4))
        np.testing.assert_allclose(result[:, :, :2], 360, atol=0.001)


class AgentPerformance(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.job = self.root / "job"
        fixture(self.job, rate="30", n=48)
        self.meta = load(self.job)
        self.file = self.root / "cues.json"
        self.cue = dict(
            source=self.meta["sha256"], rate="30", contacts={"A": [[15, 18]]}
        )
        self.file.write_text(json.dumps(self.cue))

    def run_agent(self, **kw):
        return quality.motion(
            self.job, self.meta, False, agent=True, performance=True, **kw
        )

    def decision(self, entry, stage, action, start, end):
        return dict(
            stage=stage,
            id="A",
            proposal=entry[stage + "_choice"]["proposal"],
            decision=action,
            frames=[start, end],
            reviewer="test",
            reason="synthetic control",
        )

    def decide(self, rows):
        path = self.root / "choose.json"
        path.write_text(json.dumps(dict(source=self.meta["sha256"], choices=rows)))
        return path

    def test_binding_and_opt_in(self):
        with self.assertRaisesRegex(ValueError, "agent mode"):
            quality.motion(self.job, self.meta, False, performance=True)
        report = self.run_agent(contacts=self.file)
        entry = report["tracks"]["A"]
        self.assertFalse(entry["performance"]["changed"])
        self.assertEqual(entry["performance"]["contact_source"], "supplied")
        self.assertIn(15, entry["performance"]["frames"])
        original = dict(np.load(self.job / "A.npz"))
        proposal = dict(np.load(self.job / "A.performance.npz"))
        decisions = self.decide(
            [
                self.decision(entry, "performance", "accept", 8, 29),
                self.decision(entry, "performance", "protect", 0, 7),
            ]
        )
        new = self.run_agent(contacts=self.file, decisions=decisions)
        picked = dict(np.load(self.job / "A.npz"))
        for k, trial in proposal.items():
            for sl, expected in (
                (slice(0, 8), original[k]),
                (slice(8, 30), trial),
                (slice(30, None), original[k]),
            ):
                np.testing.assert_array_equal(picked[k][sl], expected[sl])
        self.assertTrue(new["tracks"]["A"]["performance"]["changed"])
        self.assertIn("performance", new["tracks"]["A"]["provenance"]["accepted"])
        self.cue["contacts"]["A"] = []
        self.file.write_text(json.dumps(self.cue))
        with self.assertRaisesRegex(ValueError, "Stale"):
            self.run_agent(contacts=self.file, decisions=decisions)

    def test_contact_timeline(self):
        for field, value in (
            ("rate", "24"),
            ("source", "stale"),
            ("contacts", {"A": [[10, 48]]}),
            ("contacts", {"Z": []}),
            ("contacts", {"A": [[1, 6], [6, 9]]}),
        ):
            self.file.write_text(json.dumps({**self.cue, field: value}))
            with self.assertRaises(ValueError):
                gestures.contact_masks(self.file, self.meta, ["A"])

    def test_protected_stage_not_overwritten(self):
        first = self.run_agent()["tracks"]["A"]
        protect = self.decision(first, "rig", "protect", 10, 28)
        second = self.run_agent(decisions=self.decide([protect]))["tracks"]["A"]
        trial = self.decision(second, "performance", "accept", 5, 41)
        with self.assertRaisesRegex(ValueError, "protected interval"):
            self.run_agent(decisions=self.decide([protect, trial]))

    def test_preserved_supplied_rig(self):
        self.run_agent()
        data = dict(np.load(self.job / "A.npz"))
        file = self.root / "custom.npz"
        np.savez(file, id="A", **data)
        entry = self.run_agent(rig_inputs={"A": file})["tracks"]["A"]
        self.assertIn("skipped", entry["performance"])
        actual = dict(np.load(self.job / "A.npz"))
        for k in ("chest", "arm-1", "fore1", "hand1"):
            np.testing.assert_array_equal(data[k], actual[k])

    def test_proposal_preview_does_not_modify_or_approve(self):
        report = self.run_agent()
        selected = self.job / "A.npz"
        before = digest(selected)
        preview.proposal_job(self.job, report, ["A"], self.root / "draft")
        self.assertEqual(before, digest(selected))
        self.assertFalse((self.root / "draft" / "verdict.json").exists())
        (self.job / "A.performance.npz").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "Changed performance"):
            preview.proposal_job(self.job, report, ["A"], self.root / "stale")

    def test_clip_boundaries(self):
        events = [dict(start=4, peak=6, end=13), dict(start=0, peak=1, end=2)]
        self.assertEqual(preview.windows(events, 24, 2, [23]), [[0, 15], [21, 23]])
        self.assertEqual(
            preview.samples(events, 24, 2, [23], True), [*range(16), 21, 22, 23]
        )
        self.assertNotIn(10, preview.samples(events, 24, 2, [23], False))

    @unittest.skipUnless(
        shutil.which("ffmpeg") and shutil.which("ffprobe"), "needs FFmpeg"
    )
    def test_fractional_rate_clip(self):
        events = [dict(start=4, peak=6, end=13, id="A", kind="turn")]
        self.meta["rate"] = "30000/1001"
        (self.job / "take.json").write_text(json.dumps(self.meta))
        canvas = np.zeros((48, 72, 3), np.uint8)
        with patch("preview.cv2.VideoCapture") as cap:
            cap.return_value.grab.return_value = True
            cap.return_value.retrieve.return_value = (True, canvas)
            report = preview.compare(
                self.job,
                self.root / "samples",
                events,
                lambda i: canvas,
                clips=True,
                padding=2,
            )
        (info,) = report["clips"]
        self.assertEqual([info["start"], info["end"]], [2, 15])
        self.assertEqual(digest(self.root / "samples" / info["file"]), info["sha256"])

    def test_frame_callback_and_clock(self):
        events = [dict(start=16, peak=17, end=19, id="A", kind="lift")]
        m = self.meta
        canvas = np.zeros((48, 72, 3), np.uint8)
        with patch("preview.cv2.VideoCapture") as cap:
            cap.return_value.grab.return_value = True
            cap.return_value.retrieve.return_value = (True, canvas)
            result = preview.compare(
                self.job, self.root / "samples", events, lambda i: canvas, extra=[30]
            )
        self.assertEqual(result["status"], "pending inspection")
        self.assertEqual(
            result["frames"], [0, 15, 16, 17, 18, 19, 20, 30, m["frames"] - 1]
        )
        self.assertEqual(len(result["images"]), 9)


if __name__ == "__main__":
    unittest.main()
