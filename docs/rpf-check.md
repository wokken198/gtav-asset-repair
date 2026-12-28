# rpf check / ls / extract / replace — RPF 归档审计与读写

> 2026-12-22（0.8.9）：`rpf_audit.py` + `cli.py: cmd_rpf_check` + GUI `gui_pages.py: RpfDiagPage`。
> 2026-12-25（0.9.0）：RPF 加密读写（`rpf ls / extract / replace`）、加密 defrag、诊断穿透加密、
> `RPF-GAP` 空隙报告与 `RES-FLAGS-MISMATCH` 检查。CLI 与 GUI 都可用；当前全量 209 项测试通过。
> 2026-12-27（未发布）：`RES-FLAGS-MISMATCH` 提前到默认浅扫（deep 也照常检查）。

## 用法

```bash
gtav-asset-repair rpf check "<包或目录>"      # 浅扫（条目级；含 RSC7/TOC flags）
gtav-asset-repair rpf check "<包>" --deep     # 深扫：YED 表 + YFT 碰撞 octant
gtav-asset-repair rpf check "<包>" --json -   # JSON（stdout 独占；人类行全走 stderr）
play.bat rpf check "<包>" --deep              # 不动 PATH 的跑法
```

- 目录递归收集 `*.rpf`。退出码：`0` 无错误（INFO / WARN 不算）、`1` 有 ERROR、`2` 打不开或不是 RPF。
- 只读：不写文件，不依赖 CodeWalker / OpenIV。
- 深扫会解析全部 YED 和 YFT，较慢：101 个 YFT 的包约多 26 s，88 个 YFT 的目录约 47 s（纯 Python、单线程）。

## 判什么

设计原则：**只抓会崩的**；游戏一眼能看出的视觉问题不进检测器。

| 级别 | 规则 | 含义 |
|---|---|---|
| ERROR | `ENTRY-CORRUPT` | 条目解压失败 / 存储尺寸越界 |
| ERROR | `ENTRY-OVERSIZE` | 资源条目 payload 越过包尾 |
| ERROR | `ENTRY-EMPTY` | 条目没有载荷 |
| ERROR | `YED-BROKEN`（deep） | yed 有 RSC7 头但正文解析失败 |
| ERROR | `VFT-EMPTY`（deep） | yed 的 file_vft 为 0 / gen8 时代值 → gen9 引擎解引用即崩 |
| WARN（deep） | `YFT-OCTANT-EMPTY` / `YFT-OCTANT-BADIDX` | `phBoundGeometry` 有 octant 表但某个 octant 为空，或条目索引越过顶点数组 → 碰撞查询可能越界读取、可能崩。**`octants is None` 不算**。每个 YFT 每类一条：列 child、空 octant、示例计数 + 现象与可能的后果 |
| WARN | `NESTED-RPF-UNREADABLE` | 子包目录表解析失败 |
| WARN | `YED-NO-EXPRESSIONS`（deep） | yed 没有表达式（提示） |
| ERROR（默认浅扫） | `RES-FLAGS-MISMATCH` | resource 条目的载荷是独立 RSC7 blob 时，头 word3/word4（sysf/gfxf）与 RPF TOC 的 sysf/gfxf 不一致 → 引擎按 TOC 段大小解压 → zlib 失败（ERR_GEN_ZLIB_1）/ 崩溃。只比较以 RSC7 开头的载荷；正常“无头压缩载荷”不比较 |
| GAP | `RPF-GAP` | 每个档案（母档 + 每个子档各一行）：空隙字节 / 总大小 / 占比（可回收空间的估算） |
| INFO（仅 JSON） | `RPF-ENCRYPTED` | 目录表 AES/NG：经 fivefury 解密后照常检查（文本与 GUI 不显示） |
| INFO（仅 JSON） | `PLAIN-STORAGE` | 条目裸数据存储（合法；file 条目 raw 存游戏能读） |
| INFO | `YFT-NO-READER` / `YFT-UNREADABLE`（deep） | 无读取器；或 YFT 解析失败 / octant 数据畸形 → 跳过该项检查 |

依据见 [rpf-error-signatures.md](rpf-error-signatures.md)（B 节实测签名）与
[yft-octant-crash.md](yft-octant-crash.md)。

### 为什么 YFT-OCTANT 是 WARN 而不是 ERROR

官方 gen8 / gen9 各 24 个 YFT 零命中；但 mod 里很常见：一个 34 车型目录的 88 个 YFT 中 44 个命中
（126 个 bound），`CP_Merge\dlc1.rpf` 4 个 YFT、`replacevehicles\dlc.rpf` 4 个 YFT。触发取决于碰撞查询
是否落进空 octant，是潜在风险而不是必崩；WARN 不影响退出码。`octants is None`（无表）合法、静默跳过。

## 与 CW 写坏的关系

CW「RPF Explorer 拖放」写坏后的典型形态：裸数据（`PLAIN-STORAGE`，合法）+ 内容截断或全零
（`ENTRY-CORRUPT` / `ENTRY-EMPTY`）+ 有 RSC7 头但 body 坏（`YED-BROKEN`）。
`PLAIN-STORAGE` 单靠头判定**不能**证明被 CW 写坏，所以是 INFO。

## 实测基线

| 包 | 结果 |
|---|---|
| 官方 `update.rpf` | `ok`（1 INFO：`RPF-ENCRYPTED`，经 fivefury 读取） |
| mod `update.rpf` | `ok`（1401 INFO：嵌套加密 + 裸存储；0 ERROR；2 个 RSC7 yed deep 检查通过） |
| 官方 `vehicles_ingame` gen8 / gen9（各 24 YFT） | 0 空 octant、0 坏索引（共 624 个带表的 bound） |
| `dlcpacks` 9 个 RPF（deep） | `CP_Merge\dlc1.rpf`：4 YFT / 8 bound；`replacevehicles\dlc.rpf`：4 YFT / 24 bound；其余 0；总 32.4 s |
| `vehicles_gen9`（34 车型、88 YFT，deep） | 44 YFT / 22 车型 / 126 bound 命中；0 坏索引；47.4 s |

中文界面显示中文详情（`Issue.detail_zh`：现象 + 可能的后果），英文界面显示英文；
CLI 与 JSON 始终给英文 `detail`。

## 加密目录表（AES / NG，2026-12-25）

`rpf7.py` 只解明文 TOC。AES/NG 加密的包改走 vendored fivefury（自带 key 数据，
不需要 OpenRAGE 或游戏安装）：

- `rpf check`：明文目录表走 rpf7；AES/NG 目录表经 fivefury 解密后**按同样规则逐条检查**（含
  `--deep` 的 YED/YFT 检查），并递归穿透嵌套子 `.rpf`（明文或 AES/NG 都查）。读不了记
  `ERROR RPF-UNREADABLE`。`RPF-ENCRYPTED`、`PLAIN-STORAGE` 等 INFO 只保留在 `--json` 里，
  文本报告与 GUI 不显示（GUI 的“显示提示”复选框已去掉）。
- `rpf ls <archive> [--json PATH|-]`：列出条目（明文 / 加密通用，只读）。
- `rpf extract <archive> <out>`：解包（明文 / 加密通用，只读；resource 条目导出为带
  RSC7 头的 standalone 文件）。
- `rpf replace <archive> <member> <file> [--output PATH] [--no-bak]`：替换单个文件条目
  （明文 / 加密通用）。默认原地写回并保留 `<archive>.bak`（同名备份已存在则不覆盖）；
  `--output` 把结果写到新档案、原档不动。binary 条目传逻辑内容（`rpf extract` 写出的
  文件即可），resource 条目（`.ymt` 等 RSC7 容器）必须传带 RSC7 头的 standalone 文件。
  资料换好后按原条目形态写回、读回校验，详见下两节。
- `rpf defrag` 对明文 TOC 走原来的 `rpf7.rebuild_bytes`；AES/NG 加密表走 fivefury 解密→紧凑重写→
  按原 encryption 重加密（`rpf.defrag` 自动分派到 `rpf_ng.defrag_file`）。档案级 encryption 不变，
  载荷原样拷贝（条目级加密标志/存储形态不变），写回后读回校验（encryption、条目标志、存储字节哈希）
  才替换目标。**递归规则**：明文外层（OPEN）走 rpf7，只能重建完全可读的明文子档（更小才替换）；
  读不全的子档、以及明文外层里的 NG/AES 加密子档一律原样保留并计入 locked。加密外层（AES/NG）
  里 AES/NG 子档递归整理、可读明文子档走 rpf7；加密写入路径里 deflate/条目级加密的子档条目
  locked 不动。加密写入器末对齐 2,048 B：官方 NG 包尾空隙都 <2,048 B（0.00%）→ 报告 0.0% 回收；
  加 8 KB 洞实测 101,441,536 → 101,433,344 B 全回收、OpenRAGE verify 0 errors。明文路径与原来
  一致（末对齐 512 B，纯 Python）。
- **实测（2026-12-25，GUI 0.9.0）**：对 mod `update.rpf`（外层 OPEN，218 NG + 4 OPEN 子档）整理：
  218 个 NG 子档与 2 个“OPEN 表 + 条目级加密”的半加密子档（scaleform_generic 113,225,216 B /
  scaleform_minimap 3,623,936 B）locked 原样；只有完全可读的 minimap（65 条目）与 expressions
  （12 条目）重建，另加外层重排；结果 3,182,348,262 B，进游戏正常。随后 `rpf check` 浅扫：223 条
  `RPF-GAP`、218 个 `RPF-ENCRYPTED` INFO、0 ERROR/WARN（INFO 只在 JSON）。GUI 的整理报告现在也
  会显示 locked 数，避免把“有 locked 子档”的报告误读成全部整理完毕。

### 穿透检查、flags 检查与空隙报告（2026-12-25）

- **穿透**：`rpf check` / GUI 诊断对加密包解密后照常检查（`audit_path()`）；嵌套子档递归，
  加密子档经 `from_bytes(name=子档名)` 解表（NG 表密钥绑定子档名）。实测 mod `update.rpf`
  （外层 OPEN + 222 个 NG 子档，3.15 GB）全穿透非 deep 用时约 7.7 s；官方 `x64a.rpf`（NG）
  非 deep 约 1.1 s、deep 约 2.0 s。
- **`ERROR RES-FLAGS-MISMATCH`**（0.9.0 先在 deep 加入；2026-12-27 起默认浅扫也检查，未发布）：resource（`.yft` / `_hi.yft` / `.ytd` 等）载荷
  以独立 RSC7 头开头时，比较头偏移 8/12 的 word3/word4 与 RPF TOC 的 sysf/gfxf。不一致时
  引擎按 TOC 给出的段大小解压 → ERR_GEN_ZLIB_1 / BREAKPOINT（外部项目替换 res 条目时实锤：
  旧 gfxf 导致 zlib 失败）。正常零售 `x64a.rpf` 的 423 个 resource 是无 standalone 头的
  压缩存储 → 不比较、0 误报；mod `update.rpf` 的 70 个 resource 里 69 个带 RSC7 头，flags
  全一致（0 命中）。
- **空隙报告 `GAP RPF-GAP`**：每个档案一行（母档 + 每个子档）。定义：
  `gap = 文件大小 − 紧凑布局大小`；紧凑布局 = `16 + count×16 + names_len` 按 512 对齐，
  再按 TOC 顺序对每个 payload 先对齐到 512 再加其存储字节数（resource 的 0xFFFFFF 哨兵按头
  里的真实长度；加密档案从 fivefury 条目元数据取同样口径）。母档的空隙**不含**子档内部空隙
  （子档各有一行）。实测：`x64a.rpf` 1,263 / 101,433,344 B（0.00%）；重封后的 mod
  `update.rpf` 母档 0 / 3,154,522,598 B（0.00%），222 个子档各有几十～2 KB 的 NG 对齐空隙
  （0.00%～0.07%）。这是按当前布局的估算，与 `rpf7.rebuild_bytes` 的实际重排口径一致。

### 更正（2026-12-25）

此前的记录称「fivefury 的 NG 写表不可靠、写回后回读抛
`TypeError: Root RPF entry must be a directory`」。该判断有误：NG/AES 的表密钥由
档案**文件名**与文件大小导出，写入时用的是 `t.rpf`，回读却调用了 `from_bytes()` 的默认名
`archive.rpf`，表按错误的名字解出来自然不是合法目录表。按写入名
`from_bytes(data, name="t.rpf")` 或 `from_path()` 读回完全正常。fivefury 的 NG 写表可用；
`rpf replace` 现在总是用目标最终文件名读写校验。

## 写回后是否保持加密

结论：**保持原样**——档案级 encryption 与条目级的存储/加密形态都照旧；不把加密包改成
明文，也不把原本明文的 stored/resource 条目强行加密。依据来自零售档案的实测分布：

| 档案（全部为 NG，`0x0FEFFFFF`） | 条目 | deflate 二进制（全部带条目级加密） | stored 二进制（明文） | resource（明文载荷） |
|---|---:|---:|---:|---:|
| `update.rpf` | 1144 | 837 | 237 | 70 |
| `common.rpf` | 665 | 665 | 0 | 0 |
| `x64a.rpf` | 610 | 186 | 1 | 423 |

- **档案级保持**：encryption 字段告诉读档方整包按哪种方式解码，NG 包必须表与载荷一起按
  NG 重写。保留原值最小惊讶，也避免改动游戏读档路径；`rpf replace` 写前写后都断言该值不变。
- **条目级保持**：加密只加在“deflate 压缩的二进制条目”上；stored 二进制与 resource 的载荷
  在零售包里本来就是明文。替换时保留原条目的形态：压缩的继续压缩并加密（体积极小化，
  形态不变），stored 的继续 stored 明文，resource 继续 resource。把压缩条目改成明文
  虽体积更大但不见得读不了；问题是平白改变形态、丢掉压缩收益，没有证据表明更安全
  （加密只是带公开 key 的格式保护，不是访问控制）。反过来把全部条目都加密也一样没有
  收益，还会偏离零售包的结构。
- **不提供隐式转换**：不自动“解密成明文”或“全条目加密”；需要明文包请用专门的转换工具显式处理。
- **实机依据（2026-12-25）**：经手工重封的 mod `update.rpf`（外层 TOC 为 OPEN 明文、
  222 个嵌套子 RPF 全部 NG）实机进入游戏并正常游玩，没有读取失败和闪退；同一档案
  OpenRAGE `verify` 为 0 errors（223 archives / 2343 files / 15824 resources / 8.4G decoded）。
  这次实机说明游戏接受“外层明文 + 子档 NG”的分层形态；单一样本不等于任意明文档案在
  所有版本都等价于加密档案，所以 `rpf replace` 仍默认保持原样、不自动转换。
- **文件名绑定**：NG/AES 表的密钥种子依赖档案文件名。`--output` 写不同文件名时，
  表会按新文件名重新加密，用新名字读回正常；但游戏里顶替 `update.rpf` 的文件名就必须仍是
  `update.rpf`。同类地，原地写回留下的 `<name>.bak` 若直接拿 `.bak` 这个名字去打开会解表失败，
  回滚前要改回原文件名（或 `from_bytes(..., name=原名)`）。

## 加密写回的实测（2026-12-25）

| 样本 | 结果 |
|---|---|
| 合成 NG 小包（fivefury 写） | 按写入名读回正常；默认名 `archive.rpf` 报 `TypeError: Root RPF entry must be a directory`（表按错误名字解，非写坏） |
| 官方 `common.rpf`（19 MB，NG，665 条） | 替换 1 个 deflate+加密条目：读回仍 NG，665/665 可读；未改条目逐字节一致；包大小不变 |
| 官方 `x64a.rpf`（97 MB，NG，610 条：423 resource / 186 deflate+加密 / 1 stored） | 用 `rpf replace` 依次替换三类条目：仍 NG，610/610 可读，未改条目逐字节一致，三个条目的形态与内容均符合预期；OpenRAGE `verify` 解出 187 files + 423 resources（140.1M）、0 errors |
| `tests/test_rpf_ng.py` | 11 项：读取 4 项 + 写回 7 项（NG 表保持、条目形态保持、RSC7 资源替换、改名输出、失败不动原档等） |
| mod `update.rpf`（外层 OPEN + 222 个 NG 子档，重封后） | 实机进入游戏正常游玩、无读取失败/闪退；OpenRAGE `verify` 0 errors |

`rpf replace` 的写回流程：先写到目标目录下的临时同名文件（保证表按最终名字加密），
用 fivefury 重新打开校验档案 encryption、条目类型、压缩形态、加密标志与内容逐字节相等，
全部通过后才 `os.replace` 覆盖目标；失败时原档未动、临时目录被清理。

## 已知形态：OPEN 表 + NG 密文载荷的子档（半加密）

替换文件可能留下“半加密”的嵌套子 RPF：子档表 encryption 是 OPEN，但部分条目仍带
encryption_type=1，载荷是 NG 密文。实测两个被替换的 scaleform 子档属于此类：
`scaleform_generic.rpf` 323 个、`scaleform_minimap.rpf` 184 个 `.gfx` 条目；把旧 raw
用 NG 解密再 inflate 都得到合法的 `GFX\x08` 头。

- fivefury 以 OPEN 读取这些条目：按不加密处理，解压会失败（个别巧合解成空流，返回空 bytes）；
- 直接把子档 encryption 改成 NG 再 save，fivefury 会把这些已加密条目**再加密一次**
  （双重加密）：fivefury 回读仍失败，OpenRAGE `verify` 报 492 个 deflate 错误；
- 正确做法：写 NG 前先对这些 `is_encrypted` 条目用 NG 解密出 deflate 明文并放回条目载荷，
  再让 NG 写入路径正常加密一次。重封后所有条目一次解密即得明文：OpenRAGE `verify` 0 errors，
  游戏可正常进入（见上）。
- 检查到“条目带 enc 位、子档却是 OPEN”的混合形态时，不要当普通明文档处理，也不要
  把整棵子树当全明文递归重排——先按 NG 解开这些条目，再统一为 NG。
