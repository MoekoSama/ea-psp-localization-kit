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
