"""Run with python -m hoi4_blender_tools.cli check FILE [--gfx FILE]."""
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


def main(argv=None):
    parser = _Parser(prog="hoi4-blender-tools")
    parser.add_argument("command",choices=["check","roundtrip"])
    parser.add_argument("file",type=Path)
    parser.add_argument("--out",type=Path)
    parser.add_argument("--gfx",action="append",default=[],type=Path)
    parser.add_argument("--texture-root",action="append",default=[],type=Path)
    parser.add_argument("--fps",type=float)
    parser.add_argument("--rig",type=Path)
    try:
        args = parser.parse_args(argv)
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
