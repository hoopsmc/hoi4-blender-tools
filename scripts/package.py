"""Build the installable ZIP from the add-on sources alone."""
from hashlib import sha256
from pathlib import Path
from io import BytesIO
import tomllib
import zipfile


ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "hoi4_blender_tools"
NAMES = ("__init__.py","api.py","cli.py","contacts.py","gfx.py","motion.py","wire.py","worker.py",
         "blender_export.py","blender_io.py","mesh.py","rig.py","ui.py","blender_manifest.toml","LICENSE")


def package():
    info = tomllib.loads((PACKAGE/"blender_manifest.toml").read_text(encoding="utf-8"))
    data = BytesIO()
    with zipfile.ZipFile(data,"w") as archive:
        for name in NAMES:
            source = (PACKAGE/name).read_bytes().replace(b"\r\n",b"\n").rstrip(b"\n")+b"\n"
            if name.endswith(".py"):
                compile(source,name,"exec")
            item = zipfile.ZipInfo(name,(2026,12,25,0,0,0))
            item.create_system=3
            item.external_attr=0o100644<<16
            # The add-on is small. Store entries directly so different zlib
            # implementations on release runners cannot change the checksum.
            archive.writestr(item,source,compress_type=zipfile.ZIP_STORED)
    with zipfile.ZipFile(data) as check:
        if check.testzip() is not None or tuple(check.namelist())!=NAMES:
            raise ValueError("Invalid archive")
    return f"{info['id']}-{info['version']}.zip",data.getvalue()


if __name__=="__main__":
    name,data=package()
    dest=ROOT/"dist"
    dest.mkdir(exist_ok=True)
    (dest/name).write_bytes(data)
    line=sha256(data).hexdigest()+"  "+name+"\n"
    (dest/(name+".sha256")).write_text(line,encoding="ascii",newline="\n")
    print(line,end="")
