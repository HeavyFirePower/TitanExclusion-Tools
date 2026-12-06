import os
from pathlib import Path
import tempfile
import bpy
from .foliage_wind_baker import preview_active
from .localization import Problem, tr
from .naming_validator import prefix
from .rules import shared

def export(context):
    settings = context.scene.te_pipeline
    if preview_active():
        raise Problem("preview_active")
    if context.mode != "OBJECT":
        raise Problem("mode")
    objects = context.selected_objects
    active = context.active_object
    if not active or active not in objects or active.type != "MESH" or any(
            obj.type not in {"MESH", "ARMATURE"} for obj in objects):
        raise Problem("selection")
    for obj in objects:
        issue = shared.name_issue(obj.name, prefix(obj))
        if issue:
            raise Problem(issue, obj.name)
        matrix = obj.matrix_world.to_3x3()
        if any(abs(matrix[i][j] - int(i == j)) > 0.0001 for i in range(3) for j in range(3)):
            raise Problem("transform", obj.name)
        if obj.type == "MESH" and (armature := obj.find_armature()) and armature not in objects:
            raise Problem("rig", obj.name)
    raw = settings.directory.strip()
    if not raw or (raw.startswith("//") and not bpy.data.filepath):
        raise Problem("path")
    path = Path(bpy.path.abspath(raw)).expanduser()
    if not path.is_absolute():
        raise Problem("path")
    resolved = path.resolve()
    if any(shared.forbidden_directory(p) for p in (raw, path, resolved)):
        raise Problem("forbidden", str(path))
    resolved.mkdir(parents=True, exist_ok=True)
    target = resolved / (active.name + ".fbx")
    if target.exists() and not settings.overwrite:
        raise Problem("exists", target.name)
    fd, tmp = tempfile.mkstemp(dir=resolved, suffix=".fbx")
    os.close(fd)
    try:
        result = bpy.ops.export_scene.fbx(
            filepath=tmp, check_existing=False, use_selection=True, object_types={"MESH", "ARMATURE"},
            axis_forward="-Z", axis_up="Y", apply_unit_scale=True, bake_space_transform=True,
            mesh_smooth_type="FACE", add_leaf_bones=False, bake_anim=False,
            colors_type="LINEAR", prioritize_active_color=True)
        if "FINISHED" not in result or Path(tmp).stat().st_size == 0:
            raise Problem("failed")
        if settings.overwrite:
            os.replace(tmp, target)
        else:
            # Exclusive publication: an existing file wins even during concurrent exports.
            if os.name == "nt":
                os.rename(tmp, target)
            else:
                os.link(tmp, target)
        return target
    finally:
        Path(tmp).unlink(missing_ok=True)

class TE_OT_Export(bpy.types.Operator):
    bl_idname = "te_pipeline.export_fbx"
    bl_label = "Validate and export UE5.8 FBX"

    def execute(self, context):
        try:
            path = export(context)
            ok, message = True, str(path)
        except (Problem, RuntimeError, OSError, ValueError) as exc:
            ok, message = False, exc.message(context) if isinstance(exc, Problem) else str(exc)
        title = tr(context, "exported" if ok else "failed")
        self.report({"INFO" if ok else "ERROR"}, title + " · " + message)
        if not bpy.app.background:
            def draw(menu, _context):
                menu.layout.label(text=message, translate=False)
            context.window_manager.popup_menu(draw, title=title, icon="CHECKMARK" if ok else "ERROR")
        return {"FINISHED" if ok else "CANCELLED"}
