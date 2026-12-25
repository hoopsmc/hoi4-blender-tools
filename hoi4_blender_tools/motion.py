"""Frame-major HOI4 local transforms. Bone ordinals survive duplicate display names."""
from dataclasses import dataclass
from math import floor, isfinite, sqrt
from .wire import Document, Field, FormatError, numbers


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


class Clip:
    def __init__(self, doc):
        self.doc = doc
        info = doc.root.one("info")
        samples = doc.root.one("samples")
        self.fps = require(info, "fps", "f", 1)[0]
        self.count = require(info, "sa", "i", 1)[0]
        joints = require(info, "j", "i", 1)[0]
        if self.fps <= 0 or self.count < 1 or joints != len(info.blocks()):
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
    for frame in frames:
        if len(frame) != len(names):
            raise FormatError(f"Frame {len(samples)} has wrong bone count")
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
    if not samples:
        raise FormatError("No motion samples")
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
