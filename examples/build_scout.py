"""Build a textured demonstration aircraft with the Blender exporter."""
import json
from math import radians
from pathlib import Path
import struct
import sys
import bpy
import bmesh

here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent))
sys.path.insert(0,str(here))
from hoi4_blender_tools import blender_export as be,wire
from airframe import PALETTE,model

def paint(stage,name,color):
    # Uniform swatches only. Shadows, highlights, panel seams, tyres, insignia
    # and physical joints all come from three-dimensional geometry.
    pixel=bytes.fromhex(color)[::-1]+bytes([255])
    header=[124,0x100f,16,16,64,0,1]+[0]*11+[32,0x41,0,32,0xff0000,0xff00,0xff,0xff000000,0x1000,0,0,0,0]
    ref=name.lower()+'.dds'
    (stage/ref).write_bytes(b'DDS '+struct.pack('<31I',*header)+pixel*256)
    m=wire.Block('material')
    m.put('shader','s',['PdxMeshAdvanced'])
    m.put('diff','s',[ref])
    return be.create_shader(m,name,stage)


def build(stage):
    vertices,faces,slots=model()
    mesh=bpy.data.meshes.new('Scout')
    plane=bpy.data.objects.new('Scout',mesh)
    bpy.context.collection.objects.link(plane)
    mesh.from_pydata(vertices,[],faces,shade_flat=False)
    for name,color in PALETTE.items():
        mesh.materials.append(paint(stage,name,color))
    mapping={n:i for i,n in enumerate(PALETTE)}
    for poly,slot in zip(mesh.polygons,slots):
        poly.material_index=mapping[slot]
    bm=bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
    for f in bm.faces:
        f.smooth=True
    for edge in bm.edges:
        edge.smooth=edge.is_manifold and edge.calc_face_angle(0)<radians(41)
    bmesh.ops.triangulate(bm,faces=[f for f in bm.faces if len(f.verts)>4])
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    layer=mesh.uv_layers.new(name='Surface')
    for loop in mesh.loops:
        p=mesh.vertices[loop.vertex_index].co
        layer.data[loop.index].uv=(.5+.055*p.x+.007*p.z,.5+.056*p.y+.008*p.z)
    plane.select_set(True)
    bpy.context.view_layer.objects.active=plane
    bpy.context.view_layer.update()
    result=be.export_meshfile(stage/'scout.mesh')
    print(json.dumps(result))
    return result


if __name__=="__main__":
    if not bpy.app.background or "--" not in sys.argv or sys.argv.index("--")+1>=len(sys.argv):
        raise RuntimeError("Run in background Blender with -- followed by a new output directory")
    folder=Path(sys.argv[sys.argv.index("--")+1]).resolve()
    folder.mkdir(parents=True,exist_ok=False)
    bpy.ops.object.select_all(action="DESELECT")
    build(folder)
