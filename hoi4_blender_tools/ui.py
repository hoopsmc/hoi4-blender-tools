"""Native Blender menus and the HOI4 sidebar."""
from math import radians
import bpy
from bpy_extras.io_utils import ImportHelper, ExportHelper
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Vector, Euler
from . import wire
from .blender_export import (
    check_scene, import_meshfile, import_animfile,
    export_meshfile, export_animfile, create_shader,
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
    graphics:bpy.props.StringProperty(name="Optional .gfx",subtype="FILE_PATH",
                                      description="Use this file's meshsettings in the preview")

    def execute(self,context):
        def run():
            files=[bpy.path.abspath(self.graphics)] if self.graphics else []
            result=import_meshfile(self.filepath,gfx_files=files)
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


_SHADERS = (
    "PdxMeshAdvanced", "PdxMeshAdvancedAnim", "PdxMeshAdvancedSnow",
    "PdxMeshStandard", "PdxMeshSnow", "PdxMeshTrain", "PdxMeshBorder", "Collision",
)


class HOI4_OT_set_material(bpy.types.Operator):
    bl_idname="hoi4.set_material"
    bl_label="Set HOI4 Material"
    bl_description="Set the active slot's game shader and texture filenames"
    bl_options={"REGISTER","UNDO"}
    shader:bpy.props.EnumProperty(name="Shader",items=[(v,v,"") for v in _SHADERS])
    diffuse:bpy.props.StringProperty(name="Diffuse",description="Diffuse DDS filename")
    normal:bpy.props.StringProperty(name="Normal",description="Normal DDS filename")
    specular:bpy.props.StringProperty(name="Specular",description="Specular DDS filename")

    @classmethod
    def poll(cls,context):
        return bool(context.active_object and context.active_object.type=="MESH" and context.mode=="OBJECT")

    def invoke(self,context,event):
        mat=context.active_object.active_material
        if mat:
            if mat.get("hoi4_shader") in _SHADERS:
                self.shader=mat["hoi4_shader"]
            self.diffuse=mat.get("hoi4_diff","")
            self.normal=mat.get("hoi4_n","")
            self.specular=mat.get("hoi4_spec","")
        return context.window_manager.invoke_props_dialog(self,width=390)

    def execute(self,context):
        def run():
            obj=context.active_object
            mat=obj.active_material
            fields={"shader":self.shader,"diff":self.diffuse,"n":self.normal,"spec":self.specular}
            if mat:
                for key,value in fields.items():
                    if value or "hoi4_"+key in mat:
                        mat["hoi4_"+key]=value
            else:
                shader=wire.Block("material")
                for key,value in fields.items():
                    if value:
                        shader.put(key,"s",[value])
                folder=obj.get("hoi4_directory") or bpy.path.abspath("//")
                mat=create_shader(shader,"HOI4 "+obj.data.name,folder)
                if obj.material_slots:
                    obj.active_material=mat
                else:
                    obj.data.materials.append(mat)
            return {"FINISHED"}
        return _perform(self,run)


class HOI4_OT_check(bpy.types.Operator):
    bl_idname="hoi4.check"
    bl_label="Check for HOI4"
    bl_description="Check selected meshes and the active rig's action without writing a file"

    def execute(self,context):
        def run():
            report=check_scene()
            ok=_show(self,report)
            if ok:
                summary=[]
                if "mesh" in report:
                    summary.append(f'{report["mesh"]["streams"]} mesh streams')
                if "animation" in report:
                    clip=report["animation"]
                    summary.append(f'{clip["samples"]} samples at {clip["fps"]:g} fps')
                summary.append(f'{len(report["issues"])} warnings')
                self.report({"INFO"},", ".join(summary))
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
        ui.separator()
        ui.operator("hoi4.set_material",icon="MATERIAL")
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
          HOI4_OT_set_material,HOI4_OT_check,HOI4_OT_map,HOI4_PT_tools)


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
