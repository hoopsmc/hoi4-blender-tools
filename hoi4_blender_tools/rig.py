"""Column-vector rest and animation transforms for HOI4 and Blender."""
from collections import Counter
import numpy as np
from .mesh import hierarchy, singular_binds, weighted_bones
from .wire import FormatError

BASIS = np.eye(4)[[0,2,1,3]]


def xyz(v):
    return (v[0],v[2],v[1])


def matrix(t,q,s):
    xyz_part = np.asarray(q[:3],dtype=float)
    w = q[3]
    x,y,z = xyz_part
    sq = np.dot(xyz_part,xyz_part) + w*w
    if not np.isfinite(sq) or sq < 1e-18:
        raise FormatError("Invalid rotation")
    skew = np.array(((0,-z,y),(z,0,-x),(-y,x,0)))
    out = np.eye(4)
    out[:3,:3] = (np.eye(3) + (2/sq)*(w*skew + skew@skew))*np.asarray(s)
    out[:3,3] = t
    return out


def inverse(m, what):
    try:
        return np.linalg.inv(m)
    except np.linalg.LinAlgError as e:
        raise FormatError(f"{what}: singular matrix, cannot edit this bind pose") from e


class Rig:
    def __init__(self,shape):
        nodes,parents = hierarchy(shape)
        self.indices = tuple(sorted(nodes))
        self.rows = {ix:i for i,ix in enumerate(self.indices)}
        self.names = tuple(nodes[k].name for k in self.indices)
        self.parents = tuple(self.rows.get(parents[k],-1) for k in self.indices)
        self.ibind = np.repeat(np.eye(4)[None],len(nodes),axis=0)
        for i,k in enumerate(self.indices):
            self.ibind[i,:3,:] = np.asarray(nodes[k].get("tx")).reshape(4,3).T
        missing=singular_binds(nodes)
        linked=missing & weighted_bones(shape) if missing else set()
        if linked:
            raise FormatError(f"{shape.name}: no bind for weighted joints {sorted(linked)}")
        self.unbound={self.rows[ix] for ix in missing}
        order = []
        seen = set()
        for row in range(len(nodes)):
            chain = []
            while row!=-1 and row not in seen:
                chain.append(row)
                seen.add(row)
                row = self.parents[row]
            order.extend(reversed(chain))
        self.order = tuple(order)
        # A zero inverse bind is a sentinel on some shipped helpers and
        # collision skeletons. Keep it in ibind. Only the editor needs a
        # usable rest frame, inherited from the closest available parent.
        self.reference_inverse=self.ibind.copy()
        for i in self.order:
            if i in self.unbound:
                parent=self.parents[i]
                self.reference_inverse[i]=self.reference_inverse[parent] if parent>=0 else np.eye(4)
        self.bind = inverse(self.reference_inverse,shape.name)
        self.rest = self.to_local(self.bind)

    def to_local(self,world):
        result = world.copy()
        for i,parent in enumerate(self.parents):
            if parent>=0:
                result[i] = inverse(world[parent],self.names[parent]) @ world[i]
        return result

    def track_order(self,clip):
        if self.names == clip.names:
            return tuple(range(len(self.names)))
        if any(v>1 for v in Counter(self.names).values()) or any(v>1 for v in Counter(clip.names).values()):
            raise FormatError("Duplicate names require matching rig and clip order")
        ids = {n:i for i,n in enumerate(clip.names)}
        if set(ids)!=set(self.names):
            raise FormatError(f"Unmatched bones {sorted(set(ids)^set(self.names))}")
        return tuple(ids[n] for n in self.names)

    def world(self,clip,frame,mapping=None):
        mapping = self.track_order(clip) if mapping is None else mapping
        local = clip.pose(frame)
        out = np.empty_like(self.rest)
        for row in self.order:
            m = matrix(*local[mapping[row]])
            parent = self.parents[row]
            out[row] = m if parent<0 else out[parent] @ m
        return out

    def to_blender(self,world,blender_bind):
        return BASIS @ world @ self.reference_inverse @ BASIS @ blender_bind

    def from_blender(self,posed,blender_bind):
        return BASIS @ posed @ inverse(blender_bind,"Blender rest") @ BASIS @ self.bind

    def deform(self,stream,world):
        pos = np.asarray(stream.get("p"),dtype=float).reshape(-1,3)
        skin = stream.one("skin",required=False)
        if skin is None:
            return pos
        ids = np.asarray(skin.get("ix")).reshape(-1,4)
        weights = np.asarray(skin.get("w"),dtype=float).reshape(-1,4)
        # Normalize only the evaluation copy. Keep the serialized float weights intact.
        total = weights.sum(axis=1)
        if np.any((total != 0) & (np.abs(total-1)>1e-3)):
            raise FormatError("Invalid weight sum for deformed vertex")
        weights[total!=0] /= total[total!=0,None]
        transform = world @ self.ibind
        result = np.zeros_like(pos)
        for i in range(4):
            used = weights[:,i]>0
            if not np.any(used):
                continue
            indices = [self.rows[n] for n in ids[used,i]]
            m = transform[indices]
            moved = (m[:,:3,:3] @ pos[used,:,None])[:,:,0] + m[:,:3,3]
            result[used] += moved*weights[used,i,None]
        result[total==0] = pos[total==0]
        return result
