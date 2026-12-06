import bpy
from .rules import shared
from .localization import Problem, tr

def prefix(obj):
    role = "skeletal" if obj.type == "ARMATURE" or obj.find_armature() else "static"
    return shared.NAMING["roles"][role]

class TE_OT_Rename(bpy.types.Operator):
    bl_idname = "te_pipeline.rename"
    bl_label = "Format active asset name"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        obj = context.active_object
        try:
            if not obj or not obj.select_get() or obj.type not in {"MESH", "ARMATURE"}:
                raise Problem("select")
            if obj.library:
                raise Problem("linked", obj.name)
            source = context.scene.te_pipeline.name_input.strip() or obj.name
            try:
                result = shared.mesh_name(source, prefix(obj))
            except ValueError as exc:
                raise Problem(str(exc)) from exc
            if len(result.encode("utf8")) > 63:
                raise Problem("long")
            if (other := bpy.data.objects.get(result)) and other != obj:
                raise Problem("collision", result)
            obj.name = result
            context.scene.te_pipeline.name_input = ""
        except Problem as exc:
            self.report({"ERROR"}, exc.message(context))
            return {"CANCELLED"}
        self.report({"INFO"}, tr(context, "done") + " · " + result)
        return {"FINISHED"}
