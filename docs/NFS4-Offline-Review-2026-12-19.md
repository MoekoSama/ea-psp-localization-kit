# 四作汉化镜像离线复核 · 2026-12-19

## 原报告中需要修正的判断

对照《NFS4_四作字库打通与全量文本提取报告》。

1. 高风险。原报告把 PPSSPP 的 PSPModel=0 写作“实机 PSP-1000”。旧截图只能证明旧测试包在模拟器中的表现。新包改了可执行文件和资源分配，不能沿用原结论。运行环境必须支持修改后的明文 ELF。
2. 高风险。常用字样张通过无法证明正式译文的各字体槽都能显示。复核发现前端 HD13、MyriadPro-Regular12 分别缺 44、112 个字幕字符，已把听译字集加入启动及前端相关字体。HUD 使用短文本和 TRC 子集，启动字库使用加载相关子集。未知场景仍有缺字风险。
3. 中风险。普通菜单语言后缀与视频后缀不同。ProStreet 的主表使用 eng_us，视频按 English 查找。Undercover 原盘无这套 STF，新建文件即使符合读取格式，能否在原生播放路径自动启用仍需运行验证。
4. 中风险。原文建议均衡断行，可能让短句过早换行。本次保留段落，优先填满当前行。主表、弹窗及联机、Shift、字幕分别以 276、252、340、400 px 作为测宽上限。读取生成后 FntM 或 Neko 的字形前进量和右侧墨迹边界，字幕另用 STF 的 410 px 框复核。尚未从 EBOOT 和每个界面资源还原全部控件的实际绑定、缩放与动态插值。英文行及部分演职员控制行未强制重排。

## EBOOT 与内存

| 游戏 | ELF 虚拟地址 | 修改值 KiB | 资源依据 |
|---|---|---|---|
| Underground Rivals | 0xB12F4 | 149 → 277 | loadingbootup 展开成员合计 177312 → 225280 B |
| ProStreet | 0x16A2B4 | 175 → 303 | fontbootup 展开成员合计 109968 → 217072 B |
| Undercover | 0x145B94、0xA01DC | LoadingScreenHeap 175 → 367，AipMemPool 3584 → 3968 | fontbootup 展开成员合计 317344 → 493536 B，realfonts 展开成员合计 381227 → 720399 B |
| Shift | 0x1BE3B4 | Fonts 160 → 224 | 复用原项目补丁，JapanFont 171904 B，Boot.cache 从 1613824 降至 1331200 B |

前三作校验原 ELF 摘要、原盘 EBOOT 与指令，再修改容量高半字。回读还原这些字后与基准 ELF 逐字节相同。Shift 通过 Data.fxp 后方零填充区域扩展，保留 Data1.fxp 地址及原盘总长。

扩容依据为增量估算。Undercover 原版 fontbootup 展开合计已超过原加载池，不能假定所有成员同时进入该池。新包 HUD 单份展开合计从 1847968 增至 2250160 B。两个池若同时保留，会多占 576 KiB，其他堆可用空间可能下降。加载、解压、字体上传、视频解码、切换到比赛时的实际并发峰值未知。未修改未证实的池或依赖额外硬件内存。

## 文本、音轨与回读

- D:/text 下 12 份 TSV 按行与仓库 1b46341 的 deliver/text 一致。11348 行中 11169 行非空，另 179 行源文为空白。Undercover 主表 1990 为特殊字符样本，两处字面反斜杠按原字符保留。镜像回读逐行比对非空白字符及非换行控制符序列。Shift 的 US 和 UK 槽均用美国英语对应译文，共享字体对其他语种有影响。
- 使用随附 WAV 重听对应视频，利用 MP4 和 PMF 的时长、抽帧核对对应关系。未直接解码原盘 PMF 音频。ProStreet 13 段 58 条，Undercover 18 段 144 条。英文听写仅存 work/listening，镜像和附带 SRT 使用中文。Undercover 第 05 段 36.84 秒附近的修车对白受背景声遮挡，“把缸盖抛光”属推听。
- ProStreet 0x1C3D74 和 Undercover 0x1BAE2C 的语言选择路径指向 English。写入 video_XXenglish.loc 和 video_XX.stf。按 30000/1001 帧率对照 SRT 回读全部事件及空白清屏项。相关启动及前端字库字幕字符缺失为零，所查字体最大行前进量分别为 386、352 px。
- 按原容器对齐重包，追加文件按 16 扇区对齐，视频目录更新路径表。四作分别核对 1048、1247、1592、9 个未变目录项的内容，包含原 PMF。ISO 目录下 report.json 和 SHA256SUMS.txt 以最终镜像为准。
- 本地重建顺序为 tools/offline_text.py、tools/listening_export.py、tools/offline_build.py underground_rivals prostreet undercover shift、tools/offline_verify.py。使用启用断言的 Python，保留本地 work/eboots、smoke_assets、video_review、listening 以及原盘和 Windows 字体。旧 work/captions 路径不参与本次打包。

本次未启动模拟器。实体 PSP-1000 后续重点核对冷启动、读档、字幕打开与清屏、视频转比赛、连续重赛、存档和联机菜单。
