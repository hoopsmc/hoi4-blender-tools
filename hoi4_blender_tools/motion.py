"""Frame-major HOI4 local transforms. Bone ordinals survive duplicate display names."""
from copy import deepcopy
from collections import Counter
from dataclasses import dataclass
from math import floor, isfinite, sqrt
from .wire import Document, Field, FormatError, numbers


def check_expansion(frames, joints):
    """Bound editable Blender data, not the size of an opaque wire round trip."""
    # Each pose expands to ten Blender keys plus evaluated Python transforms.
    # A static channel need not occupy any bytes in the sample arrays.
    if frames < 1 or joints < 1 or joints > 4096 or frames * joints > 500_000:
        raise FormatError(
            f"Cannot expand {frames} frames × {joints} joints "
            "(expected positive counts, at most 4096 joints and 500000 joint poses)"
        )


def _checked_frames(frames, joints):
    if hasattr(frames, "__len__"):
        check_expansion(len(frames), joints)
    count = 0
    for count, frame in enumerate(frames, 1):
        check_expansion(count, joints)
        if len(frame) != joints:
            raise FormatError(f"Frame {count - 1} has wrong bone count")
        yield frame
    if not count:
        raise FormatError("No motion samples")


def require(node, name, kind, size=None):
    f = node.one(name, Field)
    if f.kind != kind or (size is not None and len(f.data) != size):
        raise FormatError(f"{node.name}/{name}: expected {kind} of size {size}, got {f.kind} of size {len(f.data)}")
    if kind == "f" and not all(map(isfinite, f.data)):
        raise FormatError(f"{node.name}/{name}: nonfinite value")
    return f.data


def schedule(first, last, source_fps, target_fps):
    if not all(map(isfinite, (first, last, source_fps, target_fps))) or last < first or min(source_fps, target_fps) <= 0:
        raise FormatError("Invalid frame range or frame rate")
    if first == last:
        return (first,)
    intervals = max(1, floor((last - first) * target_fps / source_fps + 0.5))
    if intervals > 1000000:
        raise FormatError("Bake exceeds one million intervals")
    return tuple(first + i * (last - first) / intervals for i in range(intervals)) + (last,)


def continuous(raw, previous=None):
    if len(raw) != 4 or not all(map(isfinite, raw)):
        raise FormatError("Expected a finite XYZW quaternion")
    length = sqrt(sum(v * v for v in raw))
    if length < 1e-12:
        raise FormatError("Zero quaternion")
    if previous is not None and sum(a*b for a,b in zip(raw, previous)) < 0:
        length = -length
    return tuple(x / length for x in raw)


@dataclass(frozen=True)
class Track:
    name: str
    flags: str
    base: tuple
    offsets: tuple


@dataclass(frozen=True)
class TrackMapping:
    order: tuple
    alias: tuple | None = None

    def warning(self):
        if self.alias:
            rig,clip=self.alias
            return dict(severity="warning",code="ROOT_ALIAS",where="info[0]",
                        message=f"Using clip root {clip} for skeleton root {rig}. Both names are preserved",
                        rig=rig,clip=clip)


def match_tracks(names,tracks,parents=None):
    """Map each rig slot to a source track without guessing at arbitrary renames."""
    names,tracks=tuple(names),tuple(tracks)
    if not names or not tracks:
        raise FormatError("Expected a nonempty skeleton and animation")
    alias=None
    known_root=((names[0],tracks[0])==("Root_source","Root")
                or (names,tracks)==(("root",),("joint1",)))
    if (parents is not None and len(parents)==len(names) and parents[0]==-1 and known_root
            and Counter(names[1:])==Counter(tracks[1:]) and tracks[0] not in names[1:]):
        alias=names[0],tracks[0]
        names=(tracks[0],*names[1:])
    if names==tracks:
        return TrackMapping(tuple(range(len(names))),alias)
    if Counter(names)!=Counter(tracks):
        missing=list((Counter(names)-Counter(tracks)).elements())
        extra=list((Counter(tracks)-Counter(names)).elements())
        raise FormatError(f"Missing tracks {missing}, unexpected tracks {extra}")
    if len(set(names))!=len(names):
        raise FormatError("Repeated track names require the exact matching skeleton order")
    index={name:i for i,name in enumerate(tracks)}
    return TrackMapping(tuple(index[name] for name in names),alias)


class Clip:
    def __init__(self, doc):
        self.doc = doc
        info = doc.root.one("info")
        samples = doc.root.one("samples")
        self.fps = require(info, "fps", "f", 1)[0]
        self.count = require(info, "sa", "i", 1)[0]
        joints = require(info, "j", "i", 1)[0]
        if self.fps <= 0 or self.count < 1 or joints < 1 or joints != len(info.blocks()):
            raise FormatError("Invalid rate, frame count or track count")
        self.tracks = []
        self.stride = [0, 0, 0]
        for joint in info.blocks():
            flags = require(joint, "sa", "s", 1)[0]
            if any(k not in "tqs" for k in flags) or len(flags) != len(set(flags)):
                raise FormatError(f"{joint.name}: unsupported channels {flags!r}")
            local = tuple(tuple(require(joint, k, "f", n)) for k, n in zip("tqs", (3, 4, None)))
            if len(local[2]) not in (1, 3):
                raise FormatError(f"{joint.name}: invalid scale width")
            offsets = []
            for slot, k in enumerate("tqs"):
                offsets.append(self.stride[slot] if k in flags else None)
                if k in flags:
                    self.stride[slot] += len(local[slot])
            self.tracks.append(Track(joint.name, flags, local, tuple(offsets)))
        self.arrays = []
        for slot, k in enumerate("tqs"):
            size = self.stride[slot] * self.count
            if size or samples.get(k) is not None:
                self.arrays.append(require(samples, k, "f", size))
            else:
                self.arrays.append(())
        self.names = tuple(t.name for t in self.tracks)

    def channel(self, index, frame, slot):
        if not (0 <= frame < self.count and 0 <= index < len(self.tracks) and 0 <= slot < 3):
            raise IndexError("Track, sample or channel outside clip")
        part = self.tracks[index]
        offset = part.offsets[slot]
        if offset is None:
            return part.base[slot]
        lo = frame * self.stride[slot] + offset
        return tuple(self.arrays[slot][lo:lo + len(part.base[slot])])

    def pose(self, frame):
        return [tuple(self.channel(i, frame, slot) for slot in range(3)) for i in range(len(self.tracks))]

    def edit(self, index, channel, frame, values):
        """Edit a sample in place. Promote a constant track without moving any other frame."""
        if channel not in ("t", "q", "s"):
            raise FormatError("Expected t, q or s")
        slot = "tqs".index(channel)
        old = self.channel(index, frame, slot)
        values = numbers("f", values)
        if len(values) != len(old) or not all(map(isfinite, values)):
            raise FormatError("Wrong number of components or nonfinite sample")
        if channel == "q":
            continuous(values)
        target = self.tracks[index]
        current = target.offsets[slot]
        width = self.stride[slot]
        if current is None:
            start = sum(len(t.base[slot]) for t in self.tracks[:index] if channel in t.flags)
            old_data = self.arrays[slot]
            data = numbers("f", ())
            for i in range(self.count):
                lo = i * width
                data.extend(old_data[lo:lo+start])
                data.extend(values if i == frame else old)
                data.extend(old_data[lo+start:lo+width])
            self.doc.root.one("samples").put(channel, "f", data)
            joint = self.doc.root.one("info").blocks()[index]
            joint.put("sa", "s", ["".join(k for k in "tqs" if k in target.flags or k == channel)])
            self.__init__(self.doc)
        else:
            lo = frame * width + current
            self.arrays[slot][lo:lo+len(old)] = values


def bake(names, fps, frames):
    """Build new tracks from local (translation, XYZW, uniform scale) records."""
    names = tuple(names)
    if not names or len(set(names)) != len(names) or not isfinite(fps) or fps <= 0:
        raise FormatError("Need distinct bone names and a positive rate for a new clip")
    samples = []
    for frame in _checked_frames(frames, len(names)):
        row = []
        for j, (t, q, scale) in enumerate(frame):
            scale = tuple(scale)
            if len(scale) == 3 and max(scale) - min(scale) <= 1e-6:
                scale = scale[:1]
            if len(t) != 3 or len(scale) != 1 or not all(map(isfinite, (*t, *scale))):
                raise FormatError(f"{names[j]}: expected finite translation and uniform scale")
            q = continuous(q, samples[-1][j][1] if samples else None)
            row.append(tuple(tuple(numbers("f", v)) for v in (t, q, scale)))
        samples.append(row)
    doc = Document()
    doc.root.put("pdxasset", "i", [1, 0])
    info = doc.root.add("info")
    info.put("fps", "f", [fps])
    info.put("sa", "i", [len(samples)])
    info.put("j", "i", [len(names)])
    active = [[], [], []]
    for j, name in enumerate(names):
        child = info.add(name)
        flags = ""
        for slot, k in enumerate("tqs"):
            if any(f[j][slot] != samples[0][j][slot] for f in samples[1:]):
                flags += k
                active[slot].append(j)
        child.put("sa", "s", [flags])
        for k, val in zip("tqs", samples[0][j]):
            child.put(k, "f", val)
    block = doc.root.add("samples")
    for slot, k in enumerate("tqs"):
        if active[slot]:
            block.put(k, "f", (v for f in samples for j in active[slot] for v in f[j][slot]))
    Clip(doc)
    return doc


def _local_value(raw, slot, width, name):
    values = tuple(raw)
    if not all(map(isfinite, values)):
        raise FormatError(f"{name}: nonfinite local transform")
    if slot == 1:
        values = continuous(values)
    elif slot == 2:
        if width == 3 and len(values) == 1:
            values *= 3
        if width == 1 and len(values) == 3:
            if max(values) - min(values) > 1e-6:
                raise FormatError(f"{name}: nonuniform scale cannot fit the source scalar track")
            values = values[:1]
    if len(values) != width:
        raise FormatError(f"{name}: wrong local transform width")
    packed = numbers("f", values)
    if not all(map(isfinite, packed)):
        raise FormatError(f"{name}: transform outside float32 range")
    return tuple(packed)


def _equivalent(value, original, slot, explicit):
    if slot == 1:
        # Compare orientations, including when Blender changed hemisphere.
        original = tuple(numbers("f", continuous(original, value)))
    if explicit:
        return value == original
    # Parent-relative recovery crosses multiple float32 matrix products and
    # inversions. Allow about 16 float32 epsilons at unit scale for that noise.
    return all(abs(a - b) <= 2e-6 * max(1.0, abs(a), abs(b)) for a, b in zip(value, original))


def rebake(source, names, fps, frames, *, changed=None, parents=None):
    """Overlay evaluated target-order local poses onto a copy of an imported clip.

    Explicit (target index, channel) edits bypass numerical noise filtering.
    Other channels can still move through constraints or a changed parent.
    """
    original = Clip(source)
    names = tuple(names)
    if not isfinite(fps) or fps <= 0:
        raise FormatError("Expected a positive clip rate")
    mapping=match_tracks(names,original.names,parents)
    targets=sorted(range(len(names)),key=mapping.order.__getitem__)
    changed = set(changed or ())
    if any(not 0 <= i < len(names) or key not in ("t", "q", "s") for i, key in changed):
        raise FormatError("Invalid changed bone or channel")
    rows = list(_checked_frames(frames, len(names)))
    count = len(rows)
    doc = deepcopy(source)
    info = doc.root.one("info")
    info.put("fps", "f", [fps])
    info.put("sa", "i", [count])
    bones = info.blocks()
    samples = doc.root.one("samples")
    for slot, key in enumerate("tqs"):
        columns = []
        for i, track in enumerate(original.tracks):
            j = targets[i]
            explicit = (j, key) in changed
            base = track.base[slot]
            sampled = key in track.flags
            values = []
            edited = False
            for f, row in enumerate(rows):
                value = _local_value(row[j][slot], slot, len(base), track.name)
                if not sampled or count == original.count:
                    old = original.channel(i, f, slot) if sampled else base
                    if _equivalent(value, old, slot, explicit):
                        value = old
                    else:
                        edited = True
                else:
                    edited = True
                values.append(value)
            if not edited and not sampled:
                continue
            if edited and slot == 1:
                previous = original.channel(i, 0, slot)
                for f, q in enumerate(values):
                    if sum(a*b for a, b in zip(previous, q)) < 0:
                        values[f] = tuple(-x for x in q)
                    previous = values[f]
            # A keyed initial transform can be independent of sample zero.
            if edited and (not sampled or base == original.channel(i, 0, slot)):
                bones[i].put(key, "f", values[0])
            if not sampled:
                if all(v == values[0] for v in values):
                    continue
                flags = bones[i].get("sa")[0]
                bones[i].put("sa", "s", [flags + key])
            columns.append(values)
        if columns:
            samples.put(key, "f", (x for row in zip(*columns) for value in row for x in value))
    Clip(doc)
    return doc
