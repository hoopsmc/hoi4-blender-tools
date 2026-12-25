"""Imported action edits, exercised without Blender or external assets."""
import unittest

from hoi4_blender_tools.motion import Clip, bake, check_expansion, rebake
from hoi4_blender_tools.wire import FormatError, loads


IDENTITY = (0, 0, 0, 1)


def fixture():
    rows = [
        [((f, 0, 0), IDENTITY, (1 + f / 8,)),
         ((0, 1, 0), IDENTITY, (1,)),
         ((0, 0, f), IDENTITY, (1,))]
        for f in range(3)
    ]
    doc = bake(["root", "hand", "tip"], 30.625, rows)
    doc.root.put("pdxasset", "i", [1, 7])
    doc.root.add("extra").put("tag", "s", ["untouched"])
    info = doc.root.one("info")
    info.put("mode", "i", [42])
    root = info.one("root")
    root.put("sa", "s", ["stq"])
    root.put("t", "f", [7, 8, 9])
    root.put("q", "f", [1, 0, 0, 0])
    root.put("s", "f", [9])
    root.add("annotation").put("tag", "i", [99])
    samples = doc.root.one("samples")
    samples.put("q", "f", [0, 0, 0, 1, 0, 0, 0, -1, 0, 0, 0, 1])
    samples.put("extra", "i", [])
    samples.add("metadata").put("tag", "s", ["kept"])
    return loads(doc.dumps())


def poses(clip):
    return [clip.pose(i) for i in range(clip.count)]


class AnimationTests(unittest.TestCase):
    def test_isolated_hand_edit_on_reordered_rig(self):
        source = fixture()
        raw = source.dumps()
        clip = Clip(source)
        rows = [[row[1], row[2], row[0]] for row in poses(clip)]
        rows[1][2] = ((1.0000005, 0, 0), IDENTITY, (1.125,) * 3)
        rows[1][0] = ((0, 1, 0.0000001), IDENTITY, (1,))
        out = rebake(source, ["hand", "tip", "root"], clip.fps, rows, changed={(0, "t")})
        self.assertEqual(source.dumps(), raw)
        expected = Clip(loads(raw))
        expected.edit(1, "t", 1, (0, 1, 0.0000001))
        self.assertEqual(out.dumps(), expected.doc.dumps())

    def test_edited_rotation_stays_continuous_and_base_is_independent(self):
        source = fixture()
        clip = Clip(source)
        rows = poses(clip)
        rows[0][0] = ((5, 4, 3), (0, 0, -0.6, -0.8), (2,))
        out = Clip(rebake(source, clip.names, clip.fps, rows))
        self.assertEqual(out.tracks[0].base, clip.tracks[0].base)
        self.assertEqual(out.channel(0, 0, 0), (5, 4, 3))
        self.assertEqual(out.channel(0, 0, 2), (2,))
        self.assertGreater(out.channel(0, 0, 1)[2], 0)
        self.assertTrue(all(out.channel(0, i, 1)[3] > 0 for i in range(3)))

    def test_timing_and_new_sample_count(self):
        source = fixture()
        clip = Clip(source)
        out = rebake(source, clip.names, 60, poses(clip))
        expected = loads(source.dumps())
        expected.root.one("info").put("fps", "f", [60])
        self.assertEqual(out.dumps(), expected.dumps())
        out = rebake(source, clip.names, 15, iter(poses(clip)[::2]))
        reread = Clip(loads(out.dumps()))
        self.assertEqual((reread.fps, reread.count), (15, 2))
        self.assertEqual(poses(reread), poses(clip)[::2])
        self.assertEqual(reread.tracks[0].base, clip.tracks[0].base)
        self.assertEqual(out.root.one("samples").one("metadata").get("tag"), ["kept"])

    def test_duplicate_order_and_empty_arrays(self):
        source = fixture()
        source.root.one("info").one("tip").name = "hand"
        clip = Clip(source)
        self.assertEqual(rebake(source, clip.names, clip.fps, poses(clip)).dumps(), source.dumps())
        with self.assertRaises(FormatError):
            rebake(source, reversed(clip.names), clip.fps, poses(clip))
        still = bake(["root"], 30, [[((0, 0, 0), IDENTITY, (1,))]])
        still.root.one("samples").put("q", "f", [])
        out = rebake(still, ["root"], 30, [[((1, 2, 3), IDENTITY, (1,))]])
        self.assertEqual(len(out.root.one("samples").get("q")), 0)
        self.assertEqual(Clip(out).tracks[0].base[0], (1, 2, 3))

    def test_mixed_scale_widths_and_constant_promotion(self):
        source = fixture()
        source.root.one("info").one("hand").put("s", "f", [1, 2, 3])
        clip = Clip(source)
        rows = poses(clip)
        rows[1][1] = ((0, 1, 0), IDENTITY, (4, 5, 6))
        out = Clip(rebake(source, clip.names, clip.fps, rows))
        self.assertEqual(poses(out), rows)
        self.assertEqual(out.stride[2], 4)
        rows[1][0] = ((1, 0, 0), IDENTITY, (2, 1, 1))
        with self.assertRaises(FormatError):
            rebake(source, clip.names, clip.fps, rows)

    def test_expansion_guards(self):
        check_expansion(600, 100)
        with self.assertRaises(FormatError):
            check_expansion(2_147_483_647, 1)
        with self.assertRaises(FormatError):
            bake(["x"], 30, range(1_000_000))
        with self.assertRaises(FormatError):
            rebake(fixture(), ["root", "hand", "tip"], 30, range(1_000_000))


if __name__ == "__main__":
    unittest.main()
