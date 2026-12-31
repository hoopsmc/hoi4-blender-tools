"""Floor and slip checks on a small rig built here: a root with an arm that holds a plate and a two-part leg."""
from contextlib import redirect_stdout
from importlib.util import find_spec
from io import StringIO
import math
from pathlib import Path
import tempfile
import unittest

from hoi4_blender_tools import cli, wire
from hoi4_blender_tools.mesh import Corner, stream
from hoi4_blender_tools.motion import bake

BONES = (("root", None, (0, 0, 0)), ("hand", 0, (0, 1, 0)), ("hip", 0, (0, 1, 0)), ("foot", 2, (1, 1, 0)))
NAMES = [name for name, _, _ in BONES]


def mesh(corners, bones=()):
    doc = wire.Document()
    shape = doc.root.add("object").add("part")
    material = wire.Block("material")
    material.put("shader", "s", ["PdxMeshAdvanced"])
    shape.entries.append(stream([[Corner(i, p, (0, 0, 1)) for i, p in enumerate(corners)]], material, name="mesh"))
    if bones:
        skeleton = shape.add("skeleton")
        for index, (name, parent, at) in enumerate(bones):
            joint = skeleton.add(name)
            joint.put("ix", "i", [index])
            if parent is not None:
                joint.put("pa", "i", [parent])
            joint.put("tx", "f", [1, 0, 0, 0, 1, 0, 0, 0, 1, *(-v for v in at)])
    return doc


BODY = mesh([(0, 0, 0), (2, 0, 0), (0, 2, 0)], BONES)
PLATE = mesh([(-0.5, 0, 0), (0.5, 0, 0), (0, 0, 0.2)])


def turn(degrees):
    half = math.radians(degrees) / 2
    return (0, 0, math.sin(half), math.cos(half))


def clip(*keys):
    """Each key: (hand height, hand degrees, hip degrees). The leg counter-turns so the foot keeps its key place."""
    frames = []
    for height, hand, hip in keys:
        knee = math.radians(-hip)
        frames.append([((0, 0, 0), turn(0), (1,)), ((0, height, 0), turn(hand), (1,)),
                       ((0, 1, 0), turn(hip), (1,)),
                       ((math.cos(knee), math.sin(knee), 0), turn(0), (1,))])
    return bake(NAMES, 30, frames)


@unittest.skipUnless(find_spec("numpy"), "numpy is not installed")
class ContactTests(unittest.TestCase):
    def run_cli(self, motion, *arguments):
        with tempfile.TemporaryDirectory() as folder:
            for name, doc in (("body.mesh", BODY), ("plate.mesh", PLATE), ("fall.anim", motion)):
                (Path(folder) / name).write_bytes(doc.dumps())
            output = StringIO()
            with redirect_stdout(output):
                code = cli.main(["contact", str(Path(folder) / "fall.anim"), "--rig", str(Path(folder) / "body.mesh"),
                                 *(a.replace("PLATE", str(Path(folder) / "plate.mesh")) for a in arguments)])
            return code, output.getvalue()

    def test_a_held_mesh_below_the_floor_only_between_keys(self):
        # The plate is level and just above the floor on both keys and stands on edge halfway.
        swing = clip((0.3, 0, 0), (0.3, 180, 0))
        code, output = self.run_cli(swing, "--held", "hand=PLATE", "--steps", "1")
        self.assertEqual(code, 0, output)
        code, output = self.run_cli(swing, "--held", "hand=PLATE")
        self.assertEqual(code, 1, output)
        self.assertIn("ERROR BELOW_FLOOR clip=fall object=hand:plate first=key 1.", output)
        self.assertIn("deepest=-0.200000 at key 1.5 (0.017s)", output)
        code, output = self.run_cli(clip((0.6, 0, 0), (0.6, 180, 0)), "--held", "hand=PLATE")
        self.assertEqual(code, 0, output)
        self.assertIn("OK BELOW_FLOOR clip=fall object=hand:plate lowest=+0.100000", output)

    def test_a_planted_foot_that_slips_between_keys(self):
        # The hip turns and the knee offset turns back: exact on the keys, cut short along the chord between them.
        code, output = self.run_cli(clip((1, 0, 0), (1, 0, 20)), "--planted", "foot")
        self.assertEqual(code, 1, output)
        self.assertIn("ERROR SLIP clip=fall object=foot first=key 1.5 of 2", output)
        self.assertIn("planted on 1 of 1 intervals", output)
        code, output = self.run_cli(clip((1, 0, 0), (1, 0, 0)), "--planted", "foot")
        self.assertEqual(code, 0, output)
        self.assertIn("slip=0.000000", output)

    def test_an_unknown_bone_is_an_input_error(self):
        code, output = self.run_cli(clip((1, 0, 0), (1, 0, 0)), "--planted", "toe")
        self.assertEqual(code, 1)
        self.assertIn("No bone named toe", output)


if __name__ == "__main__":
    unittest.main()
