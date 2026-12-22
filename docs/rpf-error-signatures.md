# RPF / DLC 错误签名库（社区收集 + 实测复现）

用途：给"RPF 错误发现器"（检测器）提供规则来源。**A 节是社区资料，B 节是实测复现过的**；
C 节把前两节映射成"可做硬规则 / 只做提示 / 不做"，防止把传说当规则。

## A. 社区常见错误

| # | 现象 | 根因 | 等级 | 来源 |
|---|---|---|---|---|
| A1 | 装 addon 后直接崩 / `ERR_FIL_PACK_1` | 挂载 RPF 数量超过引擎上限；解法不止一种——Packfile Limit Adjuster（专调挂载数）、HeapAdjuster（堆内存）、gameconfig（池大小）、ResourceExtensions 等 asi 扩展组合 | 社区共识 | 5mods 教程、CrashMods、ResourceExtensions.asi 实测 |
| A2 | `ERR_FIL_PACK_3` | 单个 dlc 接近 4 GiB（`ERR_FIL_PACK_3`）；超过要拆包 | 社区共识 | 5mods 教程（"DLC 接近 4GB"）、blancodagoat（4 GB/包上限，subPackCount 分包） |
| A3 | 加载时 `ERR_SYS_INVALIDRESOURCE_5` | 资源以 **binary entry** 导入（没有 RSC7 头），不是 resource 条目 | ✅ 实测（blancodagoat 构建循环 v6/v8） | [blancodagoat](https://blancodagoat.dev/gtav-rage-formats/dlc-packs/) |
| A4 | 进 addon 车崩溃 | `vehiclelayouts.meta` 缺布局数据 | 社区共识 | 5mods 教程 |
| A5 | 车无音效 | `AudioNameHash` 为空 | 社区共识 | 5mods 教程 |
| A6 | 改装件不生效/异常 | carcols/carvariations ID 超过 32767（末日 DLC 后限制） | 社区共识 | 5mods 教程 |
| A7 | 改完 XML 游戏就崩/黑屏 | 标签未闭合 / XML 错误 | 社区共识 | 5mods 教程 |
| A8 | addon "装了没反应" | dlclist 尾斜杠缺失 / 文件夹名与 setup2 nameHash 不一致 / 重复行 / order 低于官方包 | 社区共识 | [gtahash DLC order](https://gtahash.com/guides/dlc-order) |
| A9 | 旧版 addon 突然失效 | 游戏更新带来更高 order 的官方包，把 mod 覆盖了 | 社区共识 | gtahash |
| A10 | Legacy(gen8) 资源进 Enhanced(gen9) 崩溃 | 资源代别不匹配 | 社区共识 | moddingcommunity |
| A11 | 改 gameconfig 后崩溃 | gameconfig 版本与游戏 build 不符 / 改错 | 社区共识 | [Reddit r/GTAV_Mods](https://www.reddit.com/r/GTAV_Mods/comments/57incv/) |
| A12 | 大量 DLC 内存崩溃 | 需要 Heap Adjuster / gameconfig 调池 | 社区共识 | Steam 讨论、HeapAdjuster |

## B. 实测签名（2026-11/12）

| # | 签名 | 后果 | 实测证据 |
|---|---|---|---|
| B1 | **CW RPF Explorer 拖放写回 .yed → 条目变成"裸 head + 裸 system"**（RSC7 头及其 16 字节全部丢失） | 启动即崩 | 2026-12-10 mods/update/update.rpf 全文件只剩 2 个 RSC7 魔数 |
| B2 | CW 写回的长度/结构不匹配（例如 41850 字节塞进期望 39359 的槽位） | 包损坏 / 加载失败 | 同上 |
| B3 | **CW 导 XML→改→导回 `.yed`：VFT 字段被清 0**（连 game 内部运行时字段一起剥离） | 空指针闪退 | yed_analysis 4 文件全部 dict_vft=0 |
| B4 | OpenIV 写回 update.rpf 曾发生"整体重封装/defrag" → 全崩；正常逐条替换 OK | 崩溃/正常 | HANDOFF §11 记录；2026-12-10 22:26–23:14 混战 1 小时无问题 |
| B5 | **gen8 的 yed 进 gen9**：VFT=0/旧值 → 空指针闪退 | 崩溃 | 2026-12-10 实测，修复后 1 小时验证通过 |
| B6 | yed 的 VFT 必须填游戏实测值（gen9: dict `0x40700198`、expr `0x4074F320`），fivefury 的 GEN9 常量 `0x4068E748/0x406DAD90` 是错的 | 填错值同样崩 | 从原版 update.rpf 官方 yed 读出 |
| B7 | RPF7 中 `stored_raw=0xFFFFFF` 的资源，头里 4 个散字节（`head[7]/[14]/[5]/[2]`）是真实长度；≥16 MiB 资源不可用 24 位字段 | 资源解出为空/截断 | openRAGE 源码 + 本项目 `rpf7.explain()` |
| B8 | RPF 包 3.17 GB（接近 4 GiB 上限） | 超限 → `ERR_FIL_PACK_3` 类 | 实测：mods/update/update.rpf |
| B9 | `content.xml` 的 `disabled="true"` **不崩**，只是条目不启用 | 无 | 实测（2026-12-10） |
| B10 | `persistent` 场景规则（实测）：**替换类常驻 true，addon 类不常驻 false**；反了容易玩久崩/替换失效 | 玩久崩 | 实测；社区模板存在 addon 用 true 的变体 → 只能做提示 |
| B11 | 纹理 mip 缺失 / `script_rt_*` 跳过 mip 重建：**非致命**，只影响外观 | 无 | 实测；`usage_flags` 渲染目标位丢失才是崩点（GEN8-TO-GEN9 §2） |
| B12 | 卡钳位置异常 / 半辆车结构（VFT 降级）→ 视觉错误，进游戏一眼可见 | 不崩 | 取舍：不进检测器 |
| B13 | **YFT 的 `phBoundGeometry` 有 octant 表、但某个 octant count == 0**（空 octant 条目） | 碰撞查询按点符号位选中该 octant → 读数组末端之后当顶点索引 → 0xC0000005 | 实测：Emperor child 2/5 counts (12,0,12,12,0,0,12,0)，R8=7，崩 0x1CBA148；详见 [yft-octant-crash.md](yft-octant-crash.md) |

## C. 检测器映射

### 硬规则（文件级，误报低）
- CW 签名：条目 raw 头不是 RSC7（裸数据/binary entry）→ 报"CW 拖放损坏"（B1）；
- 条目声明大小 vs 实际存储格式不符、压缩流无法解压（B2）；
- **条目越界**：声明长度超出文件/包剩余字节（截断）；
- gen8 资源误放进 gen9 包：判据用 **VFT 区间**（gen9 白名单）+ 资源版本，不能只看 version 字段；
- VFT 为空/异常值（B3）——白名单必须含 gen8 合法变体（如 `0x40573560`/`0x405A3558`），否则误报；
- RSC7 页数与 system 大小声明不符；
- ≥16 MiB 资源的 4 散字节与头部不符（B7）；
- **`.ytd` 的 `script_rt_*` 条目 usage_flags 缺失渲染目标位**（`TXT-SCRIPT-RT-FLAGS`，期望 `0x00260228` 一类；GEN8-TO-GEN9 §2：`0x00260208` 即崩）——这是唯一会崩的纹理规则；
- **YFT 物理 bound 的空 octant**：有 `octants` 表时，8 个 octant 条目任一 count == 0，或索引越界（`< 0` / `>= vertex_count`）→ **WARN**（`YFT-OCTANT-EMPTY` / `YFT-OCTANT-BADIDX`，仅 `--deep`）。**`octants is None` 不算**（无 octant 表是合法状态，Sollumz 往返的小 bound 也常见）。这是潜在风险而非必崩（mod 导出链里普遍存在：一个 34 车型目录 88 个 YFT 中 44 个命中），所以是 WARN 而不是 ERROR——详见 [yft-octant-crash.md](yft-octant-crash.md)；
- 加密处理必须分开：能解密 → 正常校验；**声明加密但结构不对 → 判损坏**；无法解密且结构正常 → 标"跳过（加密）"，不能假装通过。

**防误报（合法变体，不报）**：pre-packing 布局（tracks/operand mismatch 属 gen8 合法写法）、`0x40573560` 类 gen8 VFT 变体、纯文件条目裸写（`.meta`/`.xml` 天然无 RSC7）。

### 提示（配置级，误报中）
- content.xml `persistent` 场景（B10，只提示不判崩）；
- dlclist：尾斜杠、与 nameHash/文件夹名一致性、重复行（A8，不崩只是不加载）；
- setup2 order 低于官方包（A9）；
- RPF 大小接近 4 GiB（B8/A2）。

### 不做
- `disabled`（B9）；
- 纹理 mip/emissive/平铺（B11）；
- 视觉布局/结构问题（B12）；
- 硬件/驱动类崩溃（社区 A11 里 gameconfig 改错、显存不足）。

## 来源清单

- [blancodagoat: DLC packs](https://blancodagoat.dev/gtav-rage-formats/dlc-packs/)（带 ✅🟡🔴 证据等级；八次构建失败循环、8 条校验门、fileType 表、persistent/disabled 语义）
- [5mods/tutorials: Addon or Replace](https://github-wiki-see.page/m/5mods/tutorials/wiki/How-to-do-Addon-or-Replace-for-Vehicles-or-Weapons)（ERR_FIL_PACK_1/3、改装件四属性模板、布局/音频坑）
- [gtahash: DLC load order](https://gtahash.com/guides/dlc-order)（三处一致性、order 语义、静默失败）
- [Reddit r/GTAV_Mods: addon crash](https://www.reddit.com/r/GTAV_Mods/comments/57incv/)（gameconfig 与崩溃）
- [moddingcommunity: Legacy→Enhanced](https://moddingcommunity.com/forums/topic/631334-latest-version-of-gta-5-enhanced-updated/page/2/)（代别不匹配崩溃）
- 参考：rpf7 explain、`docs/ped-ymt-rules.md` 等。

> 证据等级：✅ 实测（附命令/字节）；🟡 社区共识/反编译；🔴 传说（教程互抄，未验证）。
