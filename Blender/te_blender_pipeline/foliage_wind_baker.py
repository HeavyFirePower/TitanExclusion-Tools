import bpy
from bpy.app.handlers import persistent
from .localization import Problem, selected_meshes, tr

_preview = []
_view = None

def preview_active():
    return bool(_preview)

def bake(obj, deadzone, exponent):
    mesh = obj.data
    heights = [vertex.co.z for vertex in mesh.vertices]
    if not heights or max(heights) == min(heights):
        raise Problem("flat", obj.name)
    base, top = min(heights), max(heights)
    weights = [max(0.0, min(1.0, ((z-base)/(top-base) - deadzone)/(1-deadzone))) ** exponent
               for z in heights]
    colors = mesh.color_attributes
    attr = colors.active_color
    if attr is None:
        attr = colors.new(name="WindColor", type="FLOAT_COLOR", domain="POINT")
        attr.data.foreach_set("color", [0.0, 0.0, 0.0, 1.0] * len(attr.data))
    colors.active_color = attr
    colors.render_color_index = colors.find(attr.name)
    for i, item in enumerate(attr.data):
        vertex = mesh.loops[i].vertex_index if attr.domain == "CORNER" else i
        item.color[0] = weights[vertex]
    mesh.update()

@persistent
def restore_preview(*_args):
    global _view
    while _preview:
        mesh, name, active, render = _preview.pop()
        try:
            colors = mesh.color_attributes
            if colors.get(name):
                colors.remove(colors[name])
            if colors.get(active):
                colors.active_color = colors[active]
            if colors.get(render):
                colors.render_color_index = colors.find(render)
            mesh.update()
        except ReferenceError:
            pass
    if _view is not None:
        try:
            space, kind, color, light, shadows, cavity, object_outline = _view
            shading = space.shading
            shading.color_type, shading.light = color, light
            shading.show_shadows, shading.show_cavity = shadows, cavity
            shading.show_object_outline, shading.type = object_outline, kind
        except ReferenceError:
            pass
        _view = None

class TE_OT_BakeWind(bpy.types.Operator):
    bl_idname = "te_pipeline.bake_wind"
    bl_label = "Bake foliage wind weights"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        try:
            if preview_active():
                raise Problem("preview_active")
            objects = selected_meshes(context, edit=True)
            for obj in objects:
                zs = [vertex.co.z for vertex in obj.data.vertices]
                if not zs or max(zs) == min(zs):
                    raise Problem("flat", obj.name)
            for obj in objects:
                bake(obj, context.scene.te_pipeline.deadzone, context.scene.te_pipeline.exponent)
        except Problem as exc:
            self.report({"ERROR"}, exc.message(context))
            return {"CANCELLED"}
        self.report({"INFO"}, tr(context, "done"))
        return {"FINISHED"}

class TE_OT_WindPreview(bpy.types.Operator):
    bl_idname = "te_pipeline.wind_preview"
    bl_label = "Toggle foliage wind preview"

    def execute(self, context):
        global _view
        if preview_active():
            restore_preview()
            return {"FINISHED"}
        try:
            if not context.space_data or context.space_data.type != "VIEW_3D":
                raise Problem("view")
            objects = selected_meshes(context, edit=True)
            for obj in objects:
                colors = obj.data.color_attributes
                source = colors.active_color
                if source is None:
                    raise Problem("no_color", obj.name)
                active = source.name
                render = colors[colors.render_color_index].name if colors.render_color_index >= 0 else active
                domain = source.domain
                gray = [value for point in source.data for value in (point.color[0],)*3 + (1.0,)]
                temp = colors.new(name="TE_WindPreview", type="FLOAT_COLOR", domain=domain)
                _preview.append((obj.data, temp.name, active, render))
                temp.data.foreach_set("color", gray)
                colors.active_color = temp
                colors.render_color_index = colors.find(temp.name)
                obj.data.update()
            space = context.space_data
            s = space.shading
            _view = (space, s.type, s.color_type, s.light, s.show_shadows, s.show_cavity, s.show_object_outline)
            s.type, s.color_type, s.light = "SOLID", "VERTEX", "FLAT"
            s.show_shadows = s.show_cavity = s.show_object_outline = False
        except (Problem, RuntimeError, ReferenceError) as exc:
            restore_preview()
            self.report({"ERROR"}, exc.message(context) if isinstance(exc, Problem) else str(exc))
            return {"CANCELLED"}
        return {"FINISHED"}
