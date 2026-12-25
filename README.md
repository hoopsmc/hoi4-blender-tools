# HOI4 Blender Tools

Edit Hearts of Iron IV models and animations in Blender. Inspect files from Python or a terminal. The tools work offline.

## Blender

Choose **Edit > Preferences > Get Extensions > Install from Disk** and select the release ZIP. The add-on targets Blender 5.1 and 5.2.

1. Choose **File > Import > Hearts of Iron IV (.mesh)**.
2. Select the armature before importing an animation. If the scene has a horse and rider, choose the rig that owns the clip.
3. In the 3D Viewport press **N** and open **HOI4**. Use **Check for HOI4** to review the selection and **Map Distance** for an approximate view at game scale.
4. Select the complete model, including its locators. Export a copy from the File menu. New animation bakes use the action range and default to 30 fps. Imported clips keep their source rate unless you choose another.

The map preview uses Blender materials. Check final lighting, effects and animation playback in the game. A warning about an unresolved texture can mean the game supplies the map through a separate graphics definition.

## Terminal

From a source checkout, use Python 3.11 or newer. No Blender installation is needed for these commands.

```sh
python -m hoi4_blender_tools.cli check unit.mesh --gfx unit.gfx
python -m hoi4_blender_tools.cli check unit_move.anim --rig unit.mesh --fps 30
python -m hoi4_blender_tools.cli roundtrip unit.mesh --out unit_copy.mesh
```

Each command prints JSON. A blocking problem returns exit code 1. Omit the expected rate when inspecting clips that use their own timing. Only pass trusted local model and graphics files.

## Python

```python
from hoi4_blender_tools import api, wire
from hoi4_blender_tools.motion import Clip

doc = wire.read("unit_move.anim")
clip = Clip(doc)
print(clip.fps, clip.count, clip.names)
print(api.check(doc))
```

The ordered data model preserves repeated object names, explicit field types, original string endings and unknown properties. Inspect warnings before editing. A malformed length or missing sample stops conversion.

## Development

```sh
python -B -m tests.test_core
python -B scripts/package.py
```

The tests construct small original shapes and animations. Keep game files and private models outside the source tree. Read [format and provenance](docs/format.md) for details.

This independent tool is unaffiliated with Paradox Interactive. Hearts of Iron IV belongs to its respective rightsholders.
