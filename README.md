<p align="center">
  <img src="https://raw.githubusercontent.com/hoopsmc/hoi4-blender-tools/main/docs/images/logo.png" width="96" height="96" alt="HOI4 Blender Tools">
</p>

<h1 align="center">HOI4 Blender Tools</h1>

<p align="center">
  A Blender add-on to open, edit, check and export <em>Hearts of Iron IV</em> models and animations.
</p>

<p align="center">
  <a href="https://hoi4factory.app"><img src="https://hoi4factory.app/img/workshop/cards/website.gif" width="100%" alt="HOI4 Factory website"></a>
  <a href="https://discord.gg/rAXesGcT2t"><img src="https://hoi4factory.app/img/workshop/cards/discord.gif" width="100%" alt="HOI4 Factory Discord"></a>
  <a href="https://www.youtube.com/@ChaosRedux"><img src="https://hoi4factory.app/img/workshop/cards/youtube.gif" width="100%" alt="Chaos Redux on YouTube"></a>
</p>

<p align="center">
  <a href="https://github.com/hoopsmc/hoi4-blender-tools/releases/latest"><img alt="Release" src="https://img.shields.io/github/v/release/hoopsmc/hoi4-blender-tools?label=Release&logo=github&color=2ea44f"></a>
  <a href="LICENSE"><img alt="License" src="https://img.shields.io/github/license/hoopsmc/hoi4-blender-tools"></a>
  <a href="https://steamcommunity.com/sharedfiles/filedetails/?id=3867467431"><img alt="Steam Workshop" src="https://img.shields.io/badge/Steam-Workshop-1b2838?logo=steam&logoColor=white"></a>
  <a href="https://ko-fi.com/hoopsmccann"><img alt="Ko-fi" src="https://img.shields.io/badge/Ko--fi-Support%20the%20Project-ff5e5b?logo=kofi&logoColor=white"></a>
  <a href="https://github.com/hoopsmc/hoi4-blender-tools/issues"><img alt="Issues" src="https://img.shields.io/badge/Bugs%20%26%20Ideas-Issues-24292f?logo=github&logoColor=white"></a>
</p>

Choose **3D models** in [HOI4 Agentic Setup](https://github.com/hoopsmc/HOI4-Mod-Setup/releases/latest) to install the add-on in Blender 5.1, 5.2 or 5.3. The [Scout aircraft](#try-the-scout) shows how a mesh and its textures look in Blender. Everything else is in the [documentation](https://hoi4factory.app/wiki/tools/blender).

<p align="center">
  <img src="docs/images/banner.webp" width="100%" alt="HOI4 Blender Tools, with the Scout aircraft rendered in Blender">
</p>

<p align="center">
  <img src="docs/images/units.webp" width="100%" alt="A mounted archer shooting at the gallop, and three riflemen advancing and firing">
</p>

A mounted archer of a fantasy mod in development and rifle infantry in the look of the First World War, both drawn from their finished game files. The <a href="https://steamcommunity.com/sharedfiles/filedetails/?id=3867467431">HOI4 3D Workflow</a> shows the way from a picture to a moving unit.

## What it does

<table>
  <tr>
    <td>
      <a href="https://hoi4factory.app/blog/hoi4-blender-tools/scout-turn.mp4"><img src="docs/images/turn.webp" width="312" align="left" alt="The Scout aircraft turning, rendered in Blender from its exported game file"></a>
      <b>Import</b><br>
      Opens <code>.mesh</code> and <code>.anim</code> files with their materials, UVs, bones, weights, collision shapes and locators. The animation shows the <a href="#try-the-scout">Scout</a> after export to <code>.mesh</code> and reimport into Blender.
    </td>
  </tr>
  <tr>
    <td>
      <a href="docs/images/edit.webp"><img src="docs/images/edit.webp" width="312" align="left" alt="The Scout aircraft with every edge of its 17,536 triangles drawn"></a>
      <b>Edit</b><br>
      Change the model with Blender's own tools. Rename parts and locators, set shaders and textures from the HOI4 panel, and edit animation tracks.
    </td>
  </tr>
  <tr>
    <td>
      <a href="docs/images/check.webp"><img src="docs/images/check.webp" width="312" align="left" alt="The check command and its output for the Scout model"></a>
      <b>Check</b><br>
      Finds missing bones, invalid weights, loose vertices, unapplied scale and textures that cannot be found, before you start the game.
    </td>
  </tr>
  <tr>
    <td>
      <a href="docs/images/export.webp"><img src="docs/images/export.webp" width="312" align="left" alt="The Scout aircraft seen from behind"></a>
      <b>Export</b><br>
      Writes a copy for your mod. The Scout exported again without edits produced an identical file in Blender 5.2.2.
    </td>
  </tr>
  <tr>
    <td>
      <a href="docs/images/distance.webp"><img src="docs/images/distance.webp" width="312" align="left" alt="The Scout aircraft rendered small, as seen from far away"></a>
      <b>Preview at map distance</b><br>
      <b>Map Distance</b> shows the unit at about the size it has on the map. The preview uses Blender's lighting.
    </td>
  </tr>
  <tr>
    <td>
      <a href="docs/images/terminal.webp"><img src="docs/images/terminal.webp" width="312" align="left" alt="A round trip of the Scout mesh from the command line"></a>
      <b>Scripts and terminal</b><br>
      The same checks and round trips run from <a href="docs/python.md">Python</a> or the command line, without Blender. Each command prints JSON.
    </td>
  </tr>
</table>

## From a picture to a model

The add-on edits and checks models. To make a new one from a picture, the 3D workflow in [HOI4 Agentic Setup](https://github.com/hoopsmc/HOI4-Mod-Setup/releases/latest) uses an online service, Tripo or Meshy. You need one of them. The cards open our guide.

<p align="center">
  <a href="https://hoi4factory.app/wiki/tools/kit-3d-units#tripo"><img src="https://hoi4factory.app/img/workshop/tool-pages/card-tripo.gif" width="100%" alt="Tripo makes the 3D model of a unit from your picture"></a>
</p>

<p align="center">
  <a href="https://hoi4factory.app/wiki/tools/kit-3d-units#meshy"><img src="https://hoi4factory.app/img/workshop/tool-pages/card-meshy.gif" width="100%" alt="Meshy is the other service for the step from picture to 3D model"></a>
</p>

Referral links: [Tripo](https://studio.tripo3d.ai/?utm_source=creator_invite&utm_medium=linkcopy&utm_campaign=referral_landing_page&invite_code=WZ7AIS&uid=2251799817726814) and [Meshy](https://www.meshy.ai/?utm_source=meshy&utm_medium=referral-program&utm_content=PDYWQV&share_type=invite-friends). You get a bonus when you sign up through them: Tripo gives you 30 extra credits and up to 90% off, Meshy gives you 500 extra credits after your first payment for a plan (January 2027). We get a bonus too.

## Install in three steps

> [!TIP]
> The 3D models workflow in [HOI4 Agentic Setup](https://github.com/hoopsmc/HOI4-Mod-Setup/releases/latest) installs the add-on in Blender 5.1, 5.2 or 5.3. For a manual installation, follow these steps.

1. Download `hoi4_blender_tools-*.zip` from the [latest release](https://github.com/hoopsmc/hoi4-blender-tools/releases/latest). Do not unpack it.
2. In Blender 5.1, 5.2 or 5.3, open **Edit → Preferences → Get Extensions**, open the menu at the top right, choose **Install from Disk** and pick the ZIP.
3. In the 3D Viewport press **N**, open the **HOI4** tab and import with **File → Import → Hearts of Iron IV (.mesh)**.

> [!NOTE]
> Tested in Blender 5.1.2, 5.2.2 LTS and 5.3.1. The add-on works offline. It lets you rename existing parts and locators, but cannot add new ones to an imported model.

## Edit a unit

1. Import the mesh. If the game assigns textures separately, select the matching `.gfx` file in the import options.
2. Select the armature before importing an `.anim`. For a mounted unit, give the horse and rider their own actions. The importer keeps the scene frame rate and places keys at the times specified by each clip.
3. In the 3D Viewport press **N** and open **HOI4**. Choose **Map Distance** to see the unit at its on-map size.
4. Select the complete model, including its collision shapes and locator empties. Choose **Check for HOI4**. Fix any errors and review texture warnings.
5. Export a copy from the panel or **File → Export**. Imported clips keep their frame rate. New clips use the action range and default to 30 fps.

> [!TIP]
> To keep the original beside a duplicate, select only the complete copy for export. **Check for HOI4** shows which Blender suffixes it will ignore. Names already ending in digits such as `vent.014` keep their original spelling. If a new numeric ending is ambiguous, give the object a distinct name such as `left_vent`.

For a new model, select a mesh in Object Mode. Use **Set HOI4 Material** on each used material slot. Choose the shader and enter DDS filenames relative to the model folder. Apply scale before binding. For a skinned model, add an Armature modifier and vertex groups matching the bone names.

## Try the Scout

From a source checkout, run Blender with the command below. The [example](examples/build_scout.py) creates a new folder with an aircraft mesh and its textures: 17,536 triangles in 15 material groups. Open `scout/scout.mesh` from the import menu. In PowerShell, replace each `\` at the end of a line with a backtick.

```sh
blender --background \
  --factory-startup \
  --offline-mode \
  --python-exit-code 1 \
  --python \
    examples/build_scout.py \
  -- scout
```

## Check files from a terminal

Run these in a source checkout with Python 3.11 or newer. In PowerShell, replace each `\` at the end of a line with a backtick.

```sh
python -m \
  hoi4_blender_tools.cli \
  check unit.mesh --gfx unit.gfx

python -m \
  hoi4_blender_tools.cli \
  check unit_move.anim \
  --rig unit.mesh --fps 30

python -m \
  hoi4_blender_tools.cli \
  roundtrip unit.mesh \
  --out unit_copy.mesh
```

`check` and `roundtrip` print JSON and return exit code 1 on a blocking error. Omit `--fps` to accept the rate in the file. The command-line writer requires a separate destination.

## Check held equipment and planted feet

A clip can be right on every key and still cut the floor or slide a foot between two. `contact` samples between the keys, as the game blends them, and prints one line for each held mesh and planted bone. It needs NumPy.

```sh
python -m \
  hoi4_blender_tools.cli \
  contact unit_death.anim \
  --rig unit.mesh \
  --held Shield=unit_shield.mesh \
  --planted LeftFoot
```

```text
ERROR BELOW_FLOOR clip=unit_death object=Shield:unit_shield first=key 38 of 88 (1.233s) deepest=-0.472735 at key 79 (2.600s)
```

`--held` takes the bone that holds the mesh. The floor is the height 0, or `--floor`. A foot counts as planted between two keys on which it stays in place. Its slip is then measured halfway. Keys count from 1. Add `--json` for the same results as data.

## Documentation

- [Python examples](docs/python.md) and [format notes](docs/format.md)
- [Local compatibility results](tests/README.md)
- [Changelog](CHANGELOG.md), [contributing](CONTRIBUTING.md) and [security](SECURITY.md)

## Development

```sh
python -B -m tests.test_core
python -B -m unittest discover \
  -s tests
python -B scripts/package.py
```

The package and its SHA-256 checksum are written to `dist/`.

## HOI4 Factory tools

The wiki has a guide to [this tool](https://hoi4factory.app/wiki/tools/blender) and to [all the others](https://hoi4factory.app/wiki/tools).

| Tool | What it does | How to get it |
| --- | --- | --- |
| [HOI4 Agentic Setup](https://github.com/hoopsmc/HOI4-Mod-Setup) | Prepares a new or existing mod for AI agents, installs the tools and keeps them updated. | [Desktop app](https://hoi4factory.app/downloads) or [browser ZIP export](https://hoi4factory.app/setup/) |
| [Agentic HOI4 Modding](https://github.com/hoopsmc/Agentic-HOI4-Modding) | Teaches a coding agent to plan, build and test a whole mod, with skills, specialist agents, an offline wiki and checks. | [Desktop](https://hoi4factory.app/downloads) or [browser Setup](https://hoi4factory.app/setup/) |
| [HOI4 Agent Tools](https://github.com/hoopsmc/hoi4-agent-tools) | Looks up script, finds errors, edits and draws maps, focus trees, technologies, windows and events, and tests mechanics. | [Desktop Setup](https://hoi4factory.app/downloads) |
| [HOI4 Imagegen](https://github.com/hoopsmc/hoi4-imagegen-mcp) | Makes all the art of a mod: icons, portraits, flags, event pictures, unit counters, buildings, interface skins and animated sprites. | [Desktop Setup](https://hoi4factory.app/downloads) |
| [HOI4 ComfyUI Portrait Workflow](https://github.com/hoopsmc/comfyui-hoi4-portraits) | Makes painted leader portraits from photos or descriptions, restores old photos and exports single pictures or whole folders. | [Desktop Setup](https://hoi4factory.app/downloads) with ComfyUI or RunPod |
| [HOI4 Blender Tools](https://github.com/hoopsmc/hoi4-blender-tools) | Opens, edits, checks, previews and exports the game’s 3D models and animations. | [Desktop Setup](https://hoi4factory.app/downloads)’s 3D workflow or separate add-on |
| [HOI4 Live Tools](https://github.com/hoopsmc/HOI4-Live-Tools) | Lets an agent use the running game: test a mod, read the campaign, give orders like a player and play whole campaigns. | [Desktop Setup](https://hoi4factory.app/downloads) on Windows and macOS. Separate Linux reader |
| [HOI4 Script Extender](https://github.com/hoopsmc/hoi4-script-extender) | Gives mods abilities the game’s own script does not have: new moments to react to, map changes, light and weather, camera scenes, windows and rules. | [Downloads and supported platforms](https://github.com/hoopsmc/hoi4-script-extender/releases/latest) |
| [HOI4 Engine Accelerator](https://github.com/hoopsmc/hoi4-engine-accelerator) | Explores a faster game simulation for test campaigns with the same outcome. | Experimental, no release yet |
| [ChaosX Bot](https://github.com/hoopsmc/chaosx-discord-bot) | Answers questions about Chaos Redux and Factory tools in Discord. | Separate Discord bot |

## License

[GPL-3.0-or-later](LICENSE). Hearts of Iron IV is a trademark of Paradox Interactive AB. This is an independent project, not affiliated with or endorsed by Paradox Interactive.
