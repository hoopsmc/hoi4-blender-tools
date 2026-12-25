"""Read HOI4 meshsettings with explicit file, shape and material scoping."""
import re
from pathlib import Path
from .wire import FormatError

_TOKENS = re.compile(r'#[^\r\n]*|"[^"]*"|[{}=]|[^\s{}="#]+')
_KEYS = dict(texture_diffuse="diff", texture_normal="n", texture_specular="spec",shader="shader")


class Overrides(dict):
    def __init__(self):
        super().__init__()
        self.issues=[]


def _entries(source, *, issues=None, filename=".gfx"):
    stack = [[]]
    tokens = (m[0] for m in _TOKENS.finditer(source) if not m[0].startswith("#"))
    for key in tokens:
        if key == "}":
            if len(stack) < 2:
                raise FormatError("Unmatched brace in .gfx")
            stack.pop()
            continue
        if key in ("{", "=") or next(tokens,None) != "=":
            raise FormatError(f"Expected assignment for .gfx property {key!r}")
        val = next(tokens,None)
        if val is None or val in ("}", "="):
            raise FormatError("Missing .gfx property value")
        if val == "{":
            sub = []
            stack[-1].append((key.lower(),sub))
            stack.append(sub)
        else:
            stack[-1].append((key.lower(),val.strip('"')))
    if (len(stack)==2 and stack[0][-1][0]=="objecttypes" and issues is not None
            and any(k=="pdxmesh" and isinstance(v,list) for k,v in stack[-1])):
        issues.append(dict(severity="warning",code="GFX_EOF",where=filename,
                           message="Unclosed objectTypes container. Using complete mesh definitions only"))
    elif len(stack) != 1:
        raise FormatError("Incomplete .gfx block")
    return stack[0]


def overrides_for(mesh, gfx_files):
    mesh = Path(mesh).resolve().as_posix().casefold()
    found = Overrides()
    for path in gfx_files:
        raw = Path(path).read_bytes()
        try:
            source = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            source = raw.decode("latin-1")
        for group, children in _entries(source,issues=found.issues,filename=Path(path).name):
            if group != "objecttypes" or not isinstance(children,list):
                continue
            for kind, body in children:
                if kind != "pdxmesh" or not isinstance(body,list):
                    continue
                filename = next((v for k,v in body if k=="file" and isinstance(v,str)), "")
                filename = filename.replace("\\","/").lstrip("/").casefold()
                if not filename or not mesh.endswith("/"+filename):
                    continue
                for field, info in body:
                    if field != "meshsettings" or not isinstance(info,list):
                        continue
                    data = {k:v for k,v in info if isinstance(v,str)}
                    if "name" not in data:
                        raise FormatError("Mesh override has no shape name")
                    key = (data["name"],int(data.get("index","0")))
                    settings = {v:data[k] for k,v in _KEYS.items() if k in data}
                    if key in found and found[key] != settings:
                        raise FormatError(f"Multiple .gfx variations for {key}, select one variant")
                    found[key] = settings
    return found
