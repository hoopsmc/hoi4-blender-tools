"""Compatibility with ordered, list-valued worker trees. Imports without Blender."""
from dataclasses import dataclass, field
from copy import deepcopy
from pathlib import Path
from . import wire, api


@dataclass
class PdxNode:
    name: str
    depth: int
    properties: dict = field(default_factory=dict)
    children: list = field(default_factory=list)
    _origin: object = field(default=None,repr=False,compare=False)
    _text: bool = field(default=False,repr=False,compare=False)
    _digest: bytes | None = field(default=None,repr=False,compare=False)

    def child(self,name):
        return next((v for v in self.children if v.name==name),None)

    def walk(self):
        yield self
        for child in self.children:
            yield from child.walk()


def parse(data):
    doc = wire.loads(data)
    def visit(block,depth):
        fields = {v.name:list(v.data) for v in block.fields()}
        if len(fields)!=len(block.fields()):
            raise wire.FormatError(f"{block.name}: repeated properties require the ordered wire API")
        return PdxNode(block.name if depth else "File",depth,fields,
                       [visit(v,depth+1) for v in block.blocks()],block,doc.text,doc.source_digest)
    return visit(doc.root,0)


def read(path):
    return parse(Path(path).read_bytes())


def document(root,kinds=None):
    kinds = kinds or {}
    def convert(node,depth):
        original = getattr(node,"_origin",None)
        target = wire.Block(node.name if depth else "/")
        if original is not None:
            target.lexical = original.lexical
            target.original_unweighted = original.original_unweighted
        for key,vals in node.properties.items():
            src = original.one(key,wire.Field,False) if original else None
            kind = kinds.get(key) or (src.kind if src else None)
            if not kind:
                if not len(vals):
                    raise wire.FormatError(f"{node.name}/{key}: an empty new field needs an explicit type")
                if all(isinstance(v,str) for v in vals):
                    kind = "s"
                elif all(isinstance(v,int) and not isinstance(v,bool) for v in vals):
                    kind = "i"
                else:
                    kind = "f"
            if src and kind == src.kind and list(src.data)==list(vals):
                if kind != "f" or wire.little(wire.numbers("f",vals)) == wire.little(src.data):
                    target.entries.append(deepcopy(src))
                    continue
            target.put(key,kind,vals)
        target.entries.extend(convert(child,depth+1) for child in node.children)
        return target
    return wire.Document(convert(root,0),getattr(root,"_text",False),getattr(root,"_digest",None))


def dump(root,kinds=None):
    return document(root,kinds).dumps()


def write(path,root,kinds=None):
    result = api.save(path,document(root,kinds),roots=[Path(path).parent])
    if not result["ok"]:
        raise wire.FormatError(str(result["issues"]))
    return result
