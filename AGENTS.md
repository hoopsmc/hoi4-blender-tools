# Instructions for coding agents

HOI4 Blender Tools is a Blender add-on that opens, edits, checks, previews and exports the models (`.mesh`) and animations (`.anim`) of Hearts of Iron IV, with a Python interface and a command line.

| Part | Files in `hoi4_blender_tools/` |
|---|---|
| File format, without Blender | `wire.py`, `mesh.py`, `motion.py`, `rig.py`, `gfx.py` |
| Blender side | `blender_io.py`, `blender_export.py`, `ui.py`, `worker.py` |
| For scripts and agents | `api.py`, `cli.py` |

- Read `docs/format.md` before you change how a file is read or written, `docs/python.md` before you change `api.py` or `cli.py`. A change of either changes its page and `CHANGELOG.md`.
- An export keeps the original stream assignments, skeleton hierarchy, rest pose and full locator list. What would be lost is refused with a message, never dropped in silence.
- Only `blender_io.py`, `blender_export.py` and `ui.py` import `bpy`, so the tests run without Blender.
- Never commit game files, or models and textures from other people's mods. `.mesh`, `.anim`, `.dds` and `.blend` are ignored on purpose.

```
python -B -m tests.test_core
python -B -m unittest discover -s tests
python -B scripts/package.py            # the add-on as a zip in dist/
```
`scripts/blender_smoke.py` runs inside Blender. Run it for a change on the Blender side, and look at the imported model: a passed test does not show a wrong rotation or a missing texture.

One change for each pull request, with its documentation. A tag `v<version>` that matches `hoi4_blender_tools/blender_manifest.toml` makes a draft release.

## Run and project state

- Run `python -m hoi4_blender_tools.cli check unit.mesh --gfx unit.gfx` with your own mesh and matching graphics definition.
- Read `CHANGELOG.md` for shipped behavior and GitHub issues and pull requests for planned changes. The CLI and Blender smoke script are the local helpers. There are no bundled agent skills.
