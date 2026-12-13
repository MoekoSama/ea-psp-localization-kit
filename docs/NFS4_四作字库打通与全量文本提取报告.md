# EA PSP《极品飞车》四作字库打通与全量文本提取报告

> 工程根目录：`E:\汉化工程\ea-psp-localization-kit`
> 验收环境：隔离 PPSSPP v1.20.4（`PSPModel=0` 32 MB 内存、`Sound=True`、软件 OpenGL 480×272）
> 参考基线：沿用本工具包内《最高通缉 5-1-0》v11 与《生死卡本谷：掌控都市》v17 工程规范（原盘只读、16 扇区追加/零膨胀回封、原版 BIGF 对齐守护、512×512 纹理硬顶、点阵宋体 12px 正文 + 粗黑标题 + 中文标点底对齐 + 原版英文数字保留 + 冷启动实机验证）

---

## 一、四作总览与引擎识别

| # | 作品 | DISC_ID | 固件 | 引擎架构 | 文本格式 | 字库格式 | 全量文本条数 | 实机验证（PSP-1000 32MB + 音频） |
|---|---|---|---|---|---|---|---|---|
| 1 | **Need for Speed: Underground Rivals (USA)** | `ULUS10007` | 1.00 | EA Canada (`nfsGam`)，原盘自带明文 `BOOT.BIN` | `LOCH/LOCL` UTF-16LE + `string.idx` | `FntM` (`0x5c` 4bpp / `0x5d` 8bpp) | **2,555**（非空 2,461） | ✅ 标题屏实机中文渲染，目标错误未检出（0/0） |
| 2 | **Need for Speed: ProStreet (Asia)** | `ULAS42129` | 3.73 | EA Canada (`nfsGam`) + `zlib` 捆绑包 | `LOCH/LOCL` UTF-16LE + `string.idx`（`netcore` 9 语全导） | `FntM` (`0x5c` 4bpp / `0x5d` `BD11` `slot8`) | **3,184**（非空 3,171） | ✅ 标题屏实机中文渲染 + 进主菜单，目标错误未检出（0/0） |
| 3 | **Need for Speed: Undercover (Asia) (En,Fr)** | `ULUS10376` | 4.05 | EA Canada (`nfsGam`) + `zlib` 捆绑包 | `LOCH/LOCL` UTF-16LE + `string.idx`（10–15 语，含 `netcore` 日文） | `FntM` (`0x5c` 4bpp `MyriadPro-*`) | **3,364**（非空 3,316） | ✅ 标题屏实机中文渲染 + 进 3D 追缉画面，目标错误未检出（0/0） |
| 4 | **Need for Speed: Shift (Asia) (En,Fr,Es)** | `ULUS10462` | 5.55 | **Bright Light `Fusion`**（`Data.fxp` + `Data1.fxp` `FX1?` + `Cache/Boot.cache`） | `Language/strings/main*.bin` UTF-16LE + 有符号 `int32` 哈希表（11 语含日文） | `Neko` `cBitmapFont` `.arena`（PSP 16×8 Swizzle 4bpp/8bpp + RGBA CLUT + 有符号 `int16` cmap） | **2,245**（非空 2,221） | ✅ `512×512` 共享 `JapanFont.arena` + 12 处 EBOOT 补丁进档案页实机 0 缺字中文渲染，目标错误未检出（0/0） |
| — | **合计** | — | — | — | — | **41 套中文标准字库全量通过回读校验** | **11,348** 条（非空 11,169） | 4/4 PPSSPP 抽样验收通过 |

---

## 二、全量文本提取产物（`deliver/text/`）

所有文本均直接从只读原盘提取，保留原始顺序、`index`、`hash`、`stable_id`、控制码列表（`#B`、`^1`、`%s`、`%d`、`%D`、`%1`、`%1%%`、`%%`、`<0>`..`<6>`、`<game title>`、`\r\n`、按键占位符等，提取器内建回归自检）、原盘散装与 `netcore` 包内全部语种列、默认防覆写的 `zh` 翻译槽与完整 64 位源串 `source_sha256`，并同步导出严格单物理行（含 `controls` 换行转义）的 UTF-8 BOM TSV。

| 游戏 | JSON 交付件 | TSV 表明细 | 往返序列化校验 | 副本/捆绑包一致性审计 |
|---|---|---|---|---|
| **Underground Rivals** | `deliver/text/underground_rivals_text.json` | `main` (2,461), `trc_be2fe` (47), `trc_fe2be` (47) | 3/3 `string-exact` PASS | 无 bundle 副本 |
| **ProStreet** | `deliver/text/prostreet_text.json` | `main` (1,993), `trc_be2fe` (54), `trc_fe2be` (54), `netcore` (1,083 × **9 语**，`en_gb` 标记为 `en` 别名) | 12/12 `string-exact` PASS | 16/16 字节一致（`bootbundle.viv`, `be_to_febundle.viv`, `netcore{adhoc,inet}boot.viv` 全部 9 语 + `string.idx`） |
| **Undercover** | `deliver/text/undercover_text.json` | `main` (2,411), `trc` (23), `trc_fe2be` (21), `netcore` (909 × **11 语**，含包内 `Japanese.loc`) | 51/51 `string-exact` PASS | 18/18 字节一致（注：`trc` 中 `es_mx/ko/pt/zh_tw` 为 21 条，主语种为 23 条，按原始行数记录于 `counts_by_lang`） |
| **Shift** | `deliver/text/shift_text.json` | `main` (2,245 × 11 语：`en_us/en_uk/fr/es/de/it/nl/cs/pl/ru/ja`) | 11/11 **逐字节一致** + `Boot.cache` **逐字节一致** | 1/1 字节一致（`Cache/Boot.cache :: MainUK.bin`） |

> 注：前三作 EA `LOCH/LOCL` 重编时会按规范重排字符串偏移与 4 字节填充，故校验级别为**字符串内容逐条一致（`string-exact`）**；Shift 的 11 份语言表、`Boot.cache` 及 6 份原版 `.arena` 字库均为**逐字节一致（`byte-exact`）**。汇总索引：`deliver/text/extraction_summary.json`。

---

## 三、字库体系打通细节与避坑要点

### 3.1 前三作（EA Canada `BIGF / RefPack / FntM`）

1. **Underground Rivals (`ULUS10007`)**
   - 活跃字库容器：`frontend/{fe2be,be2fe}/fonts/realfonts.viv`（`align=4`）、`hud/loadingbootup.viv`（`align=128`, RefPack）、`hud/hudenglish.viv`（`align=128`, RefPack）。
   - 已打通 6 套字库：`FSBlack14`, `FSBlack18`, `Transmission18`, `FranklinGothicDemi11`（`mono4`），`FSBlack24DS`, `FSBlack30DS`（`pal4` 带阴影）；`Scoreboard`（纯数字）与 `auxgraph`（9 个箭头图标）保持原版不动。
   - `loadingbootup.viv` 需使用紧凑加载子集控制体积，防止触发 `LoadingScreenHeap` 溢出。
2. **ProStreet (`ULAS42129`)**
   - 正式版需同步路径：`frontend/fonts/realfonts.viv`（同步写回 `bundle/bootbundle.viv` 与 `bundle/be_to_febundle.viv`）、`hud/fontbootup.viv`（同步写回 `bundle/bootbundle.viv`）、`hud/copy{1,2}/hudeng_us.viv`（`Nfs4_messaging_21.mfn`）、`netcore/netcore{adhoc,inet}boot.viv`。（注：本次冷启动测试镜像仅改写 7 个核心文件：3 份 LOC + 2 份字体容器 + 2 份 bundle，赛中 HUD 与 `netcore` 字库已在 `deliver/fonts/` 预建供正式版启用；`auxgraph.mfn` 为 `0x5b` 图标字库，保持原版不动。）
   - 已打通 14 套字库（原模板字形数 158–252），其中 `BD11.mfn` 为 `0x5d` 8bpp 含按键图标，走 `slot8` 保留 `0..239` 原色调槽、中文写 `240..255`。
   - **内存优化策略**：`FontTable.txt` 内将 `Nfs4_help_12 / Nfs4_info_9 / Nfs4_oblique_11 / online_body*` 1:1（`scale=1.0, filter=0`）复用到 `Nfs4_body_11`，将 `Nfs4_sxb_13 / Nfs4_sxb_ds_13 / online_headerHeavy` 复用到 `Nfs4_selection_13`，大幅压低 `realfonts.viv` 常驻内存。
3. **Undercover (`ULUS10376`)**
   - 活跃字库与同步路径同 ProStreet（本次冷启动测试镜像同样改写 7 个文件；`netcore` 包待正式版同步）。前端预建 16 套字库（13 套 `MyriadPro-*` + 3 套 `online_*`，原模板字形数均为 286），`Kroeger8` 沿用原盘。
   - **内存优化策略**：`FontTable.txt` 将 13 套 `MyriadPro-*` 按小/中/大三档 1:1（`filter=0`）映射到 `MyriadPro-Regular12` / `MyriadPro-Bold15` / `MyriadPro-Regular20`，实机 PSP-1000（32 MB）直入 3D 追缉画面且两类目标错误均未检出（注：日志中另见与补丁无关的模拟器 VFPU/音频初始化提示）。

### 3.2 第四作：Need for Speed: Shift (`ULUS10462`) — Bright Light `Fusion` 引擎专项逆向

Shift 与前三作引擎完全不同，本次完成全链路逆向与实机打通：

1. **分卷容器 `Data.fxp` + `Data1.fxp`（`FX1?`）与零膨胀回写**：
   - 头长 `0xA4`：魔数 `FX1?`、版本 `3`、条目数 `2,627`、总长 `0x6396E800`（`Data.fxp + Data1.fxp`）、目录表 `2,627 × 16 B`（`name_off, size, sector, vol_flags`）、字符串表 `0x1B0A8`。
   - **关键发现**：原盘 `Data.fxp` 占 LBA 区间 **`[58,560, 438,808)`**（末扇区 `438,807`），与 `Data1.fxp`（起始 `LBA 442,560`）之间存在 **3,752 扇区（7,684,096 B ≈ 7.33 MB）全零空闲间隙**。追加修改成员至 `Data.fxp` 尾部并原位写回 LBA 58,560，**ISO 体积 0 增长（维持 1,798,471,680 B UMD 规范上限内）且 `Data1.fxp` LBA 零漂移**（剩余可用间隙 `5,873,664 B`）。
2. **预加载缓存 `Cache/Boot.cache`**：
   - 4,096 字节对齐的 19 项预加载包，缓存了 `FrontendFont.arena`、`FrontendFontSmall.arena`、`TradeFont.arena` 与 `Language/Strings/MainUK.bin`。
   - **实机踩坑与解法**：`FilesystemCache` 堆块数固定约 `1.6 MB`（原包 `1,613,824 B`）。若把放大后的字库塞进 `Boot.cache` 会触发空指针（`bad_mem=7`）；从 `Boot.cache` 剔除这 4 个替换项（缩至 `1,331,200 B`）后，游戏自动从 `Data.fxp` 读取新版中文资源，`bad_mem=0`。
3. **`Neko` `cBitmapFont` `.arena` 字库格式（6/6 原版字库实现逐字节往返一致）**：
   - 结构体以文件偏移 `0x10` 为基准：`0x40` 字体名 + 头部 + `32 B` 浮点字形表（`x, y_baseline, w, h, xb, yb, adv, has_kern`）+ `4 B` `cmap` + `8 B` `kerning` + 纹理对象（`0x40` 名称 + 纹理头 + **PSP 16×8 Swizzle** 4bpp/8bpp 像素 + 末尾 RGBA CLUT）。
   - **四大关键逆向坑位**：
     1. **`cmap` 必须按有符号 `int16` 升序排列**（`0x8000..0xFFFF` 在前、`0x0000..0x7FFF` 在后，对应 MIPS `lh` 有符号二分查找；若按无符号 `u16` 排序，一半汉字查不到！）。
     2. **图集纵坐标 `g.y` 存的是基线 Y 而非底边 Y**：图块顶行是 `y - yb`（打包时回写 `y = cy + yb`），且裁切原图块时须对负坐标（如 `'v'` 的 `x = -2.0`）做 `[0..w, 0..h]` 钳位；否则英文 `y/p/g` 下伸部会被截断 2px、`™` 等上标符号会错位、`'v'` 会整字丢失。
     3. PSP 双线性采样要求图集留白 **`pad = 2`**，避免行间 1px 渗色；汉字 `yb` 采用统一基线偏移 `yb + delta`，保证中英混排零高低跳动。
     4. `drop_orig_cjk` 阈值设为 `cp < 0x3000` 以完整保留 `™` (`U+2122`)、`©`、`—`、`…` 等通用标点。
4. **`EBOOT.BIN` 写死 `Fonts` 内存分区扩容 + 共享 `512×512` `JapanFont.arena` 方案（共 12 处无重定位 MIPS 补丁）**：
   - 解密 `EBOOT.BIN`（`work/eboots/shift_boot.bin`，SHA-256 `f54ad0d3bb7a667129795d0d226be9aada17f05baa2cb52c2798199fec9ea699`）并逐条核验 `.rel.text` **0 条 PRX 重定位冲突**：
     - **`Fonts` 分区硬编码容量**（1 处）：`VA 0x1BE3B4`（文件偏移 `0x1BE428`）`lui $a3, 3` + `addiu $a3, -0x8000` = **`0x28000`（160 KB）**，刚好仅够原版 `JapanFont.arena`（161,280 B）或三套 `256×256` 英文字库（119 KB）；改为 **`lui $a3, 4` → `0x38000`（224 KB，+64 KB）** 后即可容纳 1,100–1,500 字 `512×512` 中文字库。
     - **强制全语种走原生共享 `JapanFont.arena` 分支**（11 处，覆盖 `FontSelect_1` 初始加载与 `FontSelect_2` 语言切换的 4 个阶段）：
       - 阶段 1（发起加载 `Frontend/JapanFont.arena`）：`0x244B44` (`nop`)、`0x244FE0..0x244FE4` (`b 0x245010; nop`)
       - 阶段 2（等待加载完成，跳过第 2/3 槽）：`0x244C30` (`nop`)、`0x245184` (`nop`)
       - 阶段 3（完成解析并将 `JapanFont` 指针共享赋给 `0x24/0x28/0x2c($s0)`）：`0x244C9C` (`nop`)、`0x244CE8` (`b 0x244D2C`)、`0x24520C` (`nop`)、`0x245268` (`nop`)
       - 阶段 4（跳过欧文三槽后处理，防止对同一 `JapanFont` 指针重复缩放 3 次）：`0x244D98` (`b 0x244E10`)、`0x24533C` (`b 0x2453CC`)
   - 实机 PSP-1000（32 MB）通过读条、PSA 声明与标题画面进入档案页，1,106 字形（1,108 映射，含 924 个基本汉字）`512×512` 共享中文字库实机 0 缺字渲染（`档案` / `读取档案` / `新建档案` 及整段中文提示），目标错误均未检出（0/0）；注：由于该共享字库裁去了原日文/俄文专用码位，若对外承诺保留非中/英文语种，需按语种补充码位或改用条件分支。

---

## 四、工具链与目录清单

| 路径 | 用途 |
|---|---|
| `tools/extract_all_texts.py` | 四作全量文本一键提取（含 `netcore` 包内全语种、扩展控制码回归自检、单行 TSV、64 位摘要、默认保留 `zh` 防覆写） |
| `tools/build_all_fonts.py` | 四作 41 套中文标准字库构建 + 往返自检 + 完整 `orig_glyphs/cjk_ideographs` 清单 + 图集/样张 PNG 预览 |
| `tools/shift_codec.py` | Shift 专用 `FX1?` / `Boot.cache` / `main*.bin` / `Neko .arena` 完整编解码器 |
| `tools/common_charset.py` | 常用简体字集与从译文 JSON 提取精确最小字集接口 |
| `tools/build_smoke_isos.py` | 四作实机验证 ISO 一键构建器（严格 BIGF 替换键断言 + 每槽位 0 缺字门禁 + 回读校验） |
| `tools/run_ppsspp_smoke.py` | 隔离桌面 PPSSPP（`PSPModel=0`, `Sound=True`）自动冷启动抓图与强门禁（缺日志/目标错误非零直接失败，写入 `iso_sha256`/`script_sha256`） |
| `deliver/text/` | 四作全量文本 JSON、TSV 与 `extraction_summary.json` |
| `deliver/fonts/` | 四作 41 套已构建中文字库、PNG 样张预览与 `font_build_report.json` |
| `deliver/verification/ppsspp_smoke/` | 四作实机冷启动截图、`smoke_result.json`、`all_smoke_results.json` 与 `ppsspp.log` |
| `work/eboots/` | 四作原盘提取与解密后的 ELF（本地工作目录，`.gitignore` 已排除） |
| `work/smoke_isos/` | 四作实机测试镜像（原盘 ISO 全程未改动，`.gitignore` 已排除） |

---

## 五、后续进入正式全量汉化的注意事项

1. 本次预建字库使用 1,200 字常用字集完成全链路打通与 0 缺字测试门禁；待各作 `deliver/text/*_text.json` 的 `zh` 列翻译定稿后，用 `common_charset.get_charset_from_json()` 算出精确字符集重编并通过 `verify_font_coverage` 保证各绑定槽位 `miss = 0`。
2. `Underground Rivals`、`ProStreet`、`Undercover` 的正文换行为 EA APT 英文空格断行逻辑，正式译文回写时应沿用本工具包 `examples/carbon-otc/layout/carbon_wrap.py` 或 `examples/mw510/work/build_loc.py` 的 DP 均衡预插 `\r\n` 规范，避免双倍空行。
3. 正式版需补充实体 PSP 真机、完整生涯、存读档、赛中 HUD、结算与 `netcore` 联机长路线压测；若 `ProStreet` 或 `Undercover` 后期赛中池吃紧，已解密的 `work/eboots/{prostreet,undercover}_boot.bin` 已就位，可沿池名字符串交叉引用定位容量初始化代码（`Undercover` 池名字符串位置，ELF 虚拟地址 / 文件偏移 `+0x100`：`LoadingScreenHeap` `0x41B41C / 0x41B51C`、`AipMemPool` `0x41326C / 0x41336C`、`Render: Cage Pool` `0x40D37C / 0x40D47C`、`Online: Perm Pool` `0x42B060 / 0x42B160`）。
4. 复核中发现 Shift `vram_rgba8888` 抓帧图左侧存在一条固定竖带，正式版建议结合 PPSSPP 显示输出截图或实体 PSP 拍照进一步区分软渲染抓帧伪影与界面图层效果。
