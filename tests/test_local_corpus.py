"""Local read-only compatibility trial. No third-party data belongs in CI."""
import argparse
from collections import Counter
import json
from pathlib import Path
from scripts.local_corpus import verify
from scripts.pair_corpus import verify_pairs


def check(game, fixtures):
    baseline=verify(game)
    total=Counter()
    warnings=Counter()
    failures=[]
    for folder in fixtures:
        trial=verify(folder,fixtures=True)
        if not trial["results"]:
            raise ValueError(f"No fixture files under {folder.name}")
        total.update(trial["results"])
        warnings.update(trial["warnings"])
        failures.extend(trial["failures"])
    return {"installed_game":baseline,"worker":{"results":total,"warnings":warnings,"failures":failures},
            "linked_animations":verify_pairs(game)}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("game",type=Path)
    parser.add_argument("fixtures",type=Path,nargs="+")
    parser.add_argument("--compare",type=Path,help="Compare with a recorded run from the same game build")
    args=parser.parse_args()
    report=check(args.game,args.fixtures)
    print(json.dumps(report,indent=2,sort_keys=True))
    if args.compare and report!=json.loads(args.compare.read_text(encoding="utf-8")):
        raise SystemExit("Local corpus results differ from the selected baseline")
    return int(not report["linked_animations"]["ok"] or
               any(not report[k]["results"] or report[k]["failures"] for k in ("installed_game","worker")))


if __name__=="__main__":
    raise SystemExit(main())
