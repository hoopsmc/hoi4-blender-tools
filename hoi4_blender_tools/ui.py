"""Native Blender menus and the HOI4 sidebar."""
from pathlib import Path
from math import radians
import bpy
from bpy_extras.io_utils import ImportHelper, ExportHelper
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Vector, Euler
from . import api
from .blender_export import (
    animation_document, mesh_document, import_meshfile, import_animfile,
    export_meshfile, export_animfile,
)


def _show(op,report):
    for item in report.get("issues",()):
        op.report({"ERROR" if item["severity"]=="error" else "WARNING"},
                  f'{item["code"]} at {item["where"]}: {item["message"]}')
    return report["ok"]


def _perform(op,fn):
    try:
        return fn()
    except Exception as exc:
        op.report({"ERROR"},str(exc) or type(exc).__name__)
        return {"CANCELLED"}


class HOI4_OT_import_mesh(bpy.types.Operator,ImportHelper):
    bl_idname="hoi4.import_mesh"
    bl_label="Import HOI4 Mesh"
    bl_options={"REGISTER","UNDO"}
    filename_ext=".mesh"
    filter_glob:bpy.props.StringProperty(default="*.mesh",options={"HIDDEN"})

    def execute(self,context):
        def run():
            result=import_meshfile(self.filepath)
            _show(self,result["report"])
            for obj in list(context.selected_objects):
                obj.select_set(False)
            for obj in result["objects"]+result["locators"]+result["armatures"]:
                obj.select_set(True)
            active=result["armatures"] or result["objects"] or result["locators"]
            if active:
                context.view_layer.objects.active=active[0]
            return {"FINISHED"}
        return _perform(self,run)


class HOI4_OT_import_anim(bpy.types.Operator,ImportHelper):
    bl_idname="hoi4.import_anim"
    bl_label="Import HOI4 Animation"
    bl_options={"REGISTER","UNDO"}
    filename_ext=".anim"
    filter_glob:bpy.props.StringProperty(default="*.anim",options={"HIDDEN"})

    def execute(self,context):
        def run():
            result=import_animfile(self.filepath)
            _show(self,result["report"])
            return {"FINISHED"}
        return _perform(self,run)


class HOI4_OT_export_mesh(bpy.types.Operator,ExportHelper):
    bl_idname="hoi4.export_mesh"
    bl_label="Export HOI4 Mesh"
    filename_ext=".mesh"
    filter_glob:bpy.props.StringProperty(default="*.mesh",options={"HIDDEN"})

    def execute(self,context):
        def run():
            result=export_meshfile(self.filepath)
            _show(self,result)
            self.report({"INFO"},f'Wrote {result["streams"]} streams to {result["output"]}')
            return {"FINISHED"}
        return _perform(self,run)


class HOI4_OT_export_anim(bpy.types.Operator,ExportHelper):
    bl_idname="hoi4.export_anim"
    bl_label="Export HOI4 Animation"
    filename_ext=".anim"
    filter_glob:bpy.props.StringProperty(default="*.anim",options={"HIDDEN"})
    fps:bpy.props.FloatProperty(name="Rate (0 keeps source or defaults to 30)",min=0,max=240,default=0)

    def execute(self,context):
        def run():
            result=export_animfile(self.filepath,fps=self.fps or None)
            _show(self,result)
            self.report({"INFO"},f'Wrote {result["samples"]} samples at {result["fps"]:g} fps')
            return {"FINISHED"}
        return _perform(self,run)


class HOI4_OT_check(bpy.types.Operator):
    bl_idname="hoi4.check"
    bl_label="Check for HOI4"
    bl_description="Check selected meshes and the active rig's action without writing a file"

    def execute(self,context):
        def run():
            count=0
            ok=True
            if any(obj.type=="MESH" for obj in context.selected_objects):
                doc=mesh_document()
                roots={Path(bpy.path.abspath("//"))}
                for obj in context.selected_objects:
                    if obj.get("hoi4_directory"):
                        roots.add(Path(obj["hoi4_directory"]))
                report=api.check(doc,roots=roots)
                ok=_show(self,report) and ok
                count+=1
            obj=context.active_object
            rig=obj if obj and obj.type=="ARMATURE" else obj.find_armature() if obj and obj.type=="MESH" else None
            if rig and rig.animation_data and rig.animation_data.action:
                report=api.check(animation_document(target=rig))
                ok=_show(self,report) and ok
                count+=1
            if not count:
                raise ValueError("Select a model or an armature with an active action")
            if ok:
                self.report({"INFO"},"HOI4 check finished without blocking errors")
            return {"FINISHED"} if ok else {"CANCELLED"}
        return _perform(self,run)


class HOI4_OT_map(bpy.types.Operator):
    bl_idname="hoi4.map_preview"
    bl_label="Map Distance"
    bl_description="View the selection at an approximate on-map size in the current viewport"
    pixels:bpy.props.IntProperty(name="Model height in pixels",default=64,min=12,max=512)

    @classmethod
    def poll(cls,context):
        return context.area and context.area.type=="VIEW_3D" and context.mode=="OBJECT"

    def execute(self,context):
        def run():
            points=[o.matrix_world @ Vector(v) for o in context.selected_objects
                    if o.type=="MESH" and not o.hide_render for v in o.bound_box]
            if not points:
                raise ValueError("Select the visible model meshes first")
            space=context.space_data
            view=space.region_3d
            region=next(r for r in context.area.regions if r.type=="WINDOW")
            view.view_perspective="ORTHO"
            view.view_rotation=Euler((radians(35),0,radians(28))).to_quaternion()
            view.view_location=Vector([(min(p[i] for p in points)+max(p[i] for p in points))/2 for i in range(3)])
            view.view_distance=max(0.01,2*max((p-view.view_location).length for p in points))
            view.update()
            coords=[location_3d_to_region_2d(region,view,p) for p in points]
            height=max(p.y for p in coords)-min(p.y for p in coords)
            view.view_distance*=max(height,1)/self.pixels
            space.overlay.show_overlays=False
            space.shading.type="MATERIAL"
            view.update()
            context.area.tag_redraw()
            return {"FINISHED"}
        return _perform(self,run)


class HOI4_PT_tools(bpy.types.Panel):
    bl_space_type="VIEW_3D"
    bl_region_type="UI"
    bl_category="HOI4"
    bl_label="HOI4 Models"

    def draw(self,context):
        ui=self.layout
        ui.operator("hoi4.check",icon="CHECKMARK")
        ui.operator("hoi4.map_preview",icon="VIEW_ORTHO")
        ui.separator()
        ui.label(text="Import")
        row=ui.row(align=True)
        row.operator("hoi4.import_mesh",text="Mesh")
        row.operator("hoi4.import_anim",text="Animation")
        ui.label(text="Export selection")
        row=ui.row(align=True)
        row.operator("hoi4.export_mesh",text="Mesh")
        row.operator("hoi4.export_anim",text="Animation")
        obj=context.active_object
        if obj and obj.type=="MESH" and obj.active_material:
            mat=obj.active_material
            for key,label in (("shader","Shader"),("diff","Diffuse"),("n","Normal"),("spec","Specular")):
                prop="hoi4_"+key
                if prop in mat:
                    ui.prop(mat,f'["{prop}"]',text=label)


def _imports(self,context):
    self.layout.operator("hoi4.import_mesh",text="Hearts of Iron IV (.mesh)")
    self.layout.operator("hoi4.import_anim",text="Hearts of Iron IV (.anim)")


def _exports(self,context):
    self.layout.operator("hoi4.export_mesh",text="Hearts of Iron IV (.mesh)")
    self.layout.operator("hoi4.export_anim",text="Hearts of Iron IV (.anim)")


_CLASSES=(HOI4_OT_import_mesh,HOI4_OT_import_anim,HOI4_OT_export_mesh,HOI4_OT_export_anim,
          HOI4_OT_check,HOI4_OT_map,HOI4_PT_tools)


def register():
    for cls in _CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.TOPBAR_MT_file_import.append(_imports)
    bpy.types.TOPBAR_MT_file_export.append(_exports)


def unregister():
    bpy.types.TOPBAR_MT_file_export.remove(_exports)
    bpy.types.TOPBAR_MT_file_import.remove(_imports)
    for cls in reversed(_CLASSES):
        bpy.utils.unregister_class(cls)
