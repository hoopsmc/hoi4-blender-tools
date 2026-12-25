"""Shared inspection and write path for Blender, the command line and Python."""
from collections import Counter
import hashlib
from pathlib import Path
import math
import os
import tempfile
from .wire import FormatError, loads, read
from .mesh import inspect_mesh
from .motion import Clip


def check(doc, *, expected_fps=None, expected_bones=None, roots=(), overrides=None, scale=None, up="Y"):
    issues = []
    summary = {}
    try:
        children = doc.root.blocks()
        mesh = bool(doc.root.blocks("object"))
        motion = bool(doc.root.blocks("info"))
        if mesh == motion or not children:
            raise FormatError("Expected one mesh or animation document")
        if mesh:
            summary = inspect_mesh(doc,roots=roots,overrides=overrides,expected_bones=expected_bones,scale=scale,up=up)
            issues = summary.pop("issues")
            summary["type"] = "mesh"
        else:
            clip = Clip(doc)
            summary = dict(type="anim",fps=clip.fps,samples=clip.count,bones=list(clip.names))
            if expected_fps is not None and (not math.isfinite(expected_fps) or abs(clip.fps-expected_fps)>0.001):
                issues.append(dict(severity="error",code="FPS",where="info/fps",message="Unexpected clip rate",expected=expected_fps,observed=clip.fps))
            if expected_bones is not None:
                actual, expected = Counter(clip.names),Counter(expected_bones)
                if actual!=expected:
                    issues.append(dict(severity="error",code="BONE_SET",where="info",message="Missing or renamed animation tracks",missing=list((expected-actual).elements()),added=list((actual-expected).elements())))
            repeated = [name for name,n in Counter(clip.names).items() if n>1]
            if repeated:
                issues.append(dict(severity="warning",code="REPEATED_NAMES",where="info",message="Keep track order and explicit target rig",bones=repeated))
            for i, t in enumerate(clip.tracks):
                if len(t.base[2])!=1:
                    issues.append(dict(severity="warning",code="SCALE_WIDTH",where=t.name,message="Nonuniform scale needs a compatible target"))
                if sum(x*x for x in t.base[1]) < 1e-12:
                    issues.append(dict(severity="error",code="QUATERNION",where=t.name,message="Initial rotation has zero length",track=i))
            quat = clip.arrays[1]
            for a in range(0,len(quat),4):
                if sum(v*v for v in quat[a:a+4])<1e-12:
                    issues.append(dict(severity="error",code="QUATERNION",where="samples/q",message="Zero rotation sample",sample=a//clip.stride[1],offset=a))
                    break
    except (FormatError,OverflowError,UnicodeError) as e:
        issues.append(dict(severity="error",code="FORMAT",where="document",message=str(e)))
    return dict(ok=not any(i["severity"]=="error" for i in issues),issues=issues,**summary)


def prepare(doc, **policy):
    result = check(doc,**policy)
    if not result["ok"]:
        return None,result
    try:
        payload = doc.dumps()
        again = loads(payload)
        if again.dumps() != payload:
            raise FormatError("Serialized document changed on readback")
        verified = check(again,**policy)
        if verified != result:
            raise FormatError("Readback changed the document summary")
    except (FormatError,ValueError,OverflowError,UnicodeError) as exc:
        result["ok"] = False
        result["issues"].append(dict(severity="error",code="SERIALIZE",where="document",message=str(exc)))
        return None,result
    result.update(bytes=len(payload),sha256=hashlib.sha256(payload).hexdigest())
    return payload,result


def save(path, doc, **policy):
    path = Path(path)
    payload,result = prepare(doc,**policy)
    if payload is None:
        return result
    expected = "." + result["type"]
    if path.suffix.casefold()!=expected:
        raise FormatError(f"Destination must end in {expected}")
    fd,tmp = tempfile.mkstemp(prefix=".hoi4-",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as target:
            target.write(payload)
            target.flush()
            os.fsync(target.fileno())
        if Path(tmp).read_bytes() != payload:
            raise OSError("Temporary file failed readback")
        os.replace(tmp,path)
    finally:
        Path(tmp).unlink(missing_ok=True)
    return dict(result,output=path.name)
