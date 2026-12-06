bl_info = {
    "name": "TitanExclusion TA",
    "author": "TitanExclusion Technical Art",
    "version": (1, 0, 0),
    "blender": (4, 0, 0),
    "location": "View3D > Sidebar > TitanExclusion TA",
    "description": "Validate asset names, calibrate UV0, bake wind weights and export FBX",
    "category": "Pipeline",
}

import bpy
from . import ui_panel as ui
from .naming_validator import TE_OT_Rename
from .texel_density_tool import TE_OT_SetDensity
from .foliage_wind_baker import TE_OT_BakeWind, TE_OT_WindPreview, restore_preview
from .fbx_exporter import TE_OT_Export

_CLASSES = (ui.TE_Settings, ui.TE_OT_Language, TE_OT_Rename, TE_OT_SetDensity,
            TE_OT_BakeWind, TE_OT_WindPreview, TE_OT_Export, ui.TE_PT_Pipeline)
_HANDLERS = ((bpy.app.handlers.depsgraph_update_post, ui.geometry_updated),
             (bpy.app.handlers.load_pre, ui.clear_measurements),
             (bpy.app.handlers.undo_pre, restore_preview), (bpy.app.handlers.redo_pre, restore_preview),
             (bpy.app.handlers.save_pre, restore_preview), (bpy.app.handlers.load_pre, restore_preview))

def register():
    for cls in _CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.te_pipeline = bpy.props.PointerProperty(type=ui.TE_Settings)
    for handlers, callback in _HANDLERS:
        handlers.append(callback)

def unregister():
    restore_preview()
    ui.clear_measurements()
    for handlers, callback in _HANDLERS:
        if callback in handlers:
            handlers.remove(callback)
    del bpy.types.Scene.te_pipeline
    for cls in reversed(_CLASSES):
        bpy.utils.unregister_class(cls)
