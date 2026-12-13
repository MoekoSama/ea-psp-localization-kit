# 卡本峡谷 PSP 汉化移植验收记录

## v17 缺字、字形与换行修订

- 最终镜像位于 `candidate-v17-psp`，大小 908,886,016 B，SHA-256 为 `cd973c62533d0541b97d9e605bebb71d238825273a79c33fd4c29bdbd1ea34e4`。运行 `python -B .\build_carbon.py .\candidate-v17-psp --subtitles .\subtitles --iso --render-pool-fix` 可重建，再用 `verify_carbon.py` 和 `verify_native_subtitles.py` 回读。
- 在隔离环境以 v16 载入用户桌面的 `.ppst`。面板实际读到「山区」「外环线」「绕圈赛」。运行时字体对象分别为启动包 `HD13.mfn`、`HD13.mfn`、`BD11.mfn`，故只渲染了「区」「外」「圈赛」。审计覆盖 14 个地盘、30 条赛道名、六种赛事类型和 110 条赛事说明，也检查了 FAQ 目录及 12 条详情、GPS、比赛结果标题、设置、两套语种 HUD 字库和联机正文。已知绑定的字体按实际不透明像素回读覆盖。
- FAQ 目录中的「操作设置」「新增内容」一起补齐。重画 13 px 标题字「置」的上部字腔与下部横笔。底栏「选择」「返回」的四字保持原笔画和走字宽，去除启动 BD11 上的半透明补边像素，其余弹窗字的笔画处理沿用 v16。
- 赛事说明的代码宽度为 200 px，FAQ 正文为 300 px。保存返回、退出类原生弹窗用 184 px 内宽。开始新生涯确认文案按 APT 消息字段的约 218 px 宽度扣除内边距，使用 204 px。C.I.S. 使用 240 px、九行。默认重排优先使用可用行宽，保留原有段落、按键图标和格式参数，省略号与前文相连。四表 3,809 条回读，3,636 条译文完成度量，429 条相对 v16 调整换行。44 条有原文显式换行的记录通过段落、换行及控制检查。对尚无明确控件绑定的字段使用保守宽度预算。
- v16 将保存返回提示在「返回」中间切成两行。v17 同一确认框显示为完整单行，FAQ 的「操作设置」及「开放世界」正文实际画面可读。「山区」「绕圈赛」「外环线」同时完整显示。所有赛道名共用同一个位置参数，从 y=107 调整到 y=109。像素对照中「外环线」的墨迹范围从 y=107–119 移到 y=109–121，赛事类型与现金奖励位置一致。
- PSP-1000 32 MB 配置进入自由漫游和赛事面板时，渲染池最大连续空闲块实测 105,920 B。启动字体较 v16 增加 9,376 B，单套赛中字库增加 1,664 B。内存池容量沿用 v16。40 个载荷和 9 个归档对齐回读通过，10 个字幕轨通过原生格式检查，16 段原版 PMF 内容一致。

- [v17 最终镜像](candidate-v17-psp/NFS_Carbon_OTC_Asia_CHS_candidate.iso)
- [用户即时存档 v16 画面](runtime/runs/v17-event/state-frame.png)
- [即时存档的字体与完整文本](runtime/runs/v17-event/state-font-binding.json)
- [v17 下移后的赛事面板](runtime/runs/v17-delivery/event_track_shift.png)
- [v17 赛道名坐标对照](runtime/runs/v17-delivery/event-track-position.json)
- [v17 操作设置](runtime/runs/v17-event/v17-release/faq-controls-body.png)
- [v17 常见问题正文](runtime/runs/v17-event/v17-release/faq-open-world-body.png)
- [v16 保存返回确认框](runtime/runs/v17-event/v16-save-dialog.png)
- [v17 保存返回确认框](runtime/runs/v17-system/save_dialog.png)
- [v17 ISO 和字库回读](candidate-v17-psp/iso-verification.json)
- [v17 四表宽度、换行、标点审计](candidate-v17-psp/wrap-audit.json)

## v16 自由漫游与字形修订

- v16 候选镜像为 908,886,016 B，SHA-256 为 `c42f03a7b82f5190bdaca7f6a6f1191c1a45d955c534a3c5133102c003eb4d74`。构建命令使用 `python -B .\build_carbon.py .\candidate-v16 --subtitles .\subtitles --iso --render-pool-fix`，随后用 `verify_carbon.py` 和 `verify_native_subtitles.py` 回读。
- 同一份 `ULAS42080001` 存档分别从原盘和 v15 冷启动。原盘进入道路，渲染池最大连续空闲块为 180,672 B。v15 在自由漫游加载停滞，最大连续空闲块只剩 192 B。用户提交的 v15 蓝屏日志记录了 `0x08890C50` 向空地址写入，隔离模拟器复现的是加载停滞。存档副本与用户提供的 `DATA.BIN` 哈希一致。
- `Render: Cage Pool` 的容量立即数在 ELF 文件偏移 `0x1d913c`，从 3,670,016 B 增至 3,866,624 B。增加的 192 KiB 来自 19,086,336 B 主堆。自由漫游进入驾驶时 `AipMemPool` 和 `LoadingScreenHeap` 已释放。实测路线中，+192 KiB 测试镜像在驾驶、追缉、被捕和暂停的约 75 秒采样中，渲染池最小连续空块为 123,504 B，父主堆为 339,200 B。更大的 +256 KiB 方案也可进入，父主堆余量更小。Carbon 联机内存池保持原版容量。
- 用同一存档冷启动最终 v16 镜像，进入自由漫游并累计采样驾驶 45.72 秒，截图车速 56 MPH，渲染池最小连续空块 116,416 B。PPSSPP 使用 PSP-1000、32 MB、原生分辨率、软件渲染、开启声音。原版和 v16 日志都出现初始化音频与信号量警告，v16 驾驶中无 MEMMAP 错误。此轮硬件兼容性仍需实体 PSP-1000 验证。
- 删除确认框使用启动包 `BD11`。12 px 点阵主体只含透明和全不透明像素，调色板整体加亮的试验在该弹窗中像素完全相同。保留字体布局和原版字形后，仅在新增汉字内部强化部分细竖笔。同一确认框的 480×272 帧比较有 162 个像素的绿色通道变亮，高亮墨迹边界保持 `x=148..274`、`y=104..116`。暂停菜单使用启动包 `HD13`，新增汉字上移 1 px。
- 赛中两个 HUD 包的两套字库均回读核对「破风手」「刺客」等僚机词。新档离线默认车手名是「艾迪」，现有存档和数字联机占位保留。3,809 条表项完成回读，3,636 条译文通过对应控件预算审计。40 个替换或新增载荷按 32 KiB 对齐，9 个 BIGF 包按各自原版对齐。16 段 PMF 保持原始内容，10 个中文字幕轨通过原生 LOC/STF 检查。v16 的 PPSSPP 片头画面显示中文字幕。

- [v16 候选镜像](candidate-v16/NFS_Carbon_OTC_Asia_CHS_candidate.iso)
- [删信弹窗原生帧对比](runtime-evidence/v16-delete-font-comparison.png)
- [v16 片头中文字幕](runtime-evidence/v16-sharp-live/check_story.png)
- [v16 新档赛中默认玩家名](runtime-evidence/v16-sharp-live/fresh_race.png)
- [+192 KiB 自由漫游追缉](runtime-evidence/v16-plus192-live/second_drive.png)
- [最终 v16 冷启动驾驶](runtime/runs/v16-freeroam/candidate-v16-guarded-drive-final.png)
- [最终 v16 渲染池采样](runtime/runs/v16-freeroam/candidate-v16-guarded-drive-pools.jsonl)
- [+192 KiB 父主堆采样](runtime-evidence/v16-plus192-live/parent-main-heap.jsonl)
- [v16 字形和对齐回读](candidate-v16/iso-verification.json)

## v15 真机反馈修订

- v15 大小为 903,315,456 B，SHA-256 为 `72ec51be4a2e50072101444188175c29accd7b2e0d2f42ec9092e2f3a7db7ae7`。构建方式沿用下文，将目标目录替换为 `candidate-v15`。
- v14 的前端字库有「效」「抬」「序」。暂停页与 C.I.S. 实际使用的启动字库缺字，部分启动字体也缺少视角选项「近景／远景」里的「景」。v15 从 20 条对应 LOC 回读验证全部 46 个非空白字符，启动包七个重建字库均有覆盖。
- 真机照片将红线投影到 480×272 PSP 画面后，右边约为 x=456，正文左边约为 x=198–200。取 240 px 的断行预算，实测帮助页可放九行。205 条 C.I.S. 相关记录全部通过。按同一预算重审 v14 时，19 条有超宽行，两条已有超过九行的正文。更窄的预算下有三条长剧情说明需要压缩行数，保留关键信息和原空段落。
- 破风手、刺客和重撞手的教程按语义重排。重撞手正文从 7 行、最宽 286 px 调整为 6 行、最宽 204 px。HD13/HD14 的常规汉字统一墨迹基线。「重撞手操作」的墨迹高度由 11–14 px 统一到 13 px，字宽沿用原设定。一类笔画天然短的汉字保持原字面比例。
- 全部 3,809 条 LOC 按原格式回读。3,636 条译文逐行检查 advance、实际墨迹右边、标点和换行，已知 C.I.S. 正文再核对行数。173 条控制、数字、占位或空记录逐条保持原文。全表发现一行英文版权词目虽 advance 合格，右侧墨迹仍多 1 px，已经调整断行。动态占位符和部分未实测界面仍受原控件实际边界影响。
- 从 ISO 回读全部 39 个替换或新增载荷，校验 9 个包中的 298 个资源条目及其对齐。相对 v14 有五个载荷变化。所有 16 个 PMF 字节一致，10 个字幕轨通过原生读取测试，原版程序哈希一致。
- PSP-1000 模式、32 MB、开启音频的 v15 快速赛已完成加载、驾驶、确认重开和返回前端。此路线测得渲染池最小连续空块为 107,568 B。日志未出现 MEMMAP、DVDUMD_READ 或 GPU 非法地址。

- [v15 候选镜像](candidate-v15/NFS_Carbon_OTC_Asia_CHS_candidate.iso)
- [v15 四表宽高审计](candidate-v15/wrap-audit.json)
- [v15 字形及对齐回读](candidate-v15/iso-verification.json)
- [v15 快速赛内存采样](runtime-evidence/candidate-v15-live/scene-pools.jsonl)
- [v15 暂停选项](runtime/runs/v15-baseline/v15_options_submenu.png)
- [v15 C.I.S. 收件箱](runtime/runs/v15-baseline/v15_cis_inbox_from_race.png)
- [重撞手教程运行画面](runtime-evidence/v15-card-probe/brawler_card.png)。诊断镜像仅在开场卡特卡片中替换为 v15 的实际教程标题和正文，使用相同的字体与渲染框。

## v14 历史记录

- 目标为《极品飞车：生死卡本谷 掌控城市》PSP 亚版 `ULAS-42080`。构建基于原盘及现有校对译文，生成独立候选 ISO。
- v14 候选镜像为 903,315,456 字节，SHA-256 为 `03eabf5294c663f3de71124807b493f9023e7348eaaac0aa51be2a8ca072ba13`。

## 字体与换行

- 正文使用宋体点阵 12 px，标题兰亭中黑 13 px，窄控件用观致 8 px。`BD11` 保留原版 8bpp 索引中 `0..239` 与按键图标，汉字使用空闲高位调色板。所有重建字形页宽高 ≤512 px。原字形的像素、位移、advance 与 kerning 数据已回读逐项比较。
- 4 张 LOC 表共 3,809 行，3,636 条可译记录通过像素预算、断点标点和逐条回读。44 条原版英文显式换行的行数和空段落边界全部匹配，新增的孤立标点行和静态超宽行均为零。控制码、占位符、按键图标和重复条目一致。退出提示是审计中单独记录的文字调整，第二行改为「注意：未保存进度会丢失。」。
- C.I.S. 卡片和赛中退出提醒用 `fontbootup.viv::BD11.mfn`。继续保留两套前端正文的全表覆盖，启动 `BD11` 回读核对了 1,042 个剧情、控制说明、弹窗和 TRC 字形。C.I.S. 标题「车队信息系统」在启动包全部七个重建字库中逐字回读通过。Carter 按英文画面的三行语义断开，Sara 用四行。移除首行中文的负垂直偏移后，PNG 对照显示汉字顶部完整。
- Config A 的标题和末项 `后视` 在原译与游戏画面中完整。Config C 有两个额外动作，合排为一行并去掉标题空行，总计九行，保留全部按键图标。卡特头像下方读取存档里的车队名，按窄字节绘制。v14 新档显示 `MY CREW`，三个默认车队名条目保留原版英文。用早期测试存档在原盘和候选版中复现了同样乱码，镜像资源替换不会清理旧存档字段。
- APT 依据包括 `EventSelection.apt::m_eventInfoText` 的 x=233 和 `SelectCar.apt` 的小型统计字段。构建阈值为弹窗 156 px、分栏 216 px、长段 288 px。绑定到实际文本框的宽高、运行时值替换、滚动和分页需要场景确认。
- 所有新字库通过了其实际输入字形覆盖检查，最大图集为 512×490 px。两个赛中 HUD 字库只生成竞速提示、名次、计时等指定文本集合，以控制渲染池占用。后续生涯和在线界面的动态字符串需要实测。

## 过场字幕

- 原程序 `0x192d3c..0x192ef4` 同时加载 `video_XX.stf` 和 `video_XX<语言>.loc`，英文本地化槽对应 `video_XXEnglish.loc`。字幕字体来自 `hud/FontBootUp.viv::HD13.mfn`。
- 从用户提供的 ASS 与 SRT 交叉检查 144 条字幕，只保留中文内容。10 张时间轴按原 PMF 实测 `30000/1001` 帧率转换，帧取整误差 ≤16.6 ms，字幕间隙插入空白事件。359 个打印字符全部覆盖，最长行 357 px，原框宽 410 px。
- 用 Unicorn MIPS32 单独执行原游戏的 LOC 字符串读取函数和 STF 解析函数。10 组资源逐条匹配文本、帧号、字符串 ID 和生效的字幕框参数。该验证覆盖解析过程，画面仍以 PPSSPP 为准。
- 10 个字幕文件记录占用原视频目录扇区空余空间的 540 B。磁盘名为小写并由 NUL 终止。缺少 NUL 的两组运行构建未读入字幕，修复后开场中文可见且字幕间隙为空。
- 所有 16 个原盘 PMF 均经整文件 SHA-256 比对，`BOOT.BIN`、`EBOOT.BIN`、`PARAM.SFO` 也通过了对应比对。实测了第 0 段开场过场。其余九段通过了原生 STF／LOC 函数回读与字库检查。

## 内存与对齐

| 资源 | 原版字节 | 旧汉化字节 | 本次字节 |
| --- | ---: | ---: | ---: |
| `realfonts.viv` | 241,986 | 2,808,960 | 1,155,076 |
| `fontbootup.viv` | 43,727 | 801,904 | 212,224 |
| `fontbootup.viv` 内字体解码量 | 119,184 | 1,264,368 | 409,264 |
| `hudenglish.viv`，每份 | 385,524 | 701,344 | 412,672 |
| `bootbundle.viv`，解开外层 zlib | 2,842,308 | 6,063,792 | 3,822,976 |
| `netcoreadhocboot.viv` | 589,986 | 1,613,664 | 1,053,440 |

- Carbon 程序的 `LoadingScreenHeap` 固定为 `0x2bc00`（175 KiB），`AipMemPool` 为 `0x400000`（4 MiB）。在线永久、临时池参数分别为 512 KiB、4 MiB。数值来自本作程序分配点，表中为文件或解码体积，内存峰值以运行采样为准。
- 原盘在相同版本 PPSSPP、PSP-1000 32 MB、软件 OpenGL、开启音频的配置中可以进入首场比赛。字库过大的中间版在同处触发空目标地址 `memcpy`。暂停在 `0x08880e00` 时，调用方需复制 `0x8010` 字节，`Render: Cage Pool` 的 3,670,016 字节里最大连续空块只有 7,856 字节。同一时刻独立 VRAM 纹理池尚有 1,150,688 字节连续空间，故障来自主内存中的渲染池。
- 原版快速赛通过。v9 快速赛失败时渲染池最大连续空块只剩 144 B，独立纹理显存仍有 1,150,688 B。v13 恢复完整正文后，快速赛仍出现内存访问和 GPU 错误。v14 只将启动 `BD11` 转为原程序支持的 4bpp，字形坐标、宽高、advance 和字形覆盖延续 v13。原盘的 8bpp 按键色阶在启动字库量化为 16 色，前端字库保留原始色阶。
- 用 PPSSPP v1.20.4 的现有独立黑箱配置，PSPModel 0、32 MB、软件 OpenGL、音频开启。v14 实际加载两条不同城市路线，分别在驾驶中暂停，确认重开并检查计时归零，最后返回主菜单。最少 151 个连续与场景采样中，渲染池峰值 3,579,744 B，最小最大连续空块 90,272 B。显存纹理池最小最大连续空块 18,080 B。测试覆盖的日志无 `MEMMAP`、`DVDUMD_READ` 或 `CALL to illegal address`。启动音频通道和切换场景时的信号量告警在原版也可复现，WebSocket `10054` 来自调试连接断开。
- 新建存档的首场生涯实测 237.2 秒，含四段驾驶和三次确认重开。三次重开后比赛进度全部回到 0%，计时依次为 3.00、2.97、2.96 秒，随后确认退出并返回主菜单。日志中三类游戏错误均为零。另用原测试档确认配置 C 的九行帮助、选项页和两行退出提示。
- 8 个重打包资源保留 128 B 对齐，`realfonts.viv` 保留原版 4 B。逐项回读检查了 298 个包内条目、条目间零填充及压缩类型。FntM 的图集与调色板起始位置满足 16 B 对齐。ISO 的 39 个补丁资源以 32 KiB 对齐追加，1,631 个未替换文件的 LBA 和长度一致。原盘前缀除预期目录字段和卷大小字段外逐字节一致。

## 固定池容量与可借空间

- `Render: Cage Pool` 在 MIPS 虚拟地址 `0x1d9038` 的调用延迟槽 `0x1d903c` 传入 `0x380000`。子池回溯至实测 19,086,336 B 的上级主堆。主菜单最大连续空块 5,887,904 B，首场生涯 1,918,352 B，已测市区快速赛 1,432,176 B。增加子池会消耗同一个主堆的余量，还需验证启动、赛前加载、赛后结算和联机路径的重叠峰值。
- `AipMemPool` 为 4 MiB，离开前端进入比赛时释放。缩减它会减少前端余量，已进入比赛时它也没有额外常驻空间可借。175 KiB 的加载堆在采样中占用 132,016 B，只剩 47,184 B。两个池缺少可作为常规供体的证据。
- 在线永久池和临时池分别在 `0x255628`、`0x25534c` 传入 512 KiB 和 4 MiB，由联机初始化创建。当前测试未覆盖联机峰值。先保留原池容量与两份程序文件。后续若特定赛道再次耗尽渲染池，优先在隔离副本试验从同一主堆增加 128–256 KiB，再以 PSP-1000 验证其他流程。

## 构建与证据

在 `E:/Codex/work/carbon-otc` 运行以下命令。构建读原项目、系统字体和双语字幕目录。

```powershell
python -B .\subtitles\build_subtitles.py
python -B .\build_carbon.py .\candidate-v14 --subtitles .\subtitles --iso
python -B .\verify_carbon.py .\candidate-v14
python -B .\verify_native_subtitles.py .\candidate-v14
```

- [修正版 ISO](candidate-v14/NFS_Carbon_OTC_Asia_CHS_candidate.iso)
- [ISO 回读与 SHA-256](candidate-v14/iso-verification.json)
- [BIGF 与字库体积](candidate-v14/assets-audit.json)
- [四表换行审计](candidate-v14/wrap-audit.json)
- [剧情字幕时间轴静态验证](subtitles/build_report.json)
- [原生字幕解析测试日志](native-subtitles-v14.log)
- [APT 控件和字库子集审查](layout/static-review.md)
- [FntM 字体样张](font-style-preview.png)
- [比赛空指针与内存证据](runtime-evidence/candidate-v5-live/at-failed-texture-allocation.json)
- [加载、比赛及重开分阶段的实测池](runtime-evidence/candidate-v14-live/scene-pools.jsonl)
- [主堆连续采样](runtime-evidence/candidate-v14-live/main-heap-samples.jsonl)
- [卡特卡片与完整标题，新档](runtime/runs/candidate_v14_clean/cis_carter.png)
- [同一旧档在原版显示的车队名](runtime-evidence/original-quit-live/original_carter_same_save.png)
- [配置 C 帮助](runtime-evidence/candidate-v14-live/controls_c_final.png)
- [生涯退出确认](runtime-evidence/candidate-v14-live/career_exit_confirm.png)
- [运行时过场字幕](runtime-evidence/candidate-v14-live/native_chinese_caption.png)
- [清洁存档生涯重开压测](runtime/runs/candidate_v14_clean/stress_summary.txt)
- [清洁存档退出后回到主菜单](runtime/runs/candidate_v14_clean/after_quit.png)
