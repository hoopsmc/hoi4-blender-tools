"""Ordered Clausewitz model records. No Blender dependency."""
from array import array
from dataclasses import dataclass, field
from io import BytesIO
import hashlib
from pathlib import Path
import re
import struct
import sys


class FormatError(ValueError):
    pass


def numbers(kind, values):
    out = array(kind, values)
    if out.itemsize != 4:
        raise FormatError("32-bit number representation required")
    return out


def little(values):
    if sys.byteorder == "little":
        return values.tobytes()
    swapped = values[:]
    swapped.byteswap()
    return swapped.tobytes()


def wire_name(name):
    if not name or "\x00" in name:
        raise FormatError("Empty name or embedded NUL")
    return name.encode("latin-1")


@dataclass
class Field:
    name: str
    kind: str
    data: array | list
    # Retain exact string terminators and spelling of text floats when unchanged.
    endings: tuple = ()
    name_end: bool = False
    lexical: tuple | None = field(default=None, repr=False, compare=False)

    def signature(self):
        return (self.name, self.kind, tuple(self.data) if self.kind == "s" else little(self.data))


@dataclass
class Block:
    name: str
    entries: list = field(default_factory=list)
    lexical: tuple | None = field(default=None, repr=False, compare=False)
    original_unweighted: frozenset = field(default_factory=frozenset, repr=False, compare=False)

    def blocks(self, name=None):
        return [v for v in self.entries if isinstance(v, Block) and (name is None or v.name == name)]

    def fields(self):
        return [v for v in self.entries if isinstance(v, Field)]

    def one(self, name, cls=None, required=True):
        cls = cls or Block
        matches = [v for v in self.entries if isinstance(v, cls) and v.name == name]
        if len(matches) > 1 or (not matches and required):
            raise FormatError(f"{self.name}/{name}: expected one {cls.__name__}, found {len(matches)}")
        return matches[0] if matches else None

    def get(self, name, default=None):
        v = self.one(name, Field, required=False)
        return default if v is None else v.data

    def put(self, name, kind, values):
        if kind not in ("i", "f", "s"):
            raise FormatError(f"Unknown kind {kind!r}")
        v = self.one(name, Field, required=False)
        data = list(values) if kind == "s" else numbers(kind, values)
        if v is None:
            v = Field(name, kind, data)
            self.entries.insert(len(self.fields()), v)
        elif v.kind == kind:
            v.data = data
        else:
            raise FormatError(f"{name}: changing type {v.kind} to {kind} would lose data")
        return v

    def add(self, name):
        child = Block(name)
        self.entries.append(child)
        return child

    def replace(self, original, replacement):
        """Sibling records can be byte-identical while representing different material slots."""
        for i, current in enumerate(self.entries):
            if current is original:
                self.entries[i] = replacement
                return
        raise FormatError(f"{self.name}: record does not belong to this object")

    def walk(self):
        yield self
        for child in self.blocks():
            yield from child.walk()


@dataclass
class Document:
    root: Block = field(default_factory=lambda: Block("/"))
    text: bool = False
    source_digest: bytes | None = field(default=None,repr=False,compare=False)

    def unchanged(self):
        return self.source_digest is not None and hashlib.sha256(self.dumps()).digest() == self.source_digest

    def records(self):
        def visit(node, depth):
            if depth > 128:
                raise FormatError("Excessive nesting or cycle")
            if depth:
                yield depth, node
            children = False
            for v in node.entries:
                if isinstance(v, Block):
                    children = True
                    yield from visit(v, depth + 1)
                elif isinstance(v, Field) and not children:
                    yield depth, v
                else:
                    raise FormatError(f"{node.name}: properties must precede child objects")
        return visit(self.root, 0)

    def dumps(self, *, canonical=False):
        target = BytesIO()
        target.write(b"@@t@" if self.text else b"@@b@")
        for depth, item in self.records():
            if self.text:
                target.write(_line(depth, item, canonical))
            elif isinstance(item, Block):
                name = wire_name(item.name)
                if name.startswith(b"["):
                    raise FormatError("Object name starts with a depth marker")
                target.write(b"[" * depth + name + b"\x00")
            else:
                _binary_field(target, item)
        return target.getvalue()


def _binary_field(target, v):
    name = wire_name(v.name) + (b"\0" if v.name_end else b"")
    if len(name) > 255 or v.kind not in ("i", "f", "s"):
        raise FormatError(f"Invalid property name or type for {v.name}")
    target.write(b"!" + bytes((len(name),)) + name + v.kind.encode() + struct.pack("<i", len(v.data)))
    if v.kind != "s":
        if v.data.typecode != v.kind:
            raise FormatError(f"Wrong numeric type for {v.name}")
        target.write(little(v.data))
        return
    for i, value in enumerate(v.data):
        term = v.endings[i] if i < len(v.endings) else True
        data = value.encode("latin-1") + (b"\0" if term else b"")
        target.write(struct.pack("<i", len(data)))
        target.write(data)


def _records(data):
    cursor = 4
    size = len(data)

    def consume(length):
        nonlocal cursor
        start = cursor
        if length < 0 or length > size - start:
            raise FormatError(f"Invalid length {length} at byte {start}")
        cursor += length
        return data[start:cursor]

    def count():
        n = struct.unpack("<i", consume(4))[0]
        if n < 0 or n > (size - cursor) // 4:
            raise FormatError(f"Invalid count {n} at byte {cursor - 4}")
        return n

    while cursor < size:
        offset = cursor
        tag = consume(1)
        if tag == b"[":
            while cursor < size and data[cursor] == 91:
                cursor += 1
            depth = cursor - offset
            end = data.find(b"\0", cursor)
            if end <= cursor:
                raise FormatError(f"Missing object name or terminator at byte {offset}")
            name = data[cursor:end].decode("latin-1")
            cursor = end + 1
            yield depth, Block(name)
        elif tag == b"!":
            raw = consume(consume(1)[0])
            name = raw.removesuffix(b"\0").decode("latin-1")
            wire_name(name)
            kind = consume(1).decode("latin-1")
            n = count()
            if kind in ("i", "f"):
                vals = numbers(kind, ())
                vals.frombytes(consume(4 * n))
                if sys.byteorder != "little":
                    vals.byteswap()
                item = Field(name, kind, vals)
            elif kind == "s":
                values, endings = [], []
                for _ in range(n):
                    value = consume(struct.unpack("<i", consume(4))[0])
                    endings.append(value.endswith(b"\0"))
                    values.append(value.removesuffix(b"\0").decode("latin-1"))
                item = Field(name, kind, values, tuple(endings))
            else:
                raise FormatError(f"Unexpected type {kind!r} in {name} at byte {offset}")
            item.name_end = raw.endswith(b"\0")
            yield None, item
        else:
            raise FormatError(f"Invalid record at byte {offset}")


def _text_records(data):
    for line_no, line in enumerate(data[4:].splitlines(keepends=True), 1):
        content = line.strip()
        if not content:
            raise FormatError(f"Blank record at line {line_no}")
        if content.startswith(b"["):
            depth = len(content) - len(content.lstrip(b"["))
            if not content.endswith(b"]" * depth) or len(content) <= 2 * depth:
                raise FormatError(f"Bad object at line {line_no}")
            name = content[depth:-depth].decode("latin-1")
            yield depth, Block(name, lexical=(depth, name, line))
            continue
        try:
            parts = content.split(None, 3)
            key, kind, num = parts[:3]
            kind = kind.decode("ascii")
            n = int(num)
            body = parts[3] if len(parts) == 4 else b""
            if kind == "s":
                if not re.fullmatch(rb'(?:\s*"[^"]*")*\s*', body):
                    raise ValueError("invalid quoted string")
                vals = [v.decode("latin-1") for v in re.findall(rb'"([^"]*)"', body)]
            elif kind in ("i", "f"):
                vals = numbers(kind, map(int if kind == "i" else float, body.split()))
            else:
                raise ValueError("unknown field type")
            if n != len(vals):
                raise ValueError(f"{n} values declared, found {len(vals)}")
            item = Field(key.decode("latin-1"), kind, vals)
            item.lexical = (item.signature(), line)
            yield None, item
        except (ValueError, OverflowError) as exc:
            raise FormatError(f"Line {line_no}: {exc}") from exc


def _line(depth, item, canonical):
    name = wire_name(item.name)
    prior = None if canonical else item.lexical
    if isinstance(item, Block):
        if prior and prior[:2] == (depth, item.name):
            return prior[2]
        if b"\n" in name or b"\r" in name or name.startswith(b"["):
            raise FormatError(f"Invalid text block {item.name}")
        return b"\t" * (depth - 1) + b"[" * depth + name + b"]" * depth + b"\n"
    if prior and prior[0] == item.signature():
        return prior[1]
    if any(c in name for c in b" \t\r\n") or name.startswith(b"["):
        raise FormatError(f"Invalid text field {item.name}")
    if item.kind == "s":
        if any(any(c in s for c in '"\n\r') for s in item.data):
            raise FormatError("Quoted string requires escaping")
        values = (f'"{s}"' for s in item.data)
    elif item.kind in ("i", "f"):
        values = (str(v) if item.kind == "i" else format(v, ".9g") for v in item.data)
    else:
        raise FormatError(f"Bad field type {item.kind!r}")
    body = " ".join((item.name, item.kind, str(len(item.data)), *values))
    return b"\t" * depth + body.encode("latin-1") + b"\n"


def loads(data):
    if data[:4] not in (b"@@b@", b"@@t@"):
        raise FormatError("Expected @@b@ or @@t@ at byte 0")
    doc = Document(text=data[:4] == b"@@t@")
    stack = [doc.root]
    for depth, record in (_text_records(data) if doc.text else _records(data)):
        if depth is None:
            stack[-1].entries.append(record)
        else:
            if not 1 <= depth <= min(128, len(stack)):
                raise FormatError(f"Object {record.name!r} has invalid depth {depth}")
            stack[depth:] = [record]
            stack[-2].entries.append(record)
    if not doc.root.entries:
        raise FormatError("Document has no records")
    # A model may carry deliberately unweighted selection helpers. Remember
    # just their original slots so unrelated edits cannot invalidate them.
    for block in doc.root.walk():
        if block.name!="skin":
            continue
        fields={f.name:f for f in block.fields()}
        ix,w=fields.get("ix"),fields.get("w")
        if ix and w and ix.kind=="i" and w.kind=="f" and len(ix.data)==len(w.data):
            block.original_unweighted=frozenset(
                (a//4,tuple(ix.data[a:a+4])) for a in range(0,len(w.data),4)
                if not any(w.data[a:a+4]))
    doc.source_digest = hashlib.sha256(data).digest()
    return doc


def read(path):
    return loads(Path(path).read_bytes())
