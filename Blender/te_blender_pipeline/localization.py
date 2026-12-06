import bpy

# Keep transient errors as keys so changing the panel language also updates guidance.
STRINGS = {
    "language": ("Language", "界面语言"), "auto": ("Auto", "跟随界面"),
    "names": ("A · Asset names", "A · 资产命名"), "name": ("Name input", "命名输入"),
    "rename": ("Format active name", "清洗并重命名活动物体"),
    "select": ("Select a mesh or armature.", "请选择网格体或骨架。"),
    "mesh": ("Select at least one mesh.", "请至少选择一个网格体。"),
    "mode": ("Switch to Object Mode.", "请切换至物体模式。"),
    "ok": ("Valid", "合规"), "format": ("Use Asset_Part_01 or a four-part PascalCase name.", "请输入 Asset_Part_01 或完整四段式 PascalCase 名称。"),
    "prefix": ("Use the prefix for this object type.", "请使用与物体类型匹配的前缀。"),
    "abbreviation": ("Spell out the asset name (e.g. Weapon, Environment).", "主体名须拼写完整，例如 Weapon、Environment。"),
    "number": ("End the name with a two-digit number.", "末段请使用两位序号。"),
    "collision": ("This object name is already in use.", "该物体名称已被占用。"),
    "long": ("The name exceeds Blender's object-name limit.", "名称超出 Blender 物体名称长度限制。"),
    "linked": ("Make linked or shared mesh data local and single-user before editing.", "编辑前请将关联或共用网格数据转为本地单用户。"),
    "density": ("B · UV0 texel density", "B · UV0 纹素密度"), "resolution": ("Texture size (px)", "贴图边长（px）"),
    "category": ("Asset category", "资产品类"), "tiling": ("Effective UE UV tiling", "UE 实际平铺倍率"),
    "normalize": ("Scale UV0 islands to target", "缩放 UV0 岛至目标密度"), "slot": ("Slot", "材质槽"),
    "no_uv": ("Create a non-degenerate UV0 map for every used material slot.", "请为每个使用中的材质槽创建有效的 UV0 展开。"),
    "mismatch": ("Evaluated UVs do not reach the target. Check UV-generating modifiers.", "求值后的 UV 未达目标，请检查生成 UV 的修改器。"),
    "wind": ("C · Foliage wind weights", "C · 植被风摆权重"),
    "deadzone": ("Root deadzone", "根部死区"), "exponent": ("Curve exponent", "过渡幂次"),
    "bake": ("Bake wind weights to vertex red", "烘焙风摆权重至顶点色 R"),
    "preview": ("Preview red channel", "预览 R 通道"), "restore": ("Restore viewport", "还原视口着色"),
    "flat": ("Wind baking requires a mesh with a non-zero local Z range.", "烘焙要求网格体在本地 Z 轴上具有高度差。"),
    "no_color": ("Bake or select a vertex color attribute first.", "请先烘焙或选择一个顶点色属性。"),
    "view": ("Open a 3D viewport to preview.", "请在 3D 视口中预览。"),
    "fbx": ("D · Unreal Engine FBX export", "D · 虚幻引擎 FBX 导出"), "directory": ("Export directory", "导出目录"),
    "overwrite": ("Allow replacing an existing FBX", "允许覆盖同名 FBX"),
    "export": ("Validate and export UE5.8 FBX", "校验并导出 UE5.8 FBX"),
    "path": ("Choose an export directory. Save the blend file before using a relative path.", "请选择导出目录。使用相对路径前请先保存工程。"),
    "forbidden": ("Choose a directory outside Meshes/.", "请将导出目录移至 Meshes/ 之外。"),
    "transform": ("Apply rotation and scale. World rotation must be zero and scale one.", "请应用旋转与缩放，世界旋转应为零、缩放应为一。"),
    "rig": ("Include the bound armature in the selection.", "请同时选中绑定的骨架。"),
    "selection": ("Select only meshes and their armatures, with a mesh active.", "请仅选择网格与关联骨架，并激活一个网格。"),
    "exists": ("The FBX already exists. Enable replacement or choose another directory.", "已存在同名 FBX。请允许覆盖或选择其他目录。"),
    "exported": ("FBX exported", "FBX 导出成功"), "failed": ("Export failed", "导出失败"),
    "preview_active": ("Restore the wind preview before editing or exporting.", "编辑或导出前请先还原风摆预览。"),
    "done": ("Completed", "操作完成"),
}

def lang(context):
    settings = getattr(getattr(context, "scene", None), "te_pipeline", None)
    choice = getattr(settings, "language", "AUTO")
    if choice == "AUTO":
        return "zh" if bpy.app.translations.locale.lower().startswith("zh") else "en"
    return choice.lower()

def tr(context, key):
    return STRINGS[key][lang(context) == "zh"]

class Problem(ValueError):
    def __init__(self, key, subject=""):
        self.key = key
        self.subject = subject

    def message(self, context):
        return (self.subject + " · " if self.subject else "") + tr(context, self.key)

def selected_meshes(context, edit=False):
    if context.mode != "OBJECT":
        raise Problem("mode")
    objects = [obj for obj in context.selected_objects if obj.type == "MESH"]
    if not objects:
        raise Problem("mesh")
    if edit:
        for obj in objects:
            if obj.data.library or obj.library or obj.data.users > 1:
                raise Problem("linked", obj.name)
    return objects
