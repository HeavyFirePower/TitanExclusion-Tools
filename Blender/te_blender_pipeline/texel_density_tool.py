from collections import defaultdict
import math
import bpy
import bmesh
from mathutils import Vector
from .localization import Problem, selected_meshes, tr
from .rules import shared

def densities(mesh, matrix, cm_per_unit, pixels, tiling):
    if not mesh.uv_layers or not len(mesh.polygons):
        raise Problem("no_uv")
    mesh.calc_loop_triangles()
    uv = mesh.uv_layers[0].uv
    def triangles():
        for tri in mesh.loop_triangles:
            yield (tri.material_index, [mesh.vertices[i].co for i in tri.vertices],
                   [uv[i].vector for i in tri.loops])
    return area_density(triangles(), matrix, cm_per_unit, pixels, tiling)

def area_density(triangles, matrix, cm_per_unit, pixels, tiling):
    transform = matrix.to_3x3()
    sums = defaultdict(lambda: [0.0, 0.0])
    for slot, (a, b, c), (u, v, w) in triangles:
        areas = sums[slot]
        areas[0] += (transform @ (b-a)).cross(transform @ (c-a)).length
        areas[1] += abs((v-u).cross(w-u))
    if not sums:
        raise Problem("no_uv")
    result = {}
    for slot, (world, tex) in sums.items():
        if world <= 0 or tex <= 0:
            raise Problem("no_uv")
        density = pixels * tiling / cm_per_unit * math.sqrt(tex / world)
        if not math.isfinite(density):
            raise Problem("no_uv")
        result[slot] = density
    return result

def measure(context, obj, evaluated=True):
    settings = context.scene.te_pipeline
    units = context.scene.unit_settings.scale_length * 100
    pixels = int(settings.resolution)
    if obj.mode == "EDIT":
        bm = bmesh.from_edit_mesh(obj.data)
        layers = bm.loops.layers.uv.values()
        if not layers:
            raise Problem("no_uv")
        uv = layers[0]
        triangles = ((tri[0].face.material_index, [loop.vert.co for loop in tri], [loop[uv].uv for loop in tri])
                     for tri in bm.calc_loop_triangles())
        return area_density(triangles, obj.matrix_world, units, pixels, settings.tiling)
    source = obj.evaluated_get(context.evaluated_depsgraph_get()) if evaluated else obj
    return densities(source.data, source.matrix_world, units, pixels, settings.tiling)

def scale_islands(mesh, factors):
    """UV edge continuity, material boundary and declared seams define the islands."""
    layer = mesh.uv_layers[0].uv
    parent = list(range(len(mesh.polygons)))

    def root(i):
        while i != parent[i]:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    owners = {}
    for face in mesh.polygons:
        loops = list(face.loop_indices)
        for i, j in zip(loops, loops[1:] + loops[:1]):
            edge = mesh.loops[i].edge_index
            if mesh.edges[edge].use_seam:
                continue
            ends = tuple(sorted((mesh.loops[k].vertex_index, tuple(layer[k].vector)) for k in (i, j)))
            key = (face.material_index, edge, ends)
            parent[root(face.index)] = root(owners.setdefault(key, face.index))
    islands = defaultdict(list)
    for face in mesh.polygons:
        islands[(root(face.index), face.material_index)].extend(face.loop_indices)
    for (_, slot), loops in islands.items():
        center = sum((layer[i].vector for i in loops), Vector((0, 0))) / len(loops)
        for i in loops:
            layer[i].vector = center + (layer[i].vector - center) * factors[slot]
    mesh.update()

class TE_OT_SetDensity(bpy.types.Operator):
    bl_idname = "te_pipeline.set_density"
    bl_label = "Scale UV0 islands to target"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        from .foliage_wind_baker import preview_active
        settings = context.scene.te_pipeline
        target = shared.RULES["density_presets"][settings.category]["px_cm"]
        backups = []
        restore_edit = False
        try:
            if preview_active():
                raise Problem("preview_active")
            if context.mode == "EDIT_MESH":
                bpy.ops.object.mode_set(mode="OBJECT")
                restore_edit = True
            objects = selected_meshes(context, edit=True)
            for obj in objects:
                try:
                    current = measure(context, obj)
                    base = measure(context, obj, evaluated=False)
                    if current.keys() != base.keys():
                        raise Problem("mismatch")
                    backups.append((obj, [uv.vector.copy() for uv in obj.data.uv_layers[0].uv],
                                    {slot: target / density for slot, density in current.items()}))
                except Problem as exc:
                    raise Problem(exc.key, obj.name) from exc
            for obj, _, factors in backups:
                scale_islands(obj.data, factors)
            context.view_layer.update()
            for obj in objects:
                if any(not math.isclose(value, target, rel_tol=2e-5) for value in measure(context, obj).values()):
                    raise Problem("mismatch", obj.name)
        except (Problem, RuntimeError, ValueError, OverflowError) as exc:
            for obj, original, _ in backups:
                for uv, old in zip(obj.data.uv_layers[0].uv, original):
                    uv.vector = old
                obj.data.update()
            self.report({"ERROR"}, exc.message(context) if isinstance(exc, Problem) else str(exc))
            return {"CANCELLED"}
        finally:
            if restore_edit:
                bpy.ops.object.mode_set(mode="EDIT")
        self.report({"INFO"}, tr(context, "done") + f" · {target:g} px/cm")
        return {"FINISHED"}
