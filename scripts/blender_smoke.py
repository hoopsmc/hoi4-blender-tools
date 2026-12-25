"""Run in a disposable, factory-startup background Blender process."""
from pathlib import Path
import sys
import tempfile

import bpy

if not bpy.app.background:
    raise RuntimeError("Run as a background test")

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import hoi4_blender_tools as extension
from hoi4_blender_tools import wire, api
from hoi4_blender_tools.mesh import stream, Corner
from hoi4_blender_tools.motion import bake, Clip
from hoi4_blender_tools.blender_export import (
    import_meshfile, import_animfile, export_meshfile, export_animfile,
)


def sample():
    doc=wire.Document()
    doc.root.put("pdxasset","i",[1,0])
    shape=doc.root.add("object").add("sample")
    shader=wire.Block("material")
    shader.put("shader","s",["PdxMeshAdvanced"])
    shader.put("diff","s",["sample.dds"])
    v=[Corner(i,(x,y,0),(0,0,1),(1,0,0,1),((x,y),),((0,1.0),))
       for i,(x,y) in enumerate(((0,0),(1,0),(1,1),(0,1)))]
    shape.entries.append(stream([[v[0],v[1],v[2]],[v[0],v[2],v[3]]],shader))
    bone=shape.add("skeleton").add("Root")
    bone.put("ix","i",[0])
    bone.put("tx","f",[1,0,0,0,1,0,0,0,1,0,0,0])
    loc=doc.root.add("locator").add("tip")
    loc.put("p","f",[1,1,0])
    loc.put("q","f",[0,0,0,1])
    loc.put("pa","s",["Root"])
    return doc


def exercise(directory):
    mesh=directory/"sample.mesh"
    anim=directory/"sample.anim"
    doc=sample()
    motion=bake(["Root"],30.6,[[((t,0,0),(0,0,0,1),(1,))] for t in (0,0.5,1.0)])
    assert api.save(mesh,doc)["ok"]
    assert api.save(anim,motion)["ok"]
    before=(bpy.context.scene.render.fps,bpy.context.scene.render.fps_base)
    bpy.ops.object.select_all(action="DESELECT")
    data=import_meshfile(mesh)
    target=data["armatures"][0]
    for obj in data["objects"]+data["locators"]+[target]:
        obj.select_set(True)
    bpy.context.view_layer.objects.active=target
    result=import_animfile(anim,target=target)
    assert result["armature"]==target
    second=directory/"second.mesh"
    again=directory/"second.anim"
    export_meshfile(second)
    export_animfile(again,target=target)
    assert mesh.read_bytes()==second.read_bytes()
    assert anim.read_bytes()==again.read_bytes()
    assert before==(bpy.context.scene.render.fps,bpy.context.scene.render.fps_base)
    data["objects"][0].data.vertices[0].co.x+=0.1
    data["objects"][0].data.update()
    export_meshfile(second)
    edited=wire.read(second).root.one("object").one("sample").one("mesh")
    assert len(edited.get("p"))==12 and abs(edited.get("p")[0]-.1)<1e-5
    assert Clip(wire.read(again)).count==3


extension.register()
try:
    with tempfile.TemporaryDirectory() as temp:
        exercise(Path(temp))
    print("HOI4 Blender smoke passed",bpy.app.version_string)
finally:
    extension.unregister()
