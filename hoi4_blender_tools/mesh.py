"""HOI4 mesh stream construction and inspection, independent of the UI."""
from collections import Counter, defaultdict
from copy import deepcopy
from dataclasses import dataclass
from math import isfinite, sqrt
from pathlib import Path, PureWindowsPath
import re
from .wire import Block, Document, FormatError
from .motion import require


@dataclass(frozen=True)
class Corner:
    vertex: int
    position: tuple
    normal: tuple = ()
    tangent: tuple = ()
    uv: tuple = ()
    weights: tuple = ()
    helper_row: int | None = None


def influences(pairs, *, where="vertex"):
    merged = defaultdict(float)
    for bone, weight in pairs:
        if not isfinite(weight) or weight < 0:
            raise FormatError(f"{where}: negative or nonfinite weight")
        if weight:
            if type(bone) is not int or bone < 0:
                raise FormatError(f"{where}: invalid joint {bone!r}")
            merged[bone] += weight
    ordered = sorted(merged.items(), key=lambda p: (-p[1], p[0]))
    if len(ordered) > 4:
        raise FormatError(f"{where}: {len(ordered)} influences, would drop {ordered[4:]}")
    if not ordered or abs(sum(merged.values()) - 1) > 1e-4:
        raise FormatError(f"{where}: weights sum to {sum(merged.values()):g}, expected 1")
    return tuple(ordered)


def stream(triangles, material, *, name="stream", source=None):
    """Build triangles from corners. Separate source vertices stay distinct at coincident cuts."""
    records = {}
    indices = []
    schema = None
    for face, triangle in enumerate(triangles):
        if len(triangle) != 3:
            raise FormatError(f"{name}, face {face}: expected a triangle")
        for c in triangle:
            layout = len(c.normal), len(c.tangent), len(c.uv), bool(c.weights)
            if schema is None:
                schema = layout
            if (layout != schema or len(c.position) != 3 or layout[0] not in (0, 3) or
                    layout[1] not in (0, 4) or any(len(uv) != 2 for uv in c.uv)):
                raise FormatError(f"{name}, face {face}: inconsistent corner data")
            if not all(map(isfinite, (*c.position, *c.normal, *c.tangent, *(x for uv in c.uv for x in uv)))):
                raise FormatError(f"{name}, face {face}: nonfinite vertex or normal")
            if c.weights:
                if source is not None and not any(w for _,w in c.weights):
                    skin = source.one("skin")
                    a = 4 * c.helper_row if c.helper_row is not None else -1
                    if (a < 0 or a+4 > len(skin.get("w")) or any(skin.get("w")[a:a+4])
                            or (c.helper_row,tuple(skin.get("ix")[a:a+4])) not in skin.original_unweighted):
                        raise FormatError(f"{name}, vertex {c.vertex}: newly unweighted")
                    w = tuple(zip(skin.get("ix")[a:a+4], skin.get("w")[a:a+4]))
                else:
                    w = influences(c.weights, where=f"{name}, vertex {c.vertex}")
                c = Corner(c.vertex,c.position,c.normal,c.tangent,c.uv,w,c.helper_row)
            indices.append(records.setdefault(c,len(records)))
    if not records or len(records) > 65535:
        raise FormatError(f"{name}: {len(records)} vertices, expected 1 to 65535 in one material")
    ordered = sorted(records, key=lambda c: c.vertex)
    remap = [0] * len(ordered)
    for j,c in enumerate(ordered):
        remap[records[c]] = j
    result = Block("mesh")
    for k, attr in (("p","position"), ("n","normal"), ("ta","tangent")):
        if getattr(ordered[0], attr):
            result.put(k, "f", (v for c in ordered for v in getattr(c,attr)))
    for layer in range(schema[2]):
        result.put(f"u{layer}", "f", (v for c in ordered for v in c.uv[layer]))
    result.put("tri", "i", (remap[i] for i in indices))
    box = result.add("aabb")
    for key, fn in (("min",min),("max",max)):
        box.put(key, "f", (fn(c.position[j] for c in ordered) for j in range(3)))
    if material.name != "material":
        raise FormatError("Missing material block")
    result.entries.append(deepcopy(material))
    if schema[3]:
        skin = result.add("skin")
        skin.put("bones", "i", [max(1,max(sum(w!=0 for _,w in c.weights) for c in ordered))])
        rows = [c.weights + ((-1, 0.0),) * (4-len(c.weights)) for c in ordered]
        skin.put("ix","i",(i for row in rows for i,w in row))
        skin.put("w","f",(w for row in rows for i,w in row))
        skin.original_unweighted=frozenset(
            (i,tuple(ix for ix,w in row)) for i,row in enumerate(rows) if not any(w for ix,w in row))
    same = source is not None and source.get("p") == result.get("p")
    if source is not None:
        recognized = {"p","n","ta","tri","boundingsphere"}
        unknown = [f.name for f in source.fields() if f.name not in recognized and not re.fullmatch(r"u\d+",f.name)]
        unknown += [b.name for b in source.blocks() if b.name not in ("skin","material","aabb")]
        removed = [f.name for f in source.fields() if f.name!="boundingsphere" and result.get(f.name) is None]
        if source.blocks("skin") and not result.blocks("skin"):
            removed.append("skin")
        if unknown or removed:
            raise FormatError(f"{name}: rebuilding would discard fields {unknown+removed}")
        if same and source.blocks("aabb"):
            result.replace(box,deepcopy(source.one("aabb")))
    if source is None or source.get("boundingsphere") is not None:
        if same:
            sphere = require(source,"boundingsphere","f",4)
        else:
            center = tuple((a+b)/2 for a,b in zip(box.get("min"),box.get("max")))
            radius = sqrt(max(sum((x-y)**2 for x,y in zip(c.position,center)) for c in ordered))
            sphere = (*center,radius)
        result.put("boundingsphere","f",sphere)
    if source is not None:
        # Preserve nonstandard child records and field order. An unknown
        # per-vertex stream cannot safely be remapped to a different topology.
        original=deepcopy(source)
        for field in result.fields():
            original.put(field.name,field.kind,field.data)
        for part in result.blocks():
            dest=original.one(part.name,required=False)
            if dest is None:
                original.entries.append(part)
                continue
            if part.name=="skin" and not same and (
                    dest.blocks() or any(f.name not in {"ix","w","bones"} for f in dest.fields())):
                if original.get("tri")!=source.get("tri") or len(original.get("p"))!=len(source.get("p")):
                    raise FormatError(f"{name}: unknown skin properties cannot be remapped")
            if part.name=="skin":
                dest.original_unweighted=part.original_unweighted
            for f in part.fields():
                dest.put(f.name,f.kind,f.data)
        return original
    return result


def hierarchy(shape):
    sk = shape.one("skeleton",required=False)
    if sk is None:
        return {}, {}
    joints, parent = {}, {}
    for bone in sk.blocks():
        ix = require(bone,"ix","i",1)[0]
        if ix < 0 or ix in joints:
            raise FormatError(f"{shape.name}/{bone.name}: invalid or repeated index {ix}")
        require(bone,"tx","f",12)
        joints[ix] = bone
        parent[ix] = require(bone,"pa","i",1)[0] if bone.get("pa") is not None else -1
    done = set()
    for ix in joints:
        seen = set()
        while ix != -1 and ix not in done:
            if ix not in joints or ix in seen:
                raise FormatError(f"{shape.name}: missing parent or cycle at joint {ix}")
            seen.add(ix)
            ix = parent[ix]
        done.update(seen)
    return joints, parent


def singular_binds(joints):
    """Detect degenerate axes relative to the column lengths, independent of model scale."""
    invalid=set()
    for ix,bone in joints.items():
        a,b,c,d,e,f,g,h,i=bone.get("tx")[:9]
        det=a*(e*i-f*h)-d*(b*i-c*h)+g*(b*f-c*e)
        scale=sqrt((a*a+b*b+c*c)*(d*d+e*e+f*f)*(g*g+h*h+i*i))
        if abs(det)<=scale*1e-10:
            invalid.add(ix)
    return invalid


def weighted_bones(shape):
    return {i for m in shape.blocks("mesh") for skin in m.blocks("skin")
            for i,w in zip(skin.get("ix",()),skin.get("w",())) if w>0}


def rig_layout(shapes):
    """Return a representative shape per skeleton and ranked parent candidates.

    An unbound collision copy uses the matching skinned rig. Distinct,
    nonzero inverse binds are never combined merely because names match.
    """
    structures=defaultdict(set)
    representatives={}
    shape_rigs={}
    records=[]
    for i,shape in enumerate(shapes):
        nodes,parents=hierarchy(shape)
        if not nodes:
            continue
        layout=tuple((ix,nodes[ix].name,parents[ix]) for ix in sorted(nodes))
        empty=len(singular_binds(nodes))==len(nodes)
        records.append((empty,i,layout))
    for empty,i,layout in sorted(records):
        doc=Document()
        doc.root.entries.append(shapes[i].one("skeleton"))
        key=doc.dumps()
        if empty and len(structures[layout])==1:
            key=next(iter(structures[layout]))
        shape_rigs[i]=representatives.setdefault(key,i)
        structures[layout].add(key)
    ranked=defaultdict(list)
    for _,i,layout in records:
        visible=any(m.blocks("skin") and m.one("material").get("shader")!=["Collision"]
                    for m in shapes[i].blocks("mesh"))
        for ix,name,_ in layout:
            ranked[name].append((not visible,i,ix,shape_rigs[i]))
    matches={name:list(dict.fromkeys((rig,ix) for _,_,ix,rig in sorted(choices)))
             for name,choices in ranked.items()}
    return shape_rigs,matches


def texture_exists(filename, roots):
    if not filename or "\0" in filename:
        return False
    relative = PureWindowsPath(filename)
    if relative.anchor or ".." in relative.parts or ":" in filename:
        return False
    for root in roots:
        root = Path(root).resolve()
        target = root.joinpath(*relative.parts).resolve()
        if target.is_relative_to(root) and target.is_file():
            return True
    return False


def inspect_mesh(doc, *, roots=(), overrides=None, expected_bones=None, scale=None, up="Y"):
    rows = []
    def note(severity,code,where,message,**detail):
        rows.append(dict(severity=severity,code=code,where=where,message=message,**detail))

    if up != "Y":
        note("error","AXIS","object","Game geometry must be Y up",observed=up)
    if scale is not None and (len(scale)!=3 or any(not isfinite(x) or abs(x-1)>1e-5 for x in scale)):
        note("error","SCALE","object","Resolve unapplied object scale before binding",observed=list(scale))
    objects = doc.root.one("object")
    names = Counter()
    skeletons = []
    total = 0
    for index, shape in enumerate(objects.blocks()):
        where = f"object/{shape.name}[{index}]"
        try:
            joints, parents = hierarchy(shape)
        except FormatError as exc:
            note("error","SKELETON",where,str(exc))
            continue
        bone_names = [joints[ix].name for ix in sorted(joints)]
        if bone_names and bone_names not in skeletons:
            skeletons.append(bone_names)
        names |= Counter(bone_names)
        singular=singular_binds(joints)
        weighted=set()
        repeats = [name for name,n in Counter(bone_names).items() if n>1]
        if repeats:
            note("warning","REPEATED_NAMES",where,"Use indexed tracks for repeated names",bones=repeats)
        for j,m in enumerate(shape.blocks("mesh")):
            total += 1
            label = f"{where}/mesh[{j}]"
            try:
                positions = require(m,"p","f")
                n = len(positions)//3
                if len(positions)%3 or not 1<=n<=65535:
                    raise FormatError(f"Invalid coordinate count {len(positions)}")
                indices = require(m,"tri","i")
                if not indices or len(indices)%3:
                    raise FormatError("Expected a sequence of triangles")
                if min(indices)<0 or max(indices)>=n:
                    raise FormatError(f"Index outside [0,{n-1}]")
                loose = sorted(set(range(n)).difference(indices))
                if loose:
                    note("error","LOOSE_VERTEX",label,"Vertices unused by triangles",count=len(loose),vertices=loose[:12])
                for f in m.fields():
                    width = {"n":3,"ta":4}.get(f.name,2 if re.fullmatch(r"u\d+",f.name) else None)
                    if width:
                        require(m,f.name,"f",width*n)
                mat = m.one("material")
                shader = require(mat,"shader","s",1)[0]
                if not shader:
                    note("error","SHADER",label,"Material has no shader")
                if shader!="Collision":
                    material = (overrides or {}).get((shape.name,j),{})
                    for key in ("diff","n","spec"):
                        if key not in material and mat.get(key) is None and key!="diff":
                            continue
                        native = require(mat,key,"s",1)[0] if mat.get(key) is not None else ""
                        value = material.get(key,native)
                        if not isinstance(value,str):
                            raise FormatError(f"{key}: expected one texture filename")
                        if not value or (roots and not texture_exists(value,roots)):
                            note("warning","TEXTURE",label,"Texture unresolved, check .gfx overrides and DDS files",slot=key,filename=value)
                skin = m.one("skin",required=False)
                if skin is not None:
                    width = require(skin,"bones","i",1)[0]
                    if not 1<=width<=4:
                        raise FormatError(f"Declared influences {width}, expected 1 to 4")
                    ix = require(skin,"ix","i",n*4)
                    weight = require(skin,"w","f",n*4)
                    if singular:
                        weighted.update(i for i,w in zip(ix,weight) if w>0)
                    trouble = Counter()
                    examples = {}
                    for a in range(0,n*4,4):
                        row = weight[a:a+4]
                        faults = []
                        if not any(row):
                            preserved=(a//4,tuple(ix[a:a+4])) in skin.original_unweighted
                            faults.append("PRESERVED_HELPER" if preserved else "UNWEIGHTED")
                        elif min(row)<-1e-6 or max(row)>1+1e-6 or abs(sum(row)-1)>1e-3:
                            faults.append("WEIGHTS")
                        if any(row[k]!=0 and ix[a+k] not in joints for k in range(4)):
                            faults.append("BIND")
                        if any(row[width:]):
                            faults.append("INFLUENCES")
                        for fault in faults:
                            trouble[fault] += 1
                            examples.setdefault(fault,a//4)
                    for code,count in trouble.items():
                        if code=="PRESERVED_HELPER":
                            note("warning","UNWEIGHTED",label,"Original unweighted vertices preserved",count=count,vertex=examples[code])
                        else:
                            note("error",code,label,"Invalid skin row",count=count,vertex=examples[code])
            except FormatError as exc:
                note("error","STREAM",label,str(exc))
        if singular:
            bound=sorted(singular & weighted)
            if bound:
                note("error","SINGULAR_BIND",where,"Weighted bone has no invertible bind",bones=[joints[i].name for i in bound])
            if weighted and singular-weighted:
                ancestors=set()
                for ix in weighted:
                    while ix in parents and ix not in ancestors:
                        ancestors.add(ix)
                        ix=parents[ix]
                note("warning","UNUSED_BIND",where,"Unweighted zero bind retained in the file. The editor uses a reference pose",
                     indices=sorted(singular-weighted),ancestors=sorted(singular & ancestors))
    if expected_bones is not None:
        missing = sorted((Counter(expected_bones)-names).elements())
        extra = sorted((names-Counter(expected_bones)).elements())
        if missing or extra:
            note("error","BONE_SET","skeleton","Missing, added or renamed bones",missing=missing,added=extra)
    locs = doc.root.one("locator",required=False)
    if not total and not names and not (locs and locs.blocks()):
        note("error","EMPTY","object","No mesh streams, skeleton or locators")
    matches={}
    if locs and locs.blocks() and not any(r["severity"]=="error" for r in rows):
        _,matches=rig_layout(objects.blocks())
    for loc in locs.blocks() if locs else ():
        try:
            require(loc,"p","f",3)
            require(loc,"q","f",4)
            if loc.get("tx") is not None:
                require(loc,"tx","f",16)
            if loc.get("pa") is not None:
                parent = require(loc,"pa","s",1)[0]
                if parent not in names:
                    note("error","LOCATOR_PARENT",loc.name,"Missing locator parent",bone=parent)
                elif len(matches.get(parent,()))>1:
                    shape,ix=matches[parent][0]
                    note("warning","AMBIGUOUS_PARENT",loc.name,
                         f"Several bones named {parent}. Using shape {shape}, joint {ix} for preview",
                         bone=parent,shape=shape,joint=ix)
        except FormatError as exc:
            note("error","LOCATOR",loc.name,str(exc))
    return dict(streams=total,bones=skeletons[0] if len(skeletons)==1 else sorted(names.elements()),
                skeletons=skeletons,issues=rows)
