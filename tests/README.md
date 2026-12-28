# Local compatibility trial

The [recorded result](local_corpus_result.json) covers the local game installation, including DLC archive members, and five separate directories of privately authored units. The installation supplied 1,083 readable meshes and 1,208 animations. All 2,291 matched the original bytes after parsing, validation, serialization and readback. The seven text files also matched by ordered field name, type and value after canonical reformatting.

One additional input, `CHI_sword_sabre_X.mesh`, declared 538,976,258 elements at byte 15 in a file of 25,163 bytes. The reader refused it. The test only expects that error for the exact recorded digest. A different file with the same name receives the usual checks.

The worker trial also exercises ordered list-valued trees and texture overrides on 10 meshes and 31 animations. Counts depend on the installed content. These are codec and preflight measurements. They do not measure Blender display or game playback.

The link survey found 12,744 bindings and 9,758 distinct mesh and animation pairs. It resolved all paths and accepted 9,756 pairs, including 838 with a warning for a known root alias. Two shipped links disagree on a child name. The test expects a `BONE_SET` error only for the precise differences in `bomber_1_CAS_success.anim` and `test_object_idle.anim`. A renamed child must never be treated as a root alias.

From the repository root, supply one game folder and one or more local fixture folders. Keep all assets outside the checkout.

```sh
python -B -m tests.test_local_corpus GAME_FOLDER FIXTURES_A FIXTURES_B
```

Add `--compare tests/local_corpus_result.json` only with the same input set. For game files alone use `python -B scripts/local_corpus.py GAME_FOLDER --pairs`. To repeat the Blender test on an empty scene, run `blender --background --factory-startup --offline-mode --python-exit-code 1 --python scripts/blender_smoke.py`. The smoke test creates its own model, material, armature, locator and action.

## Installed extension

Blender 5.1.2 and 5.2.2 LTS each installed the same ZIP in a separate local profile. Both passed the smoke test through the installed extension. The same test also passed with the published 0.1.0 ZIP in Blender 5.3.1 on Windows x64 and macOS Apple Silicon. The test exported a new skinned plane with a bone-parented locator, imported an animated mesh, changed tangent handedness, a texture, a vertex and an animation key, then saved and reopened the Blender session. A renamed bone blocked export and left the previous file intact.

The name tests reserve object names before importing a two-material shape. They check that Blender's automatic suffixes stay out of an untouched file, that explicit renames and position changes survive, and that conflicting names or extra objects block export without changing the last good file.

The copy tests duplicate a complete selection twice, save and reopen the Blender file, edit one locator and duplicate the renamed copy. They compare the exported bytes for single-material and two-material shapes, including original names ending in `.007` and `.014`. An ambiguous new suffix must produce the same diagnostic in the check and in the exporter.

To check an installed copy, set `BLENDER_USER_EXTENSIONS` to an isolated extension directory before launching Blender. Install the ZIP into its `user_default` repository and append `-- --installed` to the smoke command. That mode verifies the module path before testing.

## Blender scenes

A separate Blender 5.2.2 trial covered 27 meshes, 44 material streams and 27 clips. Across 384,552 sampled vertex positions, the largest difference on any axis was below 0.000027 model units. Seven meshes with unweighted helper vertices remained exportable after adding a UV seam before those vertices.
