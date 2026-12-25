"""Original miniature game tree with an alias and a renamed child track."""
from pathlib import Path
import tempfile
import unittest
import zipfile

from hoi4_blender_tools import wire
from hoi4_blender_tools.motion import bake
from scripts.pair_corpus import verify_pairs


def skeleton(names):
    doc = wire.Document()
    doc.root.put("pdxasset", "i", [1, 0])
    bones = doc.root.add("object").add("shape").add("skeleton")
    for i, name in enumerate(names):
        bone = bones.add(name)
        bone.put("ix", "i", [i])
        if i:
            bone.put("pa", "i", [0])
        bone.put("tx", "f", [1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0])
    return doc.dumps()


class PairSurveyTests(unittest.TestCase):
    def test_known_bad_pair_requires_the_exact_difference(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            gfx = root / "gfx"
            gfx.mkdir()
            (gfx / "example.gfx").write_text(
                'pdxmesh = { file = "test_object_compass.mesh" animation = { type = "idle" } }',
                encoding="utf-8", newline="\n")
            (gfx / "example.asset").write_text(
                'animation = { name = "idle" file = "test_object_idle.anim" }',
                encoding="utf-8", newline="\n")
            pose = ((0, 0, 0), (0, 0, 0, 1), (1,))
            (gfx / "test_object_idle.anim").write_bytes(bake(["base", "joint2"], 30, [[pose, pose]]).dumps())
            mesh = gfx / "test_object_compass.mesh"
            mesh.write_bytes(skeleton(["base", "joint1"]))
            report = verify_pairs(root)
            self.assertTrue(report["ok"], report)
            self.assertEqual(len(report["invalid_pairs_rejected"]), 1)
            self.assertEqual(report["passed"], 0)
            mesh.write_bytes(skeleton(["base", "other"]))
            self.assertFalse(verify_pairs(root)["ok"])

    def test_virtual_paths_alias_and_child_rename(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            models = root / "integrated_dlc" / "example" / "gfx" / "models"
            models.mkdir(parents=True)
            (models / "case.mesh").write_bytes(skeleton(["Root_source", "elbow"]))
            (root / "gfx").mkdir()
            (root / "gfx" / "test.gfx").write_text('''objectTypes = {
                pdxmesh = { file = "/gfx/models/CASE.mesh"
                    # animation = { type = "not_defined" }
                    animation = { id = "idle" type = "example" }
                    animation = { id = "training" type = "example" }
                }
            }''', encoding="utf-8", newline="\n")
            (root / "dlc").mkdir()
            pose = ((0, 0, 0), (0, 0, 0, 1), (1,))
            with zipfile.ZipFile(root / "dlc" / "example.zip", "w") as archive:
                archive.writestr("gfx/model/test.asset", 'animation = { name = "example" file = "case.anim" }')
                archive.writestr("gfx/model/case.anim", bake(["Root", "elbow"], 30, [[pose, pose]]).dumps())
            valid = verify_pairs(root)
            self.assertTrue(valid["ok"], valid)
            self.assertEqual((valid["bindings"], valid["pairs"], valid["root_aliases"]), (2, 1, 1))
            (models / "case.mesh").write_bytes(skeleton(["Root", "wrist"]))
            invalid = verify_pairs(root)
            self.assertFalse(invalid["ok"])
            self.assertEqual(invalid["failures"], [
                {"mesh": "case.mesh", "animation": "case.anim", "codes": ["BONE_SET"]}
            ])
