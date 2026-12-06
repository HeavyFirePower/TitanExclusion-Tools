import bpy
import blf
from bpy.app.handlers import persistent
from bpy.props import BoolProperty, EnumProperty, FloatProperty, StringProperty
from .rules import shared
from .localization import Problem, lang, tr
from .naming_validator import prefix
from .texel_density_tool import measure
from .foliage_wind_baker import preview_active

_categories = {
    language: [(key, f"{preset[language]} · {preset['px_cm']:g}", "", i)
               for i, (key, preset) in enumerate(shared.RULES["density_presets"].items())]
    for language in ("en", "zh")
}
_resolutions = [(str(n), str(n), "") for n in shared.RULES["resolutions"]]
_cache = {}

def category_items(self, context):
    return _categories[lang(context)]

@persistent
def clear_measurements(*_args):
    _cache.clear()

@persistent
def geometry_updated(_scene, graph):
    if graph.id_type_updated("MESH") or graph.id_type_updated("OBJECT"):
        clear_measurements()

class TE_Settings(bpy.types.PropertyGroup):
    language: EnumProperty(items=[("AUTO", "Auto", ""), ("EN", "English", ""), ("ZH", "简体中文", "")],
                           default="AUTO")
    name_input: StringProperty()
    category: EnumProperty(items=category_items)
    resolution: EnumProperty(items=_resolutions, default="2048")
    tiling: FloatProperty(default=1.0, min=0.0001, precision=4)
    deadzone: FloatProperty(default=0.1, min=0.0, max=0.99, subtype="FACTOR")
    exponent: FloatProperty(default=1.0, min=0.05, max=8.0)
    directory: StringProperty(subtype="DIR_PATH")
    overwrite: BoolProperty(default=False)

class TE_OT_Language(bpy.types.Operator):
    bl_idname = "te_pipeline.language"
    bl_label = "Panel language"
    value: StringProperty()

    def execute(self, context):
        context.scene.te_pipeline.language = self.value
        for screen in bpy.data.screens:
            for area in screen.areas:
                if area.type == "VIEW_3D":
                    area.tag_redraw()
        return {"FINISHED"}

def wrapped_label(context, layout, text, icon="NONE"):
    # Measure the actual label font, including when Latin and CJK share a line.
    scale = context.preferences.system.ui_scale
    blf.size(0, round(12 * scale))
    width = max(70, context.region.width - 52 * scale)
    line = ""
    for char in text:
        if line and blf.dimensions(0, line + char)[0] > width:
            split = line.rfind(" ")
            if split > len(line) // 2:
                line, tail = line[:split], line[split + 1:]
            else:
                tail = ""
            layout.label(text=line, icon=icon, translate=False)
            icon, line = "NONE", tail
        line += char
    if line:
        layout.label(text=line, icon=icon, translate=False)

def show_density(context, layout, obj):
    settings = context.scene.te_pipeline
    key = (context.scene.as_pointer(), context.view_layer.as_pointer(), obj.as_pointer(),
           settings.resolution, settings.tiling, context.scene.unit_settings.scale_length)
    if obj.mode == "EDIT" or key not in _cache:
        try:
            values = measure(context, obj)
        except Problem as exc:
            values = exc.key
        _cache[key] = values
    values = _cache[key]
    if isinstance(values, str):
        wrapped_label(context, layout, obj.name, "ERROR")
        wrapped_label(context, layout, tr(context, values))
    else:
        for slot, value in values.items():
            wrapped_label(context, layout, f"{obj.name} · {tr(context, 'slot')} {slot}: {value:.2f} px/cm")

class TE_PT_Pipeline(bpy.types.Panel):
    bl_label = "TitanExclusion TA"
    bl_idname = "TE_PT_asset_pipeline"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "TitanExclusion TA"

    def draw(self, context):
        settings = context.scene.te_pipeline
        layout = self.layout
        row = layout.row(align=True)
        for key, label in (("AUTO", tr(context, "auto")), ("EN", "English"), ("ZH", "简体中文")):
            row.operator("te_pipeline.language", text=label, translate=False,
                         depress=settings.language == key).value = key

        def section(key):
            box = layout.box()
            box.label(text=tr(context, key), translate=False)
            return box

        def prop(box, field, key, **kwargs):
            box.prop(settings, field, text=tr(context, key), translate=False, **kwargs)

        def button(box, operator, key):
            box.operator("te_pipeline." + operator, text=tr(context, key), translate=False)

        box = section("names")
        objects = [obj for obj in context.selected_objects if obj.type in {"MESH", "ARMATURE"}]
        if not objects:
            box.label(text=tr(context, "select"), translate=False)
        for obj in objects:
            issue = shared.name_issue(obj.name, prefix(obj))
            wrapped_label(context, box, obj.name, "COLORSET_01_VEC" if issue else "COLORSET_03_VEC")
            if issue:
                wrapped_label(context, box, tr(context, issue), "ERROR")
        prop(box, "name_input", "name")
        button(box, "rename", "rename")
        box = section("density")
        prop(box, "resolution", "resolution")
        box.label(text=tr(context, "category"), translate=False)
        box.prop(settings, "category", text="", translate=False)
        prop(box, "tiling", "tiling")
        if context.mode in {"OBJECT", "EDIT_MESH"}:
            for obj in objects:
                if obj.type == "MESH":
                    show_density(context, box, obj)
        else:
            box.label(text=tr(context, "mode"), translate=False)
        button(box, "set_density", "normalize")
        box = section("wind")
        prop(box, "deadzone", "deadzone", slider=True)
        prop(box, "exponent", "exponent", slider=True)
        button(box, "bake_wind", "bake")
        button(box, "wind_preview", "restore" if preview_active() else "preview")
        box = section("fbx")
        prop(box, "directory", "directory")
        prop(box, "overwrite", "overwrite")
        button(box, "export_fbx", "export")
