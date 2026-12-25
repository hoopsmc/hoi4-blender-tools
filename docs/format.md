# Format and provenance

The implementation uses direct examination of locally installed model data, published descriptions, public issue reports and the calling conventions of our existing authoring tools. No external add-on module or source file is bundled or imported. The existing interchange tool's [licence](https://github.com/ross-g/io_pdx_mesh/blob/master/license.txt) was checked separately. Its [issue tracker](https://github.com/ross-g/io_pdx_mesh/issues) informed test cases for normals, ordering, animation ranges, material references and multiple armatures.

A binary document starts with `@@b@`. Each open bracket adds a level to a block name ending in a zero byte. A property starts with an exclamation mark, a single-byte name length, the name, a type and a little-endian 32-bit count. Integers and floats occupy four bytes. Strings carry a separate byte count. The text variant uses `@@t@` with names enclosed by matching runs of brackets.

The reader retains ordered fields and children. Fields of zero length still have a type. Bone names can repeat, so track ordinal and the skeleton's local joint index both matter. The skin uses four slots per vertex, even when fewer slots are active. An inverse bind consists of four columns of three floats. A locator can carry a separate 4 by 4 transform.

Animation sample arrays are frame-major by channel. A joint selects its sampled channels and supplies initial values for the others. Quaternions are stored in XYZW order. An imported rate is a floating-point value and can differ between actions on one rig. For a new bake the exporter samples both endpoints of the action and converts the time span using the scene's effective rate.

The regression suite uses generated data. Local compatibility runs may inspect an installed game. Game meshes, textures, animations and mod inputs are never included in the add-on package.
