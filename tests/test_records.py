"""Original fixtures for duplicate shapes, locator resolution and preserved fields."""
from copy import deepcopy
from dataclasses import replace
import unittest

from hoi4_blender_tools import api, wire, worker
from hoi4_blender_tools.mesh import rig_layout, stream
from hoi4_blender_tools.motion import bake, Clip, rebake, match_tracks
from tests.test_core import quad


IDENTITY = [1,0,0,0,1,0,0,0,1,0,0,0]


def model():
    doc=wire.Document()
    doc.root.put("pdxasset","i",[1,0])
    obj=doc.root.add("object")
    for slot in range(3):
        shape=obj.add("hull")
        shader,corners=quad()
        if slot==0:
            shader.put("shader","s",["Collision"])
        a,b,c,d=[replace(v,weights=((0,1.0),) if slot else ()) for v in corners]
        part=stream([(a,b,c),(a,c,d)],shader)
        shape.entries.append(part)
        sk=shape.add("skeleton")
        for i in range(2):
            bone=sk.add("pivot")
            bone.put("ix","i",[i])
            tx=IDENTITY.copy()
            tx[9]=slot
            bone.put("tx","f",tx if slot else [0]*12)
    loc=doc.root.add("locator").add("flag")
    loc.put("p","f",[1,0,0])
    loc.put("q","f",[0,0,0,1])
    loc.put("pa","s",["pivot"])
    return doc


class RecordTests(unittest.TestCase):
    def test_infantry_root_is_an_alias_only_at_the_root(self):
        self.assertEqual(match_tracks(["root"],["joint1"],[-1]).alias,("root","joint1"))
        with self.assertRaises(wire.FormatError):
            match_tracks(["root","arm"],["joint1","arm"],[-1,0])
        doc=model()
        for shape in doc.root.one("object").blocks():
            a,b=shape.one("skeleton").blocks()
            a.name,b.name="Root_source","pivot"
            b.put("pa","i",[0])
        pose=((0,0,0),(0,0,0,1),(1,))
        clip=bake(["Root","pivot"],30,[[pose,pose],[pose,pose]])
        result=api.check_pair(doc,clip)
        self.assertTrue(result["ok"],result["issues"])
        self.assertIn("ROOT_ALIAS",[r["code"] for r in result["issues"]])
        shifted=((.25,0,0),(0,0,0,1),(1,))
        edit=rebake(clip,["Root_source","pivot"],30,[[pose,pose],[shifted,pose]],parents=[-1,0])
        self.assertEqual(Clip(edit).names,("Root","pivot"))
        self.assertEqual(Clip(edit).pose(1)[0],shifted)
        for shape in doc.root.one("object").blocks():
            a,b=shape.one("skeleton").blocks()
            a.name="renamed"
        self.assertFalse(api.check_pair(doc,clip)["ok"])
        for shape in doc.root.one("object").blocks():
            a,b=shape.one("skeleton").blocks()
            a.name="Root_source"
            a.put("pa","i",[1])
            b.put("pa","i",[-1])
        self.assertFalse(api.check_pair(doc,clip)["ok"])

    def test_helper_identity_survives_seams_and_deletion(self):
        doc=model()
        part=doc.root.one("object").blocks()[1].one("mesh")
        part.one("skin").get("w")[12]=0
        doc=wire.loads(doc.dumps())
        shape=doc.root.one("object").blocks()[1]
        part=shape.one("mesh")
        mat,corners=quad()
        a,b,c,d=[replace(v,weights=((0,1.0),)) for v in corners]
        helper=replace(d,weights=((-1,0.0),),helper_row=3)
        seam=replace(a,uv=((.2,0),(1,0)))
        for faces in ([(a,b,c),(seam,c,helper)],[(a,c,replace(helper,vertex=2),)]):
            source=shape.one("mesh")
            edited=stream(faces,mat,source=part)
            shape.replace(source,edited)
            result=api.check(doc)
            self.assertTrue(result["ok"],result["issues"])
            self.assertTrue(api.prepare(doc)[1]["ok"])
        with self.assertRaises(wire.FormatError):
            stream([(a,c,replace(d,weights=((-1,0.0),)))],mat,source=part)

    def test_parent_ranking_and_collision_copy(self):
        doc=model()
        shapes=doc.root.one("object").blocks()
        reps,matches=rig_layout(shapes)
        self.assertEqual(matches["pivot"][:3],[(1,0),(1,1),(2,0)])
        self.assertNotEqual(reps[1],reps[2])
        result=api.check(doc)
        self.assertTrue(result["ok"],result["issues"])
        warnings=[x for x in result["issues"] if x["code"]=="AMBIGUOUS_PARENT"]
        self.assertEqual([(x["shape"],x["joint"]) for x in warnings],[(1,0)])
        self.assertEqual(rig_layout(shapes[:2])[0],{0:1,1:1})

    def test_bad_bind_is_fatal_only_when_weighted(self):
        doc=model()
        bones=doc.root.one("object").blocks()[1].one("skeleton").blocks()
        bones[1].put("tx","f",[0]*12)
        self.assertTrue(api.check(doc)["ok"])
        bones[0].put("tx","f",[0]*12)
        self.assertFalse(api.check(doc)["ok"])

    def test_equal_records_replace_by_identity(self):
        obj=wire.Block("test")
        first,second=obj.add("same"),obj.add("same")
        obj.replace(second,wire.Block("changed"))
        self.assertIs(obj.blocks()[0],first)
        self.assertEqual([x.name for x in obj.blocks()],["same","changed"])

    def test_material_metadata_and_unknown_nested_data(self):
        mat,(a,b,c,d)=quad()
        part=stream([(a,b,c),(a,c,d)],mat)
        part.one("material").put("extra","i",[7])
        part.one("material").add("variation").put("x","f",[2.5])
        mat.put("diff","s",["new.dds"])
        edited=stream([(a,b,c),(a,c,d)],mat,source=part)
        changed=edited.one("material")
        self.assertEqual(changed.get("diff"),["new.dds"])
        self.assertEqual(changed.get("extra")[0],7)
        self.assertEqual(changed.one("variation").get("x")[0],2.5)
        self.assertNotEqual(changed.get("diff"),part.one("material").get("diff"))
        part.put("foreign_vertex_attribute","f",[1.0]*4)
        with self.assertRaises(wire.FormatError):
            stream([(a,b,c),(a,c,d)],mat,source=part)

    def test_worker_preserves_unweighted_and_duplicate_slots(self):
        doc=model()
        skin=doc.root.one("object").blocks()[1].one("mesh").one("skin")
        skin.get("w")[0]=0
        data=doc.dumps()
        self.assertFalse(api.check(doc)["ok"])
        doc=wire.loads(data)
        self.assertTrue(api.check(doc)["ok"])
        self.assertEqual(worker.dump(worker.parse(data)),data)
        root=worker.parse(data)
        next(n for n in root.walk() if n.name=="material").properties["diff"]=["replacement.dds"]
        self.assertTrue(api.prepare(worker.document(root))[1]["ok"])
        altered=deepcopy(doc)
        altered.root.one("object").blocks()[1].one("mesh").one("material").put("n","i",[1])
        self.assertFalse(api.check(altered)["ok"])


if __name__=="__main__":
    unittest.main()
