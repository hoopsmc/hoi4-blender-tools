"""Read local assets and DLC archives in memory. Never package them."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hoi4_blender_tools import api, wire


def verify(root, *, fixtures=False):
    results=Counter()
    errors=[]
    warnings=Counter()
    negative=[]
    for name,payload in inputs(root):
        digest=hashlib.sha256(payload).hexdigest()
        try:
            doc=wire.loads(payload)
            path=root/name
            policy={}
            if fixtures:
                from hoi4_blender_tools import worker, gfx
                if worker.dump(worker.parse(payload))!=payload:
                    raise ValueError("Worker tree mismatch")
                if name.endswith(".mesh"):
                    folder=next((p for p in path.parents if p.name.lower()=="gfx"),None)
                    policy["roots"]=[path.parent]
                    if folder:
                        policy["overrides"]=gfx.overrides_for(path,folder.rglob("*.gfx"))
            encoded,report=api.prepare(doc,**policy)
            if encoded!=payload:
                raise ValueError(f"Unequal or unwritable: {report['issues'][:3]}")
            if doc.text:
                canonical=wire.loads(doc.dumps(canonical=True))
                def tree(d):
                    return [(i,n.signature() if isinstance(n,wire.Field) else n.name) for i,n in d.records()]
                if tree(canonical)!=tree(doc):
                    raise ValueError("Text field changed")
            results["text" if doc.text else "binary"]+=1
            results[report["type"]]+=1
            results["bytes"]+=len(payload)
            results["streams"]+=report.get("streams",0)
            warnings.update(i["code"] for i in report["issues"])
        except (ValueError,OSError) as exc:
            if (not fixtures and digest=="1acd2ebce2adba78e3c5a3d2e6958df04ba3c443370b0f3f5b2eb3652ccab8bb"
                    and isinstance(exc,wire.FormatError) and str(exc)=="Invalid count 538976258 at byte 15"
                    and len(payload)==25163 and b"\0" not in payload):
                negative.append(dict(file=Path(name).name,error=str(exc),sha256=digest))
            else:
                errors.append(dict(file=Path(name).name,error=str(exc)))
        else:
            if digest=="1acd2ebce2adba78e3c5a3d2e6958df04ba3c443370b0f3f5b2eb3652ccab8bb":
                errors.append(dict(file=Path(name).name,error="Accepted malformed input"))
    return dict(results=results,warnings=warnings,invalid_inputs_rejected=negative,failures=errors)


def inputs(root):
    for p in sorted(root.rglob("*")):
        if p.suffix.lower() in {".mesh",".anim"} and p.is_file():
            yield p.relative_to(root).as_posix(),p.read_bytes()
    for path in sorted((root/"dlc").rglob("*.zip")):
        with zipfile.ZipFile(path) as archive:
            for info in archive.infolist():
                if info.filename.lower().endswith((".anim",".mesh")):
                    yield path.relative_to(root).as_posix()+"!"+info.filename,archive.read(info)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("root",type=Path)
    parser.add_argument("--fixtures",action="store_true",help="Also test the worker adapter and resolve .gfx texture references")
    parser.add_argument("--pairs",action="store_true",help="Check mesh and clip links declared in .gfx and .asset files")
    args=parser.parse_args()
    report=verify(args.root,fixtures=args.fixtures)
    if args.pairs:
        from scripts.pair_corpus import verify_pairs
        report["linked_animations"]=verify_pairs(args.root)
    print(json.dumps(report,indent=2))
    return int(bool(report["failures"]) or not report["results"]
               or (args.pairs and not report["linked_animations"]["ok"]))


if __name__=="__main__":
    sys.exit(main())
