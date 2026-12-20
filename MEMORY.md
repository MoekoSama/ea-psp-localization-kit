# EA PSP 汉化工具包 · 项目记忆

更新于 2026-12-13（已根据 [2026-12-13 复核](docs/NFS4-Review-2026-12-13.md) 完成问题修复、全量重编与 PPSSPP 四作复验）。工程根目录为 `E:\汉化工程\ea-psp-localization-kit`。

## 当前基线

- [README](README.md) 和 [2026-12-03 交接](docs/HANDOFF-2026-12-03.md) 介绍 MW510 与 Carbon OTC 的历史实例。其构建版本、绝对路径、字库绑定和内存池参数不能直接套用到这四作。
- [四作报告](docs/NFS4_四作字库打通与全量文本提取报告.md) 已同步修正复核发现的口径与地址勘误；历史复核记录保留在 [2026-12-13 复核](docs/NFS4-Review-2026-12-13.md)。

| 作品 | DISC_ID | 记录数 | 去空白后英文非空 | 预建字库 |
| --- | --- | ---: | ---: | ---: |
| Underground Rivals | ULUS10007 | 2,555 | 2,461 | 6 |
| ProStreet | ULAS42129 | 3,184 | 3,171 | 14 |
| Undercover | ULUS10376 | 3,364 | 3,316 | 16 |
| Shift | ULUS10462 | 2,245 | 2,221 | 5 |
| 合计 | | 11,348 | 11,169 | 41 |

当前 [导出文本](deliver/text/) 的 `zh` 全空。中文测试句来自构建脚本，保存在本地未入库的 [测试镜像](work/smoke_isos/) 中。现有 [30 张截图与日志](deliver/verification/ppsspp_smoke/) 支持桌面 PPSSPP v1.20.4（`PSPModel=0` 32 MB + `Sound=True`）抽样验证；实体 PSP、完整生涯、长时运行、正式译文覆盖仍待正式版验收。

## 2026-12-13 复核问题已关闭项

1. **测试文案缺字已清零**：`tools/common_charset.py` 已前置全部高频与测试用字，`tools/build_smoke_isos.py` 新增每槽位实际字库 `verify_font_coverage` 强门禁（0 缺字）与 `repack_ea_container(strict=True)` 严格替换键校验；四作重编并复验通过，`Shift` 档案页 `"请读取或新建车手档案，保存游戏进度。"` 已 0 缺字实机渲染。
2. **`netcore` 遗漏语种已补齐**：`tools/extract_all_texts.py` 已导出 `ProStreet` `netcore` 全部 9 语（记录 `en_gb` 为 `en` 别名）和 `Undercover` `netcore` 全部 11 语（含 `Japanese.loc`），同时校验 `netcoreadhocboot.viv` 与 `netcoreinetboot.viv` 逐字节一致，总行数保持 11,348 不变。
3. **控制码与 TSV / 摘要保护已加固**：`CONTROL_RE` 已补齐 `<0>`..`<6>`、`%D`、`<game title>`、`%1%%` 并内建回归自检；TSV `controls` 列转义换行确保严格单物理行；`source_sha256` 升级为完整 64 位 SHA-256；默认按 `(stable_id, en)` 保留已有非空 `zh`。
4. **字库清单与冷启动脚本已修正**：`font_codec.py` 与 `build_all_fonts.py` 修复 36 份 FntM 的 `orig_glyphs` 真实计数并新增 `cmap_count`/`cjk_ideographs`；`run_ppsspp_smoke.py` 改为缺日志或目标错误非零直接失败，统一字典结构 `all_smoke_results.json` 并记录 `iso_sha256`、`script_sha256` 及可复现的四作脚本。

## 接手时先保护数据

- 根目录四张原盘只读，核对各 JSON 的 `source_iso_sha256` 后再工作。虽已默认保留 `zh`，大改前仍应在独立副本重提并按 `stable_id` 与源文核对。
- 前三作以 LOC 字符串序列（`string-exact`）、IDX 和容器副本为回读依据；Shift 的 11 个语言表、Boot.cache、6 份原版字体可逐字节往返（`byte-exact`）。Shift 原盘空隙 `[58560, 438808)` 仅适用于已核对的镜像，换版要重新检查分卷、零区和 ELF 摘要。
- Git 仓库已通过 `.gitignore` 排除所有商业 ISO、`work/`（解密 EBOOT、测试镜像、PPSSPP 运行时）及 `memstick/`，切勿强行提交受版权保护的原盘或可执行二进制。

## 正式版仍待关闭的事项

1. **正式译文与精确字集重编**：四作 `deliver/text/*_text.json` 翻译定稿后，用 `common_charset.get_charset_from_json()` 按实际译文重编全部字库（含 `ProStreet` 两份 `hudeng_us.viv` 与两作 `netcore` 启动包同步写回），并继续用 `verify_font_coverage` 保证全槽位 `miss = 0`。Undercover 的 TRC 短语种按 `counts_by_lang` 保持 21 行，不把补齐空列当作 23 条源文。
2. **Shift 多语种取舍与画面核验**：强制共享中文 `JapanFont.arena` 裁去了原日文/俄文专用码位，若承诺保留其他语种需另行收录或分流；`vram_rgba8888` 抓帧左侧竖带需在显示输出截图或实体 PSP 上确认是否为软渲染抓帧伪影。
3. **实体机与全流程验收**：在独立目录保留脚本与镜像摘要，补测实体 PSP、完整生涯、存读档、语言切换、赛中 HUD、结算与联机长时稳定性。

## 2026-12-19 四作正式译文离线候选

- 以 D:/text 12 份 TSV 为准，与 1b46341 按行一致。原始 JSON 仍作基线。新镜像和 SHA256SUMS.txt、report.json、中文 SRT 见 D:/极品飞车系列/CHS-Offline-20261219/。详见 docs/NFS4-Offline-Review-2026-12-19.md。
- 用户要求有字幕的视频全部重听后再封装。采用 work/listening 下 31 段新听译，202 条中文。不要复用 work/captions 初稿。两作视频都走 English 后缀，前端及启动字体均需覆盖字幕。Undercover 原盘无 STF，离线无法证实播放时启用。
- 前三作加载池分别增加 128、128、192 KiB，Undercover AipMemPool 另增 384 KiB。Shift 沿用 Fonts 224 KiB 及精简缓存方案。入口 tools/offline_build.py 和 tools/offline_verify.py。11348 条文本及字幕事件回读通过。旧 PPSSPP 记录属于旧包，不能当成真机结果。本轮不启模拟器，PSP-1000 峰值、HUD 字集和逐控件宽度仍需运行核实。

## 四作截图回归 R2

- 新版在 D:/极品飞车系列/CHS-Offline-R2/。见 docs/NFS4-Screenshot-R2.md。15 张用户截图证明旧版字库抽样覆盖不足，比赛暂停菜单也取启动字库。中文使用点阵宋体及阿里巴巴普惠体 3.0 Medium。检查实际透明度，不能只看 cmap 和宽高。新增断行前三作使用 LF，Shift 使用 CRLF。固定框文案单列在 tools/screen_fixes.py。
- Undercover 旧英文槽绕过字幕加载，已修改 EBOOT 语言判断。Shift 片头独立制作 14 条中文硬字幕，保留原混音，其他 PMF 不变。打包前保留 work/bug_review/tour.pmf。运行 tools/offline_verify.py 和 tools/screen_verify.py，11348 行、49 个中文字体槽回读通过。没有启动模拟器，真机峰值、控件裁切、重行及原生字幕播放尚未复验。

## R2 全量原盘对照审查（未改镜像）

- 详见 docs/NFS4-R2-Full-Audit.md、D:/极品飞车系列/CHS-R2-Audit/。入口 tools/audit_r2.py。R2 是待修版。四作 3995 个目录文件已比哈希，20 个变化 VIV 的 703 个条目按顺序检查，不能按名称去重。
- 未解决的首要风险是 Undercover 1543 从 %s %d %s 错排成 %s %s %d。另核对 Undercover 1187 和 ProStreet 1443、1655 的同类型参数语义。Counter 无法检测顺序，成品和译文一致也无法证明源译文正确。
- Shift 美英原盘有 71 条 English 或 -English- 占位被误译为简体中文，包括 0043 前车提示缺 %1。用 UK 与其他语言交叉核对。proposals.csv 有 79 条建议，未应用。共享字体强制绑定会影响非英语槽。
- 714 行的宽字体压力标记和 25 行的动态替换压力标记不能直接当作实际超限。未启动模拟器，PSP-1000 内存峰值仍无运行证据。原盘、译文及 R2 未改。

## 2026-12-20 R3 修订

- 交付 D:/极品飞车系列/CHS-Offline-R3/，保留 R2 和原始 TSV。87 项稳定 ID 覆盖位于 tools/r3_copy.json。修正 1543 等位置参数、Shift 71 条误译及短尾行。R2 的同名问题不再作为 R3 未修项。
- tools/apt_boxes.py 解析编辑文本记录及 $ 标签，哈希从 -1 开始，每字符乘 33 加码点，区分大小写。文本框局部坐标与背景贴图尺寸不同。293 条按键绑定，674 条按类别推定，仍有 364 条自动折行使用默认宽度。动态裁切、语言切换、PSP-1000 内存峰值未实测。
- 复核用 tools/offline_verify.py、tools/screen_verify.py、tools/audit_r2.py --r3、tools/r3_report.py。结果见 docs/NFS4-R3-Repair.md。未启动模拟器。
两作离线修订见 docs/NFS2-Repair.md，输出 D:/极品飞车系列/CHS-Offline-NFS2。输入哈希锁定 Carbon v17 和 MW510 v12。按 tools/nfs2_repair.py、tools/nfs2_boxes.py 顺序构建复测，377 个已测中文控件未超宽。固定池未改，住宅区死机未复现，勿标记已解决。
