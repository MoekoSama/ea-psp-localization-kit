# 四作 R4 修订（7 张实机截图缺陷 + EBOOT 分析 + 全四作全局排版排查）

2026-12-20 · 交付目录：`D:/极品飞车系列/CHS-Offline-R4/`（保留原盘、`D:/text` 与 R3 不动）。

## 一、7 张实机截图根因与修复一览

| 作品 | 截图 | 根因（EBOOT / 字库 / 同场景 APT+贴图） | R4 修正方案 |
|---|---|---|---|
| **Shift** | `文字有截断现象 全局检查.png`（`公里/时` 的“时”缺左侧笔画） | 实测原版 `JapanFont.arena` 图集证实 `Neko cBitmapFont` 存的是图集**笔触原点 `(x, y)`**，采样区为 `[x+xb, y-yb]..[+w, +h]`。此前 `shift_codec.py` 按 `x = cx` 打包，导致全字库 **92 个 `xb > 0` 的汉字/标点**（`时`、`自`、`闪`、`门`、`间`、`队`、`防`、`需`、`：`、`！`、`，` 等）左侧均被切掉 `xb` 像素 | [shift_codec.py](file:///E:/汉化工程/ea-psp-localization-kit/tools/shift_codec.py) 改为对称原点公式：`x0 = round(x + xb)`、`g["x"] = cx - xb`、`adv >= w + xb + 1`；[screen_verify.py](file:///E:/汉化工程/ea-psp-localization-kit/tools/screen_verify.py) 新增 `[x+xb..x+xb+w]` 左右 1px 透明留白门禁，全字表 1,102 字通过 |
| **ProStreet** | `文本太低.png`（`职业系列赛`、`罗莎蒙德，加利福尼亚`、`已完成赛事 0/7` 偏低） | [offline_build.py](file:///E:/汉化工程/ea-psp-localization-kit/tools/offline_build.py) 此前强制 `min_new_ink_y=0`，把 `Nfs4_body_11`（原版 `'A'` `yoff=-1, h=9`）和 `Nfs4_info_9`（原版 `'A'` `yoff=0, h=7`）中文底边下压 2.5～5 px，破坏了 `center_to_caps` 居中 | `Nfs4_body_11`/`Nfs4_oblique_11` 改为 `min_y=-2`（中文 `yoff=-2, bottom=10`，光学中心 `4.0` 对齐 `'0'`/`'A'`）；`Nfs4_selection_13`/`Nfs4_title_15` 改为 `min_y=-1`；`FontTable.txt` 将 `Nfs4_info_9` 路由至专用 `10px Nfs4_info_9.mfn` |
| **ProStreet** | `这个检查点是怎么回事.png`（赛中 HUD `1 检查点 /9` 重叠） | 反汇编 `prostreet_boot.bin` (`0x1aa438..0x1aa494` `RaceStatus` 构造) 证实：`M_Gate`（`检查点`）绑定 `font_id=3`（`Nfs4_info_9.mfn`，原版仅 7px 高，位于黄色 `/9` `y=9` 上方）；R3 将 `Nfs4_info_9` 编成 `12px, yoff=0` 致底边下探至 `y=12`，直接压在 `/9` 上 4px | 在 `realfonts.viv` 与 `hud/fontbootup.viv` 中均编译专用 **`10px` 普惠体 `Nfs4_info_9.mfn`**（`min_y=-2, rise=1, lh=10`）：`检查点` 实测 `yoff=-2, h=9..10`（最底像素行 `6..7`，距 `/9` 留 2px 空隙，总宽 `30px` 完整落入灰色梯形框内）；`screen_verify.py` 强制全 1,198 字 `yoff + h <= 9` |
| **ProStreet** | `文本超限.png`（`欢迎进入生涯模式` 右侧裁切） | `welcome.big` EditText `$M_Career_Welcome` 实测宽 `239 px`（`Nfs4_body_11`），但动态切入的 `0958`/`0959` 及同组生涯/人设说明未命中 `$label`，回退 `276 px` 溢出 37px | [apt_boxes.py](file:///E:/汉化工程/ea-psp-localization-kit/tools/apt_boxes.py) 将 `0957..0967`、`1096..1115`、`1266..1268`、`1350..1355`、`1657..1661` 绑定至 `welcome.big` 安全宽 `230 px` |
| **Undercover** | `漏译.png`（选项页时速表 `< KM/H >`） | `undercover/main/1026_8569A2C2` 与 `1778_0375CD10` 原文 `KM/H` 保留未译（同表 `MPH` 已译 `英里/时`） | 新增 [r4_copy.json](file:///E:/汉化工程/ea-psp-localization-kit/tools/r4_copy.json) 将两条补译为 `公里/时` |
| **Undercover** | `超限.png`（地图左侧黑框 `圈数竞速赛...` 溢出） | 同场景 `MapCity01/02/03.big` EditText 宽 `200 px`，同套贴图 `MapCity03.msh` 面板分隔线宽 `219 px`，但 EBOOT 动态查表 `M_Event_Info_0..14` 未匹配 `$label` 回退至 `276 px` | [apt_boxes.py](file:///E:/汉化工程/ea-psp-localization-kit/tools/apt_boxes.py) 按精确 EA 哈希绑定全部 15 条 `M_Event_Info_*` + `0035`/`0036` 至 `192 px`（`MapCity03` 安全宽） |
| **Undercover** | `超限2.png`（读取页中间黑框 `环道赛考验耐力...` 溢出） | 反汇编 `undercover_boot.bin` (`0x14631c..0x14633c`, `0x189ae8` `HudWrappedText::Init`) 证实读取黑框硬编码 `240×130`（`x=120..360`），内文区 `@0x44da48 = 220.0 px`（`MyriadPro-Regular12`），共 26 条 `M_Circuit_Tut`～`M_Tut_CD_Chase` 提示此前全部回退 `276 px` | [apt_boxes.py](file:///E:/汉化工程/ea-psp-localization-kit/tools/apt_boxes.py) 按精确 EA 哈希绑定全部 26 条读取提示至 `210 px`（EBOOT `220.0 px` 内预留 10px 边距） |

## 二、EBOOT 换行机制与全四作全局排版加固

- **EBOOT 换行分析**：`prostreet_boot.bin` (`0x38ff1c`/`0x390258`) 与 `undercover_boot.bin` (`0x3fa068`/`0x3fa3a4`) 中的 `RCMP::WordWrapString` 仅服务于联机/信使组件，而前端 Flash APT `EditText` 与 `HudWrappedText` 均只按空格 `0x20` 断行，无空格连续汉字不会自动折行，必须按真实控件/EBOOT 框宽预插换行。
- **全四作回退宽度收紧**（保留 `$label` 明确命中的宽框如 `bootpsa`/`careercompleted`/`pspstdpopup` 不受影响）：
  - `ProStreet` `main` 默认回退：`276 → 212 px`（覆盖 `popup 213`、`eventselection 208`、`persona 226`、`welcome 239`）。
  - `Undercover` `main` 默认回退：`276 → 202 px`（覆盖 `buypopup 203`、`mapcity 205`、`popup 213`、`eventselection 217`、`LoadingScreen 220`，同时修正 `0012_4B96E63E` 生涯地图引导超长段落）。
  - `Underground Rivals`：`0300..0400` 赛事简介绑定 `circuitraceeventinfo.big` (`186 px` / APT `194 px`)，`main` 默认回退 `276 → 202 px`（覆盖 `h2hpause 202`、`h2hlobby 214`、`howtoplay 217`、`quickplayeventinfo 217`、`postraceoverlay 220`）。
  - `Shift`：`c_dialog` 匹配扩充记忆棒/光盘盖/休眠/涂装弹窗，`main` 默认回退 `340 → 284 px`（覆盖 `wt_rivalinfo 285`、`c_elements 296`、`wt_eventinfo 301`、`c_dialog 306`、`c_loading 378`）。

## 三、R4 交付清单与验证结果

| 作品 | R4 镜像路径 | SHA-256 | 离线校验 | PPSSPP 实机验证（PSP-1000 32MB + 音频） |
|---|---|---|---|---|
| **Underground Rivals** | `D:/极品飞车系列/CHS-Offline-R4/underground_rivals_CHS.iso` | `39b3c1619913835c82a2c045a6f584a69a77f39ad0d5bb6c3bfda58adbaa10c4` | `offline_verify` + `screen_verify` PASS | ✅ `bad_mem=0`, `umd_err=0`（8 帧） |
| **ProStreet** | `D:/极品飞车系列/CHS-Offline-R4/prostreet_CHS.iso` | `3b39313e813cf95153dcd254554e42329e3dab3776b27bd543fc07783b741094` | `offline_verify` + `screen_verify` PASS（含 `Nfs4_info_9` 底边门禁） | ✅ `bad_mem=0`, `umd_err=0`（7 帧，主菜单中英基线齐平） |
| **Undercover** | `D:/极品飞车系列/CHS-Offline-R4/undercover_CHS.iso` | `290bc5513dc9a75847148a1aa544c28ba42ccc714b2b982dccb345266602c8c5` | `offline_verify` + `screen_verify` PASS | ✅ `bad_mem=0`, `umd_err=0`（7 帧） |
| **Shift** | `D:/极品飞车系列/CHS-Offline-R4/shift_CHS.iso` | `7e91dc8e6f5f8628892c253ad56bda1c4c1f4c35f23bdd6a4eb2a0a432b9f248` | `offline_verify` + `screen_verify` PASS（含全 1,102 字 `x+xb` 零截断门禁） | ✅ `bad_mem=0`, `umd_err=0`（8 帧，实机截图确认“时/自/闪/需/，”零截断） |

- 50 个独立打包字库槽位全数通过 `screen_verify.py`；4 作共 11,348 条文本 + 32 套字幕事件通过 `offline_verify.py` 回读与原盘未改动区段逐字节比对。
- 未覆盖项：本轮 PPSSPP 自动化验证覆盖冷启动、存档提示、标题与主菜单；具体进赛道后的 HUD `1 检查点 /9`、`TrackSelect`、`MapCity` 与 `LoadingScreen` 及实体 PSP 真机长时压测，请直接用 `D:/极品飞车系列/CHS-Offline-R4/` 镜像实机确认。
