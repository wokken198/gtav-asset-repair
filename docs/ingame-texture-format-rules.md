# GTA V 原版（in-game）贴图格式规则 — Option 3 优化依据

实测日期 2026-12-22。把「原版 in-game 资产的贴图格式、尺寸、mip 到底长什么样」按可复现的口径记清楚，
供 `ytd` 的自动重格式化（GUI 的 Option 3 / Auto reformat）以后细化时做依据。

> 范围：只讲**贴图格式**（YTD 内的 texel 格式、尺寸、mip）。不涉及 `ymt` 等结构规则。

## 0. 测量方法

- 工具：项目 vendored 的 `fivefury.ytd.read_ytd`（只读）。
- 每张图取 `name / width / height / format_name / mip_count / usage`；
  「字节」= `len(tex.to_dds_bytes()) - 128`（DDS 头去掉；等于该贴图各 mip 的 texel 数据量，不含 YTD 容器）。
- 数据源全部在 `素材不要动\`（只读）：
  - `vehicles_ingame_gen9`：19 个原版车 ytd（原 18 个车 + 2026-12-22 加入的原版 `vehshare.ytd`，来自 patch2023_02）；
    `vehicles_ingame_gen8` / `vehicles_ingame_gen8 - to 9`：各 18 个（不含 vehshare）。
  - `ped_ingame41_gen9` / `ped_ingame41_gen8` / `ped_ingame41_gen8 - to 9`：41 个 vanilla ped 基线（每套 41 个 ytd）。
  - 全库 284 个 `.ytd` 文件：283 个有效可读 + 1 个 61 B 的占位空壳 `vehicles_gen9\Audi TTS\penumbra+hi.ytd`
    （原本 `penumbra` 有 `_hi.ytd`，替换包不需要它、只为占住名字放了个只有 `RSC7` 头的空文件；不是有效 ytd，
    fivefury 报 `Unsupported texture dictionary layout`）。只用于对照「未压缩从哪来」。
- 复现（任选其一）：`gtav-asset-repair ytd list` 看单文件；或写十几行 Python 循环上表的目录，
  `Counter(t.format_name)` / `Counter((t.width,t.height))` / `Counter(t.mip_count)`。
- 另一次实测（2026-12-22）：用 CodeWalker.Core（dev48，只读）打开游戏安装的 NG 加密 RPF：
  `GTA5Keys.LoadFromPath(<GTA V>, gen9: true)` + `RpfManager.IsGen9 = true`，`RpfFile.ScanStructure` 递归子归档 →
  每个 `.ytd` 走 `RpfFile.GetFile<YtdFile>(entry)`，读 `TextureDict.Textures.data_items` 的
  `G9_Format / Width / Height / Levels / Usage`。对象：`x64e.rpf\levels\gta5\vehicles.rpf`（509 ytd / 2452 张）与
  `update\x64\dlcpacks\mp2026_01\dlc.rpf\x64\levels\gta5\vehicles\mp2026_01.rpf`（26 ytd / 214 张），结果见 §10。

## 1. 一句话结论

**原版 in-game 资产以 BC1 / BC3 为绝对主力：不透明 → BC1、带 alpha → BC3；单通道 → A8 或 BC4；
原版法线绝大多数仍是 BC1（车按 normal/_n 命名的 31 张里 BC1 29 / BC5 2；ped 571 张里 BC5 1），BC5 只是少数。
x64e.rpf 全车辆归档（§10）里 BC1 1734 / BC3 596，其余只有 BC5 43、B8G8R8A8 41、A8 27、BC2 10、R8 1；BC7 = 0。**
尺寸和 mip 都有固定习惯（见 §3）；
未压缩的 41 张 B8G8R8A8 全是 `script_rt_dials_*` 仪表渲染目标（1024×512、1 mip、usage SKIPPROCESSING）——
**`script_rt_*` 这类运行时渲染目标不在这个规律内（保持原格式）**；
旧 `wire_alpha` 是 BC2（DXT3）的锐 alpha 特例（§10）。

## 2. 原版 vs mod：未压缩贴图几乎只在 mod 里

全库 284 个 ytd（283 个可读）的格式次数（含 mod）：BC3 3752、BC1 5928、**A8R8G8B8 1317**、BC2 148、A8 327、BC5 9、BC4 30、BC7 4。

> **BC7 的 4 张不是原版证据**：它们全在 `vehicles_gen9\vehshare.ytd`——用户确认那**是他自己改的 vehshare（把车牌换成现实加州车牌）**，
> 不是原版。原版样本（含 2023-12 原版 vehshare.ytd）里 BC7 = 0。
> 2026-12-22 用户放入 patch2023_02 的原版 vehshare.ytd 后实测：54 张 = BC1 48 / BC3 3 / A8 2 / A8R8G8B8 1，**BC7 = 0**（§9）。

- 1317 张 A8R8G8B8 里 **1316 张来自 mod 目录**：`vehicles_gen9` 1094（如 felon2.ytd 一块车就 109 张）、
  `bmw gen8/gen9` 各 44、`vehicles_gen8` 32、`rpf` 38、若干 ped mod 各 10~11；
  **另 1 张是原版**：原版 vehshare 的 `vehicle_generic_plate_font`（256×128、1 mip、usage 26）。
- **原版样本（vehicles_ingame_*、ped_ingame41_*）里 A8R8G8B8 = 1**（就上面那张）；之前写的「原版 0 张未压缩」已修正。
  2026-12-22 扩大到 x64e.rpf 全车辆归档后：另有 41 张 B8G8R8A8（全部 script_rt_dials_*）+ 1 张 R8（旧 vehshare 的 plate_font），见 §10。
- BC2（DXT3）：素材库里 148 张出现在 mod/杂项样本；游戏 x64e 车辆归档另有 **10 张原版 `wire_alpha`**（128×128 DXT3，带锐 alpha 的网格贴图，§10）。
  → **原版并非 0 张 BC2**；之前「原版样本 0」是小样本结论，已撤回。

## 3. 原版车辆（vehicles_ingame_gen9：19 个 ytd，144 张贴图，20.94 MiB texel，10.02 MiB 文件）

含 2026-12-22 加入的原版 `vehshare.ytd`（54 张，格式见 §9）。19 个文件合计：

| 格式 | 张数 | MiB |
|---|---:|---:|
| BC1 | 105 | 15.34 |
| BC3 | 34 | 5.31 |
| BC5 | 2 | 0.17 |
| A8 | 2 | 0.00 |
| A8R8G8B8 | 1 | 0.13 |
| BC7 / BC4 | **0** | — |

- 尺寸（19 个合计）：2048×2048 ×1、1024×1024 ×12、1024×512 ×2、512×1024 ×1、512×512 ×21、512×256 ×6、
  256×256 ×34、256×128 ×47、128×128 ×5、128×64 ×2、64×64 ×2、4×4 ×11 —— **最大 2048**（原版 vehshare 的
  `vehicle_generic_detail2`，BC1，10 mips；只有原 18 个车 ytd 时最大是 1024）。
- mip：绝大多数一路填到**短边 = 4** 就停（见 §11；2048→10 级、1024→9 级、512→8 级、256→7 级、128→6 级、64→5 级；非正方形 256×128→6 级）；1 mip 共 19 张。
  **1 mip 的例外**：`burrito_badges`/`burrito_badges_n`（256×128，BC3/BC1）、`cognoscenti_badges`（128×128）、
  `sentinel_badges`/`sentinel_badges_n`、`sentinel2_badges`/`sentinel2_badges_n`（256×128）、4×4 的 `nodirt`（BC3）、
  以及原版 vehshare 里 4×4 的 7 张常量图（`black`、`vehicle_generic_black_plastic` 是 A8；`blank_normal`、
  `carbon_mesh_shader_spec`、`dinghyblack`、`dinghyblack_spec`、`vehicle_generic_smallspecmap` 是 BC1）和
  `vehicle_generic_plate_font`（256×128，A8R8G8B8，usage 26）。
  → **徽标/贴花/4×4 常量图本来就只做 1 mip，不要给它硬补。**
- 不含 vehshare 的原 18 个车 ytd：90 张，10.0 MiB texel，5.0 MiB 文件 —— BC1 57 / BC3 31 / BC5 2，最大 1024；
  gen8 的 18 个 ytd（86 张，8.6 MiB）BC1 53 / BC3 31 / BC5 2；`gen8 - to 9` 与 gen8 逐项相同。
- BC5 的 2 张（usage=21）是法线；BC1 里有 spec 等（usage=22 以 BC1 为主），**不要按 usage 数字猜格式**（§6）。

## 4. 原版 ped（ped_ingame41_gen9：41 个 ytd，2121 张贴图，259.0 MiB texel，128.4 MiB 文件）

| 格式 | 张数 | MiB | 用途（按名字/尺寸实测） |
|---|---:|---:|---|
| BC1 | 1445 | 183.9 | 不透明主体（diffuse 等） |
| BC3 | 566 | 71.4 | 带 alpha（多为 256×256、512×512） |
| A8 | 99 | 2.0 | 单通道灰度：98 张 128×128 的 `*_normal_*_ma2/_mb2` + 1 张 4×4（`accs_spec_001`） |
| BC4 | 10 | 1.4 | 单通道法线辅图 `uppr_normal_*_ma1/_mb1`（512/256） |
| BC5 | 1 | 0.3 | `head_normal_000`（512×512 法线） |
| 未压缩/BC7/BC2 | **0** | — | — |

- 尺寸：**最大 512**。512×512 ×1152、256×256 ×631、128×128 ×178、4×4 ×108、512×256 ×18、128×256 ×12、
  256×128 ×11、128×64 ×4、64×128 ×3、64×64 ×3、32×64 ×1。
- mip：512→8 级 ×1152、256→7 ×649、128→6 ×201、**4×4→1 mip ×108**、5→10、4→1。没有“大图只有 1 mip”。
  全量口径见 §12：ped 全部按「短边→4」满链；1 mip 只出现在 mugshot / 纹身 / 调色板等专用图。
- `ped_ingame41_gen8` 与 gen9 全部逐项相同（2121 张、格式、尺寸、mip 都一样）；`gen8 - to 9` 也相同。

## 5. 按用途的格式表（实测分布 + 推荐目标；不是引擎硬约束）

> §2–§4 的实测分布说明原版「按用途有倾向、但不是一对一」：法线大多数是 BC1，BC5 只少数；spec 也多为 BC1。
> 下表的「推荐目标格式」是**重压时的推荐值**，不是「原版每一张都这样」。判断用途还要结合材质/采样器，
> 名字（`_n`、`spec`）只是线索，同一名字在不同车/资产上可能不同格式。

| 贴图类别 | 判定线索 | 推荐目标格式 | bits/像素 | 原版实测依据 |
|---|---|---|---:|---|
| 不透明（diffuse / spec / gloss / dirt / mask / carbon / ao …） | 无 alpha 用途 | **BC1 (DXT1)** | 4 | 全 19 个车 ytd 里 BC1 105/144、ped 1445/2121；spec/gloss 原版也是 BC1（`KEEP_FORMAT_HINTS` 里的 spec/gloss/dirt/decal/mask 不该是免压理由） |
| 有 alpha（玻璃、opac、带透明贴花） | 像素 alpha 真有 <255 | **BC3 (DXT5)** | 8 | 车 BC3 34/144、ped 566/2121 |
| 法线（normal） | `*_nrml / _nrm / _normal / normal` 或材质 BumpSampler | **BC5 (ATI2)**（推荐；比原版主流 BC1 质量更高，不是原版惯例） | 8 | 车按 normal/_n 命名的 31 张：BC1 29 / BC5 2（`generic_leather2_n` 在 carbonizzare/cogcabrio）；ped 571 张：BC1 370 / BC3 92 / A8 98 / BC4 10 / BC5 1（含法线辅图与 hair）。→ 原版法线以 BC1 为主，BC5 只是少数 |
| 单通道灰度（法线辅图/掩码） | **必须确认 shader 确实只采样 R / A 一个通道**（看采样器 / swizzle；不能只凭“像素是灰的”） | **BC4**（4bpp）或原样 A8（8bpp） | 4 / 8 | ped 里 BC4 ×10、A8 ×99（另 vehshare 有 A8 ×2，是 4×4 常量图）。**反例（2026-12-22 实机）：中性灰的颜色图（DiffuseSampler 按 RGB 读）一旦转 BC4，只剩 R → 玫瑰金 / 纯红（lc500 9 张、adder 内饰 `7`）** |
| 运行时渲染目标 `script_rt_*` 等 | 名字 `script_rt*`，或 usage/usage_flags 的 render-target 位 | **不动**（原格式 + 原 flags） | — | 运行时写入，不能块压缩 |
| 已经是对格式（BC1/BC3/BC5/BC7…） | — | **不重压**（除“不透明 BC3→BC1”外都别动） | — | 避免二次损失 |
| 未压缩 32bpp 特例（字体） | `vehicle_generic_plate_font`，usage 26，256×128，1 mip | **保留原样 A8R8G8B8** | 32 | 原版 vehshare 唯一一张未压缩（§9）；不是通用目标 |
| BC7 | — | **不作为默认**；仅可选“高质量”档（见 §6） | 8 | 原版车辆/ped 基线 0 张 BC7（含 2023-12 原版 vehshare 实测 0）；全库 4 张都在用户改过车牌的 `vehicles_gen9\vehshare.ytd`（mod）→ 不是原版证据 |

- 对照：A8R8G8B8 = 32bpp；BC1 = 4bpp（1/8）、BC3/BC5/BC7 = 8bpp（1/4）、BC4 = 4bpp、A8 = 8bpp。完整 mip 链总字节约 ×4/3。
- 块压缩在显存中就是压缩后的大小，GPU 纹理单元采样时硬件解码，不走 CPU（见 README 讨论）。
- **灰度 ≠ 单通道用途（2026-12-22）**：BC4/BC5 只存 1 / 2 个通道，不能拿“像素 R≈G≈B”当单通道的证据；
  灰的颜色图仍需要 G、B（要不透明灰图 → BC1，带 alpha → BC3）。alpha 也必须读全分辨率（`<255`），
  缩略图平均会漏掉小面积半透明像素；`*_new_*` 这类含 `_n` 的名字不能判成法线；带 alpha 的法线不乱转 BC5。

## 6. 哪些结论确定、哪些不确定（务必按这个用）

**确定（原版样本实测）**
- vehicles_ingame_gen9（19 ytd / 144 张，含原版 vehshare）：BC1 105 / BC3 34 / BC5 2 / A8 2 / A8R8G8B8 1，最大 2048，无 BC7、无 BC4。
- ped_ingame41_gen9（41 ytd / 2121 张）：只有 BC1/BC3/A8/BC4/BC5，最大 512，无未压缩、无 BC7；gen8 完全相同。
- 全库 1317 张 A8R8G8B8：1316 张在 mod 目录，1 张是原版 vehshare 的 `vehicle_generic_plate_font`（256×128、1 mip、usage 26）。
- x64e.rpf 全车辆归档（509 ytd / 2452 张，§10）：BC1 1734 / BC3 596 / BC5 43 / B8G8R8A8 41（全部 `script_rt_dials_*`）/ A8 27 / BC2 10（`wire_alpha`）/ R8 1（旧 `plate_font`）；BC7 0、BC4 0。
- mp2026_01.rpf（26 ytd / 214 张，§10）：只有 BC1 151 / BC3 60 / BC5 3；无 BC7、无未压缩；最大 2048×2048。与老内容的 BC1/BC3/BC5 比例（约 71% / 24% / 2%）基本一致。

**不确定 / 不要当标准**
- **原版并非「一种用途 = 一种格式」**：法线绝大多数是 BC1（车 29/31、ped 370/571 是 BC1），BC5 只 2/1 张；spec 也多为 BC1。
  §5 的「推荐目标格式」是在实测分布上做的重压选择（例如把 normal 从 BC1 提到 BC5），不是原版强制。
- **BC7（已澄清）**：全库 4 张（`vehicle_generic_tyrewallblack` 2048²、`vehicle_generic_carbon` 1024²、
  `vehicle_genericmud_car` 1024²、`vehicle_generic_alloy_silver_spec` 1024²）全在 `vehicles_gen9\vehshare.ytd`，
  但用户确认这个 vehshare 是**他自己改过车牌的 mod 文件**（换成现实加州车牌），不是原版。
  2026-12-22 用户提供 patch2023_02 原版 vehshare.ytd，实测 54 张 BC7 = 0 → **原版 BC7 = 0 已由实测确认**（含最新已知原版 vehshare）。
  不能当原版标准 / 默认目标。
- **`usage` 数字**（20/21/22/23/19）：不当作分类依据。原版车辆里 BC5 是 usage 21，但 ped 的 BC5 是 usage 22，
  BC1 也有 22 —— 不一对一。
- 样本不是全游戏：已扫 19 个原版车 ytd（含 vehshare）+ 41 个 vanilla ped ytd 小样本、x64e 全部车辆 509 ytd、mp2026_01 车辆 26 ytd；
  其它 DLC 的 vehicles、peds 全量、其它 ytd（道具、地图）没全扫。
- 未做“转格式后进游戏”的实测：转换请先备份、按 test in game 验证（alpha 边、法线高光、贴花、script_rt 仪表）。

## 7. 对 Option 3（`lite.py` `MODE_AGGRESSIVE`）的具体修改意见

现状（读 `lite.py`）：`MIN_SIDE=1024` 让长边 <1024 的图整张跳过；未压缩一律 `→ DXT5`（不看 alpha，不到 DXT1）；
`_is_normal` / `_keep_format` 命中就走 `keep format`（未压缩的 normal/spec/gloss/dirt/decal/mask 就原样不动）；
「1024 封顶」和「换格式」绑在同一档。

按 §2–§5 的数据，建议：

1. **去掉 size gate 对 format 的限制**：`MIN_SIDE=1024` 只应该属于「缩小」；格式转换对任意尺寸都该做。
   否则 ped（全部 ≤512）一张不会被处理，车也漏掉大量 256/128 的未压缩图。
2. **`_format_for` 按用途分**（顺序：先 skip 再判）：
   - `script_rt*` / render-target usage → **跳过**（保持原格式 + flags）。
   - 已是 BC1/BC3/BC5/BC7 → 不动（仅 BC3 且完全不透明 → BC1）。
   - 未压缩（A8R8G8B8 / …）：法线（且**不带 alpha**）→ **BC5**（推荐；原版法线多为 BC1，BC5 是更高质量档）；
     有 alpha → **BC3**；其余 → **BC1**（不是一律 DXT5）。带 alpha 的法线保持原格式（BC5 没有 alpha 通道）。
     特例：`vehicle_generic_plate_font`（usage 26、1 mip 字体贴图）原版就是未压缩，保留原样。
   - ~~单通道灰度 → BC4~~ **已于 2026-12-22 废止**：只用像素灰度判单通道会把颜色图转成 BC4，
     实机 lc500 玫瑰金、adder 内饰纯红。灰度颜色图按“不透明 → BC1 / 带 alpha → BC3”走；
     只有**确认 shader 只采样单通道**的图（已知法线辅图 / 掩码）才允许 BC4。
3. **`_keep_format` 的 spec/gloss/dirt/decal/mask 移除**（原版这些就是 BC1）；`keep` 只留“运行时渲染目标 / 不懂的格式”。
4. **`cap 1024` 不要绑进 Option 3**（单独勾选项）；它只影响极少数 >1024 的图，却会掉清晰度。
   原版 vehshare 的 `vehicle_generic_detail2` 就是 2048×2048 BC1（10 mips），原版本身不封顶 1024。
5. **不要给 badge/贴花小图补 mip**（原版 badge 本来就 1 mip；对照 `needs_mips` 的豁免思路）。
6. **报告按显存口径**：显示“格式 / 张数 / texel 字节 before→after（MiB）”，不只文件大小。
   例：felon2.ytd 现行 Option 3 只把 116.5 → 86.2 MiB（只动 9 张：受 size gate 与 keep 规则影响）；
   按现值/用途细化后可到 **20.2 MiB**（80 BC1 + 11 BC3 + 21 BC5 + 1 张 script_rt 保留）。*（该估算按本文件的规则对 felon2.ytd 逐张计算，未转码实测）*
7. **BC7 只能当可选“高质量”档且需实机测试**（原版实测 0 张 BC7；Enhanced 支持但原版未用）；BC4 只用于确认单通道的图。
   **2026-12-22 已改 `lite.py`**：灰度→BC4 删除；`_is_normal` 由子串改为 token 匹配（`leather_new_*` / `carpet_new_*`
   不再被当法线转 BC5）；alpha 判定改全分辨率 `<255`（缩略图平均会漏掉 `lc500_LIGHT` 的 0.3% 半透明像素）；
   带 alpha 的法线保持原格式；`bump` 名字纳入法线 token。回归见 `tests/test_lite.py`。

## 8. 附：数据快照（2026-12-22，fivefury 只读扫）

| 集合 | ytd | 贴图 | 文件 MiB | texel MiB | 格式分布（张） |
|---|---:|---:|---:|---:|---|
| vehicles_ingame_gen9 | 19 | 144 | 10.02 | 20.94 | BC1 105 / BC3 34 / BC5 2 / A8 2 / A8R8G8B8 1 |
| vehicles_ingame_gen8 | 18 | 86 | 4.7 | 8.6 | BC1 53 / BC3 31 / BC5 2 |
| vehicles_ingame_gen8 - to 9 | 18 | 86 | 4.7 | 8.6 | 同 gen8 |
| ped_ingame41_gen9 | 41 | 2121 | 128.4 | 259.0 | BC1 1445 / BC3 566 / A8 99 / BC4 10 / BC5 1 |
| ped_ingame41_gen8 | 41 | 2121 | 128.4 | 259.0 | 同 gen9 |
| ped_ingame41_gen8 - to 9 | 41 | 2121 | 128.2 | 259.0 | 同 gen9 |
| 全库（含 mod，283 个可读） | 283 | 11515 | — | 6475.98 | BC1 5928 / BC3 3752 / A8R8G8B8 1317 / A8 327 / BC2 148 / BC4 30 / BC5 9 / BC7 4 |

> 2026-12-22 把原版 `vehshare.ytd`（patch2023_02）放进 `vehicles_ingame_gen9` 后的合计：原 18 个车 ytd 为 90 张 /
> 10.0 MiB texel / BC1 57 / BC3 31 / BC5 2（最大 1024）；vehshare 单独 54 张 / 10.9 MiB texel / BC1 48 / BC3 3 / A8 2 / A8R8G8B8 1。
> 全库 284 个文件里 1 个是 61 B 的空壳占位：`素材不要动\vehicles_gen9\Audi TTS\penumbra+hi.ytd`
> （原车有 `_hi.ytd`，替换包不需要、为占住名字只写了 `RSC7` 头，不是有效 ytd；fivefury: `Unsupported texture dictionary layout`），有效 283 个。

## 9. 原版 vehshare.ytd：版本与实测格式（2026-12-22）

**版本（推断）**
- 用户改过的 vehshare（12.64 MB）在 `素材不要动\vehicles_gen9\vehshare.ytd`（车牌换成了加州现实车牌；mod，不是原版）。
- 原版 vehshare.ytd 在 `C:\Softs\GTA V\update\x64\dlcpacks\` 的若干 dlc.rpf 里（用户 OpenIV 搜索截图，按 Path 排序）：
  `x64e.rpf` / `x64w…mpbeach`（2.593 MB，最早）→ `patchdayg9ecng`（4.893 MB，2022-04-26）→ `patchday27ng`（5.363 MB，2022 夏）
  → `patch2023_01`（5.011 MB，2023-06-13 San Andreas Mercenaries）→ **`patch2023_02`（4.968 MB，2023-12-12 The Chop Shop）**。
- dlc 目录里还有 `patch2024_01/02`、`patch2025_01/02`、`patch2026_01`（mtime 2026-07-14）等更新的包，但截图（按路径排序）里没有它们的
  vehshare.ytd，`patchday28ng/28g9ecng` 也没有 → 推断原版最新含 vehshare 的是 **patch2023_02**。
- 这些 dlc.rpf 是 NG 加密，`rpf7` 读不了（`EncryptedEntry`）；该排序来自截图 + 公开更新日期，未解包验证。
  更新日期参考：patchdayg9ecng 2022-04-26（GTA Wiki / Fandom）、patchday28* 1.64 / 2022-12-13（GTAMods Game Patches）、
  patch2023_01 2023-06-13、patch2023_02 2023-12-12（GTA 6 Wiki / GTA Wiki）、dlc 目录的 mtime（patch2026_01 = 2026-07-14）。

**实测（2026-12-22，fivefury 只读）**
- 用户把从 patch2023_02 导出的原版放到 `素材不要动\vehicles_ingame_gen9\vehshare.ytd`（2026-12-22 06:07；
  5,241,317 B = 5.00 MiB）。OpenIV 列表里该包显示 4.968 MB —— 导出的独立 .ytd 容器经重打包，字节数不要求与 RPF 内一致。
- 54 张贴图：**BC1 48 / BC3 3 / A8 2 / A8R8G8B8 1；BC7 = 0、BC4 = 0、BC2 = 0**。
  - A8：`black`、`vehicle_generic_black_plastic`（各 4×4，1 mip）。
  - A8R8G8B8：`vehicle_generic_plate_font`（256×128，1 mip，usage 26，usage_flags 131088）——**这份 vehshare 里唯一一张未压缩**。
  - BC3：`vehicle_generic_glasswindows2` 1024²、`roof_dirt` 512×256、`vehicle_generic_detail_stitch` 128×64。
  - 最大：`vehicle_generic_detail2` 2048×2048 BC1 10 mips；1 mip 共 8 张（4×4 七张 + `vehicle_generic_plate_font`）。
  - 全部贴图 `usage_flags` = 262160，唯独 `vehicle_generic_plate_font` = 131088（与旧 18 个车 ytd 的模式相同）。
- 和用户 mod 对照（`素材不要动\vehicles_gen9\vehshare.ytd`，13,250,122 B，58 张：BC1 48 / BC3 3 / A8 2 / A8R8G8B8 1 / BC7 4）：
  - mod 的 4 张 BC7：`vehicle_generic_tyrewallblack`（2048²，原版为 1024² BC1）、`vehicle_generic_alloy_silver_spec`（1024²，原版 512² BC1）、
    `vehicle_generic_carbon`（1024²，原版 512² BC1）、`vehicle_genericmud_car`（1024²，原版 1024² BC1）。
  - mod 比原版多 4 张：`vehicle_gen_bikedetail_diff/normal/spec`（1024²/1024²/512²）、`vehicle_generic_light_spec`（4×4）。
  - 其它差异：`burnt_int`/`burnt_out` 1024²→1536²；`plate01…05`、`yankton_plate`、`plate_font` 等 256×128→512×256（mips 1~6→10）；
    `leather2_n` 256²→1024²；`glassdirt`、`tyrewall_dirt/normal/spec` 512²→1024²；
    mod 的所有 `usage_flags` 都是 0（原版为 262160 / 131088）。
  → **4 张 BC7 是 mod 引入的，原版无 BC7**；这份 vehshare 里唯一未压缩是 256×128 的 `vehicle_generic_plate_font`。

## 10. 2026-12-22 扩大实测：游戏 RPF 新旧车辆 ytd 对照

**前提**：这两个归档都是 Enhanced/Gen9 的 RSC7 version 5 资源——x64e.rpf 里是 **2015 年的老车内容**，不是 gen8 布局。
两次全量读取全部成功（旧 509/509、新 26/26），统计用实际存储格式 `G9_Format`，没有按文件名/用途归类。

### 旧：`x64e.rpf\levels\gta5\vehicles.rpf`（509 ytd，2452 张）

| 格式 | 张数 |
|---|---:|
| BC1_UNORM | 1734 (70.7%) |
| BC3_UNORM | 596 (24.3%) |
| BC5_UNORM | 43 (1.75%) |
| B8G8R8A8_UNORM | 41 (1.67%) |
| A8_UNORM | 27 |
| BC2_UNORM | 10 |
| R8_UNORM | 1 |
| BC7 / BC4 | 0 |

- 最大 1024×1024；1 mip 279 张（4×4 常量、badge 等）。usage：DIFFUSE 1518 / NORMAL 453 / SPECULAR 320 / DEFAULT 75 / DETAIL 43 / SKIPPROCESSING 43。
- 异类全部有明确去处：
  - **B8G8R8A8_UNORM 41 张 = 41 个 `vehicles_*_interior.ytd` 里的 `script_rt_dials_*`**（1024×512、1 mip、usage SKIPPROCESSING）→ 仪表渲染目标，本来就该未压缩。
  - **BC2_UNORM 10 张 = `wire_alpha`**（128×128、8 mips、usage DIFFUSE）→ 旧卡车/拖车用的锐 alpha 网格贴图（biff、handler、hauler、marquis、mixer2、phantom、pounder、rubble、tiptruck2、trash）。
  - **A8_UNORM 27 张** = 4×4 小常量/小地图（`vehicle_generic_smallspecmap3`、`black`、`vehicle_generic_black_plastic` 等）+ `biff_net` 256²（网）。
  - **R8_UNORM 1 张** = 旧 `vehshare.ytd` 的 `vehicle_generic_plate_font`（256×128、1 mip、SKIPPROCESSING）。
- 旧 `vehshare.ytd` 是 **47 张**的老版本：`vehicle_generic_detail2` 1024² BC1、`tyrewallblack` 512² BC1、`carbon` 128² BC1、
  `plate_font` R8；patch2023_02 的 54 张版本才把 detail2 放大到 2048²、tyrewallblack 1024²、carbon 1024²、plate_font 改 A8R8G8B8。

### 新：`...\dlcpacks\mp2026_01\dlc.rpf\x64\levels\gta5\vehicles\mp2026_01.rpf`（26 ytd = 13 辆车 × base/+hi，214 张）

| 格式 | 张数 |
|---|---:|
| BC1_UNORM | 151 (70.6%) |
| BC3_UNORM | 60 (28.0%) |
| BC5_UNORM | 3 (1.40%) |
| 其它（BC7/BC2/A8/B8G8R8A8/R8/BC4） | 0 |

- 最大 2048×2048（8 张，全在 `+hi` 里）；1024² 23 张；1 mip 28 张（`blank`、`normal_flat_small`、`nodirt`、`vehicle_dials_smallspec`、`sentinel5_black`、badge 等）。
- 车辆：caracara3、cartuccia、driftcoquette、driftdominator8、driftelegy、estride、horus、laufer、lrcgt、merula、polignus、trflat2、velenogt、warden。
- 抽样：`cartuccia.ytd` 14 张 = BC1（mesh、`aluminium_n`、`vehicle_generic_mesh3_normal`…）+ BC3（badge/lights/blank）；`vehicle_leather2_n` 256² **BC5**、usage DETAIL；
  `laufer.ytd` 12 张全 BC1/BC3；`warden.ytd` 14 张 BC1/BC3 + `baller_badge` 256×16 BC3；`cartuccia+hi.ytd` 2 张 BC3。

### 对照结论

- **一致**：核心标准没变——不透明/高光/多数法线 BC1，alpha 类 BC3，BC5 只给少量 `*leather2_n`（usage DETAIL）细节贴图；**没有 BC7**；要压缩的图没有 32bpp 未压缩。
- **不同（历史遗留）**：旧版还有 41 张 script_rt 未压缩、10 张 wire_alpha BC2、4×4 A8 常量、旧 plate_font R8；2026 这批一个都没有。
  → script_rt 的「保持未压缩」是必须的；wire_alpha（BC2）只是旧资产的遗留，新资产没再用。
- 尺寸上限从 1024 升到 2048（只限 `+hi` 大图），mip 习惯一致（一路到 4×4；常量/badge 常为 1 mip）。

**未做**：像素级 alpha 的逐张判定（统计只读 `G9_Format`，不靠名字/usage 归类）；其它 DLC 与 peds 全量；转码后的实机测试。

## 11. MIP 链规律（2026-12-22，x64e 2452 张 + mp2026_01 214 张全量实测）

**标准不是「填到 1×1」，而是「短边到 4 就停」**：级数 = floor(log2(min(w,h))) − 1。

- 1024×1024 → 9 级、512×512 → 8、256×256 → 7、128×128 → 6、64×64 → 5、4×4 → 1；
  **非正方形按短边算**：256×128 → 6 级（到底 8×4，不是 4×4）、1024×512 → 8、512×128 → 6、64×512 → 5、256×16 → 3。
- 旧 2452 张里 **2274 张 (92.7%)** 正好是这个级数；新 214 张里 **211 张 (98.6%)**。

**例外（原版就有，不能当「缺 mip」去硬补）**

| 例外 | 旧 x64e | 新 mp2026_01 | 样例 |
|---|---:|---:|---|
| 真正的 1 mip | 144 (5.9%) | 2 (0.9%) | 旧：`*_badges*`（256×128 等）、`script_rt_dials_*`（1024×512 等）、个别 decal（`snow_s`、`primo_interior`）；新：`infernus_badges`/`_n`（256×128） |
| 短链（少于「短边=4」） | 19 (0.8%) | 1 (0.5%) | 旧：`bati_sign_1..4`（256×512→4 级）、`vehicle_generic_mesh3` 若干（64×64→2 级）、`vehicle_generic_tyrewall_normal2`（512²→4）、`vehicle_generic_scrapes`（256²→3）、`vehicle_generic_alloy_silver_spec`（256²→5）；新：`lrcgt.ytd` 的 `vehicle_generic_mesh_3`（64×64→4） |
| 超长链（多到 1×1） | 15 (0.6%) | 0 | 旧：`wire_alpha`（BC2，128²→8 级到 1×1）、`burrito_extras`/`_n`（256²→9）、`9f_badges`/`_normal`（256×128→9） |

> 4×4 常量图按公式本来就是 1 级（自然 1 mip），不算例外；旧 1 mip 144 张里包含 `script_rt_dials_*`
> （其中 B8G8R8A8 那 41 张也在此列）——它们本来就只该 1 级。

**对 Mipmap check & fill 的建议**

1. **默认只补到「短边 = 4」**，不要补到 1×1；这跟 92–99% 的原版一致（把 1×1 补出来只是多 1/3 的字节以外没什么收益，还偏离惯例）。
2. **已经是 1 mip 的（badge / dials / decal / 4×4 常量）不要补**——原版就是 1 级，不是漏。
3. `script_rt_*`（含未压缩 B8G8R8A8 的 `script_rt_dials_*`）跳过；未压缩/单通道特殊格式同 §5/§7 的建议。
4. 「有 2+ 级、但级数 < 短边=4」才算疑似缺 mip，补到目标级数；报告里注明原版也有 0.8% 的短链特例（旧 19 / 新 1），不是一律该修。
5. 级数已 > 目标（原版 0.6% 超长链）→ 只报告、**不截断**。
6. 4×4 图、非 2 的幂尺寸先跳过/提示（GTA 原版全是 2 的幂，这次统计里没有例外）。

## 12. PED 的 MIP 规律（2026-12-22 全量实测）

**结论：PED 比车辆还整齐——正常贴图全是「短边到 4」满链；没有车辆那种短链/超长链，只有极少量 1 mip 专用图。**

| 范围 | ytd | 贴图 | 满链（短边→4） | 1 mip | 短链 | 超长 |
|---|---:|---:|---:|---:|---:|---:|
| x64e.rpf 全部 ped 档案（17 个：componentpeds_*、streamedpeds_*、pedprops） | 1631 | 14317 | 14317（100%） | 0 | 0 | 0 |
| x64v.rpf 全部 ped 档案（22 个：componentpeds_*、streamedpeds_*、overlay、mugshot、tattoo…） | 7356 | 16421 | 16367（99.67%） | 54（0.33%） | 0 | 0 |
| mp2026_01 DLC ped 档案（4 个：female / male / peds） | 202 | 485 | 485（100%） | 0 | 0 | 0 |
| ped_ingame41_gen9（= x64v 的 a_f_y 41 个） | 41 | 2121 | 2121（100%） | 0 | 0 | 0 |

- 级数 = floor(log2(短边)) − 1：512²→8、256²→7、128²→6、64²→5、4×4→1；非正方形 256×128→6、512×256→7、128×64→5。
- **x64v 只有 54 张 1 mip**（0.33%），全是专用小图：
  - `ped_mugshot_txds.rpf`：34 张 `pedmugshot_01..34`（33× 64×64，1× 128×128）；
  - `ped_tattoo_txds.rpf`：16 张纹身（128×128）；
  - `streamedpeds_strm.rpf`：3 张调色板（`mp_makeup_tint`/`mp_hair_tint` 64²、`mp_crewpalette` 128²）；
  - `streamedpeds_players.rpf`：`accs_diff_003_a_uni`（512×512）1 张。
- 附带：x64e 的 `levels\generic\ped_props.rpf` 3 个 ytd 读到的纹理数是 0（不是 mip 问题），其余 x64e ped 全满链。

**对 Mipmap check & fill（ped）**

1. 默认目标仍是「短边到 4」，不是 1×1。
2. 正常 ped 贴图（componentpeds_*、streamedpeds_* 服装、overlay 等）都应该是满链；缺就补到短边 4。
3. **只跳过 1 mip 图**：`pedmugshot_*`、tattoo（纹身）、tint/palette（调色板）、上述单个 `accs_diff_003_a_uni`；不要给它们补。
4. ped 没有「允许短链」的先例（与车不同）→ 短链直接当异常；也没有超长链。

## 13. 实测：Option 3 压缩后的自用 vehshare.ytd（2026-12-22）

对象：`vehicles_gen9\vehshare.ytd`（用户改装版：换过加州车牌；13,250,122 B → 12,187,615 B，
07:57:34 改写）。本次封顶选的是 **1536**（两张 2048 缩到 1536）。与压缩前原档逐张比：

| 贴图 | 压缩前 | 压缩后 |
|---|---|---|
| `vehicle_generic_tyrewallblack` | BC7 2048² 10 mips | BC7 1536² 9 mips |
| `vehicle_generic_detail2` | DXT1 2048² 10 mips | DXT1 1536² 9 mips |
| `vehicle_generic_plate_font` | A8R8G8B8 512×256 10 mips | DXT5 512×256 10 mips |

只有这 3 张变了；其余 55 张（48 DXT1、3 DXT5、3 BC7，含 `SKIPPROCESSING` 的
`vehicle_generic_alloy_silver_spec` BC7）字节相同。58 张前后同名同序；usage 分布不变
（UNKNOWN 38 / DIFFUSE 14 / DEFAULT 1 / SPECULAR 2 / NORMAL 2 / SKIPPROCESSING 1）；
descriptor 头只差两张的 `mips` 10→9 与 `plate_font` 的 `fmt` 87→77。压缩后 0 缺 mip，
无 `script_rt`。贴图字节 27,547,188 → 23,352,952 B（−15.2%）。

**与游戏自带 vehshare.ytd（54 张：DXT1 48 / DXT5 3 / A8 2 / A8R8G8B8 1）按名字对：**

- 自带的 54 个名字自用版全有；自用版另有 4 个 mod 自己的名字（`vehicle_gen_bikedetail_diff` /
  `_normal` / `_spec`、`vehicle_generic_light_spec`，都是 DXT1）。
- 54 个同名里 **49 个格式相同**，5 个不同：
  - 4 张 BC7（`tyrewallblack`、`carbon`、`alloy_silver_spec`、`vehicle_genericmud_car`）——
    **压缩前就是 BC7**，Option 3 按「已压缩的不重压」原样保留；自带版这些是 DXT1。**不是压缩造成的**。
  - `plate_font`：自带版 A8R8G8B8 256×128 1 mip、usage `SKIPPROCESSING`；自用压缩前是
    A8R8G8B8 512×256 10 mips、usage **UNKNOWN**；这次按「未压缩 32 位 + alpha → BC3」转成了 DXT5。
    这是**压缩引入的**唯一一处与自带格式不同的改动。
- usage 也不同：自用版 38/58 是 `UNKNOWN`（mod 原档就丢，压缩前后没变）；自带版全部有定义
  （NORMAL 11 / DIFFUSE 30 / SPECULAR 7 / DEFAULT 5 / SKIPPROCESSING 1）。所以自带能靠
  `SKIPPROCESSING` 保护 `plate_font`，自用版没有这个标记。
- 结论：Option 3 做到的只是「按用途规律」的上限，**不承诺与自带逐张同格式**。用户 2026-12-22
  决定不重压 4 张 BC7、不还原 `plate_font`，**直接进游戏验证**（重点看车牌字是否发糊、4 张 BC7 是否正常）。
  **实机结果（2026-12-22）：游玩约 1 小时，“顺畅愉快”——通过**；4 张 BC7 与 DXT5 的 `plate_font` 均未见异常。
  随后用户把 `vehshare.ytd` 与 AP / CP 的 replacevehicle、replaceped 相关 YTD 全部补 mip + Option 3，
  再次实机反馈「顺利没问题」。
 如需完全对齐自带：把 4 张 BC7 重新编码成 DXT1、`plate_font` 保持未压缩——这属于另一项改动，未做。

## 14. 2026-12-27 实机案例：gen9 render-target 标志贴图转 BC1 触发引擎断言（0x80000003）

- 现象：GTA5_Enhanced.exe 1.0.1158.13 在街头流式加载时闪崩，CrashAnalyzer 报
  `0x80000003 BREAKPOINT @ GTA5_Enhanced.exe+0x1E8368A`（栈 9 帧固定：`+0x1E8368A ← +0x1E89B09
  ← +0x1192EC0 ← +0x1C1F61D ← +0x953EDD ← +0x954F4C ← +0x95195B ← +0xCF185A ← +0x13871E`）。
- 现场（dump 实测）：`[rdi+0x10]=0x291 (657)`、`[rdi+0x18]=0xB8 (184)`、`[rdi+0x30]=0x47`；
  在 `+0x1E8367` 读 `[r14+7]=0x47` 后走到 `int3`。`0x47 = Rsc8TextureFormat.BC1_UNORM`。
  该段代码的拒绝集恰好是全部 BC 格式（BC1/2/3/4/5/6H/7 及 sRGB 变体），只放行未压缩格式。
- 对应贴图：`emperor2.ytd` 里的 `2016-Cadillac-ATS-V-instrument-cluster`，657×184、1 mip；
  原版 A8R8G8B8 → Option 3 转成 BC1/DXT1。614 个 ytd 里 657×184 只有这一张。
- 该贴图 usage=DEFAULT / usage_flags=0（不是 `script_rt_dials_*` 那种 SKIPPROCESSING 保护），
  所以「usage skip 才不动」的规则没挡住。
- **根因（2026-12-27 单变量实机验证）**：原始 `alpha.ytd` 与崩溃版 `.bak` 的 gen9 描述符里，
  只有这张贴图带 `dflags` 的 0x20 位（`0x260228`，即 G9_Flags `2490920`；其余 66 张是 `0x260208`）。
  该位是 render-target 标志；对应引擎路径只接受未压缩格式（dump 的拒绝集是全部 BC 格式）。
  - R0 = `.bak` 原样（带位 + BC1 657×184 1 mip）→ 实机崩（同签名）。
  - R7 = 只把 `dflags` 从 `0x260228` 改为 `0x260208`（BC1 数据、尺寸、mip、vft/img 全不变）→
    实机不崩（可进游戏、召车、发动）。
  - S0 = 只把目标恢复 A8R8G8B8，保留 0x20 位和原始其余描述符 → 实机安全。
  - ⇒ 贴图名字、1 mip、657 不是 4 的倍数都只是相关性；决定项是描述符的 0x20 位。
  - 写回注意：不带 source 的 fivefury 默认写回会把 67 张的 `texture_vft` / `image_flags` 换成运行时
    profile，并清掉目标的 0x20 位。写回必须走 `ytd_write.save(source=...)` 保留原描述符。
- 规则（已实现，0.9.2）：**gen9 描述符带 render-target 位（0x20；G9_Flags 0x260228）的贴图不转格式
  （Option 3 保持原格式，并保留该位）。** `script_rt` 名字只作 legacy/无 gen9 flag 时的兜底。
  **Option 1/2（只缩放）与补 mip 不在本次实证范围内，行为未改**：带位贴图只缩尺寸或只补 mip 不会触发
  这个 BC 断言（实证只到“带位 + 转 BC1”）；是否还存在其它语义风险未测。
  `lite.Entry.render_target` 从 gen9 `dflags` 读取，`_keep_format` 用它保格式；`ytd.Texture.render_target`
  供检查/GUI 使用，写回保留字段。回归用例在 `tests/test_lite.py`。
- 注：此签名与 YFT octant（0xC0000005 @ 0x1CBA148）无关；也非 TDR/驱动（无 nvlddmkm 事件）。
