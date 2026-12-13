# 卡本谷 PSP 汉化工程手册

适用版本为《Need for Speed: Carbon – Own the City》PSP 亚版 `ULAS-42080`。本手册以 2026-12-06 的 **v17** 为基线，记录从自有原盘备份提取资源、构建汉化镜像到复现故障和验收的完整流程。

## 1. 基线与工程入口

| 项目 | 当前值 |
| --- | --- |
| 原盘 | `E:\汉化工程\极品飞车系列\Need for Speed - Carbon - Own the City (Asia).iso`，894,173,184 B |
| 原始提取资源 | `E:\deepseek-harness\nfs_psp_feasibility\carbon_otc\USRDIR` |
| 校对译文 | `E:\deepseek-harness\nfs_psp_feasibility\deliver\文本\json\CarbonOTC_中英对照_已译.json` |
| 构建目录 | `E:\Codex\work\carbon-otc` |
| v17 镜像 | `candidate-v17-psp\NFS_Carbon_OTC_Asia_CHS_candidate.iso`，908,886,016 B |
| v17 SHA-256 | `cd973c62533d0541b97d9e605bebb71d238825273a79c33fd4c29bdbd1ea34e4` |

**工作顺序**是锁定 `ULAS-42080` 原盘 → 提取资源与盘点压缩套层 → 对照 LOC 和运行时字体 → 构建中文文本、字体及字幕 → 回封 BIGF 与 ISO → 静态回读 → PPSSPP 冷启动复测 → PSP 真机验收。遇到缺字先检查实际加载的字体，遇到卡死先测相关分配器的最大连续空块。每次变更新建输出目录，保留原盘、存档与上一版可复现镜像。

- 当前构建用 Python 3.10、NumPy、Pillow、fontTools。Unicorn 用于在 MIPS32 环境中执行原版字幕解析函数。程序分析可以复用现有 Capstone 反汇编记录。
- 正文为 `C:\Windows\Fonts\simsun.ttc`，后备为 `C:\Windows\Fonts\msyhbd.ttc`。标题方正兰亭中黑和观致 8px 来自源工程的 `work\fonts`。换字体或软件环境后重跑字形、版面与内存检查，保留实际构建哈希。
- 用 `PARAM.SFO` 的游戏 ID、原盘路径和程序哈希确认地区版本。`runtime\carbon-baseline.iso` 是早期实验镜像，做原盘对照时使用上表列出的原盘。

## 2. 从原盘提取到程序分析

### 2.1 提取与盘点

原项目的 `iso_extract.py` 批量提取常用文本、字库及容器，输出里会出现 `USRDIR`。工具按后缀和目录过滤，视频和 `SYSDIR` 程序需要从 ISO 目录按文件记录单独读取。已有提取目录可直接用作本工程输入。

```powershell
$sourceIso = 'E:\汉化工程\极品飞车系列\Need for Speed - Carbon - Own the City (Asia).iso'
$extraction = 'E:\Codex\work\carbon-otc\extract-reference'
python -B 'E:\deepseek-harness\nfs_psp_feasibility\work\iso_extract.py' $sourceIso $extraction
```

单独取文件时复用 `upstream\build_psp_iso.py::collect_iso_files`。在构建目录导入 `inventory` 可取得 `ORIGINAL_ISO`、`collect_iso_files` 和 `SECTOR`。在以 `rb` 打开的原盘里查 `psp_game/sysdir/eboot.bin` 等路径，按记录的 `lba × 2048` 定位，读足 `size` 字节，写入工作副本并记录 SHA-256。`inventory.py` 可以递归盘点容器、套层、字库和字符集。它读取本机的原版与早期参考工程，重跑会生成或更新工作目录的 `inventory.json`。

### 2.2 解密 EBOOT 与验证 ELF

| 文件 | 字节数与识别 | SHA-256 |
| --- | --- | --- |
| 原盘 `PSP_GAME/SYSDIR/EBOOT.BIN` | 5,567,088 B，头为 `~PSP` | `0d46274048401f20ed8cf8677f994812aaf7392a7f9d13d9822215e42f135f4a` |
| 原盘 `PSP_GAME/SYSDIR/BOOT.BIN` | 5,566,745 B，全零占位 | `f815922307be9071086004b0de353ccbd33e05a67c8c8924482bf810983fb109` |
| 工作副本 `carbon_boot.bin` | 5,566,745 B，头为 `7F 45 4C 46`，小端 ELF | `13390704e5a741fcb97589a6c2eb382b934f40ba186b91c5930b80713c4be74b` |

1. 从自有原盘提取 `EBOOT.BIN` 并核对上表。如果已持有工作目录里的 `carbon_boot.bin`，直接校验并复用。当前构建脚本会拦截哈希不符的 ELF。
2. 从零重做时，用 `pspdecrypt -o` 处理提取的 `~PSP`。本手册编写时从原盘重新提取并解密，工具识别到 PRX 标签 `C0CB167C`、type 1，输出与现有 `carbon_boot.bin` 逐字节相同。支持解密模块转储的 PPSSPP 构建也可作备选。输出需要是完整、可加载的 ELF，包含有效程序段和重定位信息。任意运行时 RAM 转储通常只适合分析。
3. 解析 ELF 的程序段、虚拟地址及文件偏移。当前两个补丁所在段可以按 `文件偏移 = ELF 虚拟地址 + 0x100` 换算。运行时地址还有模块加载基址，当前隔离 PPSSPP 样本的基址为 `0x08804000`。换版本、换段或换进程时重新核对。
4. `build_carbon.py::patched_eboot()` 检查原始哈希和原指令，原位修改两处标量，输出至暂存目录的 `assets\SYSDIR\EBOOT.BIN`。`--render-pool-fix` 是历史参数名，在当前构建中启用这两处修改。原盘 `BOOT.BIN` 保持全零占位，`PARAM.SFO` 保持原有游戏 ID。v17 真机测试环境沿用 CFW/HEN，已验证的模拟器为 PPSSPP v1.20.4。

| 修改 | ELF 文件偏移 | 旧值 → 新值 |
| --- | --- | --- |
| `Render: Cage Pool` 容量 | `0x1D913C`，分配调用的延迟槽 | `lui a1, 0x38` → `lui a1, 0x3B`，3,670,016 → 3,866,624 B |
| 赛中赛事面板的赛道名纵坐标 | `0x11CC50`，同一字段供所有赛道名称使用 | `107.0` → `109.0`，下移 2 个 PSP 原生像素 |

从原盘提取并解密的复现命令如下。结果写到 `extract-reference`，确认哈希后可用于恢复丢失的工程 ELF。

```powershell
Set-Location -LiteralPath 'E:\Codex\work\carbon-otc'
@'
from pathlib import Path
from hashlib import sha256
from inventory import ORIGINAL_ISO, SECTOR, collect_iso_files

with ORIGINAL_ISO.open('rb') as stream:
    _, files = collect_iso_files(stream)
    record = files['psp_game/sysdir/eboot.bin'][0]
    stream.seek(record['lba'] * SECTOR)
    payload = stream.read(record['size'])
assert sha256(payload).hexdigest() == '0d46274048401f20ed8cf8677f994812aaf7392a7f9d13d9822215e42f135f4a'
output = Path('extract-reference')
output.mkdir(exist_ok=True)
with (output / 'EBOOT.encrypted.bin').open('xb') as stream:
    stream.write(payload)
'@ | python -B -
if ($LASTEXITCODE -ne 0) { throw 'EBOOT extraction failed' }
$decrypt = 'E:\Codex\2026-09-14\ni-h\work\pspdecrypt-bin\pspdecrypt.exe'
& $decrypt -o '.\extract-reference\carbon_boot.bin' '.\extract-reference\EBOOT.encrypted.bin'
if ($LASTEXITCODE -ne 0) { throw 'PRX decryption failed' }
Get-FileHash -LiteralPath '.\extract-reference\carbon_boot.bin' -Algorithm SHA256
```

《最高通缉 5-1-0》亚版的原盘 `BOOT.BIN` 自带 ELF，可以直接提取分析。卡本谷需要保留自己版本的解密 ELF 和各自的补丁地址，两个游戏的程序、池容量和资源绑定分别核对。

## 3. 文件格式与改动原则

| 层或格式 | 本作如何读取与回写 |
| --- | --- |
| ISO9660 | 扇区 2,048 B，主卷描述符从 LBA 16 开始。索引目录记录及文件 LBA、字节长度，检查小端和大端字段一致。追加修改资源时使用 16 扇区即 32 KiB 对齐，更新相关目录项及卷容量。 |
| `BIGF` / `.big` / `.viv` | 先检查魔数和外层。`BIGF` 的总长字段为小端，条目数、目录终点、成员偏移及长度为大端，成员名以 NUL 结尾。回封保留成员顺序、名字、目录尾部和原对齐，间隙零填充。v17 核对的九个包中八个为 128 B，`realfonts.viv` 为 4 B。 |
| 外层 zlib | 部分包是 `u32` 小端解压字节数加 zlib 流。检查解出长度后继续识别内部魔数，回写时保留原套层。`onlinebundle.viv` 可直接是明文 `BIGF`。 |
| EA RefPack | `10 FB` 等头型由 `inventory.unwrap()` 识别。`refpack.py` 负责无损解压和重压，可出现在 VIV 的成员中。每一层都要核对解压长度、内容和重封后的包目录。 |
| `.loc` / `LOCH` + `LOCL` | 保留原 20 B `LOCH` 头。`LOCL` 记录长度、数量与偏移表，字符串为 UTF-16LE、双零字节结尾，偏移相对 `LOCL` 起点。严格保留顺序与数量，回读逐条比对。`string.idx` 在魔数和条目数后保存 `u32 hash、u32 index` 小端数对。 |
| `.mfn` / `FntM` | 字形记录从偏移 `0x80` 开始，可为 12 B 或 16 B，包含尺寸、图集坐标、偏移、advance 和 kerning 元数据。`0x5C` 为 4bpp，每字节低半字节在左。`0x5D` 为 8bpp。像素块头为 16 B、CLUT 头为 48 B，色表是 RGBA。核对 TAR、图集像素和色表的 16 B 对齐及索引边界。图集宽高均不得超过 512 px。 |
| `.apt` / `.const` / `FontTable.txt` | APT 提供字框、场景对象和放置坐标，`.const` 有 LOC 键及脚本绑定，字体表将 Flash 字体名映射到实际 MFN。放置原点只给坐标，文本记录才给尺寸。自由漫游中的赛事、部分弹窗和 FAQ 还走程序内部的原生控件，应跟进活跃窗口对象。 |
| `.pmf` / `.stf` | PMF 是原过场电影。STF 是 13 列制表符时间轴，引用配套电影 LOC 的字符串序号。保留原 STF 表头及显示参数，用字幕源生成事件帧和文字表。 |
| `.ppst` / PSP 存档 | `.ppst` 是 PPSSPP 即时状态，可恢复旧版已载入的字库和资源缓存，适合重现旧故障。`ULAS42080001` 是游戏内存档，跨镜像测试用副本冷启动。 |

## 4. 文本、字体与布局重建

1. **对齐译文**。`main` 有 2,778 条，`trc_be2fe` 与 `trc_fe2be` 各 52 条，`netcore` 有 927 条。译文按 `index` 和 `hash` 对照英文。翻译只改 `zh`，保留数字、占位、空行、控制码、格式参数、按钮图标和原有重复条目。车名和赛道名沿用当前校对源表的既定处理。v17 替换的是 `English` 槽，老交接里曾讨论的 Dutch 槽未用于这个交付版本。
2. **定位运行时字体**。先确认同一 LOC 与全部资源副本，再用原版和旧版对照，必要时从原生控件的文字指针与字体对象确认具体 MFN。前端正文主要在 `frontend/fonts/realfonts.viv::BD11/BD12`。C.I.S.、原生赛事和 FAQ 在比赛中会走 `hud/fontbootup.viv`。赛中 HUD 另有 `hud/copy1/hudenglish.viv` 与 `copy2`。联机 `netcore` 的松散 LOC/MFN 和 `netcoreadhocboot.viv`、`netcoreinetboot.viv` 中的副本同步回写。`bundle\*.viv` 中命中的资源路径也要同步。
3. **按界面造字**。正文参考宋体点阵 12 px，标题兰亭中黑 13 px，小字用观致 8 px。在各活跃字体中覆盖其完整可见文本，避免把全表塞进每个赛中文字库。原版英数、按钮图标及 kerning 优先保持。前端 8bpp `BD11` 的 `0..239` 调色板保留，中文利用高位槽。启动包 `BD11` 单独转 4bpp 并回读检查原位移、尺寸和 advance，以压低驻留内存。
4. **按实际边框排版**。`layout/carbon_wrap.py` 以 advance 和真实墨迹右沿共同判定。C.I.S. 240 px、最多九行；原生赛事说明 200 px；FAQ 正文 300 px；已测原生确认框保留边距后用 184 px。`Popup.apt::txtMessage` 的文本记录宽约 218 px，已映射的新生涯警告用 204 px 内宽。未知控件采用保守预算，动态 `%s/%d` 还需用代表性实际值验证。程序尽量填满一行再换，保留明确段落和按键控制，省略号、闭合标点跟前文，开括号跟后文。
5. **把原因写回源脚本**。补字写进 `build_carbon.py` 对应界面的字集。断行或明确的文案例外写进 `layout/carbon_wrap.py`。单字笔画修正写进点阵构建过程，并保持原进位和盒子。再次打包后用实际 ISO 回读验证，避免只修某次生成的 VIV。

### 4.1 v17 关键原生界面绑定

| 画面 | 字库 | 重点检查 |
| --- | --- | --- |
| 自由漫游 → 选择赛事 | `HD13` 画地盘、赛道名，`BD11` 画赛事类型、正文 | 14 个地盘、30 个程序赛道键、六种类型、110 条赛事说明。`main#2066` 山区，`#2289` 外环线，`#1749` 绕圈赛。 |
| NFS 常见问题 | `HD13` 画标题，`BD11` 画正文与底栏 | `main#2359` 操作设置，`#2475` 新增内容，`#1756–1767` 为全部 12 条 FAQ 正文。 |
| C.I.S.、暂停确认框 | 启动 `BD11` 为正文，标题和暂停页脚使用启动 `HD13` 等 | 标题、排序按钮、首行顶边、最低一行、按键图标，以及车辆和视角选项的动态标签。 |
| HUD 和排名 | 两份 HUD 包内的 `nfsHudMain` 与 `nfsHudSecondary` | 僚机技能、追缉、计时和离线默认玩家名。已有存档里的名字由存档决定。 |
| 电影字幕 | 启动包 `HD13` | 合并 `subtitle_chars.txt` 的字符集，回读全部时间轴及文本。 |

## 5. 原生中文字幕

原亚版内置十段剧情 PMF 和对应 STF，缺少同名语言 LOC。电影加载逻辑需要 STF 与选定语言的 LOC 同时存在。英文槽逻辑名为 `video_XXEnglish.loc`，v17 的 ISO 目录项按实际加载路径写为小写 `video_XXenglish.loc`。

1. 从工程的原版 STF 和用户提供的 ASS/SRT 开始。`subtitles/build_subtitles.py` 逐段交叉比对 ASS/SRT 文本和时码，导入中文行。字幕源及原版 STF 的本机路径在脚本 `SOURCE_TEXT`、`SOURCE_STF` 两个常量中。
2. 按原片 `30000/1001` 帧率把时码舍入为整数帧。序号 0 留空，字幕开始时切换到对应文本 ID，结束至下一条开始之间插入空白事件。保留 STF 的显示参数。原工程得到十组文件、144 条字幕，片头实测显示中文。
3. ISO 原视频目录扇区剩 566 B，十条新 LOC 记录每条 54 B，共用 540 B。目录项字母大小写、紧跟名称的 NUL 字节、记录长度与新 LBA 是验收项。此前镜像一度能看到磁盘文件却无字幕，最后修复点是小写目录项和 NUL 终止。
4. 运行 `verify_native_subtitles.py`，用 Unicorn 调用原程序的 LOC/STF 解析函数读回所有电影的表。再在 PPSSPP 播放开场，在出现、变化和字幕间隙取帧。ISO 回读比对全部 16 个原盘 PMF 的哈希。其余剧情片段通过了解析和字库检查，仍需逐段实播确认同步和画面。

## 6. 构建与交付命令

使用新的输出目录。默认字幕构建会写 `subtitles` 工作目录，用显式输出参数可单独重建字幕。

```powershell
Set-Location -LiteralPath 'E:\Codex\work\carbon-otc'
$build = '.\candidate-rebuild'
python -B .\subtitles\build_subtitles.py .\subtitles-rebuild
if ($LASTEXITCODE -ne 0) { throw 'Subtitle asset build failed' }
python -B .\build_carbon.py $build --subtitles .\subtitles-rebuild --iso --render-pool-fix
if ($LASTEXITCODE -ne 0) { throw 'ISO build failed' }
python -B .\verify_carbon.py $build
if ($LASTEXITCODE -ne 0) { throw 'ISO readback failed' }
python -B .\verify_native_subtitles.py $build
if ($LASTEXITCODE -ne 0) { throw 'Native subtitle readback failed' }
Get-FileHash -LiteralPath (Join-Path $build 'NFS_Carbon_OTC_Asia_CHS_candidate.iso') -Algorithm SHA256
```

构建程序先出 `assets\USRDIR` 和 `assets\SYSDIR`，再基于原盘复制并追加，不就地重写原盘。ISO 正式文件在暂存镜像验证后生成。`iso-verification.json` 记录每个载荷路径、LBA、长度和哈希。`assets-audit.json` 记录压缩套层、图集和字库大小。`wrap-audit.json` 对四表给出逐行宽度、墨迹边界、断点和控制码核对。当前 v17 为 **40 个载荷、9 个 BIGF 包、298 个包内条目、3,809 条 LOC 记录、3,636 条译文、10 组原生字幕**。

手册编写时用全新的临时目录重跑了这四个步骤。独立重建结果的完整 ISO 哈希与 v17 交付版相同，临时产物已清理。

交付时从 ISO 回读字库和 LOC，既查字形记录存在，也查对应图块确有非零透明度。检查 ISO 未替换条目的 LBA 和长度、归档保留成员字节，以及 `BOOT.BIN`、`PARAM.SFO` 和 PMF。校验通过后登记镜像哈希、故障复现路线、适用版本和当次验证范围。若需要仅比较资源与程序两个变量，可以另建目录构建资源版，省略 `--render-pool-fix`。当前 v17 的可执行文件验证锁定两处程序改动。

## 7. 故障案例与决策

| 表现 | 如何确认根因 | 已落地的处理 |
| --- | --- | --- |
| 前端正常，赛中只剩「区」「圈赛」「外」 | 用 v16 加载相同即时状态。原生文本指针读到完整的「山区」「绕圈赛」「外环线」，活跃 `HD13/BD11` 的相应字形缺失。 | 按字段补实际使用的启动字体。顺手核对全部同类地盘、赛事和赛道键，冷启动进入同一面板。 |
| 「音音量」「头显示」「排方式」「操作置」 | 对照完整译文，检查暂停菜单、C.I.S. 和 FAQ 用的独立字体及标题/正文绑定。 | 补齐「音效音量」「抬头显示」「排序方式」「操作设置」和同组字集。「置」的 13 px 字形上部字腔曾挤成实线，v17 重绘笔画间隙。 |
| 字体发虚或顶部笔画被切 | 以 480×272 原生帧和 MFN 像素图对照。检查基线、`yoff`、字形原始调色板和控件裁切。 | 早期正文仅整体调亮透明度，二值字形画面未变。v16 在原盒内强化部分细竖笔。v17 让底栏「选择／返回」回到实笔画，标题「置」保留原宽高。C.I.S. 首行校正新增汉字的垂直偏移。 |
| 窄框断得太早、正文溢出或标点独占一行 | 同时测控件内宽、汉字 advance 和墨迹外边界。区分源段落、打包预换行与游戏二次换行。 | 保存返回提示从两行变为实测完整单行。FAQ 和赛事说明使用各自内宽。C.I.S. 九行高度超限的段落按原意收紧，配置 C 合排两项换挡并保留图标。 |
| 旧档车队名出现 `æçè…` 或按键图形 | 同一个旧存档在原盘和候选镜像对照，确认窄字节字段来自已保存的名称。 | 三个默认 `MY CREW` 入口保留英文窄字节形式。已有存档留给游戏内改名或更换存档副本。v16 给新档离线默认车手名设「艾迪」，数字联机占位保留。 |
| 过场无字幕 | 核对电影加载函数、STF/LOC 成对、电影字库和 ISO 目录项的原始字节。 | 补 `video_XXenglish.loc` 记录及有效时间轴，保留 PMF 和音频内容。先跑一条字幕，再构建和验证十组。 |
| 抬头、赛道名与相邻行贴得太近 | 从正常画面确认共用字段，按 480×272 量墨迹上下沿。 | v17 仅调整赛道名纵坐标。对照帧中「外环线」从 y=107–119 移到 y=109–121，赛事类型和现金奖励位置一致。 |
| 比赛或自由漫游加载卡死、空地址写入 | 同一存档分别测原盘、旧汉化、新候选。记录错误 PC、请求大小、对应池的最大连续空块和独立 VRAM。 | 先缩减图集和赛中常驻字集。v16 在确认主堆余量后只给 `Render: Cage Pool` 增加 192 KiB，v17 沿用。 |

### 7.1 内存验证与版本演进

- 早期 v1 的全量资源可启动，但赛中工作集过大。v7 阶段压缩 HUD 字集、定位字幕链路；中间一版故障时只剩 7,856 B 连续空间，待分配需求为 32,784 B。独立纹理 VRAM 仍有 1,150,688 B 连续空间。v9 快速赛故障时，渲染池最大连续块只剩 144 B。
- v14 重点缩减启动 `BD11` 图集并修首行，使用原渲染池容量。v15 修复用户真机反馈的选项和 C.I.S. 字集，但同一存档进入自由漫游时原盘通过，v15 在隔离模拟器停在加载页。加载中的渲染池最大连续空块为 192 B。用户另一次日志记录了 PC `0x08890C50` 向空地址写入。归档中保留了两种症状各自的证据。
- v16/v17 从实测 19,086,336 B 的父主堆分给渲染池 192 KiB。v16 诊断构建在约 75 秒驾驶、追缉与暂停采样中，父主堆至少保有 339,200 B 连续空间。+256 KiB 试验也能加载，但父主堆更紧。v17 赛事路线渲染池最大连续空块为 105,920 B。这些数字属于所测路线。
- `AipMemPool` 4 MiB，普通赛道已进入驾驶后释放。`LoadingScreenHeap` 175 KiB，先前加载采样剩约 47,184 B。联机永久池 512 KiB、临时池 4 MiB，生命周期不同。卡本谷保留这几个池的容量。另作的联机池借用方案需要重新证明分配时序和独立余量，才能用于本作。

## 8. 运行复测和交接

1. 用隔离 PPSSPP profile，`PSPModel=0`、32 MB、原生 480×272、软件 OpenGL、音频开。复用工作区的黑箱脚本，配置、日志、截图和测试存档都写到隔离目录。原盘、旧版、候选逐个冷启动，用同一游戏存档副本。旧 `.ppst` 只用于旧镜像故障重现。
2. 最短路线为「掌控都市 → 继续 → 车队据点 → 开始自由漫游」。按 Start 后停在「继续自由漫游」，向右两次打开「选择赛事」核对山区、外环线和说明。赛事页退回后，选「NFS 常见问题」核对「操作设置」「新增内容 → 开放世界」，再到「保存并退出」看确认对话。进入确认框即可检查文案。
3. 扩展回归按「快速赛 → 驾驶 → 暂停 → 重开 → 退出主菜单」以及自由漫游追缉路线。同步记录 `sample_pools.py` 的 `occupied_bytes`、`largest_free_span`，查看 `MEMMAP`、UMD 读取错误和 GPU 非法地址。PPSSPP 的既有音频通道和信号量警告可在原盘对照日志中出现，归因要结合是否停滞及具体调用点。
4. 给真机测试者提供新 ISO 名称和哈希。用游戏存档启动后重点检查缺字修复、赛道名间距、操作设置、保存返回提示和长时间漫游。v17 留待真机、后期生涯、联机峰值与其余电影实播验收。

本机已有 [v17 隔离启动脚本](runtime/runs/v17-psp-launch.py)。从构建目录执行 `python -B .\runtime\runs\v17-psp-launch.py` 会复制测试存档并启动指定 ISO。命令行可用 `press cross`、`press start`、`shot event_panel` 和 `quit`，截图和池采样写入 `runtime\runs\v17-psp`。该入口用于后续复现，手册编写期间验证的是解密、构建和回读流程。

### 常用入口和证据

- [v17 交付镜像](candidate-v17-psp/NFS_Carbon_OTC_Asia_CHS_candidate.iso) · [版本验收记录](Carbon-OTC-Verification.md) · [实施规格](Tech-Spec.md)
- [构建脚本](build_carbon.py) · [格式盘点](inventory.py) · [换行与控制码校验](layout/carbon_wrap.py) · [ISO 回读校验](verify_carbon.py) · [字幕原生解析校验](verify_native_subtitles.py)
- [已复验的本机 PSP 解密工具](<E:/Codex/2026-09-14/ni-h/work/pspdecrypt-bin/pspdecrypt.exe>) · [PSP 提取工具](<E:/deepseek-harness/nfs_psp_feasibility/work/iso_extract.py>) · [双语 JSON 导出实现](<E:/deepseek-harness/nfs_psp_feasibility/work/dump_loc_json.py>)
- [ISO 与字体回读报告](candidate-v17-psp/iso-verification.json) · [四表换行审计](candidate-v17-psp/wrap-audit.json) · [资源体积审计](candidate-v17-psp/assets-audit.json) · [字幕构建报告](subtitles/build_report.json)
- [v16 用户即时状态的运行时字库绑定](runtime/runs/v17-event/state-font-binding.json) · [赛道名下移像素对照](runtime/runs/v17-delivery/event-track-position.json) · [v17 FAQ 画面](runtime/runs/v17-event/v17-release/faq-open-world-body.png) · [保存返回确认框](runtime/runs/v17-system/save_dialog.png)
- [隔离模拟器驱动](runtime-evidence/ppsspp_driver.py) · [内存采样脚本](sample_pools.py) · [自由漫游渲染池采样](runtime/runs/v17-delivery/scene-pools.jsonl)
- [前作手册](<E:/deepseek-harness/nfs_psp_feasibility/MW510_PSP汉化从头到尾完整技术文档.md>) · [原工程 MEMORY](<E:/deepseek-harness/nfs_psp_feasibility/MEMORY.md>)
