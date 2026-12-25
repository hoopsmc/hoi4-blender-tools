"""Convert evaluated animations and rest-pose meshes without changing action timing."""
from pathlib import Path
from copy import deepcopy
from math import floor, isfinite
import bpy
import numpy as np
from mathutils import Matrix, Vector, Quaternion
from . import wire, api
from .motion import Clip, bake, schedule
from .rig import matrix
from .blender_io import (
    C, Failure, PDX_SHADER, PDX_MESHINDEX, _at_rest, _bind, _bone_id, _capture,
    _keep, _location, _original, _rig, _rig_order, _signature, _skeleton, _tag,
    create_shader, import_meshfile,
)


def list_scene_pdx_meshes():
    return [o for o in bpy.context.scene.objects if o.type=="MESH" and any(s.material and s.material.get(PDX_SHADER) for s in o.material_slots)]


def set_mesh_index(obj,index):
    obj[PDX_MESHINDEX]=int(index)


def _members(selected):
    objects=list(bpy.context.selected_objects if selected else bpy.context.scene.objects)
    meshes=[o for o in objects if o.type=="MESH"]
    locators=[o for o in objects if o.type=="EMPTY"]
    if not meshes:
        raise Failure("Select at least one mesh")
    rigs={o.find_armature() or o.get("hoi4_rig") for o in meshes}
    rigs.update(o.parent for o in locators if o.parent_type=="BONE")
    rigs.discard(None)
    return meshes,locators,rigs


def mesh_document(selected=True):
    meshes,locators,rigs=_members(selected)
    sources={o.get("hoi4_source") for o in meshes+locators}
    if len(sources)>1:
        raise Failure("Select objects from one model per export")
    original=_original(meshes[0])
    if original:
        doc=deepcopy(original)
        models=doc.root.one("object")
        scene_keys={(o.get("hoi4_shape_id"),o.get(PDX_MESHINDEX)) for o in meshes}
        original_keys={(i,j) for i,s in enumerate(models.blocks()) for j,_ in enumerate(s.blocks("mesh"))}
        if scene_keys!=original_keys or len(scene_keys)!=len(meshes):
            raise Failure("Missing or repeated imported streams. Select the complete model")
        loc=doc.root.one("locator",required=False)
        expected=len(loc.blocks()) if loc else 0
        if sorted(o.get("hoi4_locator_id",-1) for o in locators)!=list(range(expected)):
            raise Failure("The locator list changed. Include every original locator")
    else:
        doc=wire.Document()
        doc.root.put("pdxasset","i",[1,0])
        models=doc.root.add("object")
        loc=doc.root.add("locator")
    with _at_rest(rigs):
        for obj in sorted(meshes,key=lambda o:o.get(PDX_MESHINDEX,0)):
            rig=obj.find_armature() or obj.get("hoi4_rig")
            if obj.mode!="OBJECT":
                raise Failure(f"{obj.name}: switch to Object Mode")
            scale=obj.matrix_world.to_scale()
            if any(abs(x-1)>1e-5 for x in scale) or obj.matrix_world.to_3x3().determinant()<=0:
                raise Failure(f"{obj.name}: apply scale and review mirrored axes")
            mesh=obj.data
            used={v for p in mesh.polygons for v in p.vertices}
            if len(used)!=len(mesh.vertices):
                loose=next(i for i in range(len(mesh.vertices)) if i not in used)
                raise Failure(f"{obj.name}: loose vertex {loose}")
            active=sorted({p.material_index for p in mesh.polygons})
            if not active or max(active)>=len(obj.material_slots):
                raise Failure(f"{obj.name}: missing material assignment")
            if original:
                if len(active)!=1:
                    raise Failure(f"{obj.name}: changing imported material count needs a new model")
                shape=models.blocks()[obj["hoi4_shape_id"]]
                source=shape.blocks("mesh")[obj[PDX_MESHINDEX]]
                old_rig=shape.one("skeleton",required=False)
                if old_rig:
                    if not rig:
                        raise Failure(f"{obj.name}: imported rig missing")
                    bones=_rig_order(rig)
                    old={b.get("ix")[0]:b for b in old_rig.blocks()}
                    for b in bones:
                        _bind(rig,b)
                        k=b.get("hoi4_index")
                        if k not in old or _bone_id(b)!=old[k].name or (b.parent["hoi4_index"] if b.parent else -1)!=(old[k].get("pa") or [-1])[0]:
                            raise Failure(f"{obj.name}: changed bone {b.name} or its parent")
                    if len(old)!=len(bones) or not np.allclose(np.array(rig.matrix_world),np.eye(4),atol=1e-6):
                        raise Failure(f"{obj.name}: changed rig size or object transform")
                candidate=_capture(obj,active[0],rig,source)
                if _signature(candidate)!=obj.get("hoi4_baseline"):
                    shape.entries[shape.entries.index(source)]=candidate
            else:
                shape=models.add(obj.get("hoi4_shape",obj.name))
                for slot in active:
                    shape.entries.append(_capture(obj,slot,rig))
                if rig:
                    shape.entries.append(_skeleton(rig)[0])
        for o in locators:
            candidate=_location(o)
            if original:
                prev=loc.blocks()[o["hoi4_locator_id"]]
                if _signature(candidate)!=o.get("hoi4_baseline"):
                    if set(f.name for f in prev.fields())-{"pa","q","tx","p"} or prev.blocks():
                        raise Failure(f"{o.name}: unknown locator data would be discarded")
                    loc.entries[loc.entries.index(prev)]=candidate
            else:
                loc.entries.append(candidate)
    return doc


def _write(filepath,doc,*,plain_txt=False,**policy):
    path=Path(filepath)
    result=api.save(path,doc,roots=[path.parent],**policy)
    if not result["ok"]:
        raise Failure(str(result["issues"]))
    if plain_txt:
        text=deepcopy(doc)
        text.text=True
        path.with_suffix(".txt").write_bytes(text.dumps(canonical=True))
    for warning in result["issues"]:
        print("HOI4",warning)
    return result


def export_meshfile(filepath,*,exp_mesh=True,exp_skel=True,exp_locs=True,exp_selected=True,
                    as_blendshape=False,split_verts=False,sort_verts="+",plain_txt=False,debug_mode=False):
    if not exp_mesh or as_blendshape or split_verts or sort_verts not in ("+",None):
        raise Failure("Use indexed HOI4 triangles in source vertex order")
    doc=mesh_document(exp_selected)
    if not exp_skel and any(s.blocks("skeleton") for s in doc.root.one("object").blocks()):
        raise Failure("Export would omit an armature")
    if not exp_locs and doc.root.one("locator",required=False) and doc.root.one("locator").blocks():
        raise Failure("Export would omit locators")
    return _write(filepath,doc,plain_txt=plain_txt)


def _curve_signature(action):
    import hashlib
    digest=hashlib.sha256()
    def append(v):
        digest.update(repr(v).encode("utf-8"))
    for layer in action.layers:
        append((layer.name,layer.blend_type if hasattr(layer,"blend_type") else ""))
        for strip in layer.strips:
            for bag in strip.channelbags:
                for curve in bag.fcurves:
                    append((curve.data_path,curve.array_index,curve.mute,curve.extrapolation))
                    if curve.modifiers:
                        return None
                    for p in curve.keyframe_points:
                        append((tuple(p.co),p.interpolation,tuple(p.handle_left),tuple(p.handle_right)))
    return digest.hexdigest()


def _q(tqs):
    return Matrix(matrix(*tqs).tolist())


def _mapping(bones,clip):
    names=tuple(_bone_id(b) for b in bones)
    if names==clip.names:
        return list(range(len(names)))
    if len(set(names))!=len(names) or len(set(clip.names))!=len(clip.names):
        raise Failure("Repeated track names require the exact matching skeleton")
    if set(names)!=set(clip.names):
        raise Failure(f"Mismatched tracks: {sorted(set(names)^set(clip.names))}")
    index={name:i for i,name in enumerate(clip.names)}
    return [index[n] for n in names]


def _channels(m,where):
    t,q,s=m.decompose()
    actual=Matrix.LocRotScale(t,q,s)
    if max(abs(x-y) for a,b in zip(m,actual) for x,y in zip(a,b))>2e-5:
        raise Failure(f"{where}: shear cannot be represented by a translation, rotation and scale")
    return t,q,s


def _rest_matrices(rig,bones):
    return [_bind(rig,b) for b in bones]


def import_animfile(filepath,*,frame_start=1,target=None):
    rig=_rig(target)
    bones=_rig_order(rig)
    doc=wire.read(filepath)
    clip=Clip(doc)
    report=api.check(doc)
    if not report["ok"]:
        raise Failure(str(report["issues"]))
    ids=_mapping(bones,clip)
    bind=_rest_matrices(rig,bones)
    parent={b.name:b.parent.name if b.parent else None for b in bones}
    names={b.name:i for i,b in enumerate(bones)}
    scene=bpy.context.scene
    source_rate=scene.render.fps/scene.render.fps_base
    samples=[[] for b in bones]
    prior=[None for b in bones]
    for k in range(clip.count):
        pose=clip.pose(k)
        local=[_q(pose[i]) for i in ids]
        game={}
        def world(name):
            if name not in game:
                m=local[names[name]]
                game[name]=world(parent[name]) @ m if parent[name] else m
            return game[name]
        converted={}
        for i,b in enumerate(bones):
            # The imported rest may contain scale or a different bone roll.
            converted[b.name]=rig.matrix_world.inverted() @ C @ world(b.name) @ bind[i].inverted() @ C @ rig.matrix_world @ b.matrix_local
        for i,b in enumerate(bones):
            kwargs={}
            if b.parent:
                kwargs=dict(parent_matrix=converted[b.parent.name],parent_matrix_local=b.parent.matrix_local)
            basis=b.convert_local_to_pose(converted[b.name],b.matrix_local,invert=True,**kwargs)
            loc,q,s=_channels(basis,b.name)
            if prior[i] and q.dot(prior[i])<0:
                q.negate()
            prior[i]=q.copy()
            samples[i].append((*loc,*q,*s))
    ad=rig.animation_data_create()
    previous=ad.action
    action=bpy.data.actions.new(Path(filepath).stem)
    modes={pb.name:pb.rotation_mode for pb in rig.pose.bones}
    try:
        ad.action=action
        frames=[frame_start+k*source_rate/clip.fps for k in range(clip.count)]
        for i,b in enumerate(bones):
            pb=rig.pose.bones[b.name]
            pb.rotation_mode="QUATERNION"
            for prop,offset,width in (("location",0,3),("rotation_quaternion",3,4),("scale",7,3)):
                for component in range(width):
                    curve=action.fcurve_ensure_for_datablock(rig,pb.path_from_id(prop),index=component,group_name=b.name)
                    curve.keyframe_points.add(clip.count)
                    curve.keyframe_points.foreach_set("co",[v for k,frame in enumerate(frames) for v in (frame,samples[i][k][offset+component])])
                    for point in curve.keyframe_points:
                        point.interpolation="LINEAR"
                    curve.update()
        if len(action.slots)==1:
            ad.action_slot=action.slots[0]
        action["hoi4_source"]=_keep(doc)
        action["hoi4_rate"]=clip.fps
        action["hoi4_scene_rate"]=source_rate
        action["hoi4_rig"]=rig.name
        action["hoi4_baseline"]=_curve_signature(action)
        action["hoi4_target_matrix"]=[x for row in rig.matrix_world for x in row]
        bpy.context.view_layer.update()
    except Exception:
        ad.action=previous
        for pb in rig.pose.bones:
            pb.rotation_mode=modes[pb.name]
        bpy.data.actions.remove(action)
        raise
    return dict(action=action,armature=rig,report=report,path=str(filepath))


def animation_document(*,target=None,frame_start=None,frame_end=None,fps=None):
    rig=_rig(target)
    bones=_rig_order(rig)
    ad=rig.animation_data
    action=ad.action if ad else None
    if not action:
        raise Failure(f"{rig.name}: no active action")
    scene=bpy.context.scene
    scene_rate=scene.render.fps/scene.render.fps_base
    authored_rate=action.get("hoi4_scene_rate",scene_rate)
    target_rate=action.get("hoi4_rate",30.0) if fps is None else fps
    first,last=map(float,action.frame_range)
    start=first if frame_start is None else frame_start
    end=last if frame_end is None else frame_end
    src=_original(action)
    bind=_rest_matrices(rig,bones)
    if src:
        clip=Clip(src)
        _mapping(bones,clip)
        if (start==first and end==last and target_rate==clip.fps and action.get("hoi4_rig")==rig.name
                and not ad.drivers and not ad.nla_tracks and not rig.constraints
                and not any(p.constraints for p in rig.pose.bones)
                and list(action["hoi4_target_matrix"])==[x for row in rig.matrix_world for x in row]
                and _curve_signature(action)==action["hoi4_baseline"]):
            return src
        if any(f.name not in ("t","q","s","sa") for b in src.root.one("info").blocks() for f in b.fields()):
            raise Failure("Edited clip has additional channel data that cannot be baked")
    times=schedule(start,end,authored_rate,target_rate)
    old=(scene.frame_current,scene.frame_subframe)
    frames=[]
    rig_base_inverse=rig.matrix_world.inverted()
    try:
        for when in times:
            scene.frame_set(floor(when),subframe=when-floor(when))
            evaluated=rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
            worlds={}
            for i,b in enumerate(bones):
                pose=evaluated.pose.bones[b.name].matrix
                worlds[b.name]=C @ evaluated.matrix_world @ pose @ b.matrix_local.inverted() @ rig_base_inverse @ C @ bind[i]
            row=[]
            for b in bones:
                local=worlds[b.name]
                if b.parent:
                    local=worlds[b.parent.name].inverted() @ local
                t,q,s=_channels(local,b.name)
                row.append((tuple(t),(q.x,q.y,q.z,q.w),tuple(s)))
            frames.append(row)
    finally:
        scene.frame_set(old[0],subframe=old[1])
    doc=bake([_bone_id(b) for b in bones],target_rate,frames)
    if Clip(doc).count!=len(times):
        raise Failure("Baked sample count differs from the requested range")
    return doc


def export_animfile(filepath,*,frame_start=None,frame_end=None,target=None,fps=None,
                    uniform_scale=True,plain_txt=False,debug_mode=False):
    if not uniform_scale:
        raise Failure("New HOI4 animation tracks require uniform scale")
    doc=animation_document(target=target,frame_start=frame_start,frame_end=frame_end,fps=fps)
    return _write(filepath,doc,plain_txt=plain_txt)
