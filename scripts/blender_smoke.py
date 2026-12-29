"""Run in a disposable, factory-startup background Blender process."""
from copy import deepcopy
from pathlib import Path
from importlib import import_module
import os
import sys
import tempfile

import bpy

if not bpy.app.background:
    raise RuntimeError("Run as a background test")

installed="--installed" in sys.argv
if installed:
    # Test the enabled extension only in an explicitly isolated profile.
    prefix="bl_ext.user_default.hoi4_blender_tools"
    local=Path(os.environ["BLENDER_USER_EXTENSIONS"]).resolve()
    repo=next(r for r in bpy.context.preferences.extensions.repos if r.module=="user_default")
    if not Path(repo.directory).resolve().is_relative_to(local):
        raise RuntimeError("Expected a disposable user extension repository")
    assert bpy.ops.preferences.addon_enable(module=prefix)=={"FINISHED"}
else:
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    prefix="hoi4_blender_tools"
extension=import_module(prefix)
if installed:
    assert Path(extension.__file__).resolve().is_relative_to(local)
wire=import_module(prefix+".wire")
api=import_module(prefix+".api")
mesh_tools=import_module(prefix+".mesh")
motion_tools=import_module(prefix+".motion")
backend=import_module(prefix+".blender_export")
stream,Corner=mesh_tools.stream,mesh_tools.Corner
bake,Clip=motion_tools.bake,motion_tools.Clip
import_meshfile,import_animfile=backend.import_meshfile,backend.import_animfile
export_meshfile,export_animfile=backend.export_meshfile,backend.export_animfile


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


def new_model(directory):
    bpy.ops.object.select_all(action="DESELECT")
    bpy.ops.object.armature_add()
    rig=bpy.context.object
    bone=rig.data.bones[0]
    bpy.ops.mesh.primitive_plane_add()
    model=bpy.context.object
    group=model.vertex_groups.new(name=bone.name)
    group.add(list(range(4)),1,"REPLACE")
    model.modifiers.new("Skin","ARMATURE").object=rig
    tip=bpy.data.objects.new("muzzle",None)
    bpy.context.collection.objects.link(tip)
    tip.parent=rig
    tip.parent_type="BONE"
    tip.parent_bone=bone.name
    tip.location=(0,1,0)
    for obj in (rig,model,tip):
        obj.select_set(True)
    bpy.context.view_layer.objects.active=model
    assert bpy.ops.hoi4.set_material(shader="PdxMeshAdvanced",diffuse="paint.dds",
                                     normal="surface.dds",specular="metal.dds")=={"FINISHED"}
    assert bpy.ops.hoi4.check()=={"FINISHED"}
    filename=directory/"created.mesh"
    assert bpy.ops.hoi4.export_mesh(filepath=str(filename))=={"FINISHED"}
    doc=wire.read(filename)
    shape=doc.root.one("object").one(model.data.name)
    part=shape.one("mesh")
    assert len(part.get("p"))==12 and len(part.get("tri"))==6
    assert tuple(part.one("skin").get("bones"))==(1,)
    assert tuple(shape.one("skeleton").one(bone.name).get("ix"))==(0,)
    assert doc.root.one("locator").one(tip.name).get("pa")==[bone.name]
    mat=part.one("material")
    assert [mat.get(k)[0] for k in ("diff","n","spec")]==["paint.dds","surface.dds","metal.dds"]


def exercise_names(directory):
    # Two Blender objects can share one file shape. Reserve both base names
    # first so automatic Blender suffixes cannot be mistaken for edits.
    for name in ("sample","tip"):
        if name not in bpy.data.objects:
            bpy.context.collection.objects.link(bpy.data.objects.new(name,None))
    bpy.ops.object.select_all(action="DESELECT")
    src=directory/"names.mesh"
    out=directory/"renamed.mesh"
    doc=sample()
    shape=doc.root.one("object").one("sample")
    shape.entries.insert(1,deepcopy(shape.one("mesh")))
    assert api.save(src,doc)["ok"]
    imported=import_meshfile(src)
    first,part=imported["objects"]
    point,=imported["locators"]
    assert point.name!="tip" and first.name!="sample" and part.name!="sample"
    for obj in (first,part,point,*imported["armatures"]):
        obj.select_set(True)
    bpy.context.view_layer.objects.active=first
    export_meshfile(out)
    assert src.read_bytes()==out.read_bytes()

    point.name="flash_point"
    export_meshfile(out)
    expected=wire.read(src)
    expected.root.one("locator").one("tip").name=point.name
    assert out.read_bytes()==expected.dumps(), "A name-only edit changed other locator data"
    point.location.x+=1
    part.name="new_housing"
    part.location.x+=2
    export_meshfile(out)
    edited=wire.read(out)
    loc=edited.root.one("locator").one("flash_point")
    assert abs(loc.get("p")[0]-2)<1e-5 and loc.get("pa")==["Root"]
    pieces=edited.root.one("object").one("new_housing").blocks("mesh")
    assert len(pieces)==2 and abs(pieces[0].get("p")[0])<1e-5 and abs(pieces[1].get("p")[0]-2)<1e-5
    good=out.read_bytes()

    def rejected(*words):
        check=backend.check_scene()
        assert not check["ok"] and any(all(w in issue["message"] for w in words) for issue in check["issues"]),check
        try:
            export_meshfile(out)
        except wire.FormatError as exc:
            assert all(w in str(exc) for w in words),exc
        else:
            raise AssertionError("Unexpected export")
        assert out.read_bytes()==good

    for name,data in (("added_point",None),("added_part",first.data)):
        extra=bpy.data.objects.new(name,data)
        bpy.context.collection.objects.link(extra)
        extra.select_set(True)
        rejected(name,extension.__version__,"imported model")
        bpy.data.objects.remove(extra,do_unlink=True)
    extra=part.copy()
    bpy.context.collection.objects.link(extra)
    extra.select_set(True)
    rejected(extra.name,extension.__version__,"imported model")
    bpy.data.objects.remove(extra,do_unlink=True)
    first.name="other_housing"
    rejected(first.name,part.name)
    print("HOI4 names passed: suffixes, locator and shape edits, positions, unsupported additions and conflicting names")


def exercise_copies(directory):
    """Duplicate real Blender selections, including a rig and a parented point."""
    failures=[]
    for label,streams,shape_name,point_name in (
        ("one",1,"single","socket"),("two",2,"housing","flame"),
        ("numbered",2,"part.007","vent.014"),
    ):
        src=directory/f"{label}.mesh"
        out=directory/f"{label}_copy.mesh"
        doc=sample()
        shape=doc.root.one("object").one("sample")
        shape.name=shape_name
        if streams==2:
            shape.entries.insert(1,deepcopy(shape.one("mesh")))
        doc.root.one("locator").one("tip").name=point_name
        assert api.save(src,doc)["ok"]
        bpy.ops.object.select_all(action="DESELECT")
        data=import_meshfile(src)
        originals=data["objects"]+data["locators"]+data["armatures"]
        for obj in originals:
            obj.select_set(True)
        bpy.context.view_layer.objects.active=data["objects"][0]

        def verify(stage,expected):
            check=backend.check_scene()
            if not check["ok"]:
                failures.append((label,stage,[i["message"] for i in check["issues"] if i["severity"]=="error"]))
                return
            result=export_meshfile(out)
            if out.read_bytes()!=expected:
                failures.append((label,stage,"file changed"))
            warnings=[i for i in check["issues"] if i["code"]=="COPY_SUFFIX"]
            assert warnings==[i for i in result["issues"] if i["code"]=="COPY_SUFFIX"]
            if stage=="copy of a rename":
                assert any(f"replacement_{label}." in i["where"] and
                           f"replacement_{label}" in i["message"] for i in warnings),warnings

        original=src.read_bytes()
        for generation in (1,2):
            assert bpy.ops.object.duplicate()=={"FINISHED"}
            assert len(bpy.context.selected_objects)==streams+2
            assert all(not obj.select_get() for obj in originals)
            verify(f"copy {generation}",original)
        # The selection may include Blender's own suffixes on every object.
        names=[obj.name for obj in bpy.context.selected_objects]
        blend=directory/f"{label}_copies.blend"
        bpy.ops.wm.save_as_mainfile(filepath=str(blend),compress=True)
        bpy.ops.wm.open_mainfile(filepath=str(blend),load_ui=False)
        bpy.ops.object.select_all(action="DESELECT")
        for name in names:
            bpy.data.objects[name].select_set(True)
        verify("reopened",original)
        point=next(obj for obj in bpy.context.selected_objects if obj.type=="EMPTY")
        point.name=f"replacement_{label}"
        expected=wire.read(src)
        expected.root.one("locator").one(point_name).name=point.name
        verify("one renamed locator",expected.dumps())
        assert bpy.ops.object.duplicate()=={"FINISHED"}
        verify("copy of a rename",expected.dumps())
        if label=="one":
            # An unrelated object with the same stem cannot explain this suffix.
            unrelated=bpy.data.objects.new("unrelated",None)
            bpy.context.collection.objects.link(unrelated)
            copy=next(obj for obj in bpy.context.selected_objects if obj.type=="EMPTY")
            copy.name="unrelated.1001"
            previous=out.read_bytes()
            report=backend.check_scene()
            assert not report["ok"] and any(copy.name in i["message"] and "copy suffix" in i["message"]
                                            for i in report["issues"]),report
            try:
                export_meshfile(out)
            except wire.FormatError as exc:
                assert copy.name in str(exc) and "copy suffix" in str(exc)
            else:
                raise AssertionError("Ambiguous suffix was silently exported")
            assert out.read_bytes()==previous
            copy.name="outlet.42"
            expected.root.one("locator").blocks()[0].name=copy.name
            verify("short numeric rename",expected.dumps())
    assert not failures,failures
    print("HOI4 duplicate selections passed: one and two streams, numbered originals, two generations, reopen and rename")


def exercise(directory):
    mesh=directory/"sample.mesh"
    anim=directory/"sample.anim"
    doc=sample()
    motion=bake(["Root"],30.6,[[((t,0,0),(0,0,0,1),(1,))] for t in (0,0.5,1.0)])
    motion.root.one("info").one("Root").put("extension","i",[9])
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
    report=backend.check_scene(expected_fps=30.6)
    assert report["ok"] and report["mesh"]["streams"]==1 and report["animation"]["samples"]==3
    assert not backend.check_scene(expected_fps=24)["ok"]
    second=directory/"second.mesh"
    again=directory/"second.anim"
    export_meshfile(second)
    export_animfile(again,target=target)
    assert mesh.read_bytes()==second.read_bytes()
    assert anim.read_bytes()==again.read_bytes()
    assert before==(bpy.context.scene.render.fps,bpy.context.scene.render.fps_base)
    obj=data["objects"][0]
    sign=obj.data.attributes["hoi4_sign"].data[0]
    initial=sign.value
    sign.value=-initial
    export_meshfile(second)
    assert wire.read(second).root.one("object").one("sample").one("mesh").get("ta")[3]==-initial
    obj.data.attributes["hoi4_sign"].data[0].value=initial
    assert obj.data.attributes["hoi4_sign"].data[0].value==initial
    obj.active_material["hoi4_diff"]="repaint.dds"
    export_meshfile(second)
    expected=wire.read(mesh)
    expected.root.one("object").one("sample").one("mesh").one("material").put("diff","s",["repaint.dds"])
    if second.read_bytes()!=expected.dumps():
        actual=wire.read(second)
        def fields(doc):
            return [(depth,x.name,tuple(x.data) if isinstance(x,wire.Field) else None)
                    for depth,x in doc.records()]
        from itertools import zip_longest
        different=[(x,y) for x,y in zip_longest(fields(expected),fields(actual)) if x!=y]
        raise AssertionError(("Repaint changed unrelated fields",different[:3]))
    obj.data.vertices[0].co.x+=0.1
    obj.data.update()
    export_meshfile(second)
    edited=wire.read(second).root.one("object").one("sample").one("mesh")
    assert len(edited.get("p"))==12 and abs(edited.get("p")[0]-.1)<1e-5
    action=result["action"]
    bag=action.layers[0].strips[0].channelbags[0]
    curve=next(c for c in bag.fcurves if c.data_path.endswith(".location") and c.array_index==0)
    curve.keyframe_points[1].co.y+=0.125
    curve.update()
    target.data.pose_position="REST"
    assert not backend.check_scene()["ok"]
    target.data.pose_position="POSE"
    export_animfile(again,target=target)
    clip=Clip(wire.read(again))
    assert clip.count==3 and clip.fps==Clip(wire.read(anim)).fps
    assert abs(clip.pose(1)[0][0][0]-0.625)<1e-5,clip.pose(1)
    assert clip.doc.root.one("info").one("Root").get("extension")[0]==9
    assert (bpy.context.scene.render.fps,bpy.context.scene.render.fps_base)==before
    # Reopen the session with a material, a vertex and an animation key edited.
    blend=directory/"session.blend"
    names=(obj.name,target.name,data["locators"][0].name)
    bpy.ops.wm.save_as_mainfile(filepath=str(blend),compress=True)
    bpy.ops.wm.open_mainfile(filepath=str(blend),load_ui=False)
    bpy.ops.object.select_all(action="DESELECT")
    for name in names:
        bpy.data.objects[name].select_set(True)
    target=bpy.data.objects[names[1]]
    export_meshfile(directory/"session.mesh")
    export_animfile(directory/"session.anim",target=target)
    assert (directory/"session.mesh").read_bytes()==second.read_bytes()
    assert (directory/"session.anim").read_bytes()==again.read_bytes()
    target.data.bones[0].name="Changed"
    try:
        export_meshfile(second)
    except wire.FormatError as exc:
        assert "Renamed bone" in str(exc)
    else:
        raise AssertionError("A renamed bone should have blocked export")
    assert second.read_bytes()==(directory/"session.mesh").read_bytes()


if not installed:
    extension.register()
try:
    with tempfile.TemporaryDirectory() as temp:
        new_model(Path(temp))
        exercise(Path(temp))
        exercise_names(Path(temp))
        exercise_copies(Path(temp))
    print("HOI4 Blender smoke passed",bpy.app.version_string,prefix)
finally:
    if not installed:
        extension.unregister()
