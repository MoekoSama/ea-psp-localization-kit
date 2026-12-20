#!/usr/bin/env python3
"""Build EA PSP LOCH/LOCL UTF-16LE .loc binaries from translated JSON with tiered CJK wrapping & round-trip check."""
import json
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import font_codec

SKIP_CATS = {"num", "ctrl", "empty", "placeholder"}

NO_LINE_START = set("，。、：；！？）》】”’…·,.!?;:)]}%~")
NO_LINE_END = set("（《【“‘([{")
PREFER_BREAK_AFTER = set("，。、：；！？）】”’…— ")

# Tighten needlessly verbose parenthetical UI labels so buttons/tabs never overflow
TIGHT_REPLACEMENTS = [
    ("联网对战（Infrastructure）", "联网对战"),
    ("版权自理（Copyright Control）", "版权自理"),
    ("・", "·"),
]

# Explicit per-game index overrides (for num/ctrl entries that need layout cleanup)
# MW510 main#1274 ('--') is the unranked Blacklist badge beside Player Name in Overview; blanking removes ugly floating bars.
MW510_OVERRIDES = {
    ("main", 1274): " ",
    ("main", 1730): "© 2005 Electronic Arts Inc. 保留所有权利。",
}

TOKEN_RE = re.compile(
    r"(Memory[\xa0 ]Stick(?: Duo)?™?|#[A-Za-z]|%[0-9.]*[a-zA-Z%]|%\d+|<[^>]+>|\{[^}]+\}|——|……|[A-Za-z0-9_./:'’\-™®©]+|\s+|.)"
)

DIALOG_KEYWORDS = (
    "确定继续", "是否", "未保存", "警告", "覆盖", "删除", "无法", "失败", "错误",
    "断开", "不足", "已满", "请先", "请勿", "确认", "重新尝试", "确定要", "将丢失",
    "请输入", "已经被", "已被占用", "不支持", "无法连接", "Memory\xa0Stick",
)


def is_cjk(ch: str) -> bool:
    o = ord(ch)
    return (0x4E00 <= o <= 0x9FFF) or (0x3400 <= o <= 0x4DBF) or (0x3000 <= o <= 0x303F) or (0xFF00 <= o <= 0xFFEF)


def read_loc_bytes(data: bytes) -> list[str]:
    assert data[:4] == b"LOCH", f"Bad LOCH magic: {data[:4]!r}"
    loch_len = struct.unpack_from("<I", data, 4)[0]
    assert data[loch_len:loch_len + 4] == b"LOCL", f"Bad LOCL magic at {loch_len}"
    locl_len, u0, count = struct.unpack_from("<III", data, loch_len + 4)
    assert loch_len + locl_len == len(data), f"Size mismatch: {loch_len}+{locl_len} != {len(data)}"
    offs = struct.unpack_from(f"<{count}I", data, loch_len + 16)
    out = []
    for off in offs:
        pos = loch_len + off
        end = pos
        while end + 1 < len(data) and (data[end] != 0 or data[end + 1] != 0):
            end += 2
        out.append(data[pos:end].decode("utf-16-le"))
    return out


def build_loc_bytes(strings: list[str], orig_loch: bytes = None) -> bytes:
    """Pack list of Python strings into EA LOCH/LOCL UTF-16LE binary."""
    if orig_loch is not None:
        assert len(orig_loch) == 20 and orig_loch[:4] == b"LOCH"
        loch = bytearray(orig_loch)
    else:
        loch = bytearray(struct.pack("<4sIIII", b"LOCH", 20, 0, 1, 20))

    count = len(strings)
    pool_start = 16 + count * 4
    offs = []
    pool = bytearray()
    for s in strings:
        offs.append(pool_start + len(pool))
        pool += s.encode("utf-16-le") + b"\x00\x00"

    while (pool_start + len(pool)) % 4 != 0:
        pool += b"\x00"

    locl_len = pool_start + len(pool)
    locl = bytearray(struct.pack("<4sIII", b"LOCL", locl_len, 0, count))
    for off in offs:
        locl += struct.pack("<I", off)
    locl += pool
    out = bytes(loch) + bytes(locl)

    rt = read_loc_bytes(out)
    assert rt == strings, f"LOC round-trip mismatch! expected {len(strings)}, got {len(rt)}"
    return out


def _str_w(s: str, adv_map: dict[int, int], default_adv: int) -> int:
    return sum(adv_map.get(ord(c), default_adv) for c in s if c not in "\r\n")


def wrap_cjk_line(line: str, adv_map: dict[int, int], max_px: int, default_adv: int = 12,
                  fill_width: bool = False) -> str:
    """Wrap a single paragraph into maximally balanced lines <= max_px using DP, never starting a line with punctuation."""
    if not line or _str_w(line, adv_map, default_adv) <= max_px:
        return line
    if line.startswith("#B") or line.startswith("#C") or line.startswith("#A"):
        return line
    if not any(is_cjk(c) for c in line):
        return line

    # Preserve leading bullet indent like " - " cleanly
    lead = ""
    body = line
    if body.startswith(" - ") or body.startswith("- "):
        m = re.match(r"^(\s*-\s+)", body)
        if m:
            lead = m.group(1)
            body = body[len(lead):]

    raw_toks = TOKEN_RE.findall(body)
    toks: list[str] = []
    i = 0
    while i < len(raw_toks):
        t = raw_toks[i]
        if toks and all(ch in NO_LINE_START for ch in t):
            toks[-1] += t
        elif len(t) == 1 and t in NO_LINE_END and i + 1 < len(raw_toks):
            raw_toks[i + 1] = t + raw_toks[i + 1]
        else:
            toks.append(t)
        i += 1

    if lead and toks:
        toks[0] = lead + toks[0]

    # Precompute widths of every token; strip leading/trailing space when evaluating a line slice
    n = len(toks)
    tok_ws = [_str_w(t, adv_map, default_adv) for t in toks]
    pref = [0] * (n + 1)
    for idx in range(n):
        pref[idx + 1] = pref[idx] + tok_ws[idx]

    def slice_str_w(a: int, b: int) -> tuple[str, int]:
        # Skip leading pure-space tokens and trailing pure-space tokens
        lo, hi = a, b
        while lo < hi and toks[lo].strip() == "":
            lo += 1
        while hi > lo and toks[hi - 1].strip() == "":
            hi -= 1
        if lo >= hi:
            return "", 0
        s = "".join(toks[lo:hi]).rstrip(" ")
        return s, _str_w(s, adv_map, default_adv)

    # Pass 1: find minimum possible number of lines K_min (greedy upper bound / exact DP on line count)
    min_k = [10**9] * (n + 1)
    min_k[0] = 0
    for j in range(n):
        if min_k[j] >= 10**9:
            continue
        for i in range(j + 1, n + 1):
            _, w = slice_str_w(j, i)
            if w > max_px:
                if i == j + 1:
                    # Single atomic token exceeds max_px: allow it on its own line
                    if min_k[j] + 1 < min_k[i]:
                        min_k[i] = min_k[j] + 1
                break
            if min_k[j] + 1 < min_k[i]:
                min_k[i] = min_k[j] + 1

    k_target = max(1, min_k[n])
    total_w = _str_w(line.strip(), adv_map, default_adv)
    ideal_w = total_w / k_target

    # Pass 2: among all layouts with minimum line count (<= k_target), minimize squared raggedness + orphan penalty!
    # dp[i] = (lines_used, cost, prev_idx)
    INF = (10**9, 10**18, -1)
    dp = [INF] * (n + 1)
    dp[0] = (0, 0.0, -1)

    for j in range(n):
        lj, cj, _ = dp[j]
        if lj >= k_target:
            continue
        for i in range(j + 1, n + 1):
            seg, w = slice_str_w(j, i)
            if w > max_px and i > j + 1:
                break
            if not seg:
                continue
            # Use the panel edge for non-final lines when the layout should fill its box.
            diff = (w - max_px if i < n else 0) if fill_width else w - ideal_w
            pen = diff * diff
            # Discourage super-short orphan lines (< 38% of ideal width)
            if w < ideal_w * 0.38:
                pen += 4000.0
            # Gentle preference for ending non-final lines on natural CJK punctuation when reasonably balanced
            if i < n and seg[-1] in PREFER_BREAK_AFTER:
                pen -= 180.0
            cand = (lj + 1, cj + pen, j)
            if cand < dp[i]:
                dp[i] = cand

    # Reconstruct lines
    lines_out: list[str] = []
    cur = n
    while cur > 0:
        _, _, prev = dp[cur]
        if prev < 0:
            break
        seg, _ = slice_str_w(prev, cur)
        if seg:
            lines_out.append(seg)
        cur = prev
    lines_out.reverse()
    return "\r\n".join(lines_out) if lines_out else line


def choose_box_max_px(zh: str, en: str, tname: str, row_idx: int,
                      popup_px: int, panel_px: int, wide_px: int) -> int:
    """Pick safe pixel width budget based on UI container class (narrow popup vs perf part desc vs split panel vs full-width screen)."""
    # Boot autosave screen & TRC full-width screens fit ~24-26 chars; PSA #1658/#1659 fit ~24 chars
    if tname.startswith("trc_"):
        return wide_px
    if "游戏内展示车辆" in zh or "现实驾车请务必" in zh or len(en) > 450:
        return wide_px
    # Narrow modal warning / confirm / error / save / Double Down popups (~156px = ~13 CJK chars)
    if tname == "main" and 1224 <= row_idx <= 1227:
        return popup_px
    if len(en) <= 200 and any(k in zh for k in DIALOG_KEYWORDS):
        return popup_px
    # Performance / Visual upgrade part descriptions (main#2028..2225) & Blacklist rival bios (main#1278..1292):
    # Box fits ~14-15 CJK chars cleanly without triggering APT auto-wrap double spacing!
    if tname == "main" and (2028 <= row_idx <= 2225 or 1278 <= row_idx <= 1292):
        return min(panel_px, 174)
    # Standard split-screen panels (FAQ, Loading Tips, tutorials: ~19 CJK chars = 228px)
    return panel_px


def format_zh_for_game(zh: str, en: str, tname: str, row_idx: int,
                       adv_map: dict[int, int] | None,
                       popup_px: int = 180, panel_px: int = 205, wide_px: int = 265) -> str:
    """Apply tight-label replacements, clean CJK-digit spaces, and tiered CJK wrapping."""
    s = zh
    for old, new in TIGHT_REPLACEMENTS:
        if old in s:
            s = s.replace(old, new)
    # Clean spaces between CJK and digits so EA's space-wrapper never strands numbers on a solo line
    s = re.sub(r"([\u4e00-\u9fff])\s+([0-9]+(?:[.,-][0-9]+)?%?)\s+([\u4e00-\u9fff])", r"\1\2\3", s)
    s = re.sub(r"([\u4e00-\u9fff])\s+([0-9]+(?:[.,-][0-9]+)?%?)\s+([\u4e00-\u9fff])", r"\1\2\3", s)
    if adv_map is None:
        return s

    max_px = choose_box_max_px(s, en, tname, row_idx, popup_px, panel_px, wide_px)
    norm = s.replace("\r\n", "\n").replace("\r", "\n")
    parts = norm.split("\n")
    out_parts = [wrap_cjk_line(p, adv_map, max_px=max_px) for p in parts]
    return "\r\n".join(out_parts)


def load_adv_map(fntm_path: Path | None) -> dict[int, int] | None:
    if fntm_path is None or not fntm_path.exists():
        return None
    inf = font_codec.parse_fntm_full(fntm_path.read_bytes())
    return {r["ch"]: r["adv"] for r in inf["recs"]}


def load_translated_tables(
    json_path: Path,
    orig_loc_map: dict[str, Path],
    ref_fntm: Path | None = None,
    popup_px: int = 180,
    panel_px: int = 205,
    wide_px: int = 265,
    overrides: dict[tuple[str, int], str] | None = None,
) -> dict[str, bytes]:
    """Build {table_name: loc_bytes} from translated JSON, validating count & index alignment against original .loc."""
    adv_map = load_adv_map(ref_fntm)
    data = json.loads(json_path.read_text(encoding="utf-8"))
    overrides = overrides or {}
    results = {}
    for t in data["tables"]:
        tname = t["name"]
        orig_path = orig_loc_map[tname]
        orig_bytes = orig_path.read_bytes()
        orig_strs = read_loc_bytes(orig_bytes)
        rows = t["strings"]
        assert len(rows) == len(orig_strs), f"{tname}: JSON rows {len(rows)} != orig .loc {len(orig_strs)}"

        new_strs = []
        changed = 0
        wrapped = 0
        for i, r in enumerate(rows):
            assert r["index"] == i, f"{tname}: row index mismatch at {i}"
            if (tname, i) in overrides:
                s = overrides[(tname, i)]
                changed += 1
                new_strs.append(s)
                continue
            cat = r.get("cat", "")
            zh = r.get("zh", "")
            if cat in SKIP_CATS or not zh:
                s = orig_strs[i]
            else:
                s = format_zh_for_game(zh, orig_strs[i], tname, i, adv_map,
                                       popup_px=popup_px, panel_px=panel_px, wide_px=wide_px)
                if s != zh:
                    wrapped += 1
                if s != orig_strs[i]:
                    changed += 1
            new_strs.append(s)

        loc_bytes = build_loc_bytes(new_strs, orig_loch=orig_bytes[:20])
        results[tname] = loc_bytes
        print(f"  [LOC] {json_path.name}::{tname:10s} rows={len(new_strs):4d} changed={changed:4d} "
              f"wrapped/tight={wrapped:3d} size={len(orig_bytes):,}B -> {len(loc_bytes):,}B (round-trip OK)")
    return results


if __name__ == "__main__":
    base = Path(r"E:\deepseek-harness\nfs_psp_feasibility")
    print("=== Testing MW510 tiered CJK wrap ===")
    mw_locs = load_translated_tables(
        base / "deliver/文本/json/MW510_中英对照_已译.json",
        {
            "main": base / "mw510/USRDIR/locale/english.loc",
            "trc_be2fe": base / "mw510/USRDIR/locale/trc/be2fe/english.loc",
            "trc_fe2be": base / "mw510/USRDIR/locale/trc/fe2be/english.loc",
        },
        ref_fntm=base / "deliver/字体/已打通字库/MW510/nfsbody12.mfn",
        popup_px=180, panel_px=205, wide_px=265,
        overrides=MW510_OVERRIDES,
    )
    mw_strs = read_loc_bytes(mw_locs["main"])
    for idx in [15, 754, 755, 1243, 1274, 1624, 1625, 1658, 1659]:
        print(f"  [main#{idx:4d}] {mw_strs[idx]!r}")
