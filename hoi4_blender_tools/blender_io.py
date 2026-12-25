"""Blender adapter. All entry points run on the Blender main thread."""
import base64
from contextlib import contextmanager
import hashlib
from pathlib import Path
import re
import warnings
import bpy
import numpy as np
from mathutils import Matrix, Vector, Quaternion
from . import api, wire, gfx
from .mesh import Corner, stream, rig_layout, texture_exists
from .rig import BASIS, Rig, xyz

PDX_MESHINDEX = "hoi4_index"
PDX_SHADER = "hoi4_shader"
C = Matrix(BASIS.tolist())
Failure = wire.FormatError


def _tag(doc):
    return hashlib.sha256(doc.dumps()).hexdigest()


def _keep(doc):
    block = bpy.data.texts.new(".hoi4_" + _tag(doc)[:12])
    block.write(base64.b64encode(doc.dumps()).decode("ascii"))
    return block


def _original(data):
    src = data.get("hoi4_source")
    if src is None:
        return None
    return wire.loads(base64.b64decode(src.as_string(), validate=True))


def _linked(name,data):
    obj = bpy.data.objects.new(name,data)
    bpy.context.collection.objects.link(obj)
    # Keep Blender's actual name, including any suffix added on collision.
    obj["hoi4_import_name"] = obj.name
    return obj


def _name_stem(name):
    return re.sub(r"\.[0-9]{3,}\Z","",name)


def _export_name(obj,original,issues=None):
    imported=obj.get("hoi4_import_name")
    if imported is None:
        if obj.get("hoi4_source") is not None and obj.name!=original:
            raise Failure(f"{obj.name}: reimport the model to distinguish a rename from a Blender suffix")
        return original
    if obj.name in (imported,original):
        return original
    name=obj.name
    stem=_name_stem(name)
    if stem!=name:
        # A duplicate inherits the import name, but Blender reallocates
        # numeric suffixes. Restore the *whole* file name, even e.g. tip.007.
        if stem in (_name_stem(imported),_name_stem(original)):
            name=original
        else:
            # A renamed part may itself have been duplicated. An unrelated
            # object sharing the same base name is not evidence of that.
            peer=bpy.data.objects.get(stem)
            if (peer is None or peer.get("hoi4_source")!=obj.get("hoi4_source")
                    or peer.get("hoi4_import_name")!=imported):
                raise Failure(f"{obj.name}: cannot distinguish a numeric rename from a copy suffix. "
                              "Choose a name without a trailing dot and three or more digits")
            name=stem
        message=f"Treating {obj.name} as a Blender copy of {name}. Ignoring the copy suffix"
        if issues is None:
            warnings.warn(message,stacklevel=2)
        else:
            issues.append(dict(severity="warning",code="COPY_SUFFIX",where=obj.name,message=message))
    try:
        encoded=wire.wire_name(name)
    except UnicodeEncodeError as exc:
        raise Failure(f"{obj.name}: HOI4 names must use Latin-1 characters") from exc
    if encoded.startswith(b"["):
        raise Failure(f"{obj.name}: a HOI4 name cannot start with [")
    return name


def _rig(target=None):
    if target is not None:
        if target.type!="ARMATURE":
            raise Failure("The animation target must be an armature")
        return target
    active = bpy.context.view_layer.objects.active
    if active and active.type=="ARMATURE":
        return active
    if active and active.type=="MESH" and active.find_armature():
        return active.find_armature()
    choices = [o for o in bpy.context.scene.objects if o.type=="ARMATURE"]
    if len(choices)!=1:
        raise Failure("Select the target armature before applying an animation")
    return choices[0]


def _rig_order(rig):
    bones = list(rig.data.bones)
    bones.sort(key=lambda b:b.get("hoi4_index",2**31))
    for b in bones:
        if b.get("hoi4_import_name",b.name)!=b.name:
            raise Failure(f"Renamed bone {b['hoi4_import_name']} to {b.name}")
    original = rig.data.get("hoi4_bone_count")
    if original is not None and len(bones)!=original:
        raise Failure(f"{rig.name}: changed bone count, expected {original} got {len(bones)}")
    return bones


def _bone_id(b):
    return b.get("hoi4_name",b.name)


def _make_rig(shape,name):
    model = Rig(shape)
    data = bpy.data.armatures.new(name)
    rig = _linked(name,data)
    layer = bpy.context.view_layer
    active = layer.objects.active
    if bpy.context.mode!="OBJECT":
        raise Failure("Use Object Mode to import an armature")
    layer.objects.active=rig
    rig.select_set(True)
    try:
        bpy.ops.object.mode_set(mode="EDIT")
        made = {}
        for i in model.order:
            b = data.edit_bones.new(model.names[i])
            b.head = (0,0,0)
            b.tail = (0,0.12,0)
            b.matrix = Matrix((BASIS @ model.bind[i] @ BASIS).tolist())
            b.length = 0.12
            if model.parents[i]>=0:
                b.parent = made[model.parents[i]]
                b.use_connect = False
            b["hoi4_name"] = model.names[i]
            b["hoi4_import_name"] = b.name
            b["hoi4_index"] = model.indices[i]
            b["hoi4_inverse"] = model.reference_inverse[i].reshape(-1).tolist()
            b["hoi4_helper"] = i in model.unbound
            made[i] = b
    finally:
        if rig.mode=="EDIT":
            bpy.ops.object.mode_set(mode="OBJECT")
        layer.objects.active=active
    data["hoi4_bone_count"]=len(model.names)
    for bone in data.bones:
        bone["hoi4_rest"]=[x for row in bone.matrix_local for x in row]
    return rig


def _bind(rig,b):
    if "hoi4_inverse" in b:
        stored = Matrix(np.array(b["hoi4_rest"]).reshape(4,4).tolist())
        if not np.allclose(np.array(stored),np.array(b.matrix_local),atol=1e-6,rtol=0):
            raise Failure(f"{b.name}: rest pose changed, rebind the mesh before exporting")
        return Matrix(np.array(b["hoi4_inverse"]).reshape(4,4).tolist()).inverted()
    return C @ rig.matrix_world @ b.matrix_local @ C


def _skeleton(rig):
    bones = _rig_order(rig)
    indices = {b.name:b.get("hoi4_index",i) for i,b in enumerate(bones)}
    sk = wire.Block("skeleton")
    for bone in bones:
        b = sk.add(_bone_id(bone))
        b.put("ix","i",[indices[bone.name]])
        if bone.parent:
            b.put("pa","i",[indices[bone.parent.name]])
        inv = _bind(rig,bone).inverted()
        b.put("tx","f",[inv[r][c] for c in range(4) for r in range(3)])
    return sk,indices


def create_shader(material,name,directory,*,overrides=None):
    def item(key):
        value = material.get(key) if isinstance(material,wire.Block) else getattr(material,key,None)
        if isinstance(value,str):
            return value
        return value[0] if value else ""
    mat = bpy.data.materials.new(name)
    values={key:item(key) for key in ("shader","diff","n","spec")}
    for key,value in (overrides or {}).items():
        if key in values:
            mat["hoi4_display_"+key]=value
            if not isinstance(material,wire.Block) or material.get(key) is not None:
                mat["hoi4_original_"+key]=values[key]
            values[key]=value
    mat[PDX_SHADER] = values["shader"]
    if mat[PDX_SHADER]=="Collision":
        return mat
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    bsdf = next((n for n in nodes if n.type=="BSDF_PRINCIPLED"),None)
    for j,key in enumerate(("diff","n","spec")):
        path = values[key]
        if path or (isinstance(material,wire.Block) and material.get(key) is not None):
            mat["hoi4_"+key] = path
        if not path or not texture_exists(path,[directory]):
            continue
        tex = nodes.new("ShaderNodeTexImage")
        tex.label = key
        tex.location = (-640,320-310*j)
        tex.image = bpy.data.images.load(str(Path(directory)/path.replace("\\","/")),check_existing=True)
        tex["hoi4_slot"]=key
        tex["hoi4_filename"]=str(Path(bpy.path.abspath(tex.image.filepath)).resolve())
        tex["hoi4_root"]=str(Path(directory).resolve())
        mat["hoi4_image_"+key]=path
        if bsdf and key=="diff":
            links.new(tex.outputs["Color"],bsdf.inputs["Base Color"])
        if bsdf and key=="n":
            normal = nodes.new("ShaderNodeNormalMap")
            normal.location = (-320,0)
            tex.image.colorspace_settings.name = "Non-Color"
            links.new(tex.outputs["Color"],normal.inputs["Color"])
            links.new(normal.outputs["Normal"],bsdf.inputs["Normal"])
        if bsdf and key=="spec":
            tex.image.colorspace_settings.name = "Non-Color"
            links.new(tex.outputs["Color"],bsdf.inputs["Specular IOR Level"])
    return mat


def _material(mat):
    if mat is None or not mat.get(PDX_SHADER):
        raise Failure("Choose Set HOI4 Material in the HOI4 panel for this material slot")
    result = wire.Block("material")
    for key in ("shader","diff","n","spec"):
        prop="hoi4_"+key
        if prop not in mat:
            continue
        value=mat[prop]
        if "hoi4_image_"+key in mat:
            nodes=[n for n in mat.node_tree.nodes if n.get("hoi4_slot")==key] if mat.node_tree else []
            if len(nodes)!=1 or not nodes[0].image:
                raise Failure(f"{mat.name}: {key} image was removed or duplicated. Use Set HOI4 Material")
            node=nodes[0]
            actual=Path(bpy.path.abspath(node.image.filepath,library=node.image.library)).resolve() if node.image.filepath else None
            if actual!=Path(node["hoi4_filename"]):
                if actual is None:
                    image=node.image.name
                elif actual.is_relative_to(Path(node["hoi4_root"])):
                    image=actual.relative_to(Path(node["hoi4_root"])).as_posix()
                elif value!=mat["hoi4_image_"+key]:
                    image=value
                else:
                    raise Failure(f"{mat.name}: set a relative {key} filename for the image outside the model folder")
                if value not in (image,mat["hoi4_image_"+key]):
                    raise Failure(f"{mat.name}: {key} image and HOI4 filename disagree")
                value=image
        if value==mat.get("hoi4_display_"+key):
            if "hoi4_original_"+key not in mat:
                continue
            value=mat["hoi4_original_"+key]
        result.put(key,"s",[value])
    return result


def _mesh_object(shape,part,rig,folder,overrides):
    mesh = bpy.data.meshes.new(shape.name)
    obj = _linked(shape.name,mesh)
    pos = np.asarray(part.get("p")).reshape(-1,3)
    tri = np.asarray(part.get("tri")).reshape(-1,3)
    mesh.from_pydata(pos[:,[0,2,1]].tolist(),[],tri[:,[0,2,1]].tolist(),shade_flat=False)
    mesh.update()
    shader = part.one("material")
    mat = create_shader(shader,"HOI4 "+shape.name,folder,overrides=overrides)
    mesh.materials.append(mat)
    if mat[PDX_SHADER]=="Collision":
        obj.display_type="WIRE"
        obj.hide_render=True
    for f in part.fields():
        if f.name.startswith("u") and f.name[1:].isdigit():
            layer = mesh.uv_layers.new(name=f.name)
            for loop in mesh.loops:
                i = loop.vertex_index*2
                layer.data[loop.index].uv = (f.data[i],1-f.data[i+1])
    if part.get("n") is not None:
        mesh.normals_split_custom_set_from_vertices([xyz(v) for v in np.asarray(part.get("n")).reshape(-1,3)])
    if part.get("ta") is not None:
        tangent = mesh.attributes.new("hoi4_tangent","FLOAT_VECTOR","POINT")
        sign = mesh.attributes.new("hoi4_sign","FLOAT","POINT")
        tangent = mesh.attributes["hoi4_tangent"]
        for i,v in enumerate(np.asarray(part.get("ta")).reshape(-1,4)):
            tangent.data[i].vector=xyz(v)
            sign.data[i].value=float(v[3])
    skin = part.one("skin",required=False)
    if rig is not None:
        obj["hoi4_rig"]=rig
    if skin is not None:
        if rig is None:
            raise Failure(f"{shape.name}: skin without skeleton")
        if skin.original_unweighted:
            helpers=mesh.attributes.new("hoi4_helper_row","INT","POINT")
            for row,_ in skin.original_unweighted:
                # Zero means no provenance. A Blender point attribute follows
                # the original vertex through deletion, seams and reindexing.
                helpers.data[row].value=row+1
        groups = {b["hoi4_index"]:obj.vertex_groups.new(name=b.name) for b in _rig_order(rig)}
        for i,(ix,w) in enumerate(zip(skin.get("ix"),skin.get("w"))):
            if w>0:
                groups[ix].add([i//4],w,"ADD")
        obj.modifiers.new("HOI4 skin","ARMATURE").object=rig
    return obj


def _surface_signature(mesh):
    """Only these inputs invalidate the point tangents supplied by the file."""
    digest=hashlib.sha256()
    def add(items,key,width,dtype=np.float32):
        data=np.empty(len(items)*width,dtype=dtype)
        items.foreach_get(key,data)
        digest.update(data.tobytes())
    add(mesh.vertices,"co",3)
    add(mesh.loops,"vertex_index",1,np.int32)
    add(mesh.polygons,"loop_total",1,np.int32)
    add(mesh.corner_normals,"vector",3)
    if mesh.uv_layers:
        add(mesh.uv_layers[0].data,"uv",2)
    return digest.hexdigest()


def _capture(obj,slot,rig,source=None):
    mesh = obj.data
    if len(mesh.uv_layers)>8:
        raise Failure(f"{obj.name}: unsupported UV layer count")
    if any(m.type!="ARMATURE" and m.show_viewport for m in obj.modifiers):
        raise Failure(f"{obj.name}: apply visible geometry modifiers before export")
    if mesh.shape_keys is not None:
        raise Failure(f"{obj.name}: bake shape keys before export")
    mat = _material(obj.material_slots[slot].material)
    transform=C @ obj.matrix_world
    linear=transform.to_3x3()
    normal_matrix=linear.inverted().transposed()
    winding=(0,2,1) if linear.determinant()<0 else (0,1,2)
    mesh.calc_loop_triangles()
    uv = list(mesh.uv_layers)
    has_n = source is None or source.get("n") is not None
    has_t = bool(uv) if source is None else source.get("ta") is not None
    use_points=has_t and source is not None and _surface_signature(mesh)==obj.get("hoi4_surface")
    if use_points:
        vectors=mesh.attributes.get("hoi4_tangent")
        signs=mesh.attributes.get("hoi4_sign")
        if (not vectors or not signs or vectors.domain!="POINT" or signs.domain!="POINT"
                or vectors.data_type!="FLOAT_VECTOR" or signs.data_type!="FLOAT"):
            raise Failure(f"{obj.name}: original tangent or handedness attribute missing")
    elif has_t:
        if not uv:
            raise Failure(f"{obj.name}: cannot recalculate tangents without a UV layer")
        mesh.calc_tangents(uvmap=uv[0].name)
    indices = _skeleton(rig)[1] if rig else {}
    skinned = any(mod.type=="ARMATURE" for mod in obj.modifiers)
    helpers=mesh.attributes.get("hoi4_helper_row")
    if skinned and not indices:
        raise Failure(f"{obj.name}: missing armature")
    def corner(index):
        loop=mesh.loops[index]
        v=mesh.vertices[loop.vertex_index]
        position=tuple(transform @ v.co)
        normal=tuple((normal_matrix @ mesh.corner_normals[index].vector).normalized()) if has_n else ()
        tangent=()
        if use_points:
            t=linear @ vectors.data[v.index].vector
            tangent=(*t,signs.data[v.index].value)
        elif has_t:
            t=(linear @ loop.tangent).normalized()
            tangent=(*t,loop.bitangent_sign*(1 if linear.determinant()<0 else -1))
        weights=[]
        helper_row=None
        if skinned:
            for g in v.groups:
                if g.weight<=0:
                    continue
                group = obj.vertex_groups[g.group].name
                if group not in indices:
                    raise Failure(f"{obj.name}, vertex {v.index}: missing bone {group}")
                weights.append((indices[group],g.weight))
            if not weights and helpers and source is not None and source.blocks("skin"):
                if helpers.domain!="POINT" or helpers.data_type!="INT":
                    raise Failure(f"{obj.name}: invalid helper provenance attribute")
                if helpers.data[v.index].value>0:
                    helper_row=helpers.data[v.index].value-1
                    weights=[(-1,0.0)]
            if not weights:
                raise Failure(f"{obj.name}, vertex {v.index}: no positive bone weight")
        uvs=tuple((float(l.data[index].uv[0]),1-float(l.data[index].uv[1])) for l in uv)
        return Corner(v.index,position,normal,tangent,uvs,tuple(weights),helper_row)
    triangles=([corner(t.loops[i]) for i in winding] for t in mesh.loop_triangles if t.material_index==slot)
    try:
        part=stream(triangles,mat,name=f"{obj.name}[{slot}]",source=source)
    finally:
        if has_t and not use_points:
            mesh.free_tangents()
    return part


def _signature(part):
    doc=wire.Document()
    doc.root.entries.append(part)
    return _tag(doc)


def _geometry_signature(part):
    return _signature(wire.Block(part.name,[entry for entry in part.entries
                                            if entry.name!="material"]))


@contextmanager
def _at_rest(rigs):
    saved = [(r,r.data.pose_position) for r in rigs]
    try:
        for r,v in saved:
            r.data.pose_position="REST"
        bpy.context.view_layer.update()
        yield
    finally:
        for r,v in saved:
            r.data.pose_position=v
        bpy.context.view_layer.update()


def _location(empty,issues=None):
    matrix=empty.matrix_world.copy()
    bone=None
    if empty.parent_type=="BONE" and empty.parent:
        rig=empty.parent
        bone=rig.data.bones.get(empty.parent_bone)
        if bone is None:
            raise Failure(f"{empty.name}: missing locator parent")
        matrix=(C @ _bind(rig,bone) @ C).inverted() @ matrix
    m=C @ matrix @ C
    t,q,s=m.decompose()
    loc=wire.Block(_export_name(empty,empty.get("hoi4_name",empty.name),issues))
    loc.put("p","f",t)
    loc.put("q","f",(q.x,q.y,q.z,q.w))
    if any(abs(x-1)>1e-6 for x in s) or empty.get("hoi4_matrix",False):
        loc.put("tx","f",[m[r][c] for c in range(4) for r in range(4)])
    if bone:
        loc.put("pa","s",[_bone_id(bone)])
    return loc


def _read_locator(loc,rigs,matches):
    t=Vector(loc.get("p"))
    x,y,z,w=loc.get("q")
    m=Matrix.Translation(t) @ Quaternion((w,x,y,z)).to_matrix().to_4x4()
    if loc.get("tx") is not None:
        m=Matrix(np.asarray(loc.get("tx")).reshape(4,4).T.tolist())
    m=C @ m @ C
    empty=_linked(loc.name,None)
    empty["hoi4_name"]=loc.name
    empty["hoi4_matrix"]=loc.get("tx") is not None
    empty.empty_display_type="ARROWS"
    empty.empty_display_size=0.15
    if loc.get("pa"):
        parent=loc.get("pa")[0]
        if not matches.get(parent):
            raise Failure(f"{loc.name}: missing locator parent {parent}")
        shape,ix=matches[parent][0]
        rig=rigs[shape]
        b=next(b for b in rig.data.bones if b.get("hoi4_index")==ix)
        empty.parent=rig
        empty.parent_type="BONE"
        empty.parent_bone=b.name
        m=C @ _bind(rig,b) @ C @ m
        bpy.context.view_layer.update()
    empty.matrix_world=m
    return empty


def import_meshfile(filepath,*,imp_mesh=True,imp_skel=True,imp_locs=True,join_materials=False,
                    bonespace=False,gfx_files=()):
    if bonespace or join_materials:
        raise Failure("Import uses separate material streams in armature space")
    path=Path(filepath)
    doc=wire.read(path)
    overrides=gfx.overrides_for(path,gfx_files)
    report=api.check(doc,roots=[path.parent],overrides=overrides)
    if not report["ok"] or report.get("type")!="mesh":
        raise Failure(str(report["issues"]))
    source=_keep(doc)
    rigs={}
    objects=[]
    shapes=doc.root.one("object").blocks()
    shape_rigs,matches=rig_layout(shapes)
    if imp_skel:
        for key in dict.fromkeys(shape_rigs.values()):
            rigs[key]=_make_rig(shapes[key],path.stem)
            rigs[key]["hoi4_source"]=source
    elif imp_locs and matches:
        raise Failure("Import the skeleton with bone-parented locators")
    for i,shape in enumerate(shapes):
        rig=rigs.get(shape_rigs.get(i))
        if imp_mesh:
            for j,m in enumerate(shape.blocks("mesh")):
                settings=overrides.get((shape.name,j),{})
                obj=_mesh_object(shape,m,rig,path.parent,settings)
                if settings:
                    obj["hoi4_overrides"]=settings
                obj["hoi4_directory"]=str(path.parent.resolve())
                obj["hoi4_shape"]=shape.name
                obj["hoi4_shape_id"]=i
                obj[PDX_MESHINDEX]=j
                obj["hoi4_original_slot"]=[i,j]
                obj["hoi4_source"]=source
                if m.get("ta") is not None:
                    obj["hoi4_surface"]=_surface_signature(obj.data)
                snapshot=_capture(obj,0,rig,m)
                obj["hoi4_geometry"]=_geometry_signature(snapshot)
                obj["hoi4_baseline"]=_signature(snapshot)
                objects.append(obj)
    locators=[]
    loc=doc.root.one("locator",required=False)
    if imp_locs and loc:
        with _at_rest(rigs.values()):
            for j,part in enumerate(loc.blocks()):
                obj=_read_locator(part,rigs,matches)
                obj["hoi4_source"]=source
                obj["hoi4_locator_id"]=j
                obj["hoi4_original_locator"]=j
                bpy.context.view_layer.update()
                obj["hoi4_baseline"]=_signature(_location(obj))
                locators.append(obj)
    return dict(objects=objects,armatures=list(rigs.values()),locators=locators,report=report,path=str(path))
