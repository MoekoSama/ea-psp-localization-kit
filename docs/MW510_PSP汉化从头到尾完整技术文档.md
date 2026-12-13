# 《极品飞车：最高通缉 5-1-0》（PSP 亚版 ULAS-42031）汉化从头到尾完整技术文档

> **文档性质**：端到端全周期工程归档手册（覆盖光盘逆向、全格式解密/解压、字库造字、文本翻译与动态规划排版、APT 界面坐标补丁、EBOOT 内存池扩容、v1→v12 全部 12 项疑难排错铁证、自动化实机压测与一键复现）
> **最后更新**：2026-12-04（**v12 终版定稿**）
> **工程根目录**：`E:\deepseek-harness\nfs_psp_feasibility\`
> **原盘路径（全程只读）**：`E:\汉化工程\极品飞车系列\Need for Speed - Most Wanted - 5-1-0 (Asia).iso`
> **关联文档**：[HANDOFF-2026-12-03.md](file:///E:/deepseek-harness/nfs_psp_feasibility/HANDOFF-2026-12-03.md) · [EA_PSP_NFS移植与汉化工程经验文档.md](file:///E:/deepseek-harness/nfs_psp_feasibility/EA_PSP_NFS移植与汉化工程经验文档.md) · [MEMORY.md](file:///E:/deepseek-harness/nfs_psp_feasibility/MEMORY.md)

---

## 第一章：项目总览与最终版交付基线

### 1.1 目标版本与终版成品校验

| 项目 | 数值 / 路径 |
|---|---|
| **游戏名称** | Need for Speed: Most Wanted 5-1-0（Asia / 亚版） |
| **PSP Disc ID** | `ULAS-42031` |
| **引擎体系** | EA Canada / Team Fusion PSP 引擎（`EAGL` / `Cage` / `APT Flash UI` / `FntM` / `BIGF` / `RefPack` / `LOCH-LOCL`） |
| **原始 ISO（只读）** | `E:\汉化工程\极品飞车系列\Need for Speed - Most Wanted - 5-1-0 (Asia).iso`（`926,580,736 B`） |
| **最终版汉化 ISO（v12）** | `E:\deepseek-harness\nfs_psp_feasibility\deliver\汉化镜像\NFS_Most_Wanted_5-1-0_Asia_CHS.iso` |
| **终版 ISO 体积** | `938,541,056 B`（原盘末尾 16 扇区对齐追加 `+11,960,320 B`，原盘未改文件 LBA 零漂移） |
| **终版 ISO SHA-256** | `8BC082AE8269315D8832B59F97666731AA5361BCAF9DA46495AFFD5CA28601FA` |
| **支持运行环境** | PPSSPP（全版本）及所有已破解（CFW / HEN）PSP-1000 / 2000 / 3000 / Go / Street 真机与 PSV Adrenaline（不支持未破解官方系统 OFW，因 `EBOOT.BIN` 为解密打补丁版） |

### 1.2 最终版替换文件全清单（共 14 个文件）

| 序号 | ISO 内路径 | 原始大小 | 终版大小 | BIGF 对齐 | 作用说明 |
|---:|---|---:|---:|---:|---|
| 1 | `PSP_GAME/SYSDIR/BOOT.BIN` | `4,359,208 B` | `4,359,208 B` | — | 未加密 ELF 主程序，含 PS2 式内存池扩容补丁 |
| 2 | `PSP_GAME/SYSDIR/EBOOT.BIN` | `4,359,552 B` | `4,359,208 B` | — | 替换为与 `BOOT.BIN` 完全一致的已打补丁未加密 ELF |
| 3 | `PSP_GAME/USRDIR/bundle/bootbundle.viv` | `1,079,767 B` | `1,200,623 B` | `128` | 开机核心 zlib 捆绑包（内嵌 `realfonts.viv`、`loadingbootup.viv`、`english.loc`、`trc/be2fe/english.loc`） |
| 4 | `PSP_GAME/USRDIR/bundle/febundle.viv` | `198,061 B` | `198,062 B` | `128` | 前端组件 zlib 捆绑包（内嵌已改行距的 `pspcareerfelistbox.big`） |
| 5 | `PSP_GAME/USRDIR/frontend/backendscreens/backendscreenfonts.viv` | `3,998 B` | `26,752 B` | `128` | 后端弹窗小字库（`Kroeger8.mfn` 扩至全量 1,430 字） |
| 6 | `PSP_GAME/USRDIR/frontend/be2fe/components/pspcareerfelistbox.big` | `155,984 B` | `155,984 B` | 原位 | 生涯/改装店列表 APT 组件（行距坐标 `5/16/27 → 3/18/32`） |
| 7 | `PSP_GAME/USRDIR/frontend/fe2be/components/pspcareerfelistbox.big` | `155,984 B` | `155,984 B` | 原位 | 同上，FE→BE 过渡副本 |
| 8 | `PSP_GAME/USRDIR/frontend/be2fe/fonts/realfonts.viv` | `93,818 B` | `363,488 B` | `16` | 前端主字库包（`NFSBody12` 1430 字、`NFSPixel8` 1430 字、`NFSTitle20` 931 字 + 1:1 `FontTable.txt`） |
| 9 | `PSP_GAME/USRDIR/frontend/fe2be/fonts/realfonts.viv` | `93,818 B` | `363,488 B` | `16` | 同上，FE→BE 过渡副本 |
| 10 | `PSP_GAME/USRDIR/hud/hudenglish.viv` | `102,916 B` | `256,000 B` | `128` | 赛中 HUD 字体包（`nfsHudMain`/`nfsHudSecondary` 各 1,020 字，低于日版 311.9 KB） |
| 11 | `PSP_GAME/USRDIR/hud/loadingbootup.viv` | `111,213 B` | `160,256 B` | `128` | 加载/暂停/赛后结算驻留字库包（`NFSBody12`/`NFSBody10` 各 1,032 字；`Kroeger8`/`HelveticaNeue14` 保持原版） |
| 12 | `PSP_GAME/USRDIR/locale/english.loc` | `163,676 B` | `78,284 B` | — | 主文本表（2,601 行，UTF-16LE + 分层 DP 均衡换行） |
| 13 | `PSP_GAME/USRDIR/locale/trc/be2fe/english.loc` | `5,116 B` | `2,516 B` | — | PSP TRC 系统存档提示表（47 行，BE→FE 副本） |
| 14 | `PSP_GAME/USRDIR/locale/trc/fe2be/english.loc` | `5,116 B` | `2,516 B` | — | PSP TRC 系统存档提示表（47 行，FE→BE 副本） |

> **注**：`PSP_GAME/PARAM.SFO` 与 `PSP_GAME/USRDIR/frontend/career.viv`（英文对手名）保持 100% 原版字节未改动。

### 1.3 版本演进里程碑（v1 → v12）

| 版本 | 核心突破与解决的问题 |
|---|---|
| **v1** | 纠偏 `FntM` 像素/调色板头偏移（18/46 → 16/48），打通全量雅黑中文字库、UTF-16LE `.loc` 与 ISO 打包，冷启动进游戏成功 |
| **v2** | 锁定 PSP GU `<= 512×512` 纹理硬顶（修复「最」字花屏）；锁定 `LoadingScreenHeap` 160 KB 导致的进赛 `0xFFFFFFEC` 崩溃；引入观致 8px 与分级换行 |
| **v3–v4** | 发现 `loadingbootup.viv` 兼管加载/暂停/雷达提示；排查 4 车开赛卡死 |
| **v5** | 反汇编 `0x04ed38` 发现游戏内置原生 UTF-8 解码器，消除 `carpresets.bin` 单字节死循环，首次通过 4 车实赛 + HUD + 暂停菜单 |
| **v6–v7** | 根因定位 `DVDUMD_READ 00000000/00000004` 哨兵写入 OOM 死循环；极限裁剪字库（删去未用 `FranklinGothicDemi11`），补齐全部 11 条加载提示 |
| **v8** | 升级 DP（动态规划）最小方差均衡换行；按玩家要求还原英文对手名节省常驻内存 |
| **v9.1** | 定型视觉美学：**点阵宋体 SimSun 12px + 方正兰亭中黑 15px + 观致 8px + 原版 EA 英文/数字**；引入 `FontTable.txt` 别名复用砍掉 209 KB 常驻内存；**原位修补 `pspCareerFEListBox.apt` 坐标拉大列表行距**；全包恢复原版 BIGF `align=128` |
| **v10** | 落地 **PS2 式解密 `EBOOT.BIN` 内存池借用**（借 `Online Pool` -192 KB 补给 `LoadingScreenHeap` 与 `AipMemPool`）；`font_codec.py` 加入自动紧裁切与大陆标点底对齐；全 15 位黑名单简介 14 字紧凑收口；通过 PSP 真机完整生涯赛零卡死验证 |
| **v11** | 根据玩家真机 4 张实拍全局清零赛后（翻倍/结果/结算）与全盘短 UI 缺字；`NFSRewards` 改为 1:1 无滤波消除黄条发糊；通过 3 轮二分隔离锁定 `loadingbootup.viv` 200 KB 赛前硬顶与原版 `Kroeger8/HelveticaNeue14` 保护红线；修复 `——` 跨行与 `・→·` 间隔号 |
| **v12（终版）** | 根据玩家实机反馈修复暂停菜单「常规 - 4人 Ad Hoc 联机模式」（`main#1620`）8 行文字底部与 `△ 返回` 重叠（收口为 6 行），全部 11 条 FAQ 与严格 PSP-1000 32 MB 压测全绿收官 |

---

## 第二章：光盘解包、解密与全部专有格式深度解析

本章完整记录本工程涉及的 **8 类 PSP/EA 专有文件格式** 如何读取、解密、解压、修改与无损回封。

### 2.1 PSP ISO9660 光盘结构与「16 扇区追加补丁法」

- **实现脚本**：[build_psp_iso.py](file:///E:/deepseek-harness/nfs_psp_feasibility/work/build_psp_iso.py)
- **为何不采用 UMDGen 全盘重排？**
  - PSP 游戏（尤其 EA 作品）偶尔存在隐式 LBA 校验或音频流扇区对齐敏感问题；全盘重建 ISO 会打乱所有未改动文件的 LBA，大幅拉长构建时间且风险不可控。
- **追加补丁法工作原理**：
  1. 以流式块拷贝（1 MiB/块）复制原版 ISO 到临时文件 `*.building`，保证原盘 0..452,431 扇区内的全部未改文件（音轨、赛道模型、视频、`PARAM.SFO`）**LBA 地址 100% 零变动**。
  2. 解析 ISO9660 主卷描述符（PVD，LBA 16）与可选 Joliet 辅助卷描述符（SVD），递归遍历目录树，建立 `lowercase_path → 目录记录偏移列表` 索引。
  3. 对每个待替换文件，先将文件尾补零对齐至 **16 扇区（32 KiB = 32,768 B）** 边界（PSP UMD 底层 ECC 物理块为 16 扇区，对齐可最大化真机光驱/记忆棒读取效率），再写入新文件数据并补零至 2048 B 扇区尾。
  4. 原位更新该文件在所有目录树（PVD + SVD）中对应目录记录的 **Extent LBA**（偏移 `+2` LE + `+6` BE）与 **Data Length**（偏移 `+10` LE + `+14` BE），同时更新 PVD/SVD 的 **Volume Space Size**（总扇区数，偏移 `+80` LE + `+84` BE）。
  5. **回读双重守护校验**：重新用解析器打开成品 ISO，逐一读取全部 14 个替换文件并与源文件做 **全字节 SHA-256 比对**，同时校验未改关键文件（如 `PSP_GAME/PARAM.SFO`）的 LBA 与 SHA-256 与原盘逐字节一致，确认无误后原子重命名落地。

---

### 2.2 `EBOOT.BIN` 与 `BOOT.BIN` 如何解密与修改

#### 2.2.1 为什么不需要破解 Kirk 加密密钥？
- 零售 PSP 光盘上的 `PSP_GAME/SYSDIR/EBOOT.BIN` 经过索尼 Kirk 硬件加密（文件头为魔数 `~PSP`，大小 `4,359,552 B`），直接用十六进制编辑器打开全是密文，无法定位代码指令。
- **关键突破（2005–2006 早期 PSP 光盘的黄金特性）**：EA 在《最高通缉 5-1-0》亚版光盘中保留了索尼 SDK 打包阶段生成的**完全未加密原始 ELF/PRX**——即同目录下的 **`PSP_GAME/SYSDIR/BOOT.BIN`**（大小 `4,359,208 B`，文件头为标准 `\x7fELF`）！
- 校验方法：
  - 读取 `BOOT.BIN` ELF 头：`e_type = 0xFFA0`（索尼 PSP 可重定位 PRX 模块）、`e_entry = 0xDAC`、`phoff = 0x34`、`p_vaddr = 0x0`。
  - 通过 PPSSPP 内存转储与 `BOOT.BIN` 节区字节比对，确认加密的 `EBOOT.BIN` 解密后与光盘里的 `BOOT.BIN` **指令、字符串与重定位表 100% 同源**。
  - 若遇到像后期作品（如某些 2007+ 游戏）把 `BOOT.BIN` 填零的情况，则只需在 PPSSPP 中开启「转储已解密 EBOOT」或用 `PRXDecrypter` / `pspsdk` 工具将 `~PSP` 解密为 `\x7fELF` 即可无缝接入同一套流程。

#### 2.2.2 虚拟地址与文件偏移的精确换算
- `mw510_boot.bin` 的第一个 `PT_LOAD` 程序头中：`p_offset = 0x100`，`p_vaddr = 0x00000000`。
- 运行时 PSP 内核将主模块加载到用户内存起始基址 `base = 0x08804000`。
- 因此三套地址换算关系极为简洁：
  - **文件偏移** `file_offset = elf_vaddr + 0x100`
  - **运行时内存地址** `runtime_addr = 0x08804000 + elf_vaddr`
  - 例如：`LoadingScreenHeap` 创建代码位于 `elf_vaddr = 0x0ce104`，对应 `mw510_boot.bin` 文件偏移 `0x0ce204`，对应运行时 PC `0x088d2104`。

#### 2.2.3 如何定位并安全修改 MIPS 内存池常量
1. **定位字符串**：在 `mw510_boot.bin` 的 `.rodata` 段搜索内存池名称（如 `"LoadingScreenHeap"` 在 `0x2dbaf0`，`"Online Pool"` 在 `0x2dd810`）。
2. **反查交叉引用与核心分配器**：
   - 全文件扫描 `lui + addiu` 组合指向目标字符串地址的调用点，找到两个核心内核封装函数：
     - `CreateHeap(parent, name, size, ...)` = `0x0001e7e8`（`jal` 机器码 `0x0c0079fa`）
     - `AllocPool(...)` = `0x0001ec2c`（`jal` 机器码 `0x0c007b0b`）
   - 编写 [list_all_heaps.py](file:///E:/deepseek-harness/nfs_psp_feasibility/work/list_all_heaps.py) 扫描全程序所有对 `0x0c0079fa` 和 `0x0c007b0b` 的调用，立刻列出全游戏所有硬编码堆/池名称与尺寸（详见第五章）。
3. **MIPS 带符号 16 位立即数计算规则（极易算错！）**：
   - MIPS 的 `addiu rt, rs, imm` 会对 16 位 `imm` 做**符号扩展**（`imm >= 0x8000` 时相当于减去 `0x10000 - imm`）。
   - **实例 1（`LoadingScreenHeap` 改 416 KB = `0x068000`）**：
     - `0x068000 = 0x070000 + (-0x8000)`
     - `0x0ce104`（foff `0x0ce204`）：`lui a2, 0x0007` → `0x3c060007`（原 `0x3c060003`）
     - `0x0ce11c`（foff `0x0ce21c`，`jal` 延迟槽）：`addiu a2, a2, -0x8000` → `0x24c68000`（原值即 `-0x8000`）
   - **实例 2（`AipMemPool` 改 3.72 MB = `0x3b8000`）**：
     - `0x3b8000 = 0x3c0000 + (-0x8000)`
     - `0x04ee34`（foff `0x04ef34`）：`lui a0, 0x003c` → `0x3c04003c`（原 `0x3c040037`）
     - `0x04ee3c`（foff `0x04ef3c`）：`addiu a2, a0, -0x8000` → `0x24868000`（原 `0x2486b000` = `-0x5000`，即 `0x370000 - 0x5000 = 0x36b000`）
   - **实例 3（`Online Pool` 缩至 64 KB = `0x010000`）**：
     - `0x1c5084`（foff `0x1c5184`，`jal` 延迟槽）：`lui a2, 0x0001` → `0x3c060001`（原 `0x3c060004` = `256 KB`）
4. **PRX 重定位表检查**：池尺寸属于纯标量常量而非指针，不在 `.rel.sceStub` / `PT_LOPROC` 重定位表内，直接原位改写字节即可，且需同时写入 `SYSDIR/EBOOT.BIN` 与 `SYSDIR/BOOT.BIN`。

---

### 2.3 EA `BIGF` / `BIG4` 归档与 `u32 + zlib` 捆绑包（`.viv` / `.big`）

- **实现脚本**：[big_parse.py](file:///E:/deepseek-harness/nfs_psp_feasibility/work/big_parse.py)
- **两层包装形式**：
  1. **明文 `BIGF` / `BIG4` 归档**（如 `realfonts.viv`, `loadingbootup.viv`, `hudenglish.viv`, `backendscreenfonts.viv`, `pspcareerfelistbox.big`）：
     - 文件头 16 字节：
       - `0x00..0x03`: 魔数 `b"BIGF"` 或 `b"BIG4"`
       - `0x04..0x07`: `u32 LE` 总文件长度（部分变体为 BE，解析器自动判定）
       - `0x08..0x0B`: `u32 BE` 条目数 `count`
       - `0x0C..0x0F`: `u32 BE` 头部总长（首个数据区起始偏移）
     - 条目表紧随其后，每项为：`u32 BE offset` + `u32 BE size` + `NUL-terminated ASCII path`。
  2. **`u32 + zlib` 外壳捆绑包**（如 `bundle/bootbundle.viv`, `bundle/febundle.viv`）：
     - 前 4 字节：`u32 LE` 解压后原始字节长度；
     - 第 5 字节起：标准 `zlib` 压缩流（魔数 `0x78 0x9C` 或 `0x78 0xDA`）；
     - 解压后内部即为一个完整的 `BIGF` 归档！
     - 重打包流程：`zlib.decompress(raw[4:])` → 替换内部 `BIGF` 条目（按 `align=128` 重排） → `struct.pack("<I", len(new_big)) + zlib.compress(new_big, level=9)`。
- **关键工程红线**：
  1. **严守原版 `align=128` 对齐**：MW510 原盘中 `bootbundle.viv`、`febundle.viv`、`loadingbootup.viv`、`hudenglish.viv`、`backendscreenfonts.viv` 内每个文件偏移全部是 **128 字节整数倍**（适配 PSP 64B 缓存行与 DMA 突发读取），若图省事按 `align=16` 重打会破坏对齐假设；为此专门编写 [verify_alignments_v9.py](file:///E:/deepseek-harness/nfs_psp_feasibility/work/verify_alignments_v9.py) 强制断言全部重打包文件 `new_align >= orig_align`。
  2. **副本必须同步替换**：游戏冷启动从 `bundle/bootbundle.viv` 读 `realfonts.viv` / `loadingbootup.viv` / `english.loc`，切菜单/回前端时还会从 `USRDIR/` 散文件或 `febundle.viv` 读取，**散文件与 bundle 副本必须双双更新**。

---

### 2.4 EA `RefPack (0x10FB)` LZ77 压缩算法解析与重压缩

- **实现脚本**：[refpack.py](file:///E:/deepseek-harness/nfs_psp_feasibility/work/refpack.py)
- **适用范围**：`loadingbootup.viv`、`hudenglish.viv`、`backendscreenfonts.viv` 内部的所有 `.mfn` 字库在归档前均经过 EA 专有 **RefPack（QFS）LZ77** 压缩；而 `realfonts.viv` 内部 `.mfn` 为未压缩明文。
- **文件头判定与格式**：
  - 魔数检测：`b[1] == 0xFB` 且 `b[0] in (0x10, 0x11, 0x90, 0x91)`（本作为 `0x10 0xFB`）。
  - 紧随 2 字节魔数之后是 **3 字节大端无符号整数**（当 `b[0] & 0x80 == 0` 时），表示解压后的精确字节长度（如 `0x10 0xFB 0x01 0xEC 0xB0` → `126,128 B`）。
- **4 类控制指令位级解码**：
  1. **2 字节短引用（`0x00 <= b0 <= 0x7F`）**：读 `b1`；`lit_len = b0 & 0x03`，`copy_len = ((b0 >> 2) & 0x07) + 3`（3..10B），`dist = ((b0 & 0x60) << 3) + b1 + 1`（1..1024B）。
  2. **3 字节中引用（`0x80 <= b0 <= 0xBF`）**：读 `b1, b2`；`lit_len = (b1 >> 6) & 0x03`，`copy_len = (b0 & 0x3F) + 4`（4..67B），`dist = ((b1 & 0x3F) << 8) + b2 + 1`（1..16384B）。
  3. **4 字节长引用（`0xC0 <= b0 <= 0xDF`）**：读 `b1, b2, b3`；`lit_len = b0 & 0x03`，`copy_len = ((b0 & 0x0C) << 6) + b3 + 5`（5..1028B），`dist = ((b0 & 0x10) << 12) + (b1 << 8) + b2 + 1`（1..131072B）。
  4. **纯字面量 / 终止符（`0xE0 <= b0 <= 0xFF`）**：
     - `0xE0..0xFB`：连续拷贝 `((b0 & 0x1F) + 1) * 4` 字节字面量（4..112B）；
     - `0xFC..0xFF`：终止符，拷贝剩余 `b0 & 0x03`（0..3B）字面量后结束。
- **重压缩与验证**：
  - 不能使用「全字面量假压缩」（体积会膨胀且触发 `LoadingScreenHeap` 溢出），`refpack.py` 实现了基于 3 字节滚动哈希链的真 LZ77 压缩器，实测 1-bit 点阵宋体 `126 KB` 可压至 `45 KB`（压缩比 35%！），每次压缩完毕立刻调用 `decompress(comp) == orig` 做字节级往返断言。

---

### 2.5 `LOCH / LOCL` 本地化文本二进制格式

- **实现脚本**：[build_loc.py](file:///E:/deepseek-harness/nfs_psp_feasibility/work/build_loc.py)
- **二进制布局**：
  1. **`LOCH` 块（固定 20 B）**：`b"LOCH"` + `u32 LE 20` + `u32 0` + `u32 1` + `u32 20`（构建时直接保留原文件前 20 B）。
  2. **`LOCL` 块**：
     - `+0x00`: `b"LOCL"`
     - `+0x04`: `u32 LE locl_len`（整个 `LOCL` 块总长，4 字节对齐）
     - `+0x08`: `u32 LE 0`
     - `+0x0C`: `u32 LE count`（字符串总条数：`main` = 2,601、`trc` = 47）
     - `+0x10`: `count × u32 LE` 偏移表（每项均为**相对于 `LOCL` 起始处**的字节偏移）
     - 偏移表之后为字符串池：每条字符串按 **UTF-16LE** 编码并以 `0x00 0x00` 结尾，池尾补零对齐到 4 字节边界。
- **天然优势**：因为是原生 UTF-16LE，所有中文字符、全角标点、版权符 `©™` 直接写入标准 Unicode 码位即可，无需做任何码表映射或双字节扩容 hack！

---

### 2.6 EA `FntM` PSP 字库格式位级解剖

- **实现脚本**：[font_codec.py](file:///E:/deepseek-harness/nfs_psp_feasibility/work/font_codec.py)
- **整体结构**：`[FntM 主头]` → `[字形记录表]` → `[TAR 32B 头 + 像素子头 16B + 像素数据]` → `[CLUT 48B 头 + 调色板数据]`。
- **核心偏移与关键踩坑定论**：

| 区块 | 偏移 / 长度 | 含义与避坑说明 |
|---|---|---|
| **主头** | `0x00..0x03` | 魔数 `b"FntM"` |
| | `0x10` (`u16`) | `count` 字形总数 |
| | `0x12` (`u8`) / `0x13` (`u8`) | **`asc`（上升部）/ `desc`（下降部）** —— 加载页与部分渲染器直接用 `asc + desc` 决定换行行距！ |
| | `0x1C` (`u32`) | `pix_block_off = tar_off + 32` |
| | `0x24` (`u8`) | `line_h` 行高（调整行距时需同步把增量加到 `desc` 而保持 `asc` 不变，避免单行按钮垂直偏心） |
| | `0x30` (`u32`) | `tar_off`（`TAR ` 块起始偏移） |
| **字形表** | 每项 **16 B** 或 **12 B** | 自动检测步长（验证 `count` 条 `u16 codepoint` 严格升序）。字段含：`ch (u16)`、`u/v (u16)` 图集坐标、`w/h (u8)` 字形宽高、`xoff/yoff (i8)` 偏移、`adv (u8)` 步进宽 |
| **`TAR` 头** | **32 B** | `tar_off .. tar_off + 32` |
| **像素子头** | **16 B**（绝非 18 B！） | `+0x00` 类型码（`0x5c` = 4bpp、`0x5d` = 8bpp），`+0x04` 宽高 `u16 tex_w, tex_h`。早期误作 18 B 会使原版 4bpp 英文字母错位 4px 竖劈！ |
| **像素数据** | 线性无 Swizzle | `0x5c` 为**低半字节在前** 4bpp（`even = byte & 0x0F`, `odd = byte >> 4`）；`0x5d` 为线性 8bpp；**宽高严禁超过 PSP GU 硬件硬顶 `512 × 512`** |
| **CLUT 块** | **48 B 头**（绝非 46 B！）+ 调色板 | 4bpp 占 `16 × 4 B = 64 B` RGBA；8bpp 占 `256 × 4 B = 1,024 B` RGBA |

- **4 种调色板处理模式（自动识别）**：
  1. `mono4`（4bpp 纯白透明渐阶，如 `NFSBody12` / `NFSTitle20` / `NFSPixel8` / `load_nfsbody*`）：重建单调 `0..15` 纯白 Alpha 阶梯，彻底避免原版非单调调色板造成反色毛边。
  2. `pal4`（4bpp 带黑阴影或彩色，如 `nfsHudSecondary`）：保留原调色板与非零 `bg_idx`，先合成 1px 阴影再按 RGBA 欧氏距离匹配最近色槽。
  3. `slot8`（8bpp 含高彩图标，预留给 Carbon `BD11`）：完整保留原版 `0..239` 彩色按键图标槽，汉字写入 `240..255`。
  4. `pal8`（8bpp 256 色，如 `nfsHudMain`）：提取最亮前景 RGB 预计算 256 级 Alpha 查找表映射。

---

### 2.7 EA APT Flash UI（`.apt`）与 `FontTable.txt`

1. **`FontTable.txt`（位于 `realfonts.viv` 内）**：
   - CSV 格式，共 11 列：`flash字体名, flash字号, realfont字体名, realfont字号, x偏移, y偏移, x缩放, y缩放, 按键x偏移, 按键y偏移, 滤波模式(0=邻近/1=双线性)`。
   - **终版最优配置**：
     ```csv
     NFSBody10,	10, 	NFSBody12, 	12,	2.0, 5.0,	1.0, 1.0,	0.0, 0.0,	0
     NFSBody12,	12, 	NFSBody12, 	12,	2.0, 5.0,	1.0, 1.0,	0.0, 0.0,	0
     NFSPixel8,	8, 	NFSPixel8, 	8,	1.0, 4.0,	1.0, 1.0,	0.0, 0.0,	0
     NFSTitle20,	20, 	NFSTitle20, 	20,	0.0, 5.0,	1.0, 1.0,	0.0, 0.0,	0
     NFSRewards,	15, 	NFSTitle20, 	20,	0.0, 3.0,	1.0, 1.0,	0.0, 0.0,	0
     ```
   - 效果：`NFSBody10` 与 `NFSRewards` 仅需放 4–8 KB 的纯 ASCII 占位 stub，真正渲染 100% 指向 `NFSBody12` 与 `NFSTitle20`，直接砍掉近 **200 KB** 前端常驻内存，且全部 `1.0x` 无滤波保证每个汉字像素级锐利！
2. **`.apt` 二进制原位坐标修改（零体积变化）**：
   - 针对 `pspCareerFEListBox.big` 内部 `.apt`：
     - 搜索 NUL 结尾实例名 `txt0`..`txt5` 及阴影层 `txt0_BG`..`txt5_BG` 共 12 个字符串的字节偏移；
     - 在 `.apt` 内按 4 字节对齐搜索引用该字符串偏移的指针 `off4`，验证 `base = off4 - 0x34` 处 `u32 == 3`（`PlaceObject` 类型）；
     - 结构体 `base + 36`（`+0x24`）即为 `float32 ty` 纵坐标！原位将三行纵坐标从 `5.0 / 16.0 / 27.0`（11px 间距）改为 **`3.0 / 18.0 / 32.0`（15px 间距，+4px 行距）**，文件长度严格保持 `155,984 B` 不变，无需重建任何 `.apt` 指针表。

---

### 2.8 `career.viv :: carpresets.bin` 与过场字幕调研结论

- **对手车手名（`carpresets.bin`）**：逆向 `BOOT.BIN` `0x04ed38..0x04ed60` 证实游戏对 16 B 定长对手名字段内置了**原生 UTF-8 → UTF-16 解码器**（实测 v5 写入标准 UTF-8 中文车手名完美运行）；后按玩家个人审美及省内存需求，终版保持 `career.viv` 原版英文对手名不动。
- **过场字幕**：MW510 本身无剧情 FMV 与字幕系统（选项表 `mpoptions.big` 仅含音乐/音效音量）；同系列 Carbon OTC 虽含 10 段 `video_00..09.pmf` + `.stf` 时间轴且 `EBOOT` (`0x192d3c`) 有 `video_XX<Lang>.loc` 加载逻辑，但亚版光盘完全缺失所有 `.loc` 字幕文件且无菜单开关，已明确记录备查。

---

## 第三章：文本提取、翻译校对与动态规划排版工程

### 3.1 文本全量资产与保护规范

- **翻译底稿**：[MW510_中英对照_已译.json](file:///E:/deepseek-harness/nfs_psp_feasibility/deliver/文本/json/MW510_中英对照_已译.json)
- **术语总表**：[术语表与专名对照.json](file:///E:/deepseek-harness/nfs_psp_feasibility/deliver/文本/json/术语表与专名对照.json)
- **统计规模**：共 **2,695 行**（`main` 2,601 行 + `trc_be2fe` 47 行 + `trc_fe2be` 47 行），其中 **2,572 行可译文本 100% 翻译并独立校对完成**，其余 123 行（`num` / `ctrl` / `empty` / `placeholder`）原样保留。
- **严格校验项**：
  - 完整保留所有控制符与格式占位符：`#A` / `#B` / `#C`（制作人员名单居中/大字标签）、`%d` / `%s` / `%0.2f`、动态替换标签 `<TN>`（赛道名）/`<BN>`（Boss 名）/`<LP>`（圈数）/`<TM>`（时间）/`<NR>`（场次）；
  - 保留全部真实车型与赛道英文专名，统一默认城市为 `石港市`（`main#754`）、默认车手名为 `艾迪`（`main#755`）、`UNRANKED` → `未上榜`；
  - 清除汉字与数字之间多余空格（正则 `([\u4e00-\u9fff])\s+([0-9]+...)\s+([\u4e00-\u9fff])`），防止 EA 空格换行器把 `100` 孤立甩到下一行；
  - 标题画面版权 `main#1730` 固定为单行 `© 2005 Electronic Arts Inc. 保留所有权利。`；未上榜占位 `main#1274`（`--`）改为空格消除黑名单总览旁的难看短横。

### 3.2 为什么必须写「DP 动态规划均衡换行」？

- **引擎限制**：反汇编 `0x2b48c` 确认 EA APT 英文槽的内置自动换行器**只认空格（`0x20`）**，遇到无空格连续中文不会在字间自动换行，必须由构建脚本依据实际字库像素步进宽（`adv_map`）预先插入 `\r\n`。
- **普通贪心换行的三大痛点**：
  1. 末行常常只剩 1–2 个「孤字」；
  2. 容易把标点（`，。！？`）放到行首，或把双破折号 `——` 劈成两半；
  3. 一旦预插宽度比该界面 Flash `TextField` 宽了哪怕 1 像素，APT 会先硬折一行再读到 `\r\n` 再换一行，立刻产生刺眼的「双倍空行」。
- **终版两阶段 DP 算法（`build_loc.py :: wrap_cjk_line`）**：
  1. **原子分词**：正则 `TOKEN_RE` 将控制码、`——`、`……`、连续英文/数字整体视为不可拆分原子，并把 `NO_LINE_START`（`，。、：；！？）》】”’…·,.!?;:)]}%~`）黏附到前一词尾、把 `NO_LINE_END`（`（《【“‘([{`）黏附到后一词头。
  2. **第一阶段 DP**：求出在不超出 `max_px` 下的**最少行数 `K_min`**，计算理想均匀行宽 `ideal_w = total_w / K_min`。
  3. **第二阶段 DP**：在严格不超过 `K_min` 行的所有断行方案中，最小化目标代价函数：
     - 平方不齐度 `(w - ideal_w)²`（让每行长度工整平齐）；
     - 孤行重罚（`w < 0.38 × ideal_w` 时 `+4000`）；
     - 自然标点微奖（非末行以 `，。、：；！？）】”’…— ` 结尾时 `-180`）。

### 3.3 五档容器像素宽预算与专项覆盖表

| 容器档位 | 宽度预算（约字数） | 适用范围 |
|---|---|---|
| **窄弹窗档** | `popup_px = 156 px`（~13 字） | 含 `DIALOG_KEYWORDS` 的警告/覆盖/删除/退出/存档确认弹窗 |
| **改装说明 & 黑名单档** | `174 px`（~14 字） | 性能/外观改装件说明 `main#2028..2225` 与全部 15 位黑名单简介 `main#1278..1292` |
| **常规分栏档** | `panel_px = 228 px`（~19 字） | 11 条加载提示与暂停常见问题（FAQ）、模式说明 |
| **全宽屏档** | `wide_px = 288 px`（~24 字） | 开机 PSA 免责声明 `main#1658/#1659`、全部 `trc_*` 记忆棒提示与超长文本 |
| **人工精修覆盖（`MW510_OVERRIDES`）** | 逐行定版 | 翻倍弹窗 `main#1224/1226/1227`（零断词）、`main#1620`（4人 Ad Hoc FAQ 严格 6 行不压 `△ 返回`）、`main#1274`（去 `--`）、`main#1730`（单行版权） |

---

## 第四章：字体美学定型、渲染调优与全盘字库配置

### 4.1 终版字体组合与选型依据

经过 **微软雅黑 → 融合像素 12px → 点阵宋体 + 方正兰亭中黑 + 观致 8px** 三代实机对比，终版定型为：

1. **正文 / 列表 / 加载 / 暂停 / 结算**：**Windows 系统点阵宋体 `C:\Windows\Fonts\simsun.ttc` 12px**
   - 理由：FreeType 在 12px 下直接命中 `simsun.ttc` 内嵌 EBDT/EBLC **真 1-bit 手工点阵宋体**，在 PSP 480×272 低分屏上笔画横平竖直、零虚边、GBK 覆盖率 100%，且 1-bit 位图让 RefPack 压缩率飙升至 ~35%。
2. **大标题 & 奖励横幅 & 赛中 HUD**：**方正兰亭中黑 `work/fonts/FZLanTingZhongHei_GB18030.ttf`**（`msyhbd.ttc` 兜底 `©™・`）
   - 理由：15px 标题字重饱满、字面平齐、极具主机大作视觉冲击力；赛中 HUD（12px / 11px 带 1px 阴影）在高速动态画面下辨识度极佳。
3. **极窄 8px 性能条 & 后端小字**：**观致 8px `work/fonts/GuanZhi-8px.ttf`**（`8×7` 纯 1-bit）
   - 理由：完美匹配 `careerPerfParts.apt` 里 8px 行距的「最高速度 / 操控 / 加速性能」，彻底告别纵向叠字。
4. **全盘英文与数字（`replace_ascii=False`）**：
   - 全部保留原版 EA 紧凑竞速英文与数字，既保留原作风格，又防止宽体中文字数字撑破「花费：20,000 / 现金：22,000」等紧凑横槽。

### 4.2 三大像素级渲染黑科技（均固化于 `work/font_codec.py`）

1. **自动透明边紧裁切（Tight Cropping）**：
   - 写入图集前自动裁剪每个字形四周 `bits == bg_idx` 的空行/空列并同步补偿 `xoff += tx0, yoff += ty0`。
   - 收益：消去 SimSun 12px 每个字右侧自带的 1 列全空白（`12×12 → 11×12`）及 `。` 底部的 1 行空白，**0 损画质直接节省 15%–20% 图集高度与显存**。
2. **大陆规范中文标点底对齐**：
   - SimSun 12px 在默认基线下，`，。、：；！` 底边比汉字浮高 2–3px。
   - 做法：先取样本汉字（`国/中/多/车/赛`）实测墨迹最底行 `hanzi_bottom`，对 `，。、：；！？` 紧裁切后强制设为 `yoff = hanzi_bottom - gh_eff`，实机标点与汉字底边像素级平齐！
3. **双通道行距同步**：
   - `FntM` 内部同步把 `line_h` 增量（`12 → 15`, `+3`）写入 `desc` 而保持 `asc` 不变；
   - 对独立 `TextField` 列表（`pspCareerFEListBox.apt`）直接原位修改 12 个 `PlaceObject.ty`（`5/16/27 → 3/18/32`），**保留 12px 大字同时多出 4px 呼吸行距**。

### 4.3 终版全盘 6 套活跃字库精确规格表

| 容器文件 | 字库名 | 字体源 / 字号 | 格式 | 纹理尺寸 | 字数 | 未压缩大小 | 短 UI 缺字 |
|---|---|---|---|---|---:|---:|---:|
| `realfonts.viv`（be2fe/fe2be） | `NFSBody12.mfn`（兼供 `NFSBody10`） | SimSun 12px | `mono4` | `512×424` | **1,430** | `126,112 B` | **0**（全库 0） |
| `realfonts.viv`（be2fe/fe2be） | `NFSTitle20.mfn`（兼供 `NFSRewards` 1:1） | 方正兰亭中黑 15px | `mono4` | `512×464` | **931** | `134,080 B` | **0** |
| `realfonts.viv`（be2fe/fe2be） | `NFSPixel8.mfn` | GuanZhi 8px | `mono4` | `512×178` | **1,430** | `68,848 B` | **0**（全库 0） |
| `backendscreenfonts.viv` | `Kroeger8.mfn` | GuanZhi 8px | `mono4` | `512×178` | **1,430** | `68,848 B` | **0**（全库 0） |
| `hud/loadingbootup.viv` | `NFSBody12.mfn` | SimSun 12px | `mono4` | `512×300` | **1,032** | `89,584 B` | **0** |
| `hud/loadingbootup.viv` | `NFSBody10.mfn` | SimSun 12px | `mono4` | `512×294` | **1,032** | `88,048 B` | **0** |
| `hud/hudenglish.viv` | `nfsHudMain.mfn` | 方正兰亭中黑 12px | `pal8` | `512×344` | **1,020** | `189,728 B` | **0** |
| `hud/hudenglish.viv` | `nfsHudSecondary.mfn` | 方正兰亭中黑 11px+影 | `pal4` | `512×332` | **1,020** | `97,632 B` | **0** |

> 注：`hud/loadingbootup.viv` 内的 `Kroeger8.mfn` 与 `HelveticaNeue14.mfn` 以及 `realfonts.viv` 内未使用的 `FranklinGothicDemi11.mfn` 保持原版未修改。

---

## 第五章：全流程 12 项实战疑难故障与解决方案实录

这是本工程最核心的排错沉淀，按时间顺序完整记录每一个真机/模拟器踩坑的现象、根因证明与最终解法：

### 问题 1：`FntM` 4bpp 原版英文字母竖向劈裂错位 4 像素
- **现象**：v1 早期打包后，未替换的原版英文字母（如 `A/B/C`）发生横向错行与竖向撕裂。
- **根因**：早期脚本将 `FntM` 像素子头长度误设为 `18 B`、CLUT 头设为 `46 B`，导致 4bpp 像素解码起始多偏移了 2 字节（即 4 个 4bpp 像素）。
- **解法**：核对原盘多种字库后修正为 **`PIXEL_HEADER = 16`、`CLUT_HEADER = 48`**，同步修复 4bpp (`0x5c`) 与 8bpp (`0x5d`) 原版字形回读。

### 问题 2：大标题「最」字出现花块乱码
- **现象**：主界面「最高通缉」等标题底行字符（`NFSTitle20` 的「最」字，位于图集 `y=511`）渲染成花屏噪点。
- **根因**：**PSP GU 图形硬件单张纹理宽高硬顶为 `512 × 512`**，图集高度一旦超过 512 像素即越界回绕。
- **解法**：在 `build_all_assets.py` 中写入硬断言 `assert meta["tex_w"] <= 512 and meta["tex_h"] <= max_tex_h`，并结合紧裁切确保全部字库高度严格 `<= 512`。

### 问题 3：首次进入比赛瞬间 `0xFFFFFFEC` 空指针崩溃
- **现象**：v1 刚能冷启动主菜单，一点开始比赛即在 PPSSPP 报 `Bad memory access: ffffffec`。
- **根因**：反汇编 `BOOT.BIN` `0x0ce118` 发现加载界面的 `LoadingScreenHeap` 硬编码仅 **`0x28000`（160 KB）**；v1 把 `loadingbootup.viv` 打到 445 KB 导致堆分配返回 `NULL (0x0)`，EA 内存管理器访问块头 `ptr - 0x14` 即读 `0xFFFFFFEC` 崩溃。
- **解法**：早期先压缩 `loadingbootup.viv` 体积，后期在 v10/v11 中结合解密 `EBOOT.BIN` 将 `LoadingScreenHeap` 扩容至 `0x68000`（416 KB）。

### 问题 4：汉化对手名后 4 车开赛直接卡死
- **现象**：v3/v4 将 `career.viv :: carpresets.bin` 的 43 个对手名改成单字节 `0xA1..0xFE` 别名后，主菜单正常但一进 4 车比赛立即死锁。
- **根因**：A/B 对比 + 反汇编 `0x04ed38..0x04ed60` 发现，引擎对 `carpresets.bin` 内置了**原生 UTF-8 → UTF-16 解码器**；喂入非法单字节高位导致解码器陷入死循环。
- **解法**：改写为标准 UTF-8 后 4 车开赛立刻畅通无阻（v5 实测验证）；后续在 v8 按玩家要求恢复 `career.viv` 原版英文对手名以腾出额外内存。

### 问题 5：加载页、暂停菜单与雷达热度提示大面积缺字
- **现象**：v2 虽然能进比赛，但加载提示、赛中「通缉热度上升」、暂停菜单「暂停菜单/重新开始/退出」出现漏字。
- **根因**：全盘扫描 `BOOT.BIN` 字符串表发现，`HudManager` 与 `BackendScreenManager` 并不读 `realfonts.viv`，而是直接复用开机就驻留在内存里的 **`hud/loadingbootup.viv`**！
- **解法**：将加载提示、操作说明、暂停菜单与赛后结算全量纳入 `loadingbootup.viv`。

### 问题 6：游玩一段时间后整机卡死，日志每秒刷 `DVDUMD_READ 00000000 / 00000004`
- **现象**：真机和 PPSSPP 游玩 5–10 分钟（尤其逛安全屋多车预览 + 黑名单 + 改装店 + 退赛切换加载图后）整机画面冻死；PPSSPP 日志每隔精确 **1.000 秒** 重复报错：
  ```
  DVDUMD_READ E[MEMMAP]: Bad memory access detected and ignored: 00000000
  DVDUMD_READ E[MEMMAP]: Bad memory access detected and ignored: 00000004
  ```
- **根因（反汇编 `0x041aac..0x041d00` 铁证）**：
  1. `DVDUMD_READ` 异步读盘线程向堆申请读盘缓冲区，因前端 `AipMemPool`（原 3.42 MB）或 `LoadingScreenHeap`（原 160 KB，单张 `loadingquick3.viv` 就占 81.3 KB！）耗尽而拿到 `NULL (0x0)`；
  2. 读盘前线程向 `0(buf)` / `4(buf)` 写入调试哨兵 `0xDEADBEEF` / `0xBBCCAA11` 触发空指针写入；
  3. 紧接着 `sceIoReadAsync(fd, 0, size)` 返回 `EINVAL`，线程调用 `sceKernelDelayThread(1000ms)` 无限死循环重试，整机假死！
- **三管齐下根治解法**：
  1. **资源瘦身**：`FontTable.txt` 别名复用砍掉 ~200 KB 常驻字库，跳过未使用 `FranklinGothicDemi11.mfn`，开启紧裁切；
  2. **恢复原版 BIGF `align=128` 对齐**；
  3. **PS2 式 `EBOOT.BIN` 借池扩容**：从开机即常驻但已停服的 `Online Pool`（`0x1c5084`，256 KB → 64 KB）借出 **-192 KB**，分别把 `LoadingScreenHeap` 扩到 **416 KB**（`0x68000`）、`AipMemPool` 扩到 **3.72 MB**（`0x3b8000`）。玩家在 PSP 真机长时游玩再未出现一次卡死！

### 问题 7：改装店性能条文字重叠 & 列表上下挤在一起
- **现象**：性能改装页右侧「最高速度/操控/加速性能」上下压字；左侧两行列表项（如「原厂默认 / 已拥有」）字贴字，缩小字体又看不清。
- **根因**：性能条行距仅 8px；左侧列表项由两个独立 `TextField`（`txt0`, `txt1`）堆叠而成，改 `FntM.line_h` 对独立文本框间距无效。
- **解法**：性能条 `NFSPixel8` 换用纯 1-bit `GuanZhi-8px`（`8×7`）；对 `pspCareerFEListBox.apt` 做二进制原位坐标补丁（12 个 `PlaceObject.ty` 从 `5/16/27 → 3/18/32`），保留 12px 大字同时多出 4px 行距！

### 问题 8：改装说明与黑名单 13/12 号简介出现诡异大空白行与超框
- **现象**：黑名单 13 号维克托、12 号伊兹与部分性能改装件说明每两行中间莫名冒出一整行大空行，导致底部文字冲出半透明黑框。
- **根因**：原 `panel_px=228` 超出了这两个界面 `TextField` 的实际宽度（~180px），APT 强制自动折行后又遇到我们插入的 `\r\n` 再换一行，叠加成双倍空行。
- **解法**：在 `build_loc.py` 中将 `main#2028..2225` 与 `main#1278..1292` 统一划入 **`174px`（~14 字）紧凑档**，所有 15 位黑名单简介均规整落在框内。

### 问题 9：逗号句号浮在半空、双破折号跨行、`・` 渲染为空白
- **现象**：SimSun 12px 下 `，。` 偏高像在文字中间；`main#1280` 出现 `行吧— / —继续`；`文斯・基利克` 中间空白。
- **解法**：`font_codec.py` 加入 `hanzi_bottom` 标点底对齐；`build_loc.py` `TOKEN_RE` 加入 `——|……|` 原子保护；`TIGHT_REPLACEMENTS` 将 `・` 规范为 `·`。

### 问题 10：真机实拍赛后「翻倍或归零」「比赛结果」「积分结算」大面积缺字 & 奖励黄条发糊
- **现象**：v10 真机通关首场生涯赛后，赛后弹窗显示 `车可取更与奖励……` / `在奖：` / `一本！一？` / `名：` / `单：` / `获：`，且奖励页 4 条黄色笔刷横幅文字发虚偏扁。
- **根因**：三大赛后界面全部走 `hud/loadingbootup.viv :: NFSBody10`（仅 263 字）与 `NFSBody12`（仅 638 字）；奖励黄条因 `FontTable.txt` 对 `NFSRewards` 设为 `0.8, 0.8, filter=1` 双线性缩小导致发糊。
- **解法**：`load_nfsbody10/12` 双双扩充至 **1,032 字**，`NFSTitle20` 扩至 931 字、`hudenglish.viv` 扩至 1,020 字，`NFSRewards` 改为 **`1.0, 1.0, filter=0, y_offset=3.0`**，全部实拍问题一次清零。

### 问题 11：v11 扩容加载字库时再度触发进赛 `0xFFFFFFEC`（3 轮二分铁证）
- **现象**：v11 初版尝试把 `loadingbootup.viv` 内 4 套字库全部扩到 1,430 字（`fonts_raw = 329 KB`）且把 `LoadingScreenHeap` 提到 480 KB，结果在 PSP-1000 和 PSP-2000（64 MB）上都在点「准备好开赛了吗？→ X」瞬间再现 `0xFFFFFFEC`！
- **根因查明（科学二分法）**：
  1. **为何 PSP-2000 也爆？** 2005 年游戏 `PARAM.SFO` 无 `MEMSIZE=1`，在所有 PSP 机型上用户态内存均锁定 24 MB；
  2. **Bisect 1**（还原原版 `hudenglish.viv` + `backendscreenfonts.viv`）→ 依然崩溃，排除 HUD；
  3. **Bisect 2**（仅还原原版 `loadingbootup.viv`，保留 480 KB `EBOOT` + 新版 `realfonts`/`hudenglish`/`backendscreenfonts`）→ **100% 通过**！铁证问题仅在 `loadingbootup.viv` 内部；
  4. **Bisect 3**（保持 `loadingbootup.viv` 内 `Kroeger8`/`HelveticaNeue14` 原版不动，仅替换 1,000 字的 `NFSBody10/12`，`fonts_raw = 192.3 KB`）→ **100% 通过**；而一旦把 `NFSBody10/12` 提至 1,430 字（`fonts_raw = 270.2 KB`）立刻复现崩溃！
- **定论与解法**：`loadingbootup.viv` 存在两道进赛硬红线——**① `Kroeger8.mfn` / `HelveticaNeue14.mfn` 必须保持原版不动；② 4 字库未压缩总和必须 `<= 205 KB`**。最终锁定 `1,032 字 × 2`（总和 `196.7 KB`），实现 **短 UI/赛后/加载 0 缺字** 与 **进赛 0 崩溃** 的完美平衡！

### 问题 12：暂停菜单「常规 - 4人 Ad Hoc 联机模式」文字压到 `△ 返回`
- **现象**：v11 玩家长玩无任何卡死，但打开「暂停菜单 → 最高通缉常见问题 → 常规 → 4人 Ad Hoc 联机模式」（`main#1620`）时，第 8 行文字与底部 `△ 返回` 重叠。
- **根因**：全盘审计全部 11 条 FAQ（`main#1618..1628`）发现，暂停 FAQ 弹窗在 `△ 返回` 上方最多容纳 7 行，而其余 10 条均在 4–6 行以内，唯独 `main#1620` 在 `panel_px=228` 下因 `Ad Hoc` 原子跨宽触发 `4 + 1 + 3 = 8` 行。
- **解法（v12 终版）**：在 `build_loc.py :: MW510_OVERRIDES` 中将 `main#1620` 精准排为 6 行（每行 `<= 233px`，兼顾加载页右栏与暂停 FAQ 宽框），实机打开该页及全部 6 行 FAQ 页逐张截图确认底部留白充足。

---

## 第六章：自动化压测方法论、工具链与一键复现

### 6.1 隔离 PPSSPP 实机压测规范

- **驱动位置**：`E:\Gemini\pm4-font-fix\bb.py`（独立 Windows 桌面隔离运行，通过 PPSSPP WebSocket Debugger 自动发键并直接读取 PSP VRAM `0x04000000` 的 **RGB565 `512×272×2`** 原始显存抓图，不干扰用户桌面）。
- **两项必开魔鬼压力项**：
  1. **`[SystemParam] PSPModel = 0`**：强制按最严苛的 **PSP-1000（32 MB）** 内存环境测试；
  2. **`[Sound] Enable = True`**：开启 ATRAC 音乐流式读取线程，复现真实游玩时的 UMD/内存并发压力。
- **日志零错误门禁**：自动扫描 `ppsspp.log`，断言 `Bad memory access`、`MemFault`、`DVDUMD_READ` 报错条数严格为 **`0`**。

### 6.2 完整工具链清单与一键复现命令

全部定稿脚本保存在 `E:\deepseek-harness\nfs_psp_feasibility\work\`，并已同步归档至 `deliver\工具\`：

| 脚本 | 功能 |
|---|---|
| [font_codec.py](file:///E:/deepseek-harness/nfs_psp_feasibility/deliver/工具/font_codec.py) | EA `FntM` 通用编解码器（紧裁切、标点底对齐、4 调色板模式、`desc` 同步行距） |
| [build_loc.py](file:///E:/deepseek-harness/nfs_psp_feasibility/deliver/工具/build_loc.py) | `LOCH/LOCL` UTF-16LE 构建器 + 两阶段 DP 均衡换行 + 分档预算 + 专项覆盖 |
| [big_parse.py](file:///E:/deepseek-harness/nfs_psp_feasibility/work/big_parse.py) | EA `BIGF` / `BIG4` 与 `u32+zlib` 捆绑包解析/对齐重打包 |
| [refpack.py](file:///E:/deepseek-harness/nfs_psp_feasibility/work/refpack.py) | EA `0x10FB` RefPack 真 LZ77 压缩/解压与往返校验 |
| [build_all_assets_mw510_v11.py](file:///E:/deepseek-harness/nfs_psp_feasibility/deliver/工具/build_all_assets_mw510_v11.py) | 全量字库 + `FontTable.txt` + `.apt` 坐标补丁 + `.loc` + bundle + `EBOOT.BIN` 补丁构建（工作副本为 `work/build_all_assets.py`） |
| [build_psp_iso.py](file:///E:/deepseek-harness/nfs_psp_feasibility/work/build_psp_iso.py) | PSP ISO9660 16 扇区追加打包器 + SHA-256 全量回读验证 |
| [build_mw510_v9.py](file:///E:/deepseek-harness/nfs_psp_feasibility/work/build_mw510_v9.py) | 一键串联构建全部资产并产出最终版 ISO 与 SHA-256 |
| [global_audit_v11.py](file:///E:/deepseek-harness/nfs_psp_feasibility/deliver/工具/global_audit_v11.py) | 全盘 6 套字库缺字审计 |
| [audit_faq_lines.py](file:///E:/deepseek-harness/nfs_psp_feasibility/deliver/工具/audit_faq_lines.py) | 全盘多行 FAQ / 加载提示行数与像素宽审计 |
| [verify_alignments_v9.py](file:///E:/deepseek-harness/nfs_psp_feasibility/work/verify_alignments_v9.py) | 全量 BIGF 对齐度审计 |
| [verify_v11_live.py](file:///E:/deepseek-harness/nfs_psp_feasibility/deliver/工具/verify_v11_live.py) / [verify_v12_faq.py](file:///E:/deepseek-harness/nfs_psp_feasibility/deliver/工具/verify_v12_faq.py) | 严格 PSP-1000（32 MB）+ 音频全流程与暂停 FAQ 自动化实机验收 |

**一键从零重建并全套验收终版 ISO**：
```powershell
python "E:\deepseek-harness\nfs_psp_feasibility\work\build_mw510_v9.py"
python "E:\deepseek-harness\nfs_psp_feasibility\work\global_audit_v11.py"
python "E:\deepseek-harness\nfs_psp_feasibility\work\audit_faq_lines.py"
python "E:\deepseek-harness\nfs_psp_feasibility\work\verify_alignments_v9.py"
python "E:\deepseek-harness\nfs_psp_feasibility\work\verify_v11_live.py"
python "E:\deepseek-harness\nfs_psp_feasibility\work\verify_v12_faq.py"
```

---

## 第七章：向《生死卡本谷 掌控城市》（Carbon OTC）迁移复用速查

1. **直接复用**：`font_codec.py`、`refpack.py`、`big_parse.py`、`build_loc.py`、`build_psp_iso.py` 与「点阵宋体 12px + 方正兰亭中黑 + 观致 8px + 原版 EA 英文/数字 + `FontTable.txt` 1:1 复用」方案可 100% 复用。
2. **Carbon 独有检查清单**：
   - `BD11.mfn`（8bpp）必须走 `slot8` 模式，严禁破坏 `0..239` 槽内的 PSP 按键图标占位符（`·¸¹º»¼½¾∞`）；
   - Carbon 全文共 1,688 个去重字符，靠 `font_codec.py` 自动紧裁切（`11×12`）可在 `pad=1` 下以 `512×492 <= 512×512` 稳塞进单张纹理；
   - `netcore/netcoreadhocboot.viv` 与 `netcoreinetboot.viv` 内嵌 RefPack 压缩的 `netcore/locale/*.loc` 副本，必须与散文件同步更新；`onlinebundle.viv` 为明文 BIGF（非 zlib）；
   - 开工前先扫 `BOOT.BIN` 全部内存池与各 `.viv` 原版对齐值，并第一时间以 `PSPModel=0 + Sound=True` 建立实机自动化压测门禁。
