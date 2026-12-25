"""Read local assets and DLC archives in memory. Never package them."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hoi4_blender_tools import api, wire


def inputs(root):
    for p in sorted(root.rglob("*")):
        if p.suffix.lower() in {".mesh",".anim"} and p.is_file():
            yield p.relative_to(root).as_posix(),p.read_bytes()
    for path in sorted((root/"dlc").rglob("*.zip")):
        with zipfile.ZipFile(path) as archive:
            for info in archive.infolist():
                if info.filename.lower().endswith((".anim",".mesh")):
                    yield path.name+"!"+info.filename,archive.read(info)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("root",type=Path)
    args=parser.parse_args()
    outcomes=Counter()
    problems=[]
    for name,payload in inputs(args.root):
        try:
            doc=wire.loads(payload)
            encoded,result=api.prepare(doc)
            if encoded!=payload:
                problems.append(dict(file=name,issues=result["issues"],error="Unequal or unwritable"))
                continue
            if doc.text:
                canonical=wire.loads(doc.dumps(canonical=True))
                def tree(d):
                    return [(i,n.signature() if isinstance(n,wire.Field) else n.name) for i,n in d.records()]
                if tree(canonical)!=tree(doc):
                    problems.append(dict(file=name,error="Text field changed"))
                    continue
            outcomes[result["type"]]+=1
            if result["issues"]:
                outcomes["with_warnings"]+=1
        except (ValueError,OSError) as exc:
            problems.append(dict(file=name,error=str(exc)))
    print(json.dumps(dict(results=outcomes,rejected=problems),indent=2))
    return int(bool(problems) or not outcomes)


if __name__=="__main__":
    sys.exit(main())
