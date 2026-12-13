"""Carbon OTC locale wrapping and all-row regression audit.

Callable API: build_tables(json_path, source_files, ref_fntm, audit_path).
The source project remains read-only; returned values are packed LOC bytes.
"""
from __future__ import annotations

import collections
import importlib.util
import json
import re
import sys
from pathlib import Path

PROJECT = Path(r"E:\deepseek-harness\nfs_psp_feasibility")
WORK = Path(__file__).resolve().parents[1] / "upstream"
if str(WORK) not in sys.path:
    sys.path.insert(0, str(WORK))

import build_loc

# Carbon UI bounds use the 480px PSP coordinate system visible in the APT.
# EventSelection.apt places m_eventInfoText at x=233; SelectCar.apt places its
# compact labels at x=13. Those establish separate panel and full-screen
# regions, while exact text-field extents are not encoded in those placements.
# Keep conservative budgets: 216px for split panels, 156px for dialogs, 288px
# for centered full-width copy. Runtime screenshots must confirm each screen.
POPUP_PX = 156
PANEL_PX = 216
NATIVE_DIALOG_PX = 184
NATIVE_DIALOG_ROWS = (1507, *range(1543, 1551), 1748, 1958, 2213, 2217)
FRONTEND_DIALOG_PX = 204  # Popup.apt::txtMessage has a 217.95 px field before its text inset.
FRONTEND_DIALOG_ROWS = (1621,)
EVENT_DESCRIPTION_PX = 200  # Native text area at x=48, width 200 in the event panel constructor.
EVENT_DESCRIPTION_ROWS = range(1638, 1748)
FAQ_DESCRIPTION_PX = 300  # Native FAQ text area inside the x=76..406 panel.
FAQ_DESCRIPTION_ROWS = range(1756, 1768)
CIS_ROWS = range(6, 211)
CIS_WIDTH = 240
CIS_LINES = 9
CIS_LABEL_ROWS = (1535, 1536, 1537, 1538, 1539, 1540, 1541, 1551)
PAUSE_OPTION_ROWS = (1583, 1588, 1602, 2232, 2233, 2249, 2255, 2268, 2269, 2271, 2272, 2278, 2279)
PAUSE_OPTION_WIDTH = 120
STORY_POPUP_LINES = {
    87: (
        "我得带你去个地方。这辆车先借你开，",
        "让你重新找回手握方向盘的感觉。",
        "卡特是我的僚机，他会陪咱们一起跑，",
        "所以多少有点挑战性。",
    ),
    89: (
        "嘿，看你重返赛道真不错。出了那场事故",
        "我很难过。希望跑这么一小圈能让你暂时忘掉",
        "烦恼。放心——这次我会手下留情的！！！",
    ),
}
EDITORIAL_OVERRIDES = {
    ("main", 1903): {
        "text": "艾迪",
        "reason": "Use Eddie for the offline default player name while retaining numbered slots.",
    },
    ("main", 69): {
        "text": "听说你不记得我了？我们见过几次。\r\n我跟你哥更熟，总说你俩长得不像。\r\n你来打听巴迪吧？手下都叫他巴德。\r\n我看他就是只花钱买名声的黄鼠狼。\r\n他以前跟强权车队混，现在是巨鳄老大。\r\n\r\n他爸怕儿子的违法勾当传出去，\r\n巴迪就到处躲。去大学城找他吧，\r\n也就那儿肯收留他。",
        "reason": "Keep the Buddy dossier in the nine-row C.I.S. panel.",
    },
    ("main", 109): {
        "text": "使用破风手：\r\n按赛车界面中我头像旁的键发动技能。\r\n我会尽量切到你前方，跟紧我的车，\r\n借尾流积攒加速。需要时切出车线，\r\n也可以一直跟到我收起破风气流。\r\n提示：最好在直道上用破风技能。\r\n提示：破风能量耗尽后需冷却30秒。",
        "reason": "Keep Drafter instructions on complete phrases within the C.I.S. panel.",
    },
    ("main", 115): {
        "text": "使用刺客：\r\n按赛车界面中我头像旁的键发动技能。\r\n我会锁定前方的车，尽量抢到它前面\r\n撒下能扎破轮胎的钉刺带。\r\n提示：只能锁定前方看得见的车。\r\n提示：技能冷却30秒，看准时机再用！",
        "reason": "Keep Assassin instructions and the cooldown tip inside the C.I.S. panel.",
    },
    ("main", 121): {
        "text": "使用重撞手：\r\n按赛车界面中我头像旁的键发动技能。\r\n我会锁定前方的车，把它撞离路线。\r\n撞得够准，还能让对手暂时瘫痪。\r\n提示：只能锁定前方看得见的车。\r\n提示：技能冷却30秒，看准时机再用！",
        "reason": "Keep Brawler instructions and the cooldown tip inside the C.I.S. panel.",
    },
    ("main", 131): {
        "text": "我和几个前幸运7队员想帮你查清\r\n米克车祸的真相。你来挑人一起跑吧。\r\n\r\n车队声望是所有车手实力的总和。\r\n多参赛、赢比赛，车手的实力就会提高。\r\n声望不够，新队员就不愿加入。\r\n\r\n先选两名队员和你一起跑。\r\n提高声望，就能招更多人。",
        "reason": "Keep all three recruiting paragraphs in the nine-row C.I.S. panel.",
    },
    ("main", 145): {
        "text": "我也有过一个兄弟，在银行劫案中遇害。\r\n他是那天唯一当班的保安，被歹徒枪杀。\r\n他就这么因公殉职了。你该明白，\r\n为什么我想抓住真凶，也懂你的心情。\r\n\r\n咱们做个交易。我查出谁发了短信后，\r\n给你48小时讨回自己的公道。\r\n时间一到，我就叫警局的老朋友出马，\r\n把那家伙送进大牢。",
        "reason": "Keep both detective paragraphs in the nine-row C.I.S. panel.",
    },
    ("main", 1958): {
        "text": "确定要退出吗？\r\n注意：未保存进度会丢失。",
        "reason": "Keep the original quit prompt's two-line layout and avoid splitting 未保存 across lines.",
    },
}
LAYOUT_EXCEPTIONS = {
    ("main", 87): "Match the four observed soft-wrap rows in the C.I.S. story card.",
    ("main", 89): "Match the three observed soft-wrap rows in the C.I.S. story card.",
    ("main", 93): "Fit Config C's two extra actions in the fixed-height help panel; retain both icons and labels.",
}
ASCII_CREW_ROWS = (1584, 1870, 2419)
ASCII_CREW_REASON = "Preserve original ASCII because this C.I.S. field decodes its text as a narrow byte string."
WIDE_PX = 288
LONG_SOURCE_WIDE_CHARS = 250
WIDE_ZH_HINTS = (
    "游戏内展示车辆", "现实驾车请务必", "保持领先", "控制整座城市",
)

CONTROL_RE = re.compile(r"#[A-Za-z]")
FORMAT_RE = re.compile(r"%[0-9.]*[a-zA-Z%]")
ICONS = "·¸¹º»¼½¾∞"
SOURCE_TOKENS = re.compile(r"#[A-Za-z]|%[0-9.]*[a-zA-Z%]|[·¸¹º»¼½¾∞]")
REPEATED_PUNCTUATION = re.compile(r"([!！?？])\1+")
PUNCTUATION_ONLY = set("，。、：；！？,.!?;:()（）《》【】“”‘’—–-…·%~ ")


def _width(zh: str, en: str, table: str, row: int) -> int:
    if table == "main" and row in CIS_ROWS:
        return CIS_WIDTH
    if table == "main" and row in PAUSE_OPTION_ROWS:
        return PAUSE_OPTION_WIDTH
    if table == "main" and row in CIS_LABEL_ROWS:
        return 72
    if table == "main" and row in EVENT_DESCRIPTION_ROWS:
        return EVENT_DESCRIPTION_PX
    if table == "main" and row in FAQ_DESCRIPTION_ROWS:
        return FAQ_DESCRIPTION_PX
    if table == "main" and row in NATIVE_DIALOG_ROWS:
        return NATIVE_DIALOG_PX
    if table == "main" and row in FRONTEND_DIALOG_ROWS:
        return FRONTEND_DIALOG_PX
    if table.startswith("trc_") or len(en) > LONG_SOURCE_WIDE_CHARS or any(x in zh for x in WIDE_ZH_HINTS):
        return WIDE_PX
    if len(en) <= 200 and any(x in zh for x in build_loc.DIALOG_KEYWORDS):
        return POPUP_PX
    return PANEL_PX


def _format(zh: str, en: str, table: str, row: int, adv: dict[int, int], glyphs) -> tuple[str, int]:
    # Keep already-authored paragraph breaks and all Carbon button/icon tokens.
    width = _width(zh, en, table, row)
    editorial = EDITORIAL_OVERRIDES.get((table, row))
    if editorial:
        text = editorial["text"]
        assert all(build_loc._str_w(line, adv, 12) <= width for line in text.split("\r\n"))
        return text, width
    normalized = zh.replace("\r\n", "\n").replace("\r", "\n")
    if table == "main" and row in STORY_POPUP_LINES:
        lines = STORY_POPUP_LINES[row]
        assert "".join(lines) == normalized
        return "\r\n".join(lines), width
    if table == "main" and row == 93:
        # Config C has two extra actions inside the same fixed-height C.I.S. box.
        assert "配置 C\n\n" in normalized and "¸ - 升档\n· - 降档" in normalized
        normalized = normalized.replace("配置 C\n\n", "配置 C\n", 1)
        normalized = normalized.replace("¸ - 升档\n· - 降档", "¸ - 升档    · - 降档", 1)
        assert len(normalized.splitlines()) == 9
    lines = []
    for paragraph in normalized.split("\n"):
        paragraph = re.sub(r"([\u4e00-\u9fff])\s+([0-9]+(?:[.,-][0-9]+)?%?)\s+([\u4e00-\u9fff])", r"\1\2\3", paragraph)
        control = re.match(r"^(#[ABC])(?=.)", paragraph)
        prefix, body = (control.group(1), paragraph[2:]) if control else ("", paragraph)
        body_width = width - build_loc._str_w(prefix, adv, 12)
        if prefix and prefix in ("#A", "#B"):
            wrapped = body
        elif any(build_loc.is_cjk(ch) for ch in body):
            wrapped = build_loc.wrap_cjk_line(body, adv, body_width, fill_width=True)
        else:
            wrapped = _wrap_words(body, adv, body_width)
        if prefix:
            wrapped = prefix + wrapped
        paragraph_lines = _fix_boundaries(wrapped.split("\r\n"), adv, width)
        if not prefix and any(line_metrics(line, glyphs)["ink_right_px"] > width for line in paragraph_lines):
            overhang = max((g['xoff'] + g['w'] - g['adv'] for g in glyphs.values()), default=0)
            ink_width = width - overhang
            if any(build_loc.is_cjk(c) for c in body):
                wrapped = build_loc.wrap_cjk_line(body, adv, ink_width, fill_width=True)
            else:
                wrapped = _wrap_words(body, adv, ink_width)
            paragraph_lines = _fix_boundaries(wrapped.split("\r\n"), adv, ink_width)
        lines.extend(paragraph_lines)
    return "\r\n".join(lines), width


def _wrap_words(text: str, adv: dict[int, int], width: int) -> str:
    """Wrap untranslated English credits at existing word boundaries."""
    if build_loc._str_w(text, adv, 12) <= width or not text.strip():
        return text
    words = re.findall(r"\S+", text)
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}" if current else word
        if current and build_loc._str_w(candidate, adv, 12) > width:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    return "\r\n".join(lines)


def _fix_boundaries(lines: list[str], adv: dict[int, int], width: int) -> list[str]:
    """Keep ellipses and format placeholders attached across generated wraps."""
    fixed = list(lines)
    for i in range(1, len(fixed)):
        previous, current = fixed[i - 1], fixed[i]
        if not previous or not current:
            continue
        if current.startswith("……"):
            candidate = previous + "……"
            if build_loc._str_w(candidate, adv, 12) <= width:
                fixed[i - 1], fixed[i] = candidate, current[2:]
            previous, current = fixed[i - 1], fixed[i]
        while re.match(r"^%[0-9.]*[a-zA-Z%]", current) and previous:
            candidate_previous = previous[:-1]
            candidate_current = previous[-1] + " " + current
            if not candidate_previous or build_loc._str_w(candidate_current, adv, 12) > width:
                break
            fixed[i - 1], fixed[i] = candidate_previous, candidate_current
            previous, current = candidate_previous, candidate_current
    return fixed


def _counts(pattern: re.Pattern[str], value: str) -> collections.Counter[str]:
    return collections.Counter(pattern.findall(value))


def _break_count(value: str) -> int:
    return value.replace("\r\n", "\n").replace("\r", "\n").count("\n")


def _blank_paragraph_break_count(value: str) -> int:
    normalized = value.replace("\r\n", "\n").replace("\r", "\n")
    return normalized.count("\n\n")


def line_metrics(text, glyphs):
    right = pen = left = 0
    for c in text:
        glyph = glyphs.get(ord(c))
        if glyph is None:
            pen += 12
            continue
        if glyph['w']:
            left = min(left, pen + glyph['xoff'])
            right = max(right, pen + glyph['xoff'] + glyph['w'])
        pen += glyph['adv']
    return {"px": pen, "ink_left_px": left, "ink_right_px": right}


def _audit_row(table: str, row: int, zh: str, out: str, width: int,
               adv: dict[int, int], glyphs) -> dict[str, object]:
    norm = out.replace("\r\n", "\n").replace("\r", "\n")
    before_paras = zh.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    after_paras = norm.split("\n")
    line_records = []
    starts = []
    ends = []
    punctuation_only = []
    repeated_punctuation = []
    for pidx, paragraph in enumerate(after_paras):
        metrics = line_metrics(paragraph, glyphs)
        px = metrics["px"]
        line_records.append({"line": pidx + 1, "text": paragraph, **metrics})
        content = paragraph.strip()
        if content and all(ch in PUNCTUATION_ONLY for ch in content) and not any(source == paragraph for source in before_paras):
            punctuation_only.append({"line": pidx + 1, "text": paragraph})
        for match in REPEATED_PUNCTUATION.finditer(paragraph):
            repeated_punctuation.append({"line": pidx + 1, "text": match.group(),
                                         "px": build_loc._str_w(match.group(), adv, 12)})
        if any(source.startswith(paragraph) for source in before_paras):
            continue
        if paragraph and paragraph[0] in build_loc.NO_LINE_START:
            starts.append({"line": pidx + 1, "px": px, "text": paragraph})
    hard = [x for x in line_records if max(x["px"], x["ink_right_px"]) > width]
    occupied_rows = len(norm.rstrip().splitlines())
    over_height = table == "main" and row in CIS_ROWS and occupied_rows > CIS_LINES
    for pidx, paragraph in enumerate(after_paras[:-1]):
        # Existing paragraph boundaries are authored by the translation and are not wrap errors.
        if any(source.endswith(paragraph) for source in before_paras):
            continue
        if paragraph and paragraph[-1] in build_loc.NO_LINE_END:
            ends.append({"line": pidx + 1, "px": build_loc._str_w(paragraph, adv, 12), "text": paragraph})
    assert _counts(CONTROL_RE, zh) == _counts(CONTROL_RE, out), f"{table}#{row}: control code changed"
    assert _counts(FORMAT_RE, zh) == _counts(FORMAT_RE, out), f"{table}#{row}: format placeholder changed"
    for icon in ICONS:
        assert zh.count(icon) == out.count(icon), f"{table}#{row}: button token {icon!r} changed"
    return {
        "table": table, "index": row, "width_px": width,
        "before_lines": len(zh.splitlines()) or 1,
        "after_lines": line_records,
        "occupied_rows": occupied_rows, "over_height": over_height,
        "over_width": hard, "line_start_punctuation": starts,
        "line_end_open_punctuation": ends,
        "punctuation_only_wrap_lines": punctuation_only,
        "repeated_punctuation": repeated_punctuation,
        "preserved": {"controls": dict(_counts(CONTROL_RE, zh)),
                      "format_placeholders": dict(_counts(FORMAT_RE, zh)),
                      "button_icons": {c: zh.count(c) for c in ICONS if c in zh}},
    }


def build_tables(json_path: Path, source_files: dict[str, Path], ref_fntm: Path,
                 audit_path: Path) -> dict[str, bytes]:
    """Wrap every translatable Carbon row, validate it, and return packed LOCs."""
    data = json.loads(Path(json_path).read_text(encoding="utf-8"))
    glyphs = {r['ch']: r for r in build_loc.font_codec.parse_fntm_full(Path(ref_fntm).read_bytes())['recs']}
    adv = {ch: r['adv'] for ch, r in glyphs.items()}

    result: dict[str, bytes] = {}
    audit: dict[str, object] = {
        "game": "Carbon: Own the City", "disc_id": "ULAS-42080",
        "font": str(ref_fntm), "bounds_px": {"cis": CIS_WIDTH, "options": PAUSE_OPTION_WIDTH, "dialog": POPUP_PX,
                                             "native_dialog": NATIVE_DIALOG_PX, "frontend_dialog": FRONTEND_DIALOG_PX,
                                             "event_description": EVENT_DESCRIPTION_PX,
                                             "faq_description": FAQ_DESCRIPTION_PX, "split_panel": PANEL_PX,
                                             "full_width": WIDE_PX},
        "cis_rows_max": CIS_LINES,
        "basis": "C.I.S. and native dialog use observed inner margins. Event and FAQ use native text box widths. Unmapped screens use conservative bounds and dynamic placeholder values depend on runtime.",
        "apt_clues": [
            {"asset": "febundle.viv::frontend/screens/careerfe/eventselection.big::EventSelection.apt", "object": "m_eventInfoText", "x": 233.0},
            {"asset": "febundle.viv::frontend/screens/careerfe/selectcar.big::SelectCar.apt", "objects": ["txtTopSpeed", "txtAcceleration", "txtHandling"], "x": 13.0},
        ],
        "layout_exceptions": [
            {"table": table, "index": row, "reason": reason}
            for (table, row), reason in sorted(LAYOUT_EXCEPTIONS.items())
        ],
        "editorial_exceptions": [],
        "source_explicit_break_audit": {},
        "tables": {},
    }
    all_rows: list[dict[str, object]] = []
    ascii_fallback = []
    total_break_rows = total_break_mismatches = total_paragraph_mismatches = 0
    for table in data["tables"]:
        name = table["name"]
        if name not in source_files:
            raise KeyError(f"No source LOC supplied for Carbon table {name!r}")
        original = Path(source_files[name]).read_bytes()
        source_rows = build_loc.read_loc_bytes(original)
        rows = table["strings"]
        if len(rows) != len(source_rows):
            raise AssertionError(f"{name}: JSON rows {len(rows)} != source LOC rows {len(source_rows)}")
        output_rows: list[str] = []
        row_audits = []
        changed = wrapped = added_breaks = skipped = 0
        break_rows = break_mismatches = paragraph_mismatches = 0
        for i, row in enumerate(rows):
            if row["index"] != i:
                raise AssertionError(f"{name}: JSON index mismatch at {i}")
            zh = row.get("zh", "")
            if row.get("cat", "") in build_loc.SKIP_CATS or not zh:
                output_rows.append(source_rows[i])
                skipped += 1
                continue
            en_breaks, zh_breaks = _break_count(row.get("en", "")), _break_count(zh)
            en_paragraph_breaks = _blank_paragraph_break_count(row.get("en", ""))
            zh_paragraph_breaks = _blank_paragraph_break_count(zh)
            break_rows += int(en_breaks > 0)
            break_mismatches += int(en_breaks != zh_breaks)
            paragraph_mismatches += int(en_paragraph_breaks != zh_paragraph_breaks)
            target = zh
            if name == "main" and source_rows[i] == "MY CREW":
                # shortcut: the C.I.S. crew label decodes as a narrow byte string; preserve the game's ASCII label.
                target = source_rows[i]
                ascii_fallback.append(i)
            editorial = EDITORIAL_OVERRIDES.get((name, i))
            if editorial:
                target = editorial["text"]
                audit["editorial_exceptions"].append({
                    "table": name, "index": i, "reason": editorial["reason"],
                })
            formatted, width = _format(target, source_rows[i], name, i, adv, glyphs)
            assert re.sub(r"\s+", "", formatted) == re.sub(r"\s+", "", target), (name, i)
            assert SOURCE_TOKENS.findall(formatted) == SOURCE_TOKENS.findall(source_rows[i]), (name, i)
            audit_row = _audit_row(name, i, zh, formatted, width, adv, glyphs)
            if (name, i) in EDITORIAL_OVERRIDES:
                audit_row["editorial_exception"] = EDITORIAL_OVERRIDES[(name, i)]["reason"]
            if (name, i) in LAYOUT_EXCEPTIONS:
                audit_row["layout_exception"] = LAYOUT_EXCEPTIONS[(name, i)]
            if name == "main" and i in ASCII_CREW_ROWS:
                assert formatted == "MY CREW"
                audit_row["source_byte_exception"] = ASCII_CREW_REASON
            if formatted != zh:
                changed += 1
                original_breaks = _break_count(zh)
                extra_breaks = max(0, formatted.count("\r\n") - original_breaks)
                wrapped += int(extra_breaks > 0)
                added_breaks += extra_breaks
            output_rows.append(formatted)
            row_audits.append(audit_row)
            all_rows.append(audit_row)

        by_source: dict[str, str] = {}
        for source, rendered in zip(source_rows, output_rows):
            assert by_source.setdefault(source, rendered) == rendered, (name, source)
        duplicate_source_groups = sum(count > 1 for count in collections.Counter(source_rows).values())

        packed = build_loc.build_loc_bytes(output_rows, orig_loch=original[:20])
        assert build_loc.read_loc_bytes(packed) == output_rows
        result[name] = packed
        total_break_rows += break_rows
        total_break_mismatches += break_mismatches
        total_paragraph_mismatches += paragraph_mismatches
        audit["source_explicit_break_audit"][name] = {
            "translated_rows_with_english_breaks": break_rows,
            "break_count_mismatches": break_mismatches,
            "blank_paragraph_mismatches": paragraph_mismatches,
        }
        audit["tables"][name] = {
            "rows": len(rows), "translated_audited": len(row_audits),
            "skipped_unchanged": skipped, "changed": changed,
            "wrapped_rows": wrapped, "added_line_breaks": added_breaks, "audit_rows": row_audits,
            "duplicate_source_groups_checked": duplicate_source_groups,
        }

    audit["summary"] = {
        "tables": len(result), "rows": sum(x["rows"] for x in audit["tables"].values()),
        "translated_audited": len(all_rows),
        "over_width_lines": sum(len(x["over_width"]) for x in all_rows),
        "over_height_rows": sum(x["over_height"] for x in all_rows),
        "bad_line_starts": sum(len(x["line_start_punctuation"]) for x in all_rows),
        "bad_line_ends": sum(len(x["line_end_open_punctuation"]) for x in all_rows),
        "punctuation_only_wrap_lines": sum(len(x["punctuation_only_wrap_lines"]) for x in all_rows),
        "repeated_punctuation_runs": sum(len(x["repeated_punctuation"]) for x in all_rows),
        "source_explicit_break_rows": total_break_rows,
        "source_break_count_mismatches": total_break_mismatches,
        "source_blank_paragraph_mismatches": total_paragraph_mismatches,
        "control_placeholder_icon_assertions": "passed for each audited translated row",
        "ascii_crew_label_rows": ascii_fallback,
    }
    assert ascii_fallback == [1584, 1870, 2419]
    audit_target = Path(audit_path)
    audit_target.parent.mkdir(parents=True, exist_ok=True)
    audit_target.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if any(audit["summary"][key] for key in (
        "over_width_lines", "over_height_rows", "bad_line_starts", "bad_line_ends", "punctuation_only_wrap_lines",
        "source_break_count_mismatches", "source_blank_paragraph_mismatches",
    )):
        raise AssertionError(f"Carbon wrapping audit failed: {audit['summary']}")
    print(json.dumps(audit["summary"], ensure_ascii=False))
    return result
