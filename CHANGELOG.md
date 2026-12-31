# Changes

## Unreleased

- New `contact` command: finds a held mesh below the floor and a planted foot that slips, between the keys of a clip as well as on them.

## 0.1.1

- Open meshes that have no stored bounding box. The importer calculates the bounds from the vertices and leaves the source file untouched.

## 0.1.0

Install `hoi4_blender_tools-0.1.0.zip` in Blender 5.1 or 5.2. Open **Edit → Preferences → Get Extensions**, choose **Install from Disk** from the menu and select the ZIP. In the 3D Viewport, press **N** and open the **HOI4** tab.

- Import and export Hearts of Iron IV meshes, materials, UV layers, skin weights, bones, collision shapes and locators.
- Rename imported parts and locators in Blender and export their new names and positions.
- Duplicate a complete model without adding Blender's numeric suffixes to its shape and locator names.
- Edit animation tracks on a chosen armature and preserve the original frame rate independently of the scene.
- Set material filenames from the HOI4 panel and load texture overrides from a graphics definition.
- Check the selection for missing bones, invalid weights, loose vertices, unapplied scale and unresolved textures.
- Preview a unit at map distance, or inspect a file from Python or the JSON command line.

Tested with the installed extension in Blender 5.1.2 and 5.2.2 LTS. The file reader and writer reproduced 1,083 game meshes and 1,208 animations byte for byte. Map Distance uses Blender lighting, so check the final appearance in the game.
