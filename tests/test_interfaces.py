"""Offline end-to-end trials with generated inputs and no installed game."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest

from hoi4_blender_tools import api, cli, wire
from hoi4_blender_tools.gfx import overrides_for
from hoi4_blender_tools.mesh import stream
from tests.test_core import quad


def model():
    doc=wire.Document()
    doc.root.put("pdxasset","i",[1,0])
    shape=doc.root.add("object").add("unit")
    mat,(a,b,c,d)=quad()
    shape.entries.append(stream([(a,b,c),(a,c,d)],mat))
    return doc


def invoke(*args):
    log=StringIO()
    with redirect_stdout(log):
        code=cli.main([str(a) for a in args])
    result=json.loads(log.getvalue())
    assert result["ok"]==(code==0)
    return result


class Interfaces(unittest.TestCase):
    def test_graphics_uses_only_complete_definitions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            asset=root/"unit.mesh"
            file=root/"unit.gfx"
            asset.write_bytes(model().dumps())
            (root/"paint.dds").write_bytes(b"fixture")
            contents=('objectTypes={ pdxmesh={ file="unit.mesh" '
                      'meshsettings={ name="unit" index=0 texture_diffuse="paint.dds" } }')
            file.write_text(contents,encoding="utf-8")
            report=invoke("check",asset,"--gfx",file)
            self.assertTrue(report["ok"])
            self.assertEqual([x["code"] for x in report["issues"]],["GFX_EOF"])
            file.write_text(contents+"}",encoding="utf-8")
            self.assertFalse(invoke("check",asset,"--gfx",file)["issues"])
            file.write_text(contents[:-3],encoding="utf-8")
            with self.assertRaises(wire.FormatError):
                overrides_for(asset,[file])
            self.assertFalse(invoke("check",asset,"--gfx",file)["ok"])

    def test_cli_writes_only_valid_separate_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            asset=root/"unit.mesh"
            out=root/"copy.mesh"
            original=model().dumps()
            asset.write_bytes(original)
            self.assertFalse(invoke("roundtrip",asset,"--out",asset)["ok"])
            self.assertTrue(invoke("roundtrip",asset,"--out",out)["ok"])
            self.assertEqual(out.read_bytes(),original)
            asset.write_bytes(original[:-4])
            self.assertFalse(invoke("roundtrip",asset,"--out",out)["ok"])
            self.assertEqual(out.read_bytes(),original)
            self.assertFalse(invoke("check",out,"--fps","nan")["ok"])
            self.assertFalse(invoke("check",out,"--unsupported")["ok"])
            self.assertFalse(invoke("roundtrip",out)["ok"])
            doc=model()
            doc.root.one("object").one("unit").one("mesh").get("tri")[0]=999
            self.assertFalse(api.save(out,doc)["ok"])
            self.assertEqual(out.read_bytes(),original)


if __name__=="__main__":
    unittest.main()
