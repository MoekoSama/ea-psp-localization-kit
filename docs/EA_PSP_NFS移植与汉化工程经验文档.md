# EA PSP《极品飞车》系列汉化移植与工程经验手册

> 沉淀自：《极品飞车：最高通缉 5-1-0》（ULAS-42031）v1 → v11 完整实战排错与真机级调优
> 适用范围：EA Canada / Team Fusion 同期 PSP 引擎游戏（`EAGL` / `Cage` / `APT Flash UI` / `FntM` / `BIGF` / `RefPack` / `LOCH-LOCL`），尤其是 **Need for Speed: Carbon - Own the City** 及同期 EA PSP 作品。

---

## 1. 引擎核心文件格式与避坑红线

### 1.1 `FntM` 字库格式（PSP 版最容易踩坑的 4 处）

1. **像素子头与 CLUT 头字节偏移**：
   - `TAR` 头固定 **32 B**（主头 `u32[0x30]` 指向 `TAR`，`u32[0x1C]` 指向 `pix_block = tar_off + 32`）。
   - 像素子头固定 **16 B**（不是 18 B！），CLUT 头固定 **48 B**（不是 46 B！）。早期误设为 18/46 会导致 4bpp (`0x5c`) 原版字形整体错位 4 像素、出现竖向劈裂。
   - 字形记录表支持 **16 B** 与 **12 B** 两种步长，解析时通过验证 `count` 条 `codepoint` 严格升序自动探测。
   - 像素编码：`0x5c` 为 **线性低位在先 4bpp**（`even = byte & 0x0F`, `odd = byte >> 4`，**无 PSP 16×8 Swizzle**）；`0x5d` 为线性 8bpp 索引图。
2. **PSP GU 硬件纹理硬顶：`<= 512 × 512`**：
   - PSP GU 硬件纹理宽高上限严格为 **512×512**。一旦 `tex_h > 512`（哪怕是 514），底部行的字形会在实机/模拟器上花屏错乱（实战中 `NFSTitle20` 处于 `y=511` 的「最」字出现花块）。
   - **工程红线**：构建脚本中必须硬断言 `assert tex_w <= 512 and tex_h <= 512`。
3. **调色板 4 种模式必须分场景处理**：
   - `mono4`（4bpp 纯白透明渐阶）：归一化为 0..15 单调白 alpha 阶梯，避免原版非单调调色板反色。
   - `pal4`（4bpp 带黑阴影/彩色，如 `nfsHudSecondary`, `online_bodyDark`）：保留原调色板与非零 `bg_idx`，新字合成 1px 阴影后按 RGBA 距离匹配最近索引。
   - `slot8`（8bpp 含高彩图标，如 `Carbon BD11`）：原版图标占用 `0..239`，把 16 级白字写入空闲的 `240..255`，**绝不破坏原版按键图标**。
   - `pal8`（8bpp 满 256 色，如 `MW nfsHudMain`）：提取最亮前景 RGB 预计算 256 项 alpha 查找表映射。
4. **行距由 `line_h` 与 `asc + desc` 共同决定**：
   - 仅改 `FntM` 主头 `0x24` 的 `line_h` 在部分画面（如 `LoadingBootUp`）不生效，因为渲染器读取的是 `0x12`（`asc`）+ `0x13`（`desc`）。
   - **正确做法**：拉大多行行距时保持 `asc` 不变（防止单行按钮文字上下偏移），只把增量加到 `desc`（`out[0x13] = tpl_desc + (line_h_override - tpl_line_h)`），使 `asc + desc == line_h`。

---

### 1.2 中文字体选型、紧裁切与标点基线对齐

1. **小字号（10–12px）首选真 1-bit 内嵌点阵字体**：
   - PSP 原生分辨率仅 `480×272`，矢量轮廓字体缩到 10–12px 会出现笔画发虚、部分复杂字缺笔（如雅黑某些字号）或 RefPack 压缩率暴跌。
   - **实战最优组合**：
     - **正文/列表/暂停/加载**：Windows 系统 `simsun.ttc` **12px**（FreeType 直接命中 EBDT/EBLC 真 1-bit 点阵宋体，GBK/Unicode 全覆盖 0 缺字，RefPack 压缩比极高）。
     - **大标题（15px+）与 HUD**：**方正兰亭中黑**（配合 `msyhbd.ttc` 兜底 `©™・`），饱满平齐有主机大作质感。
     - **极窄统计条（行距 8px，如性能条）**：**观致 8px**（`GuanZhi-8px.ttf`，`8×7` 纯 1-bit），既清晰又绝不纵向打架。
     - **英文与数字**：保留原版 EA 字形（`replace_ascii=False`），既保住紧凑竞速风格，又避免中文等宽数字撑爆「购买价格：20,000 现金：22,000」这类紧凑横排槽位。
2. **紧裁切（Tight Cropping）一举两得**：
   - `SimSun 12px` 每个汉字右侧固定自带 1 列全空白像素（`12×12` 实际有效墨迹为 `11×12`），`。` 底部还多带 1 行空白。
   - 写图集前自动裁去四周 `bits == bg_idx` 的空行/空列并同步补偿 `xoff += tx0, yoff += ty0`，可在 **0 减字、0 损画质** 前提下直接省下 **15%–20% 显存与图集高度**（让 Carbon 1,688 字也能稳塞进单张 `512×512`！）。
3. **大陆规范中文标点底对齐**：
   - `SimSun 12px` 在 FreeType `anchor='ls'` 下，`，。、：；！` 的底边比汉字底边高出 2–3px，实机观感像「标点浮在半空」。
   - **修复公式**：实测样本汉字（`国/中/多/车/赛`）实际墨迹底行 `hanzi_bottom`，对 `，。、：；！？` 紧裁切后强制令 `yoff = hanzi_bottom - gh_eff`，实机与汉字底边像素级齐平。

---

### 1.3 `BIGF` / `zlib` 打包对齐与 ISO 追加策略

1. **必须尊重原版 `BIGF` 条目对齐粒度**：
   - PSP 的 DMA / 缓存行（64 B）与引擎文件流对齐要求严格。MW510 原盘中 `bootbundle.viv`、`febundle.viv`、`loadingbootup.viv`、`hudenglish.viv`、`backendscreenfonts.viv`、`career.viv` 内部偏移全部为 **`align=128`**，若统一降级为 `align=16` 会埋下读取隐患。
   - **规范**：重打包前先扫描原文件全部条目偏移的最小 2 的幂对齐值，打包后自动化校验 `new_align >= orig_align`。
2. **注意捆绑包（Bundle）里的重复副本**：
   - EA PSP 游戏极爱把散文件再打一份进 `bundle/*.viv`（如 MW510 的 `bootbundle.viv` 内嵌 `realfonts.viv` / `loadingbootup.viv` / `english.loc` / `career.viv`，`febundle.viv` 内嵌 `pspcareerfelistbox.big`；Carbon 的 `netcoreadhocboot.viv` / `netcoreinetboot.viv` 内嵌 RefPack 压缩的 `netcore/locale/*.loc`）。
   - **只改散文件不改 bundle 往往完全不生效，或者只在某些切换路径才生效！** 动手前务必全盘枚举所有 `.viv`/`.big` 内的同名文件。
3. **ISO9660 16 扇区追加补丁法**：
   - 不做全盘重排（避免隐藏 LBA 表或音轨偏移失效），直接复制原盘，在末尾 16 扇区（32 KiB）对齐处追加替换文件，仅改写 PVD/SVD 卷大小与对应目录记录（同时写 LE 与 BE 字段），并对未改关键文件（如 `PARAM.SFO`）做 SHA-256 守护校验与全量回读核验。

---

## 2. EA APT 界面排版与行距改造经验

### 2.1 为什么会出现「空白行 / 双倍行距」？
- EA APT 英文槽的原生换行器只认**空格**（MW510 `0x2b48c`），遇到无空格的中文长句不会自动在字间断行，必须在 `.loc` 预插 `\r\n`。
- **致命陷阱**：如果你预插 `\r\n` 的宽度预算（如 16 字 = 192px）比该界面 Flash `TextField` 的实际像素宽（如 180px）哪怕宽了 **1 像素**，APT 会在行末强制硬折一次，紧接着又读到你插的 `\r\n` 再换一行，屏幕上就会出现**诡异的大空白行**（实战中性能改装说明与黑名单 13 号简介均因此中招）。
- **解法**：采用 **DP（动态规划）最小方差均衡换行**，严格按容器类别分档控宽（窄弹窗 13 字 / 改装说明与黑名单简介 14 字 / 常规分栏 19 字 / 全宽屏 24 字），并强制实施行首禁标点、行尾禁前括号/前引号、连体符号（`——`、`……`）不可拆分。

### 2.2 列表项上下挤在一起，不必缩小字体——直接改 `.apt` 坐标！
- 当界面中两行文字（如外观改装的「原厂默认 / 已拥有」、性能改装的「悬挂套件 1 / 不可用」）分别放在两个独立 `TextField`（`txt0`, `txt1`）里时，修改 `FntM.line_h` 无法拉开它们的间距。
- **EA APT 二进制原位修改法（零体积变化、零指针漂移）**：
  - 在 `.apt` 内定位字符串 `txt0`, `txt1`, `txt0_BG`, `txt1_BG` 的偏移，反向搜索 4 字节对齐指针；
  - 指针所在地址 `- 0x34` 即为 `PlaceObject`（`type == 3`）结构体起始，偏移 `+0x20 / +0x24`（从结构体头算 `+32 / +36`）即 `float tx, ty`；
  - 原位改写 `ty`（如 `5.0 / 16.0 / 27.0 → 3.0 / 18.0 / 32.0`），既保留 **12px 大字清晰度**，又立竿见影获得 **4px 舒适行距**。

### 2.3 别盲目给 `carpresets.bin` 等窄字节表做单字节映射
- MW510 早期尝试把 16B 对手名字段映射为单字节 `0xA1..0xFE` + 字库零像素别名，结果 4 车开赛必卡死——反汇编 `0x04ed38` 才发现游戏内置了**原生 UTF-8 → UTF-16 解码器**，喂入非法单字节高位导致解码器死循环！
- **教训**：任何非 `.loc` 的 C 字符串表，动手前先查 `BOOT.BIN` 的字符解码逻辑，支持原生 UTF-8 就直接写标准 UTF-8，切勿硬套 GBK/单字节魔改。

---

## 3. PSP 内存卡死（`DVDUMD_READ 00000000`）深度排错与 PS2 式内存池借用

### 3.1 如何快速识别内存耗尽死锁
- PPSSPP 日志若每隔 **1.000 秒** 重复刷出：
  ```
  DVDUMD_READ E[MEMMAP]: Bad memory access detected and ignored: 00000000
  DVDUMD_READ E[MEMMAP]: Bad memory access detected and ignored: 00000004
  ```
  这不是光盘坏道也不是文件损坏！反汇编 `0x041aac..0x041d00` 证实：UMD 异步读盘线程拿到了 `malloc` 返回的 **`NULL (0x0)` 缓冲区指针**，读盘前先向 `0(buf)` / `4(buf)` 写入哨兵 `0xDEADBEEF` / `0xBBCCAA11` 触发空指针写入异常，接着 `sceIoReadAsync(fd, 0, size)` 返回 `EINVAL`，于是线程 `sceKernelDelayThread(1000ms)` 无限死循环重试，整机卡死。

### 3.2 两道防线：资源端瘦身 + `EBOOT.BIN` 借池扩容（双管齐下）

1. **第一道防线：资源端极限瘦身与 `FontTable.txt` 清晰度红线**
   - **利用 `FontTable.txt` 复用字库（慎用非 1.0 缩放！）**：EA APT 前端全部字体走 `FontTable.txt` 映射（`flash_font -> realfont_name, x_scale, y_scale, filter`）。把 `NFSBody10` 映射到 `NFSBody12`、把 `NFSRewards` 映射到 `NFSTitle20` 可砍掉内存中重复常驻的整张图集；但**切忌用 `0.8, 0.8, filter=1` 对汉字做双线性缩小**（MW510 v10 实机奖励黄条因此严重发糊），必须设为 **`1.0, 1.0, filter=0`**（原生 1:1 像素锐利显示，按需微调 `y_offset` 居中即可）。
   - **全局排查所有隐蔽字库容器（别只盯 `realfonts.viv`！）**：MW510 赛后「翻倍或归零」「比赛结果」「积分结算」三大结算弹窗实际走的是 **`hud/loadingbootup.viv :: NFSBody10.mfn` & `NFSBody12.mfn`**（与前端无关！）。若只把 `loadingbootup.viv` 裁成 200–600 字子集，赛后界面会大面积漏字。开工前必须全盘扫描 ISO 内全部 `.mfn` 并对每套字库单独跑 `miss_shortUI = 0` 覆盖审计。
   - **严守 `loadingbootup.viv` 赛前隐性内存天花板（v11 二分法铁证）**：
     - 实测（Bisect 1–3）表明 `hud/loadingbootup.viv` 在进入比赛瞬间同时受制于两道硬红线：
       1. 内部 **`Kroeger8.mfn` 与 `HelveticaNeue14.mfn` 必须保持原版字节不动**（替换后进赛瞬间会触发 `0xffffffec` 空指针异常）；
       2. 4 套字库未压缩总大小存在 **`~200–205 KB` 的赛前加载池硬上限**（`196.7 KB` 100% 通过，`231 KB` / `270 KB` 即使把 `LoadingScreenHeap` 扩到 480 KB 仍在进赛瞬间崩溃，且与 PSP-1000/2000 机型无关，因 2005 年未带 `MEMSIZE=1` 的游戏在全机型均锁定 24 MB 用户区）。
     - 将 `load_nfsbody12` 与 `load_nfsbody10` 精准控制在 **~1,030 字（各 ~88 KB，4 字库总和 196.7 KB）**，即可同时满足 **100% 赛后/结算/加载/暂停/短 UI 零缺字** 与 **进赛零崩溃**；而前端车手简介与改装说明仅在前端渲染，由 `realfonts.viv :: NFSBody12`（全量 1,430 字）兜底。
   - **按真实场景裁剪子集 + 紧裁切**：未使用的模板字库（如 `FranklinGothicDemi11.mfn`）保持原版不动；赛中 `hudenglish.viv`（压缩 256 KB / 未压缩 288 KB）应严格低于官方日版 `hudjapanese.viv`（311.9 KB / 354.4 KB）。
2. **第二道防线：解密 `EBOOT.BIN` 内存池腾挪（移植自 PS2 经典思路）**
   - 仅靠资源瘦身往往会撞上原厂为英文小字库写死的「微缩固定池」——典型如 MW510 的 **`LoadingScreenHeap` 只有 `160 KB`（`0x28000`）**，而 `LoadingBootUp.msh`（84.2 KB）+ 加载字库 + 单张原版 `loadingquick3.viv`（79.4 KB）峰值可达 **364 KB**，极易在切回主菜单/快速赛加载图时瞬间 OOM；前端 **`AipMemPool` 写死 `3.42 MB`（`0x36b000`）**，逛黑名单/改装店切换多辆 3D 车时同样吃紧。
   - **查找方法（可直接复用到 Carbon 等其他 EA PSP 游戏）**：
     1. 提取原盘未加密的 `PSP_GAME/SYSDIR/BOOT.BIN`（或用工具解密 `EBOOT.BIN`）；
     2. 搜索字符串 `LoadingScreenHeap`、`AipMemPool`、`Online Pool`、`Main Heap`、`SND Heap`；
     3. 用 MIPS `LUI + ADDIU` 交叉引用定位初始化函数，读取紧邻的 `size` 立即数（如 `lui a2, 0x3` + `addiu a2, a2, -0x8000` = `0x28000`）；
     4. 确认该地址不在 PRX 重定位表中（池大小是纯常量，不被重定位）；
     5. **从停服/离线无用且开机常驻的池（如 `Online Pool` 256 KB → 64 KB）借出内存**，直接补给 `LoadingScreenHeap`（160 KB → **416 KB** `0x68000`）与 `AipMemPool`（3.42 MB → **3.72 MB** `0x3b8000`），并写回 `SYSDIR/EBOOT.BIN` 与 `SYSDIR/BOOT.BIN`。

---

## 4. 自动化实机验证与压测方法论

1. **永远不要只测冷启动和首场比赛**：
   - MW510 的 `DVDUMD_READ` 卡死在冷启动和首场 `loadinggame*.viv`（41 KB）下均不会触发，直到**开启音频**、连续逛完**安全屋多车预览 + 黑名单 + 改装店 + 退出比赛切 `loadingquick*.viv`（81 KB）**才会暴露！
2. **隔离 PPSSPP 验证必须拉满压力条件**：
   - 使用独立桌面隔离的 PPSSPP WebSocket 调试驱动（不干扰用户桌面），抓图直接读 PSP VRAM `0x04000000`（MW510 为 **RGB565** `512×272×2`，注意不要按 RGBA32 解错位）。
   - **必开两项魔鬼开关**：
     - **`PSPModel = 0`**（强制模拟最严苛的 **PSP-1000 32 MB 内存**，而非默认 PSP-2000 64 MB！在 32 MB 下不爆内存，所有机型才真正安全）；
     - **`[Sound] Enable = True`**（开启 ATRAC 音乐流式读取线程，复现真实游玩时的 UMD 与堆并发分配压力）。
   - **自动化日志门禁**：跑完全程后自动扫描 `ppsspp.log`，断言 `Bad memory access` 与 `DVDUMD_READ E[` 数量严格为 **`0`**，结合实机截图人工逐项核验行距、标点、断行与缺字，全部通过方可签发版本。
