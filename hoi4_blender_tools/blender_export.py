"""Convert evaluated animations and rest-pose meshes without changing action timing."""
from pathlib import Path
from copy import deepcopy
import hashlib
import json
from math import floor
import bpy
import numpy as np
from mathutils import Matrix
from . import __version__, wire, api
from .motion import Clip, bake, schedule, rebake, check_expansion, match_tracks
from .rig import matrix
from .blender_io import (
    C, Failure, PDX_SHADER, PDX_MESHINDEX, _at_rest, _bind, _bone_id, _capture,
    _keep, _location, _original, _rig, _rig_order, _signature, _skeleton,
    _export_name, _geometry_signature, create_shader, import_meshfile,
)


def list_scene_pdx_meshes():
    return [o for o in bpy.context.scene.objects if o.type=="MESH" and any(s.material and s.material.get(PDX_SHADER) for s in o.material_slots)]


def set_mesh_index(obj,index):
    obj[PDX_MESHINDEX]=int(index)


def check_scene(*,target=None,selected=True,expected_fps=None,roots=()):
    """Run the same no-write inspection in the sidebar and in a headless job."""
    objects=list(bpy.context.selected_objects if selected else bpy.context.scene.objects)
    reports={}
    issues=[]
    def inspect(name,operation):
        try:
            result=operation()
            issues.extend(result["issues"])
            reports[name]={k:v for k,v in result.items() if k not in {"ok","issues"}}
        except (ValueError,RuntimeError,OSError) as exc:
            issues.append(dict(severity="error",code="SCENE_"+name.upper(),where=name,
                               message=str(exc) or type(exc).__name__))
    if any(obj.type=="MESH" for obj in objects):
        folders={Path(bpy.path.abspath("//")),*map(Path,roots)}
        overrides={}
        for obj in objects:
            if obj.get("hoi4_directory"):
                folders.add(Path(obj["hoi4_directory"]))
            if obj.get("hoi4_overrides"):
                overrides[obj["hoi4_shape"],obj[PDX_MESHINDEX]]=dict(obj["hoi4_overrides"])
        inspect("mesh",lambda:api.check(mesh_document(selected,name_issues=issues),roots=folders,overrides=overrides))
    active=target or bpy.context.active_object
    rig=active if active and active.type=="ARMATURE" else None
    if active and active.type=="MESH":
        rig=active.find_armature()
    if rig and rig.animation_data and rig.animation_data.action:
        inspect("animation",lambda:api.check(animation_document(target=rig),expected_fps=expected_fps))
    if not reports and not issues:
        issues.append(dict(severity="error",code="SELECTION",where="scene",
                           message="Select a mesh or an armature with an active action"))
    return dict(ok=not any(i["severity"]=="error" for i in issues),issues=issues,**reports)


def _members(selected):
    objects=list(bpy.context.selected_objects if selected else bpy.context.scene.objects)
    meshes=[o for o in objects if o.type=="MESH"]
    locators=[o for o in objects if o.type=="EMPTY"]
    if not meshes:
        raise Failure("Select at least one mesh")
    rigs={_mesh_rig(o) for o in meshes}
    rigs.update(o.parent for o in locators if o.parent_type=="BONE")
    rigs.discard(None)
    return meshes,locators,rigs


def _mesh_rig(obj):
    modifiers=[m for m in obj.modifiers if m.type=="ARMATURE"]
    original=obj.get("hoi4_rig")
    if len(modifiers)>1:
        raise Failure(f"{obj.name}: multiple armature modifiers")
    if not modifiers:
        return original
    active=modifiers[0]
    if not active.object or not active.show_viewport or not active.show_render:
        raise Failure(f"{obj.name}: missing or disabled armature target")
    if original and active.object!=original:
        raise Failure(f"{obj.name}: armature differs from imported bind")
    return active.object


def _check_imported_members(objects):
    seen={}
    additions=set()
    for obj in objects:
        if obj.get("hoi4_source") is None:
            additions.add(obj.name)
            continue
        # A Blender duplicate inherits the source pointer and the original slot.
        key=(obj["hoi4_shape_id"],obj[PDX_MESHINDEX]) if obj.type=="MESH" else (obj["hoi4_locator_id"],)
        if key in seen:
            additions.update((seen[key],obj.name))
        seen[key]=obj.name
    if additions:
        raise Failure(f"Version {__version__} cannot add new parts or locators to an imported model. "
                      f"Check new or duplicated objects: {', '.join(sorted(additions))}")


def _rename_shapes(models,meshes,issues):
    # Each material stream is a Blender object, but the file has one name
    # per shape. A sibling that kept its generated suffix must not undo an edit.
    shapes=models.blocks()
    changed={}
    for obj in meshes:
        index=obj["hoi4_shape_id"]
        original=shapes[index].name
        name=_export_name(obj,original,issues)
        if name!=original:
            if index in changed and changed[index]!=name:
                raise Failure(f"{changed[index]} and {name} share one shape. Rename only one of its objects")
            changed[index]=name
    for index,name in changed.items():
        shapes[index].name=name


def mesh_document(selected=True,*,name_issues=None):
    meshes,locators,rigs=_members(selected)
    sources={o.get("hoi4_source") for o in meshes+locators} - {None}
    if len(sources)>1:
        raise Failure("Select objects from one model per export")
    if sources:
        _check_imported_members(meshes+locators)
    original=_original(meshes[0])
    if original:
        doc=deepcopy(original)
        models=doc.root.one("object")
        scene_keys={(o.get("hoi4_shape_id"),o.get(PDX_MESHINDEX)) for o in meshes}
        original_keys={(i,j) for i,s in enumerate(models.blocks()) for j,_ in enumerate(s.blocks("mesh"))}
        if scene_keys!=original_keys or len(scene_keys)!=len(meshes):
            raise Failure("Missing or repeated imported streams. Select the complete model")
        _rename_shapes(models,meshes,name_issues)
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
            rig=_mesh_rig(obj)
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
                raise Failure(f"{obj.name}: use Set HOI4 Material in the HOI4 panel for each face group")
            if original:
                if len(active)!=1:
                    raise Failure(f"{obj.name}: changing imported material count needs a new model")
                if list(obj.get("hoi4_original_slot",()))!=[obj["hoi4_shape_id"],obj[PDX_MESHINDEX]]:
                    raise Failure(f"{obj.name}: imported stream reassigned")
                shape=models.blocks()[obj["hoi4_shape_id"]]
                source=shape.blocks("mesh")[obj[PDX_MESHINDEX]]
                if source.blocks("skin") and not any(m.type=="ARMATURE" for m in obj.modifiers):
                    raise Failure(f"{obj.name}: missing skin modifier")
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
                    if _geometry_signature(candidate)==obj.get("hoi4_geometry"):
                        source.replace(source.one("material"),candidate.one("material"))
                    else:
                        shape.replace(source,candidate)
            else:
                shape=models.add(obj.get("hoi4_shape",obj.data.name))
                for slot in active:
                    shape.entries.append(_capture(obj,slot,rig))
                if rig:
                    shape.entries.append(_skeleton(rig)[0])
        for o in locators:
            candidate=_location(o,name_issues)
            if original:
                if o.get("hoi4_original_locator")!=o["hoi4_locator_id"]:
                    raise Failure(f"{o.name}: imported locator reassigned")
                prev=loc.blocks()[o["hoi4_locator_id"]]
                # Compare the transform under the original name. A name-only
                # edit must preserve the exact floats and any additional fields.
                name=candidate.name
                candidate.name=prev.name
                if _signature(candidate)!=o.get("hoi4_baseline"):
                    if set(f.name for f in prev.fields())-{"pa","q","tx","p"} or prev.blocks():
                        raise Failure(f"{o.name}: unknown locator data would be discarded")
                    loc.replace(prev,candidate)
                    prev=candidate
                prev.name=name
            else:
                loc.entries.append(candidate)
    return doc


def _write(filepath,doc,*,plain_txt=False,name_issues=(),**policy):
    path=Path(filepath)
    result=api.save(path,doc,roots=[path.parent],**policy)
    if not result["ok"]:
        raise Failure(str(result["issues"]))
    if plain_txt:
        text=deepcopy(doc)
        text.text=True
        path.with_suffix(".txt").write_bytes(text.dumps(canonical=True))
    result["issues"].extend(name_issues)
    for warning in result["issues"]:
        print("HOI4",warning)
    return result


def export_meshfile(filepath,*,exp_mesh=True,exp_skel=True,exp_locs=True,exp_selected=True,
                    as_blendshape=False,split_verts=False,sort_verts="+",plain_txt=False,debug_mode=False):
    if not exp_mesh or as_blendshape or split_verts or sort_verts not in ("+",None):
        raise Failure("Use indexed HOI4 triangles in source vertex order")
    name_issues=[]
    doc=mesh_document(exp_selected,name_issues=name_issues)
    if not exp_skel and any(s.blocks("skeleton") for s in doc.root.one("object").blocks()):
        raise Failure("Export would omit an armature")
    if not exp_locs and doc.root.one("locator",required=False) and doc.root.one("locator").blocks():
        raise Failure("Export would omit locators")
    return _write(filepath,doc,plain_txt=plain_txt,name_issues=name_issues)


def _curve_signatures(action):
    """Track edited channels independently to distinguish tiny edits from matrix noise."""
    digests={}
    for layer in action.layers:
        for strip in layer.strips:
            for bag in strip.channelbags:
                for curve in bag.fcurves:
                    if curve.modifiers or curve.sampled_points:
                        return None
                    digest=digests.setdefault(curve.data_path,hashlib.sha256())
                    digest.update(repr((layer.name,bag.slot_handle,curve.array_index,curve.mute,
                                        bool(curve.group and curve.group.mute),curve.extrapolation)).encode())
                    for p in curve.keyframe_points:
                        digest.update(repr((tuple(p.co),p.interpolation,tuple(p.handle_left),
                                            tuple(p.handle_right),p.easing)).encode())
    return {path:h.hexdigest() for path,h in digests.items()}


_CHANNELS=(("location",0,3,"t"),("rotation_quaternion",3,4,"q"),("scale",7,3,"s"))


def _rig_signature(rig,bones):
    values=[(b.name,b.parent.name if b.parent else "",b.inherit_scale,b.use_inherit_rotation,
             b.use_local_location,rig.pose.bones[b.name].rotation_mode,
             tuple(x for row in b.matrix_local for x in row)) for b in bones]
    return hashlib.sha256(repr(values).encode()).hexdigest()


def _q(tqs):
    return Matrix(matrix(*tqs).tolist())


def _parents(bones):
    indices={b.name:i for i,b in enumerate(bones)}
    return tuple(indices[b.parent.name] if b.parent else -1 for b in bones)


def _mapping(bones,clip):
    return match_tracks([_bone_id(b) for b in bones],clip.names,_parents(bones))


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
    mapping=_mapping(bones,clip)
    ids=mapping.order
    if mapping.alias:
        report["issues"].append(mapping.warning())
    check_expansion(clip.count,len(bones))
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
            for prop,offset,width,_ in _CHANNELS:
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
        action["hoi4_curves"]=json.dumps(_curve_signatures(action))
        action["hoi4_range"]=list(action.frame_range)
        action["hoi4_hierarchy"]=_rig_signature(rig,bones)
        action["hoi4_slot"]=ad.action_slot_handle
        action["hoi4_target_matrix"]=[x for row in rig.matrix_world for x in row]
        action.use_fake_user=True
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
    if action.use_frame_range:
        first,last=action.frame_start,action.frame_end
    start=first if frame_start is None else frame_start
    end=last if frame_end is None else frame_end
    src=_original(action)
    bind=_rest_matrices(rig,bones)
    changed=set()
    if src:
        clip=Clip(src)
        _mapping(bones,clip)
        if action.get("hoi4_hierarchy")!=_rig_signature(rig,bones):
            raise Failure(f"{rig.name}: changed rest hierarchy or rotation mode for imported action")
        if ad.action_slot_handle!=action["hoi4_slot"]:
            raise Failure(f"{rig.name}: wrong action slot")
        previous=json.loads(action["hoi4_curves"])
        current=_curve_signatures(action)
        if current is not None and previous is not None:
            for i,b in enumerate(bones):
                for prop,_,_,key in _CHANNELS:
                    path=rig.pose.bones[b.name].path_from_id(prop)
                    if current.get(path)!=previous.get(path):
                        changed.add((i,key))
        if ([start,end]==list(action["hoi4_range"]) and target_rate==clip.fps and action.get("hoi4_rig")==rig.name
                and not ad.drivers and not ad.nla_tracks and not rig.constraints
                and ad.action_influence==1 and ad.action_blend_type=="REPLACE"
                and not any(p.constraints for p in rig.pose.bones)
                and list(action["hoi4_target_matrix"])==[x for row in rig.matrix_world for x in row]
                and current is not None and current==previous):
            return src
    times=schedule(start,end,authored_rate,target_rate)
    check_expansion(len(times),len(bones))
    old=(scene.frame_current,scene.frame_subframe)
    frames=[]
    if rig.data.pose_position!="POSE":
        raise Failure(f"{rig.name}: switch from Rest Position to Pose Position before baking")
    if src:
        base=Matrix(np.asarray(action["hoi4_target_matrix"]).reshape(4,4).tolist())
    else:
        base=rig.matrix_world.copy()
    rig_base_inverse=base.inverted()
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
    names=[_bone_id(b) for b in bones]
    doc=(rebake(src,names,target_rate,frames,changed=changed,parents=_parents(bones))
         if src else bake(names,target_rate,frames))
    if Clip(doc).count!=len(times):
        raise Failure("Baked sample count differs from the requested range")
    return doc


def export_animfile(filepath,*,frame_start=None,frame_end=None,target=None,fps=None,
                    uniform_scale=True,plain_txt=False,debug_mode=False):
    if not uniform_scale:
        raise Failure("New HOI4 animation tracks require uniform scale")
    doc=animation_document(target=target,frame_start=frame_start,frame_end=frame_end,fps=fps)
    return _write(filepath,doc,plain_txt=plain_txt)
