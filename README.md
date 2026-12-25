# HOI4 Blender Tools

Open Hearts of Iron IV models and animations in Blender, edit them and export a copy for your mod. Check a mesh and its animation together before starting the game.

![Blue and gold Scout aircraft rendered in Blender after reimport](docs/scout.png)

Blender rendered the [Scout](#try-an-original-model) after reopening its exported mesh.

## Install

Download the add-on ZIP from the [latest release](https://github.com/hoopsmc/hoi4-blender-tools/releases/latest). In Blender 5.1 or 5.2, open **Edit → Preferences → Get Extensions**, open the menu at the top right and choose **Install from Disk**. Select the ZIP without unpacking it.

## Edit a unit

1. Choose **File → Import → Hearts of Iron IV (.mesh)**. If the game assigns textures separately, select the matching `.gfx` file in the import options.
2. Select the armature before importing an `.anim`. For a mounted unit, give the horse and rider their own actions. The importer keeps the scene frame rate and places keys at the times specified by each clip.
3. In the 3D Viewport press **N** and open **HOI4**. **Map Distance** shows the unit at an approximate on-map size. The preview uses Blender lighting.
4. Select the complete model, including its collision shapes and locator empties. Choose **Check for HOI4**. Fix any errors and review texture warnings.
5. Export a copy from the panel or **File → Export**. Imported clips keep their frame rate. New clips use the action range and default to 30 fps.

Version 0.1.0 lets you rename existing parts and locators, but cannot add new ones to an imported model.

To keep the original beside a duplicate, select only the complete copy for export. **Check for HOI4** shows which Blender suffixes it will ignore. Names already ending in digits such as `vent.014` keep their original spelling. If a new numeric ending is ambiguous, give the object a distinct name such as `left_vent`.

For a new model, select a mesh in Object Mode. Use **Set HOI4 Material** on each used material slot. Choose the shader and enter DDS filenames relative to the model folder. Apply scale before binding. For a skinned model, add an Armature modifier and vertex groups matching the bone names.

## Try an original model

From a source checkout, run Blender with the following command. The [example](examples/build_scout.py) creates a new folder containing an aircraft mesh and its textures. Open `scout/scout.mesh` from the import menu. The aircraft has 17,536 triangles and 15 material groups. Exporting it again without edits produced an identical file in Blender 5.2.2.

```sh
blender --background --factory-startup --offline-mode --python-exit-code 1 --python examples/build_scout.py -- scout
```

## Check files from a terminal

In a source checkout with Python 3.11 or newer, run the following commands. These checks work without Blender.

```sh
python -m hoi4_blender_tools.cli check unit.mesh --gfx unit.gfx
python -m hoi4_blender_tools.cli check unit_move.anim --rig unit.mesh --fps 30
python -m hoi4_blender_tools.cli roundtrip unit.mesh --out unit_copy.mesh
```

Each command prints JSON and returns exit code 1 on a blocking error. Omit `--fps` to accept the rate in the file. The command-line writer requires a separate destination.

Read the [Python examples](docs/python.md), [format notes](docs/format.md) and [local compatibility results](tests/README.md).

## Development

```sh
python -B -m tests.test_core
python -B -m unittest discover -s tests
python -B scripts/package.py
```

The package and its SHA-256 checksum are written to `dist/`. The add-on works offline and is distributed under [GPL-3.0-or-later](LICENSE).

This independent tool is unaffiliated with Paradox Interactive. Hearts of Iron IV belongs to its respective rightsholders.
