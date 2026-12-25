# Python examples

## Inspect a clip and its mesh

Run from the root of a source checkout. These modules use the Python standard library.

```python
import json
from hoi4_blender_tools import api, wire
from hoi4_blender_tools.motion import Clip

model = wire.read("unit.mesh")
motion = wire.read("unit_move.anim")
print(json.dumps(api.check_pair(model, motion, expected_fps=30)))
clip = Clip(motion)
print(clip.fps, clip.count, clip.names)
print(clip.pose(0)[0])
```

A pose is a list of local translation, XYZW rotation and scale triples in track order. Use `api.check(model)` for geometry, weights and materials. Supply `roots=[folder]` to check texture files on disk. A pair check compares the track list with the skeletons in the model.

## Change a texture

A shape can have several mesh streams. This example changes the diffuse texture on the first stream of the first shape. Files with repeated object names keep their original order.

```python
from pathlib import Path
from hoi4_blender_tools import api, wire

model = wire.read("unit.mesh")
shape = model.root.one("object").blocks()[0]
part = shape.blocks("mesh")[0]
part.one("material").put("diff", "s", ["winter.dds"])
result = api.save(Path("winter.mesh"), model, roots=[Path.cwd()])
if not result["ok"]:
    raise ValueError(result["issues"])
print(result["sha256"], result["issues"])
```

For tools that already use list-valued properties and ordered children, import `from hoi4_blender_tools import worker`. Use `worker.read(path)` or `worker.parse(data)`, then `worker.write(path, root)` to check and save. `worker.dump(root)` serializes to memory. Use the ordered wire API when a block has repeated property keys.

## Run inside Blender

Put the checkout on the script's Python path, start with an empty scene and run the script with Blender's `--background --factory-startup --offline-mode --python-exit-code 1 --python` options. Blender includes NumPy. The code below imports one rigged unit, checks the selected model and exports the active action.

```python
import json
import bpy
from hoi4_blender_tools import blender_export as io

bpy.ops.object.select_all(action="DESELECT")
unit = io.import_meshfile("unit.mesh", gfx_files=["unit.gfx"])
rig = unit["armatures"][0]
for item in unit["objects"] + unit["armatures"] + unit["locators"]:
    item.select_set(True)
bpy.context.view_layer.objects.active = rig
io.import_animfile("unit_move.anim", target=rig)
result = io.check_scene(target=rig)
print(json.dumps(result))
if result["ok"]:
    io.export_meshfile("unit_copy.mesh")
    io.export_animfile("unit_move_copy.anim", target=rig)
```

Omit `gfx_files` for models with embedded material filenames. Graphics definitions supply preview overrides. They remain separate from the mesh. Use the explicit `target` argument when two armatures share bone names.

## Editing limits

- Each material stream supports up to 65,535 vertices and four positive bone weights per vertex. A sharp normal, a different UV or a different tangent can split a vertex. The exporter keeps coincident source vertices distinct.
- For imported meshes, preserve the original stream assignments, skeleton hierarchy, rest pose and full locator list. A selection that would omit an original stream or locator is refused.
- Known root aliases are reported. Repeated track names require the matching skeleton order. A conflicting child name blocks animation import.
- Apply visible geometry modifiers and bake shape keys before export. A transform with shear cannot be stored as translation, rotation and scale.
- New animations require uniform scale. An imported three-component scale track retains its width. The Blender adapter limits expansion to 4,096 joints and 500,000 joint poses per clip.
