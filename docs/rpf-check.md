# rpf check —— RPF 只读审计（cwdetect 第一版）

> 版本：2026-12-11（0.8.8 发布版；`src/gtav_asset_repair/rpf_audit.py` + `cli.py: cmd_rpf_check`
> + GUI `gui_pages.py: RpfDiagPage`）。状态：CLI 与 GUI 都可用、145 个测试全过；还剩
> 「遍历目录 + hashes.txt 比对」（见 HANDOFF 待办）。

## 用法

```bash
gtav-asset-repair rpf check "<包或目录>"                  # 浅扫（条目级）
gtav-asset-repair rpf check "<包>" --deep                 # 深扫（解 yed 检查 VFT）
gtav-asset-repair rpf check "<包>" --json -               # JSON（stdout 独占；人类行全走 stderr）
play.bat rpf check "<包>" --deep                          # 不动 PATH 的跑法
```

- 参数是目录时会递归收集 `*.rpf`。
- 退出码：`0` 无错误（INFO/WARN 不算）、`1` 有 ERROR、`2` 打不开/不是 RPF。
- 只读：不写任何文件、不依赖 CodeWalker/OpenIV。

## 判什么（规则表）

设计原则（用户定的）：**只抓「会崩的」**。游戏能一眼看出来的视觉问题（卡钳错位、半辆车）不进检测器；
纹理 mip 链、dlclist 引用缺失这类「只是没用/难看」的只要 INFO/WARN。

| 级别 | 规则 | 含义 | 依据 |
|---|---|---|---|
| ERROR | `ENTRY-CORRUPT` | 文件条目存储尺寸越界或解压失败 → 游戏读不出 → 崩 | RPF 条目解析（`rpf7.py`） |
| ERROR | `ENTRY-OVERSIZE` | 资源条目 payload 越过包尾（写回时 size 记录错） | RPF7 实测 |
| ERROR | `ENTRY-EMPTY` | 条目没有载荷 | — |
| ERROR | `YED-BROKEN`（deep） | yed 有 RSC7 头但正文解析失败 | fivefury `read_yed` |
| ERROR | `VFT-EMPTY`（deep） | yed 的 file_vft 为 0 / gen8 时代值；**gen9 引擎加载会解引用它 → 崩**（CW 导出 XML 再导入会清零） | 实测：修复版填 `0x40700198` 后游戏正常 |
| WARN | `NESTED-RPF-UNREADABLE` | 子包目录表解析失败 | `rpf7.parse` |
| WARN | `YED-NO-EXPRESSIONS`（deep） | yed 没有表达式（可能无害，提示） | — |
| INFO | `RPF-ENCRYPTED` | Enhanced 原版包 NG 加密，目录表不可读 → 跳过不判（**加密本身不崩**） | 实测：官方包可正常玩 |
| INFO | `PLAIN-STORAGE` | 条目以裸数据存储（无 RSC7 头）。**合法**：file 条目把数据处理成 raw 存，游戏能读（实测混合包玩 1 小时无问题） | 实测 + OpenRAGE 格式文档 |
| WARN | `ENTRY-ENCRYPTED`（嵌套） | 子包加密 → 跳过 | — |

## 与 CW 写坏的关系

CW「RPF Explorer 拖放」写坏资源后，典型形态是：裸数据（`PLAIN-STORAGE`，合法）+ 内容截断/全零
（`ENTRY-CORRUPT`/`ENTRY-EMPTY`）+ 有 RSC7 头但 body 坏（`YED-BROKEN`）。
`PLAIN-STORAGE` 单靠头判定**不能**证明文件被 CW 写坏——所以它是 INFO 而不是 ERROR，避免误报。

## 实测基线

| 包 | 结果 |
|---|---|
| `C:/Softs/GTA V/update/update.rpf`（官方） | `ok`（1 条 INFO：NG 加密，正确跳过） |
| `C:/Softs/GTA V/mods/update/update.rpf`（我们的包，18:19 后） | `ok`（1401 条 INFO：嵌套加密 + 裸存储；0 ERROR；2 个 RSC7 yed deep 检查通过） |

## 尚未做（下一步）

- 目录遍历（`--all` 扫 mods\update + 所有 dlcpacks，替代 OpenIV 手点）；
- 导出哈希清单（`hashes.txt`）并与 OpenIV 的清单比对（「缺失率越少越好」的量化）；
- 裸存储 yed 的 deep 检查（现在跳过，只报 INFO）。
