"""Floor contact of held meshes and slip of planted bones, sampled on and between the keys of a clip.

A clip that is right on every key can still cut the floor or move a planted foot between two, because the game
blends each bone's local translation and rotation and composes the pose afterwards. These checks do the same.
Needs numpy, as the rig does.
"""
import numpy as np
from .mesh import hierarchy
from .motion import Clip
from .rig import Rig
from .wire import FormatError


def _shapes(doc):
    return doc.root.one("object").blocks()


def _vertices(doc):
    """Every rendered vertex of a mesh file, in the file's space."""
    found = []
    for shape in _shapes(doc):
        for part in shape.blocks("mesh"):
            material = part.one("material", required=False)
            if material is not None and (material.get("shader") or [""])[0] == "Collision":
                continue
            found.append(np.asarray(part.get("p"), dtype=float).reshape(-1, 3))
    if not found:
        raise FormatError("The mesh has no rendered vertices")
    return np.concatenate(found)


def _rig(doc, clip):
    reason = "The reference mesh has no skeleton"
    for shape in _shapes(doc):
        if hierarchy(shape)[0]:
            rig = Rig(shape)
            try:
                return rig, rig.track_order(clip)
            except FormatError as exc:
                reason = str(exc)
    raise FormatError(reason)


def _blend(first, second, part):
    """One local pose between two keys: translation and scale linear, rotation along the short arc."""
    if not part:
        return first
    pose = []
    for a, b in zip(first, second):
        t, q, s = (np.asarray(v, dtype=float) for v in a)
        t2, q2, s2 = (np.asarray(v, dtype=float) for v in b)
        if np.dot(q, q2) < 0:
            q2 = -q2
        pose.append((t + (t2 - t) * part, q + (q2 - q) * part, s + (s2 - s) * part))
    return pose


def check(rig_doc, clip_doc, *, held=(), planted=(), floor=0.0, tolerance=0.001, slip=0.0001, steps=8):
    """`held`: (bone, mesh document, label). `planted`: bone names. Keys count from 1 in the results.

    A held mesh is rigid in its bone's space. A bone is planted between two keys when it stays within `slip`
    of the body's longest side on both; halfway between them it may not move farther than that.
    """
    if steps < 1 or tolerance < 0 or slip <= 0:
        raise FormatError("Expected steps of at least 1, tolerance of at least 0 and a positive slip")
    clip = Clip(clip_doc)
    rig, mapping = _rig(rig_doc, clip)
    body = _vertices(rig_doc)
    length = float(np.ptp(body, axis=0).max())
    wanted = [bone for bone, _, _ in held] + list(planted)
    unknown = sorted(set(wanted) - set(rig.names))
    if unknown:
        raise FormatError(f"No bone named {', '.join(unknown)}. The rig has {', '.join(rig.names)}")
    if not wanted:
        raise FormatError("Name a held mesh or a planted bone")
    keys = [clip.pose(i) for i in range(clip.count)]

    def world(position):
        low = min(int(position), clip.count - 1)
        high = min(low + 1, clip.count - 1)
        return rig.compose(_blend(keys[low], keys[high], position - low), mapping)

    def when(position):
        return dict(key=round(position + 1, 3), seconds=round(position / clip.fps, 4))

    meshes = [(bone, _vertices(doc), label) for bone, doc, label in held]
    lowest = {}
    first = {}
    for index in range((clip.count - 1) * steps + 1):
        position = index / steps
        pose = world(position)
        for n, (bone, vertices, _) in enumerate(meshes):
            matrix = pose[rig.names.index(bone)]
            low = float((vertices @ matrix[1, :3]).min() + matrix[1, 3]) - floor
            if low < lowest.get(n, (np.inf,))[0]:
                lowest[n] = low, position
            if low < -tolerance:
                first.setdefault(n, position)
    results = []
    for n, (bone, _, label) in enumerate(meshes):
        low, position = lowest[n]
        row = dict(check="BELOW_FLOOR", object=f"{bone}:{label}", ok=n not in first,
                   lowest=low, lowest_at=when(position))
        if n in first:
            row["first"] = when(first[n])
        results.append(row)
    if planted:
        poses = [world(i) for i in range(clip.count)]
        halves = [world(i + 0.5) for i in range(clip.count - 1)]
        for bone in planted:
            row = rig.names.index(bone)
            worst, position, still, over = 0.0, 0.0, 0, []
            for i, half in enumerate(halves):
                a, b = poses[i][row, :3, 3], poses[i + 1][row, :3, 3]
                if np.linalg.norm(b - a) > slip * length:
                    continue
                still += 1
                moved = float(np.linalg.norm(half[row, :3, 3] - (a + b) / 2))
                if moved > worst:
                    worst, position = moved, i + 0.5
                if moved > slip * length:
                    over.append(i + 0.5)
            found = dict(check="SLIP", object=bone, ok=not over, planted_intervals=still,
                         intervals=len(halves), slip=worst, body_lengths=worst / length, slip_at=when(position))
            if over:
                found["first"] = when(over[0])
            results.append(found)
    return dict(ok=all(r["ok"] for r in results), keys=clip.count, fps=clip.fps, floor=floor, results=results)


def lines(result, clip):
    """One readable line per held mesh and planted bone."""
    out = []
    for row in result["results"]:
        state = "OK" if row["ok"] else "ERROR"
        text = f"{state} {row['check']} clip={clip} object={row['object']}"
        if "first" in row:
            text += f" first=key {row['first']['key']:g} of {result['keys']} ({row['first']['seconds']:.3f}s)"
        if row["check"] == "BELOW_FLOOR":
            at = row["lowest_at"]
            name = "deepest" if row["lowest"] < 0 else "lowest"
            text += f" {name}={row['lowest']:+.6f} at key {at['key']:g} ({at['seconds']:.3f}s)"
        elif not row["planted_intervals"]:
            text = f"NOTE SLIP clip={clip} object={row['object']} is planted between no two keys, nothing measured"
        else:
            at = row["slip_at"]
            text += (f" slip={row['slip']:.6f} ({row['body_lengths']:.8f} body lengths) at key {at['key']:g} "
                     f"({at['seconds']:.3f}s), planted on {row['planted_intervals']} of {row['intervals']} intervals")
        out.append(text)
    return out
