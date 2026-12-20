# Carbon OTC & MW510 R2 深度排查与修订报告（2026-12-20）

## 1. 排查方法与覆盖范围

沿用 NFS4 R4 相同手法，对基线盘 `D:/极品飞车系列/CHS-Offline-NFS2/carbon_CHS.iso`（Carbon v17 离线修订版）与 `mw_CHS.iso`（MW510 v12 离线修订版）执行全量静态反汇编、字库审计、APT+同场景 `.msh` 贴图测宽、占位符展开测宽及隔离 PPSSPP（`PSPModel=0` 32 MB + `Sound=True`）冷启实机核查：

1. **EBOOT 反汇编**：分析两部明文 ELF 中 `HudWrappedText::Init`、`LoadingScreen`、`RaceStatus`、`PopupLine`、字体 ID 表及全部 ASCII LOC 键引用。
2. **全量字库审计**：检查全部 `.viv` / bundle 嵌套 `.mfn` 图集尺寸、色表透明索引、中英基线 `yoff`/`yoff+h`、像素非空、1px gutter 及各阶段字库对 `main`/`trc`/`netcore`/`video` 表的缺字归因。
3. **APT + 同套 `.msh` 贴图 + 占位符展开测宽**：突破 `docs/NFS2-Repair.md` 仅覆盖 `$label` 控件的限制，全量排查未标标签/动态替换框（赛事详情、FAQ、媒体中心、弹窗、地图/挑战提示、确认框）在代入真实 `<BN>/<TN>/<TM>/<ET>/%s` 后的实际渲染像素宽。

## 2. 实锤问题与 R2 修复明细

构建脚本：`tools/nfs2_r2_repair.py`；原盘与 `CHS-Offline-NFS2` 只读保留，新镜像输出至 `D:/极品飞车系列/CHS-Offline-NFS2-R2/`，全程保持原盘 LBA、目录顺序与固定内存池指令不变。

### A. 《极品飞车：卡本峡谷 掌控都市》（Carbon OTC · `ULAS42080`）

| 类别 | 根因证据 | 修复措施 |
|---|---|---|
| **EBOOT/APT 硬编码超限** | EBOOT `0x11bda4` `HudWrappedText::Init` 宽 **`160.0 px`**（`M_Rival_Ready` `#1998`）；`eventselection.big` 挑战框 **`143×34 px`**；`map.big` `'You are ready'` 框 **`85×83 px`**。`#1998` 模板已 `186px`、`#1982`（`M_Rival_Challenge`）单行 `216px`（代入 `%s/%d/%s` 达 `290~340px`）。 | `#1998` 精排为 3 行（`≤ 72px` + `%s`）；`#1982` 严格保留 `%s -> %d -> %s` 顺序精排为 3 行（模板 `≤ 66px`）。 |
| **APT 框超限** | `mcaddmusicinfo.big` `$T_MediaWelcome`（`#2415`）框宽 **`268×132 px`**（`online_body`），原译 `288px`；`faqtemplate.big` 框宽 **`294×171 px`**（`BD11`），`#1756..#1767` 中 10 条宽 `298~300px`。 | `#2415` 按 `online_body ≤ 248px` 重排（8 行）；10 条 FAQ 按 `BD11 ≤ 282px` 重排（`≤ 10` 行）。 |
| **确认框/碎尾** | `addmemberconfirm.big` / `buypopup.big` 宽 **`177 px`**，`#1549` 代入双 `%s` 超宽、`#1835` 单行 `186px`、`#1838/#1893` 2 字碎尾；`netcore` `#283/#527/#533/#556` 2 字碎尾。 | 全部按安全框宽重排并消除碎尾，同步写回 `netcoreadhocboot.viv` 与 `netcoreinetboot.viv`。 |
| **启动字库缺字** | `hud/fontbootup.viv::BD11.mfn` 缺少 EBOOT 引用键中的 7 个汉字：`峡/谷`（`M_Game_Name`）、`延`（`HD_Msg_Time_Increased`）、`均/户/端/络`（联机断线提示）。 | 从同盘 `realfonts.viv::BD11.mfn` 无损移植 7 字并匹配 16 色 CLUT 与竖笔强化；图集维持 **`512×332`**（**0 像素增高、0 显存净增**），同步写回 `bootbundle.viv`。 |
| **单位漏译** | `HUD_KPH`（`#1468`）与菜单选项（`#2257`）仍为 `KM/H`；实测 `公/里///时` 4 字均已存在于 `hudenglish.viv` 两套 HUD 字库中。 | `#1468`、`#2257` 译为 `公里/时`（不动 `hudenglish.viv`，0 赛中显存增幅；`MPH` 因 `hudenglish` 缺“英”字暂维持英文以避免扩大赛中 HUD 纹理池）。 |

*已核实排除项*：`crewbio.big` 简介框实测 `311×91 px`（安全）；`bootpsa.big` 法律页 `336 px`（安全）；`psptrcpopup.big` `355×122 px`（安全）；`main#212..#548` 僚机台本在 EBOOT 零文字引用；`video_00..09` 字幕使用 `fontbootup::HD13.mfn` 且 0 缺字；`#2544 SPEED` 为配件型号名不翻译；`LS_HudWrappedText_1..4`（`282/262/260/230 px`）对应 `M_SpecLoad_1..4`（`204~216 px`）均安全。

### B. 《极品飞车：最高通缉 5-1-0》（MW510 · `ULAS42031`）

| 类别 | 根因证据 | 修复措施 |
|---|---|---|
| **启动字库缺 TRC/EBOOT 汉字** | `hud/loadingbootup.viv` 的 `NFSBody10.mfn` 与 `NFSBody12.mfn` 缺少 TRC 存档提示核心字 **`勿`/`况`**（影响 11 条 Memory Stick 存读档提示）及 EBOOT 提示中的 20 字（`些状判若肉肌轿旅很队他其互并悉且尝供彩谢`）。 | 从同盘 `realfonts.viv::NFSBody12.mfn` 移植全部 22 字（`NFSBody10` 保持 `yoff_delta=-1` 基准）；采用 `pad=0` 紧凑重排后 `NFSBody10/12` 图集反而由 `512×294`/`512×296` 缩至 **`512×252`/`512×256`**（反省 ~20.9 KB 纹理占用），`loadingbootup.viv` 缩 `1,536 B`，`bootbundle.viv` 缩 `3,948 B`。 |
| **赛事详情模板严重超限** | `careereventdetails.big` 框宽 **`191×96 px`**（`NFSBody12`）；`M_Event_Template`（`#1515..#1605`）中 **45 条**模板本身 `192~228 px`，代入真实 `<BN>`（最宽 `126px`，常见 `63~114px`）与 `<TN>/<TM>/<ET>` 后达 **`230~327 px`**。 | 全部 45 条按占位符展开宽 `≤ 182 px`、`≤ 5` 行精排，严格校验所有 `<BN>/<TN>/<TM>/<HL>/<LP>/<NR>/<ET>` 数量与顺序 100% 不变。 |
| **弹窗与 FAQ 超限** | `pspstdpopup.big` 框宽 **`180×197 px`**（`pspStdPopup.msh` 分隔线 `184 px`），EBOOT `PopupLine` `168 px`；27 条系统/联机弹窗文本宽 `192~228 px`（代入 `%s` 后更宽）；`faqtemplate.big`（`236×118 px`）有 4 条紧贴右边界。 | 27 条弹窗按 `≤ 172 px` 重排；4 条 FAQ（`#1619/#1620/#1622/#1627`）按 `≤ 228 px`、`≤ 7` 行重排。 |
| **速度单位漏译** | `#1092 km/h`、`#1832 KM/H`、`#1094 mph`、`#1841 MPH`；实测 `公/里///时/英` 5 字均已存在于 MW510 全部 HUD/启动/前端字库。 | 补译为 `公里/时` / `英里/时`（0 缺字；`#2359 SPEED` 为配件型号名保留）。 |

*已核实排除项*：MW510 全部 6 套中文字库基线与原拉丁 `'A'`/`'0'` 对齐良好（无 ProStreet 类低垂或 HUD 碰撞）；`hudenglish::nfsHudMain` 对所有 HUD EBOOT 键 0 缺字；`careerblacklist.big`（`180 px`）黑名单简介最大 `171 px` 安全；`careerperfparts.big`（`193 px`）安全；`bootpsa.big`（`325 px`）与 `psptrcpopup.big`（`355 px`）安全。

## 3. 交付摘要与验证结果

| 镜像 | 输出路径 | SHA-256 | 离线回读 | 隔离 PPSSPP（32 MB + 音频） |
|---|---|---|---|---|
| Carbon OTC R2 | `D:/极品飞车系列/CHS-Offline-NFS2-R2/carbon_CHS.iso` | `79a05f4db8da74874ef4a706ccaae9a2d1ddf3619f14fceb9ebc20311f970294` | 1,670 文件 LBA 不变；未改文件逐字节一致；标注 APT 框 0 超限；`fontbootup::BD11` 补齐 7 字 0 缺字 | `ULAS42080` `bad_mem=0` `umd_err=0`；6 帧截图确认标题与 `video_00` 字幕清晰无缺字 |
| MW510 R2 | `D:/极品飞车系列/CHS-Offline-NFS2-R2/mw_CHS.iso` | `b6da8989af02ec767740b75bc2208cbf21d72ee9105670679276c8bde46c5652` | 870 文件 LBA 不变；未改文件逐字节一致；标注 APT 框 0 超限；`loadingbootup` TRC & EBOOT 0 缺字 | `ULAS42031` `bad_mem=0` `umd_err=0`；6 帧截图确认安全提示、标题版权、档案创建页清晰无串边 |

## 4. 边界与未覆盖项

- 本轮未修改两部 EBOOT 固定内存池指令；Carbon 住宅区 LAYLA 历史死机问题仍缺少对应故障日志与实机复现，**不标记为已解决**。
- 隔离 PPSSPP 验证覆盖两作冷启动至标题/剧情字幕/档案创建页；赛中 HUD 速度单位、生涯赛事详情面板、Carbon `M_Rival_Ready` 触发态与实体 PSP 长时压测待用户使用 R2 镜像实玩抽验。
