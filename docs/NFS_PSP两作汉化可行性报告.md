# NFS PSP 两作汉化可行性报告

> 生成：2026-10-24 ｜ 工作目录：`E:\deepseek-harness\nfs_psp_feasibility\`
> 对象：`E:\Need for Speed - Most Wanted - 5-1-0 (Asia).iso`（ULAS-42031）、`E:\Need for Speed - Carbon - Own the City (Asia).iso`（ULAS-42080）

## 一、结论速览

**两作均可行，且条件相当好。** 文本、字体两条关键链路本次已全部打通并做出实物验证：

| 环节 | MW 5-1-0 | Carbon OTC | 状态 |
|---|---|---|---|
| 文本格式 | LOCH/LOCL，**UTF-16LE 原生** | 同左 | ✅ 全部导出（2601/2778 句） |
| 字体格式 | FntM + RefPack | 同左 | ✅ 完全破解，含解码器 |
| 喂字造字库 | 支持（有日语 CJK 管线） | 支持 | ✅ **已用 msjh.ttc 喂出 725 字中文字库并渲染验证** |
| 图片（UI 图标/封面） | PNG | PNG | ✅ 完美导出 |
| 图片（游戏纹理） | SHPM/G359 | 同左 | ⚠️ 容器已明，像素层留专项 |
| EBOOT 依赖 | 无（资源全在盘外） | 无 | ✅ 文本/字体不需要碰码 |

---

## 二、盘面基本信息

| | MW 5-1-0 | Carbon OTC |
|---|---|---|
| DISC ID | ULAS-42031（region=roa） | ULAS-42080（region=roa） |
| 固件要求 | 2.00 | 2.71 |
| SYSDIR/EBOOT.BIN | 加密（~PSP） | 加密（~PSP） |
| SYSDIR/BOOT.BIN | **明文 ELF**（4,359,208 B，老固件回退） | 全零占位（无明文） |
| 体积 | 926,580,736 B | 894,173,184 B |

- 本作所有汉化涉及的资源（.loc 文本、字体、UI 皮肤）都在 `USRDIR` 与 bundle 内，**不需要改 EBOOT**。
- MW 的明文 BOOT.BIN 是意外之喜：若日后需要代码级改动（如解锁日语语言项），有现成明文可分析。
- Carbon 若需代码分析，可用标准 prxdecrypter 解密 EBOOT（2.71 时代加密，工具链成熟）。

## 三、档案库复用（本次扫描所得）

- `E:\Codex\2026-10-11\nin`（NFS Carbon PS2/PS3 繁中工程）：`work/carbon_formats.py` 记录了同族 EA 格式（chunky、0x39000 语言体系、FntF 字体、FeUI 屏幕结构），本次 PSP 版的 FntM 解析直接受其启发。
- `E:\deepseek-harness\PS2_PSP_PS3_汉化工程总记录.md`：NFS 系列全套方法论（冷启动验收、JDLZ/压缩格式、字体图集来源、每版只追加变更资源等铁律），PSP 版工程应继续沿用。
- PSP 平台经验：DUNAMIS15 等 5 个 PSP galgame 工程 + `2026-09-26/yo` PSP 字体修复工具。
- 术语资产：PS2 版 Carbon 的全文 4,900 条繁中译文、MW PS2 版 V1.0 定稿译文可作 PSP 版翻译底稿（PSP 版剧情与 PS2 版不同源，但 UI/车辆/赛道术语高度重合）。

## 四、文本系统（已 100% 提取）

### 4.1 格式

`.loc` = `LOCH` 头（20 B）+ `LOCL` 块（count + u32 偏移表 + 字符串池）。字符串为 **UTF-16LE、NUL 结尾、4 字节对齐填充**。`string.idx` = 魔数 + count + (hash, 索引) 对。编码原生 Unicode，中文可直接写入，**无需造编码映射表**——这是 PSP EA 引擎对汉化最友好的形态。

英文串中的控制码（`#B` 换行/颜色等前缀）需在翻译时保留。已见 `’`（U+2019）等非 ASCII 字符正常使用。

### 4.2 提取结果（deliver/文本/）

| 游戏 | 主 .loc | trc 前后端 | 网络模式 | 合计 |
|---|---|---|---|---|
| MW 5-1-0 | 2601 句 × 6 语言（英/法/德/意/西/**日**） | 47 句 × 12 | — | **18,818 行** |
| Carbon OTC | 2778 句 × 6 语言（含**荷兰语**） | 52 句 × 12 | 927 句 × 6 | **25,736 行** |

已导出为带 BOM 的 TSV（index + text），可直接进翻译流程。

### 4.3 语言槽策略（关键决策点）

- **MW**：盘上带 `japanese.loc`（1166 句真日语 + 其余 "-Japanese-"/BLANK 占位）和 `hudjapanese.viv`（sushi 系列 CJK 字体）。**日语槽是现成的 CJK 通道**——若语言菜单可选中日语（需实机验证），中文直接进日语槽最干净；否则退而求其次替换一门欧洲语言（如西语）。
- **Carbon**：无日语版，但**有荷兰语**（EA 常规欧版第 6 语言）。惯例做法：**替换荷兰语槽为繁中**（荷兰语资源使用率最低）。所有 6 门语言共用的字体/皮肤结构相同，替换无额外风险。

两案都不需要动 EBOOT。

## 五、字体系统（完全破解 + 喂字体验证成功）

### 5.1 格式（本次逆向，已往返校验）

- 外壳：**RefPack（0x10FB）压缩**。解码器按 refpack-rs 位级规范实现，16/16 文件往返校验通过（`work/refpack.py`）。
- 本体：**FntM**（PS2 版 FntF 的 PSP 表亲），**两种字形记录变体**：
  - 16B 记录（主流，43 套中的绝大多数）：`(char u16, w u8, h u8, x u16, y u16, page u16, 0xFF u16, 0 u16, adv u16)` @0x80
  - 12B 记录（NFSBody10/12、nfsHudMain/Secondary、lcd/lcdSmall、auxgraph、lucida10）
  - 头部：`0x0A` u16 字形数；`0x18` u16 字形表终点（部分字体该字段为 0，按 128+count×stride 重算）；`0x1C` u32 像素块地址；`0x40/0x44` f32 = 1/纹理宽、1/纹理高
  - **像素块：18 字节子头**（`0x5C` + u24 载荷长 + u16 纹理宽 + u16 纹理高 + 10B）之后才是位图——首版报告漏了这层，导致整图错位 36px
  - 位图：**4bpp，偶数列=低 nibble**，按行排列，无 swizzle
- 原版字库已知瑕疵：每套约 1-4 个字形（如 bodyRegular 的 `r`/`[`）墨迹落在记录盒外 1-2px——EA 造字工具的原始缺陷（引擎用记录中的 bearing 字段修正渲染），不影响我们重建的字库。

### 5.2 盘上字库清单（43 套独立字库全部渲染验证，见 deliver/字体/全字库图集/）

| 类别 | MW 5-1-0 | Carbon OTC |
|---|---|---|
| 正文/标题 | NFSBody10、NFSBody12、NFSTitle20、NFSPixel8、NFSRewards、FranklinGothicDemi11 | NFS_bodyRegular/bodySmall、NFS_Header/HeaderLarge、NFS_screenTitle、NFSTitle20、HD13/HD14、BD11/BD12、PX8、NFSPixel8、FranklinGothicDemi11、HelveticaNeue14、Kroeger8 |
| HUD | nfsHudMain/Secondary、Scoreboard、EASansPosition、Kroeger8、lcd/lcdSmall | — |
| 日语 CJK | **sushi14/24DS/30DS（371 字形，276 CJK：假名+153 汉字）** | — |
| 网络大厅 | — | online_body(+Dark)、online_header×3、online_ranking(mini)、espntkr |
| 特殊 | auxgraph（箭头符号）、lucida10（EA Trax 制作名单） | 同左 |

盘上没有可用中文字库（sushi 仅 153 个汉字的最小日语集），**必须喂字造库**。

### 5.3 喂字体 PoC（deliver/字体/）

用 Windows 繁中字体 **msjh.ttc（微软正黑体）** 喂入 Carbon `NFS_bodyRegular.mfn` 模板：

- 726 字形（ASCII + 符号 + 常用繁体字）→ 512×629 图集 → 重建 `NFS_bodyRegular_ZH_test.mfn`（172,786 B）
- **逐像素往返校验 726/726 全部一致**（构建→重解析→重提取比对，修复了首版的 nibble 打包顺序 bug 与裁切 bug）
- 渲染样张《極品飛車：生死卡本谷》《最高通緝 5-1-0 漢化測試》等 8 句全部正确成形（20px 渲染、笔画完整无裁切、含 advance 排版）

正片工程建议：每作 5-8 套字库（body/bodySmall/title/header/screenTitle/HUD×2），16-24px 渲染（抗锯齿下采样），每套 3,000-4,000 常用繁体字 + Latin-1 全集，512 宽图集（引擎已验证支持，sushi30DS 即 512×644）。构建器 `work/font_feed.py` 已就绪。

## 六、图片系统

### 6.1 完美导出（deliver/图片/）

- 两作 ICON0.PNG（144×80 图标）、PIC1.PNG（480×272 启动画面）、nfsempty/nfssave.png（存档图标）均为标准 PNG，PIL 直读验证通过。

### 6.2 游戏纹理：SHPM/G359（容器已明，像素层待专项）

- `.msh` = **SHPM** 容器：`SHPM + u32 总长 + u32 块数 + 块名目录（"0000".."NNNN" + 偏移）`，常带 "Buy ERTS" 彩蛋注释；多数文件再套一层 RefPack。
- 块内容为 **EAGL64 "metal bin"** 资源（`Name=hiliteBgLoop, TextureClassName=...` 等属性文本可见）——EA 图形库 UI 皮肤系统；纹理块头部含疑似 (宽,高) u16 对与像素数据。
- 已验证：字体图集（FntM）同为 EA 4bpp 方案且**无 swizzle**，解码像素级正确 → 纹理解码在同族格式内具备能力基础。
- 未完成：G359 纹理块的行布局/调色板/swizzle 组合尚有变体未收敛（本次已排除多种常见组合）。
- **对汉化的实际影响**：文本/字库主线不需要纹理解码；需要的是少量**按语言打包的 UI 贴图重绘**（见 6.3）。届时可用 PPSSPP 抓帧获取参考图，定位到具体资源后按需逆向——工作量有界。

### 6.3 按语言打包的 UI 资源（汉化需重绘清单）

- MW：`pausemenu{english,french,german,italian,spanish}.viv`、`hud{language}.viv`（含 `common{English,Japanese}.msh`）
- Carbon：`febundle` 内 skin、`fontbootup.viv`、online 系列资源
- 这些文件内含烤死在图里的英文 UI 元素（停机菜单背景条、HUD 底板等），中文版需逐个替换或改用通用底图。数量可控（每作 6-12 个文件）。
- 视频类：`eag_english.pmf` 等 5 语种开场 logo 视频为可选项目。

## 七、重建与回写路线

1. **文本**：`.loc` 重打包（重算偏移表 + NUL 填充 + 4 字节对齐）→ 替换 ISO 内同路径文件。中文串普遍比英文短，主 .loc 尺寸大概率不增反减；万一超长，用 ISO 重建工具（或追加至盘尾改目录记录）扩容。`string.idx` 含 hash 字段——需实机确认 hash 是否校验（PS2 版同族系统 hash 仅用于查找，不校验；大概率同样安全）。
2. **字体**：重建 FntM（构建器已验证）→ 重打 .viv（BIGF 打包器需按本次逆向的字段顺序回写：LE 总长 + BE 数量/头长 + (off,size) 表）→ 同尺寸或重建 ISO。
3. **语言槽**：MW 优先实机测日语槽可选性；Carbon 直接占荷兰语槽。
4. **验收**：沿用档案库铁律——冷启动新镜像、不恢复即时存档、逐版本只追加变更资源。

## 八、风险与待验证清单

| # | 风险 | 等级 | 对策 |
|---|---|---|---|
| 1 | MW 日语槽是否在语言菜单可选 | 中 | 实机/模拟器验证；不可选则走欧语槽替换（与 Carbon 同案） |
| 2 | `string.idx` hash 是否被校验 | 低 | PS2 同族系统只查不校；实机一测便知 |
| 3 | 4bpp 调色板来源（引擎固定 or 文件内嵌） | 中 | 先喂灰阶字库上实机看颜色，再决定是否需要定位调色板 |
| 4 | 纹理像素层未全解 | 中 | 只影响 UI 重绘的自主性；可 PPSSPP 抓帧辅助 |
| 5 | 翻译量大：MW 2601 句 / Carbon 3705 句 | 高（工作量） | 有 PS2 系列术语库与 TGR 工作流（localize-game-text skill） |
| 6 | .loc 文本宽度限制（对话框/菜单换行） | 中 | 控制码 `#B` 保留 + 实机调排版；中文较英文短，整体有利 |
| 7 | UPDATE/EBOOT 与母盘差异 | 低 | 不触碰；以母盘资源为准 |

## 九、工作量估算（不含翻译本身）

| 阶段 | MW 5-1-0 | Carbon OTC |
|---|---|---|
| 字库生成（5-8 套 × 调参） | 2-3 天 | 3-4 天（字体更多） |
| 文本重打包 + 语言槽接入 | 1-2 天 | 1-2 天 |
| UI 贴图处理 | 2-3 天 | 2-3 天 |
| 实机联调/验收 | 2-3 天 | 2-3 天 |
| **合计** | **约 1.5-2 周** | **约 2 周**（与 MW 并行可压缩） |

## 十、交付物索引（E:\deepseek-harness\nfs_psp_feasibility\）

- `deliver/文本/` — 两作全部 .loc 的 TSV（25,736 + 18,818 行）
- `deliver/图片/` — 封面/图标/存档 PNG（标准格式）
- `deliver/字体/` — 原版字库图集渲染 ×4、**喂字中文字库 `NFS_bodyRegular_ZH_test.mfn`**、中文渲染样张
- `deliver/工具/` — `iso_scan.py`（ISO 解剖）、`iso_extract.py`（批量提取）、`big_parse.py`（VIV/BIGF）、`refpack.py`（RefPack 解码/编码）、`font_feed.py`（FntM 解析+喂字构建）、`dump_loc.py`（文本导出）
- `mw510/`、`carbon_otc/` — 两作完整提取树（589 + 1,181 文件）与解包产物（`UNPACK/`）
- `work/fontprobe/` — 全部格式逆向过程图证

## 十一、下一步建议

1. 模拟器（PPSSPP）跑两作，确认语言菜单项与日语槽可选性（MW）；
2. 用 `font_feed.py` 产出一套正式 body 字库 + 替换一个语言的 .loc 做最小可玩补丁，上实机验证字色/排版/hash 链路；
3. 验证通过后启动翻译与全套字库生产。
