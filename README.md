# TitanExclusion 外部 DCC 管线工具集

这套工具供美术在建模、植被制作和源图提交前使用。Blender 侧栏负责命名、UV0、风摆和 FBX 导出，独立桌面窗口负责源图质检。两者读取同一版生产规则。

## 安装 Blender 插件

1. 从工程根目录运行下列命令。打包脚本支持 Windows PowerShell 5.1 及 PowerShell 7，可重复运行。
2. 在 Blender 4.2 及以上版本将生成的 `Blender/te_blender_pipeline.zip` 拖入 Blender 窗口并确认安装，也可在偏好设置的扩展菜单选择 **Install from Disk**。Blender 4.0 / 4.1 使用 **Edit → Preferences → Add-ons → Install** 选择同一 ZIP 并启用插件。
3. 在 3D 视口按 **N**，打开 **TitanExclusion TA** 标签。顶部 **Auto / 跟随界面** 读取 Blender 当前语言，以 `zh` 开头时显示简体中文。**English** 和 **简体中文** 可手动覆盖；选择保存在当前场景中。

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\TitanExclusion-Tools\Blender\build_blender_addon.ps1
```

交付给美术时可只分发 ZIP。规则 JSON 和公共校验代码在打包时一同嵌入，安装后可离线使用。

## Blender 操作

### A · 命名

选择网格或骨架，侧栏逐个显示名称及红绿状态。输入新名称并点击 **清洗并重命名活动物体**，留空时使用活动物体当前名称。静态网格用 `SM_`，骨架或绑定骨架的网格用 `SK_`。例如输入 `envTower_wall_2` 得到 `SM_EnvironmentTower_Wall_02`。名称冲突会提示修改，防止 Blender 自动追加 `.001`。

生产名采用 `<Prefix>_<AssetName>_<PartOrVariant>_<Descriptor>`。主体及文字部件使用英文 PascalCase，部件也可为两位变体号。网格与实例以两位序号结尾。贴图可继承带编号的部件，例如 `T_Noise_Pack_01_Mask` 的部件为 `Pack_01`。

### B · UV0 纹素密度

选中一个或多个网格，选择方形贴图边长、品类和 UE 实际平铺倍率。分辨率可选 512、1024、2048、4096。侧栏按网格和材质槽显示当前密度。点击 **缩放 UV0 岛至目标密度**，每个岛以自身中心等比缩放；其他 UV 通道保持原值。工具支持物体模式和网格编辑模式。共用网格数据的对象须先转为单用户。

| 品类 | 目标 px/cm | 品类 | 目标 px/cm |
| --- | ---: | --- | ---: |
| 环境 / 建筑 | 10.24 | 通用道具 | 10.24 |
| 静态载具 | 12.5 | 可驾驶载具 | 35 |
| 第一人称武器 | 100 | 第一人称瞄具特写 | 130 |
| 角色服装 | 15 | 第一人称手臂 / 手套 | 50 |

计算式为 `密度 = 贴图边长 × |有效平铺倍率| × √(Σ UV0 三角形面积 / Σ 世界三角形面积 cm²)`。世界面积计入物体变换和场景单位比例。环境与道具的 10.24 px/cm 对应 1024 px/m。使用与 UE 的 LOD0 基础色贴图相同的分辨率，并将倍率设为 `|Base_UV_Tiling × UV_Scale|`；缺省取 1。面板当前分辨率与倍率作用于这次选中的全部槽。

物体模式显示修改器求值后的密度，编辑模式显示可编辑的基础网格。标定会复测求值结果，遇到无法随基础 UV0 缩放的程序化 UV 时还原此次更改。缩放后请复核单象限贴图的岛间距、边界和原有烘焙贴图的对位。UE 的最终读数还受实际导入单位、LOD、材质实例和贴图尺寸影响。

### C · 植被风摆

在物体模式选择本地 Z 轴朝上的植被网格，调节 **根部死区** 和 **过渡幂次**，点击 **烘焙风摆权重至顶点色 R**。归一化高度 `h = (z − zmin) / (zmax − zmin)`，写入值 `R = clamp((h − deadzone) / (1 − deadzone), 0, 1) ^ exponent`。根部为 0，最高点为 1。零高度网格会提示修正。

优先使用活动的顶点色属性，支持顶点域或面角域及字节色或浮点色。已有 G、B、A 分量原样保留。无颜色属性时创建 `WindColor`。点击 **预览 R 通道** 查看单通道灰度，再点 **还原视口着色** 恢复原显示。保存文件时插件会自动清除临时预览。导出 FBX 时活动颜色集优先，按线性数值输出。导入 UE 后在静态网格编辑器选 **Vertex Colors → Red Channel** 核对根部和叶尖，再启用风场。

### D · UE5.8 FBX 导出

在物体模式下选择要交付的网格和绑定骨架，并激活用于命名 FBX 的网格。指定导出目录，点击 **校验并导出 UE5.8 FBX**。导出器逐个校验名称、世界旋转为零和世界缩放为一，并拦截路径中任意大小写的 `Meshes/` 目录段。位置可按资产摆位保留。已有同名文件时，可在面板显式勾选覆盖。

每次将所选对象写入一个以活动网格命名的 FBX。导出使用 **−Z Forward、Y Up、Apply Transform、Smoothing = Face**，包含绑定骨架，关闭额外叶骨和动画片段烘焙。成功弹窗显示最终路径，校验失败时提示对应修正项。

## 独立源图质检窗口

Windows 需要带 Tcl/Tk 的 Python 3.10 或更新版本。双击 `TextureAuditorGUI/Launch_TextureAuditor.bat`，或在已关联 Python 的系统上双击 `texture_auditor.pyw`。工具仅依赖 Python 标准库，分发时保留同级 `Shared/` 目录。

1. 选择文件夹，按需勾选 **递归扫描子目录**，点击 **开始质检**。可随时切换中英文，已有结果和修复建议同步刷新。
2. 查看扫描、通过、警告与违规计数。点选行可阅读完整说明；双击行或点击 **打开所在文件夹** 可定位源文件。
3. 点击 **导出 CSV 报告**，保存当前语言的逐文件结果，包含绝对路径、尺寸、每通道位深和修复建议。CSV 使用带 BOM 的 UTF-8，便于 Excel 打开。

工具读取 TIFF / BigTIFF、PNG、TGA、JPEG、BMP、PSD / PSB、OpenEXR 文件头。宽高分别检查 2 的幂次，可接受矩形贴图。每通道至少 8 bit；8-bit 法线可通过并附自产法线推荐 16-bit 的提示。命名支持 `BC`、`ORM`、`N`、`DetailNormal`、`DirtMask`、`FeatureMask`、`Emissive`、`Mask`。`_H` 在提交检查中标为违规。扫描归档源目录时也会显示历史高度图，工具只读源图。遇到无法识别的受检图像头或尚无读取器的常见图像格式，结果会提示补充可核验的源图。

### Rule 26 · 反照率物理范围

业务 `_BC` 读取最高分辨率源像素，跳过 `_Core/` 与 `T_Default_*`。整数 RGB 按 sRGB 解码，在线性空间用 Rec.709 权重求亮度。30 和 243 是精确的 8-bit sRGB 比较边界。线性 0.015 和 0.90 为手册近似值。全透明像素排除，部分透明像素各计一次。

死黑比例以全部可见像素为分母。过曝比例以可见非金属像素为分母，按归一化 UV 的像素中心对齐同目录同名 ORM。同尺寸 8-bit 素材的 B 值 0–128 均属非金属。无 ORM 时全图按非金属计算。已提供但不可读的 ORM 会给出未测量提示。严格超过 5% 为 WARN，严格超过 15% 为 FAIL。中英文列表与 CSV 均包含六位小数的百分比和原始计数。

自带 Python 解码器支持常见 8/16 位非交错 RGB(A) PNG、整型条带 TIFF（未压缩、LZW、Deflate）以及 8-bit 通道的原始或 RLE TGA。8-bit 文件可优先使用已安装的 Pillow。无法精确解码时报告读取问题，仍可继续扫描其他文件。

## 规则维护与工具入口

| 位置 | 用途 |
| --- | --- |
| [Shared/te_rules_schema.json](Shared/te_rules_schema.json) | 命名、前缀、缩写、通道、违规目录、位深与八个密度目标的唯一配置源 |
| [Shared/te_rules.py](Shared/te_rules.py) | 两个工具共用的名称、目录校验和重命名逻辑 |
| [Blender/te_blender_pipeline/](Blender/te_blender_pipeline/) | Blender 插件源码、扩展清单及双语 UI |
| [Blender/build_blender_addon.ps1](Blender/build_blender_addon.ps1) | 读取当前规则，构建并校验安装包 |
| [Blender/te_blender_pipeline.zip](Blender/te_blender_pipeline.zip) | 可直接安装的离线包 |
| [TextureAuditorGUI/](TextureAuditorGUI/) | Tk 桌面窗口、扫描引擎、文件头读取器和 Windows 启动器 |

修改规范时先更新共享 JSON，再运行打包脚本并在 Blender 中安装新包。独立质检窗口在下次启动时读取最新规则。
