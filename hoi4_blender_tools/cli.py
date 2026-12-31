"""Run with python -m hoi4_blender_tools.cli check FILE [--gfx FILE].

contact CLIP --rig BODY.mesh [--held BONE=FILE.mesh] [--planted BONE] needs numpy and prints one line per object.
"""
import argparse
import json
from pathlib import Path
import sys
import math
from . import api, wire
from .gfx import overrides_for


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def _contact(args):
    if not args.rig:
        raise ValueError("contact needs --rig with the body mesh")
    if not math.isfinite(args.floor+args.tolerance+args.slip):
        raise ValueError("Floor, tolerance and slip must be finite")
    try:
        from . import contacts
    except ImportError as exc:
        raise ValueError(f"contact needs numpy: {exc}") from exc
    held=[]
    for entry in args.held:
        bone,mark,path=entry.partition("=")
        if not bone or not mark or not path:
            raise ValueError("Write --held as BONE=FILE.mesh")
        held.append((bone,wire.read(Path(path)),Path(path).stem))
    result=contacts.check(wire.read(args.rig),wire.read(args.file),held=held,planted=args.planted,
                          floor=args.floor,tolerance=args.tolerance,slip=args.slip,steps=args.steps)
    if args.json:
        print(json.dumps(result,ensure_ascii=True,allow_nan=False))
    else:
        print("\n".join(contacts.lines(result,args.file.stem)))
    return 0 if result["ok"] else 1


def main(argv=None):
    parser = _Parser(prog="hoi4-blender-tools")
    parser.add_argument("command",choices=["check","roundtrip","contact"])
    parser.add_argument("file",type=Path)
    parser.add_argument("--out",type=Path)
    parser.add_argument("--gfx",action="append",default=[],type=Path)
    parser.add_argument("--texture-root",action="append",default=[],type=Path)
    parser.add_argument("--fps",type=float)
    parser.add_argument("--rig",type=Path)
    parser.add_argument("--held",action="append",default=[],metavar="BONE=MESH")
    parser.add_argument("--planted",action="append",default=[],metavar="BONE")
    parser.add_argument("--floor",type=float,default=0.0)
    parser.add_argument("--tolerance",type=float,default=0.001)
    parser.add_argument("--slip",type=float,default=0.0001)
    parser.add_argument("--steps",type=int,default=8)
    parser.add_argument("--json",action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.command=="contact":
            return _contact(args)
        if (args.command=="check" and args.out) or (args.command=="roundtrip" and not args.out):
            raise ValueError("Supply --out only for roundtrip")
        if args.fps is not None and (not math.isfinite(args.fps) or args.fps<=0):
            raise ValueError("Rate must be finite and positive")
        doc = wire.read(args.file)
        policy = dict(expected_fps=args.fps,roots=[args.file.parent,*args.texture_root],
                      overrides=overrides_for(args.file,args.gfx))
        if args.rig:
            reference = wire.read(args.rig)
            rig = api.check(reference)
            if rig.get("type")!="mesh" or not rig["ok"]:
                raise ValueError("Invalid reference rig")
            policy["rig"] = reference
        if args.command=="roundtrip":
            if args.file.resolve()==args.out.resolve():
                raise ValueError("Choose a separate output file")
            result = api.save(args.out,doc,**policy)
        else:
            result = api.check(doc,**policy)
    except (ValueError,OSError,OverflowError) as exc:
        result = dict(ok=False,issues=[dict(severity="error",code="INPUT",where="file",message=str(exc))])
    print(json.dumps(result,ensure_ascii=True,allow_nan=False))
    return 0 if result["ok"] else 1


if __name__=="__main__":
    sys.exit(main())
