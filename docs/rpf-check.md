# rpf check — RPF 只读审计

> 2026-12-22（0.8.9）：`rpf_audit.py` + `cli.py: cmd_rpf_check` + GUI `gui_pages.py: RpfDiagPage`。
> CLI 与 GUI 都可用；全量 171 项测试通过。

## 用法

```bash
gtav-asset-repair rpf check "<包或目录>"      # 浅扫（条目级）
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
| WARN | `ENTRY-ENCRYPTED`（嵌套） | 子包加密 → 跳过 |
| INFO | `RPF-ENCRYPTED` | 目录表加密（Enhanced 原版包）→ 跳过不判 |
| INFO | `PLAIN-STORAGE` | 条目裸数据存储（合法；file 条目 raw 存游戏能读） |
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
| 官方 `update.rpf` | `ok`（1 INFO：NG 加密，跳过） |
| mod `update.rpf` | `ok`（1401 INFO：嵌套加密 + 裸存储；0 ERROR；2 个 RSC7 yed deep 检查通过） |
| 官方 `vehicles_ingame` gen8 / gen9（各 24 YFT） | 0 空 octant、0 坏索引（共 624 个带表的 bound） |
| `dlcpacks` 9 个 RPF（deep） | `CP_Merge\dlc1.rpf`：4 YFT / 8 bound；`replacevehicles\dlc.rpf`：4 YFT / 24 bound；其余 0；总 32.4 s |
| `vehicles_gen9`（34 车型、88 YFT，deep） | 44 YFT / 22 车型 / 126 bound 命中；0 坏索引；47.4 s |

中文界面显示中文详情（`Issue.detail_zh`：现象 + 可能的后果），英文界面显示英文；
CLI 与 JSON 始终给英文 `detail`。
