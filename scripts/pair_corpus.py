"""Check linked mesh and animation files from a local installation without extracting DLC."""
import argparse
from collections import Counter, defaultdict
from functools import lru_cache
import json
from pathlib import Path, PurePosixPath
import posixpath
import sys
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hoi4_blender_tools import api, wire
from hoi4_blender_tools.gfx import _TOKENS

# Shipped links with renamed child tracks. A root alias must not make these pass.
_NEGATIVES = {
    ("bomber_1_CAS.mesh", "bomber_1_CAS_success.anim"): ("fighter", "fighter_1"),
    ("test_object_compass.mesh", "test_object_idle.anim"): ("joint1", "joint2"),
}


def _links(text):
    """Keep nested assignments scoped, allowing unrelated vectors and flag lists."""
    stack = [("", {})]
    key = previous = ""
    for match in _TOKENS.finditer(text):
        token = match[0]
        if token.startswith("#"):
            continue
        if token == "{":
            stack.append((key if previous == "=" else "", {}))
        elif token == "}" and len(stack) > 1:
            kind, body = stack.pop()
            if kind == "animation" and stack[-1][0] == "pdxmesh" and "type" in body:
                stack[-1][1].setdefault("clips", []).append(body["type"])
            elif kind in ("animation", "pdxmesh") and "file" in body:
                yield kind, body
        elif previous == "=" and key in ("name", "file", "type"):
            stack[-1][1][key] = token.strip('"')
        key, previous = previous.casefold(), token


def _files(root):
    """Mount loose and archived gfx trees under the same game-relative names."""
    mounts = [root]
    for folder in ("integrated_dlc", "dlc"):
        mounts.extend(sorted((root / folder).glob("*/")))
    extensions = (".gfx", ".asset", ".mesh", ".anim")
    for folder in mounts:
        for path in sorted((folder / "gfx").rglob("*")):
            if path.suffix.casefold() in extensions and path.is_file():
                yield path.relative_to(folder).as_posix(), (path, None)
    for path in sorted((root / "dlc").rglob("*.zip")):
        with zipfile.ZipFile(path) as archive:
            for name in archive.namelist():
                if name.casefold().startswith("gfx/") and name.casefold().endswith(extensions):
                    yield name, (path, name)


def _read(source):
    path, member = source
    if member is None:
        return path.read_bytes()
    with zipfile.ZipFile(path) as archive:
        return archive.read(member)


def verify_pairs(root):
    """Count unique virtual file pairs, not repeated references to the same clip."""
    assets = {}
    definitions = []
    shadows = 0
    for name, source in _files(Path(root)):
        key = name.casefold()
        if key.endswith((".mesh", ".anim")):
            shadows += key in assets
            assets[key] = (name, source)
        else:
            definitions.append((name, source))

    animations = defaultdict(set)
    references = []
    for name, source in definitions:
        raw = _read(source)
        if b".anim" not in raw.lower() and b".mesh" not in raw.lower():
            continue
        for kind, body in _links(raw.decode("utf-8-sig", "replace")):
            path = body["file"].replace("\\", "/").lstrip("/").casefold()
            key = posixpath.normpath(path)
            if key not in assets:
                key = posixpath.normpath(posixpath.join(posixpath.dirname(name.casefold()), path))
            if kind == "animation" and "name" in body:
                animations[body["name"]].add(key)
            elif kind == "pdxmesh":
                references.extend((key, clip) for clip in body.get("clips", ()))

    pairs = defaultdict(set)
    unresolved = Counter()
    for mesh, clip in references:
        if mesh not in assets:
            unresolved["missing_mesh"] += 1
        elif clip not in animations:
            unresolved["missing_definition"] += 1
        elif len(animations[clip]) != 1:
            unresolved["ambiguous_definition"] += 1
        else:
            animation = next(iter(animations[clip]))
            if animation in assets:
                pairs[mesh].add(animation)
            else:
                unresolved["missing_animation"] += 1

    @lru_cache(maxsize=96)
    def load_clip(key):
        return wire.loads(_read(assets[key][1]))

    def basename(key):
        return PurePosixPath(assets[key][0]).name

    failures = []
    rejected = []
    aliases = Counter()
    warnings = Counter()
    clips = set()
    for mesh, linked in sorted(pairs.items()):
        clips.update(linked)
        try:
            document = wire.loads(_read(assets[mesh][1]))
        except (OSError, ValueError, zipfile.BadZipFile):
            document = None
        for animation in sorted(linked):
            names = (basename(mesh), basename(animation))
            try:
                if document is None:
                    raise ValueError("Invalid mesh")
                report = api.check_pair(document, load_clip(animation))
                errors = [i for i in report["issues"] if i["severity"] == "error"]
                codes = {i["code"] for i in errors}
                warnings.update({i["code"] for i in report["issues"] if i["severity"] == "warning"})
                if any(i["code"] == "ROOT_ALIAS" for i in report["issues"]):
                    aliases[mesh] += 1
                if names in _NEGATIVES and not report["ok"] and len(errors) == 1 and codes == {"BONE_SET"}:
                    old, new = _NEGATIVES[names]
                    if errors[0].get("missing") == [old] and errors[0].get("added") == [new]:
                        rejected.append(dict(mesh=names[0], animation=names[1], code="BONE_SET"))
                        continue
                if report["ok"]:
                    continue
            except (OSError, ValueError, zipfile.BadZipFile):
                codes = {"FORMAT"}
            failures.append(dict(mesh=basename(mesh), animation=basename(animation), codes=sorted(codes)))
    load_clip.cache_clear()
    total = sum(map(len, pairs.values()))
    return dict(ok=bool(total) and not failures and not unresolved, bindings=len(references),
                pairs=total, passed=total - len(failures) - len(rejected), meshes=len(pairs), animations=len(clips),
                root_aliases=sum(aliases.values()), alias_meshes=len(aliases), warnings=dict(warnings),
                shadowed_paths=shadows, unresolved=dict(unresolved), invalid_pairs_rejected=rejected, failures=failures)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="Game or mod directory containing gfx")
    result = verify_pairs(parser.parse_args().root)
    print(json.dumps(result, indent=2))
    sys.exit(0 if result["ok"] else 1)
