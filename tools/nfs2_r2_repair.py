"""Offline R2 layout, missing-glyph, and unit-translation repair for Carbon OTC & MW510.

Inputs (strictly read-only):
  D:/极品飞车系列/CHS-Offline-NFS2/carbon_CHS.iso (verified against carbon.json SHA-256)
  D:/极品飞车系列/CHS-Offline-NFS2/mw_CHS.iso     (verified against mw.json SHA-256)

Outputs (new versioned directory; never modifies original or CHS-Offline-NFS2):
  D:/极品飞车系列/CHS-Offline-NFS2-R2/carbon_CHS.iso
  D:/极品飞车系列/CHS-Offline-NFS2-R2/mw_CHS.iso
  D:/极品飞车系列/CHS-Offline-NFS2-R2/r2_report.json
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import struct
import sys
import zlib
from pathlib import Path

import numpy as np

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
sys.path.append(str(TOOLS_DIR.parent / "examples/carbon-otc"))

import big_parse
import extract_all_texts as ext
import font_codec as fc
import refpack
from build_psp_iso import collect_iso_files
from inventory import entries, unwrap

SRC_DIR = Path(r"D:\极品飞车系列\CHS-Offline-NFS2")
OUT_DIR = Path(r"D:\极品飞车系列\CHS-Offline-NFS2-R2")

NO_LINE_START = set("，。、：；！？）》】”’…·,.!?;:)]}%~")
NO_LINE_END = set("（《【“‘([{")
TOKEN_RE = re.compile(
    r"(<[A-Z]{2}>|%[0-9.]*[a-zA-Z%]|#[A-Za-z]|——|……|[A-Za-z0-9_./:'’\-™®©]+|\s+|.)"
)


def build_loc_bytes(rows: list[str], orig_loch: bytes) -> bytes:
    assert len(orig_loch) == 20 and orig_loch[:4] == b"LOCH"
    count = len(rows)
    pool_start = 16 + count * 4
    offs = []
    pool = bytearray()
    for s in rows:
        offs.append(pool_start + len(pool))
        pool += s.encode("utf-16-le") + b"\x00\x00"
    while (pool_start + len(pool)) % 4 != 0:
        pool += b"\x00"
    locl_len = pool_start + len(pool)
    locl = bytearray(struct.pack("<4sIII", b"LOCL", locl_len, 0, count))
    for off in offs:
        locl += struct.pack("<I", off)
    locl += pool
    out = bytes(orig_loch) + bytes(locl)
    rt = ext.parse_ea_loc(out)["rows"]
    assert rt == rows, "LOC round-trip mismatch"
    return out


def px_width(line: str, g: dict[str, dict]) -> int:
    x = right = 0
    for c in line:
        r = g.get(c)
        if r is None:
            x += 12
        else:
            right = max(right, x + r["xoff"] + r["w"])
            x += r["adv"]
    return max(x, right)


def dp_wrap_para(
    para: str,
    g: dict[str, dict],
    max_px: int,
    token_px_overrides: dict[str, int] | None = None,
) -> str:
    """Balanced DP wrap preserving atomic tokens and punctuation rules."""
    if not para.strip():
        return para
    overrides = token_px_overrides or {}

    def line_w(s: str) -> int:
        if not overrides:
            return px_width(s, g)
        # Replace placeholder tokens with virtual width calculation
        tmp = s
        extra = 0
        for tok, w in overrides.items():
            cnt = tmp.count(tok)
            if cnt:
                tmp = tmp.replace(tok, "")
                extra += cnt * w
        return px_width(tmp, g) + extra

    if line_w(para) <= max_px:
        return para

    toks = TOKEN_RE.findall(para)
    n = len(toks)
    # Precompute cumulative line widths between token indices [i..j)
    INF = 10**12
    dp = [INF] * (n + 1)
    nxt = [-1] * (n + 1)
    dp[n] = 0

    for i in range(n - 1, -1, -1):
        # Skip leading spaces on wrapped line (except first line)
        s_acc = ""
        for j in range(i + 1, n + 1):
            s_acc += toks[j - 1]
            stripped = s_acc.strip() if i > 0 else s_acc.rstrip()
            w = line_w(stripped)
            if w > max_px:
                if j == i + 1:
                    # Single token wider than max_px; forced break
                    pass
                else:
                    break
            # Check kinsoku rules at boundary j
            if j < n:
                next_tok = toks[j].lstrip()
                prev_tok = toks[j - 1].rstrip()
                if next_tok and next_tok[0] in NO_LINE_START:
                    continue
                if prev_tok and prev_tok[-1] in NO_LINE_END:
                    continue
            if j == n:
                # Penalize very short orphan tail (<= 2 CJK chars)
                cjk_cnt = len(re.findall(r"[\u4e00-\u9fff]", stripped))
                orphan_pen = 25000 if (i > 0 and 0 < cjk_cnt <= 2 and len(stripped) <= 3) else 0
                cost = orphan_pen + dp[j]
            else:
                slack = max(0, max_px - w)
                # Slight bonus for breaking after sentence/clause punctuation
                last_ch = stripped[-1] if stripped else ""
                punc_bonus = -1200 if last_ch in "。！？；，" else (-400 if last_ch in "：、—… " else 0)
                cost = slack * slack + 2000 + punc_bonus + dp[j]
            if cost < dp[i]:
                dp[i] = cost
                nxt[i] = j

    lines = []
    i = 0
    while i < n:
        j = nxt[i]
        if j <= i:
            j = i + 1
        seg = "".join(toks[i:j])
        lines.append(seg.strip() if i > 0 else seg.rstrip())
        i = j
    return "\r\n".join(lines)


def wrap_text(
    text: str,
    g: dict[str, dict],
    max_px: int,
    token_px_overrides: dict[str, int] | None = None,
) -> str:
    # Preserve explicit paragraph breaks (\r\n\r\n) and bullet lines, reflow single soft wraps
    paras = re.split(r"(?:\r\n|\n){2,}", text)
    out_paras = []
    for p in paras:
        # Join single linebreaks inside paragraph unless it's a numbered/bullet list
        sub_lines = p.splitlines()
        if any(re.match(r"^\s*(?:-|\d+\)|全部|你的音乐|游戏音乐|排行榜：)", ln) for ln in sub_lines):
            # Re-wrap each logical item separately (merge continuation lines)
            merged = []
            for ln in sub_lines:
                if merged and not re.match(r"^\s*(?:-|\d+\)|全部|你的音乐|游戏音乐|排行榜：)", ln):
                    merged[-1] += ln.lstrip()
                else:
                    merged.append(ln)
            out_paras.append("\r\n".join(dp_wrap_para(m, g, max_px, token_px_overrides) for m in merged))
        else:
            joined = ""
            for k, ln in enumerate(sub_lines):
                part = ln.strip() if k > 0 else ln.rstrip()
                if joined and part and (
                    (re.search(r"[A-Za-z0-9™>]$", joined) and re.match(r"^[A-Za-z0-9<\u4e00-\u9fff]", part))
                    or (re.search(r"[\u4e00-\u9fff]$", joined) and re.match(r"^[A-Za-z0-9<]", part))
                ):
                    joined += " " + part
                else:
                    joined += part
            out_paras.append(dp_wrap_para(joined, g, max_px, token_px_overrides))
    return "\r\n\r\n".join(out_paras)


def add_glyphs_from_donor(
    target_raw: bytes,
    donor_raw: bytes,
    chars: list[str],
    yoff_delta: int = 0,
    pad: int = 1,
    reinforce_vertical: bool = False,
) -> bytes:
    """Copy exact glyph bitmaps/metrics from donor FntM into target FntM, repacking atlas compactly."""
    f = fc.parse_fntm_full(target_raw)
    donor = fc.parse_fntm_full(donor_raw)
    existing = {r["ch"] for r in f["recs"]}
    donor_by_ch = {r["ch"]: r for r in donor["recs"]}

    # Build palette LUT from donor palette to target palette
    bg = int(f["atlas"][0, 0])
    assert f["pal"][bg][3] == 0, f"Background index {bg} not transparent: {f['pal'][bg]}"
    lut = np.array([fc._rgba_dist_match(c, f["pal"], bg) for c in donor["pal"]], dtype=np.uint8)

    new_recs = []
    for r in f["recs"]:
        bits = f["atlas"][r["y"] : r["y"] + r["h"], r["x"] : r["x"] + r["w"]].copy()
        new_recs.append(dict(r, bits=bits))

    added_codes = []
    for ch in chars:
        cp = ord(ch)
        if cp in existing:
            continue
        assert cp in donor_by_ch, f"Donor missing char {ch!r} (U+{cp:04X})"
        dr = donor_by_ch[cp]
        dbits = donor["atlas"][dr["y"] : dr["y"] + dr["h"], dr["x"] : dr["x"] + dr["w"]]
        qbits = lut[dbits].copy()
        if reinforce_vertical and qbits.shape[0] >= 3 and qbits.shape[1] >= 2:
            opaque = qbits == 15
            vertical = opaque[:-2, :-1] & opaque[1:-1, :-1] & opaque[2:, :-1]
            gap = ~(opaque[:-2, 1:] | opaque[1:-1, 1:] | opaque[2:, 1:])
            target_slice = qbits[1:-1, 1:]
            target_slice[vertical & gap & (target_slice == 0)] = 9
        rec = dict(dr)
        rec["yoff"] = dr["yoff"] + yoff_delta
        rec["num_kerns"] = 0
        rec["kern_idx"] = 0
        rec["bits"] = qbits
        new_recs.append(rec)
        existing.add(cp)
        added_codes.append(cp)

    if not added_codes:
        return target_raw

    # Repack shelves with identical-tile deduplication
    w = f["tex_w"]
    shelves: list[list[int]] = []
    bottom = pad
    tiles: dict[tuple[int, int, bytes], tuple[int, int]] = {}
    placed = []
    for r in sorted(new_recs, key=lambda r: (-r["h"], -r["w"], r["ch"])):
        a, b = r["w"], r["h"]
        bits = r["bits"]
        key = (a, b, bits.tobytes())
        if not a * b:
            x = y = 0
        elif key in tiles:
            x, y = tiles[key]
        else:
            s = max((s for s in shelves if s[0] + a + pad <= w), default=None)
            if s is None:
                s = [pad, bottom]
                shelves.append(s)
                bottom += b + pad
            x, y = tiles[key] = (s[0], s[1])
            s[0] += a + pad
        placed.append(dict(r, x=x, y=y))

    h = bottom + (bottom % 2)
    assert h <= 512, f"Atlas height {h} exceeds PSP GU 512px ceiling"

    # Sort glyph records by codepoint (EA FntM binary search requires sorted codepoints)
    placed.sort(key=lambda r: r["ch"])
    kern_clean = f["kerning"].rsplit(b"Buy ERTS", 1)[0]
    data = fc.build_fntm_full(dict(f, kerning=kern_clean), placed, w, h, f["pal"], bg)

    # Strict readback check
    g = fc.parse_fntm_full(data)
    assert g["count"] == len(placed)
    assert g["tex_w"] == w and g["tex_h"] == h
    by_ch_old = {r["ch"]: r for r in f["recs"]}
    by_ch_new = {r["ch"]: r for r in g["recs"]}
    for cp, old_r in by_ch_old.items():
        nr = by_ch_new[cp]
        for k in ("w", "h", "adv", "xoff", "yoff", "r8", "num_kerns", "kern_idx"):
            assert nr[k] == old_r[k], (cp, k)
        old_crop = f["atlas"][old_r["y"] : old_r["y"] + old_r["h"], old_r["x"] : old_r["x"] + old_r["w"]]
        new_crop = g["atlas"][nr["y"] : nr["y"] + nr["h"], nr["x"] : nr["x"] + nr["w"]]
        assert np.array_equal(old_crop, new_crop), f"Pixel drift on U+{cp:04X}"
    for cp in added_codes:
        nr = by_ch_new[cp]
        assert nr["w"] > 0 and nr["h"] > 0
        crop = g["atlas"][nr["y"] : nr["y"] + nr["h"], nr["x"] : nr["x"] + nr["w"]]
        assert any(g["pal"][int(i)][3] > 0 for i in set(crop.flatten().tolist())), f"Empty added glyph U+{cp:04X}"
    return data


def encode_mode(raw: bytes, mode: str) -> bytes:
    if mode == "zlib":
        out = struct.pack("<I", len(raw)) + zlib.compress(raw, 9)
    elif mode == "refpack":
        out = refpack.recompress(raw)
    else:
        out = raw
    assert unwrap(out) == (raw, mode)
    return out


def repack_big_members(container_data: bytes, repl: dict[str, bytes]) -> bytes:
    raw, mode = unwrap(container_data)
    items, align = entries(raw)
    parts = []
    matched = set()
    for name, p, n in items:
        key = name.lower().replace("\\", "/")
        if key in repl:
            matched.add(key)
            parts.append((name, repl[key]))
        else:
            parts.append((name, raw[p : p + n]))
    assert matched == set(repl.keys()), f"Unmatched BIGF replacements: {set(repl.keys()) - matched}"
    new_raw = big_parse.build_big(parts, big_parse.parse_big_bytes(raw)[2], align)
    check, new_align = entries(new_raw)
    assert new_align >= align
    assert [(k, new_raw[p : p + n]) for k, p, n in check] == parts
    return encode_mode(new_raw, mode)


def extract_tokens(s: str) -> list[str]:
    return re.findall(r"<[A-Z]{2}>|%[0-9.]*[a-zA-Z%]|#[A-Za-z]|[·¸¹º»¼½¾∞]", s)


def patch_iso_in_place(src_iso: Path, dest_iso: Path, changes: dict[str, bytes], expected_src_sha: str) -> dict:
    with src_iso.open("rb") as f:
        actual_sha = hashlib.file_digest(f, "sha256").hexdigest()
        assert actual_sha == expected_src_sha, f"Source ISO SHA mismatch: {actual_sha} != {expected_src_sha}"
        f.seek(0)
        _, files = collect_iso_files(f)

        # Verify every replacement fits inside its existing LBA headroom without touching any neighbor
        by_lba = sorted([(v[0]["lba"], k, v[0]["size"]) for k, v in files.items()])
        next_lba = {}
        for i, (lba, k, _) in enumerate(by_lba):
            next_lba[k] = by_lba[i + 1][0] if i + 1 < len(by_lba) else None

        size_deltas = {}
        for k, v in changes.items():
            assert k in files, f"Missing ISO path {k}"
            for r in files[k]:
                pos = r["lba"] * 2048
                assert pos % 32768 == 0, f"Unaligned LBA for {k}"
                nl = next_lba[k]
                if nl is not None:
                    max_bytes = (nl - r["lba"]) * 2048
                    assert len(v) <= max_bytes, f"{k} exceeds LBA headroom: {len(v)} > {max_bytes}"
                size_deltas[k] = {"old": r["size"], "new": len(v), "delta": len(v) - r["size"]}

        shutil.copyfile(src_iso, dest_iso)
        with dest_iso.open("r+b") as d:
            for k, v in changes.items():
                for r in files[k]:
                    pos = r["lba"] * 2048
                    d.seek(pos)
                    pad_zero = max(0, r["size"] - len(v))
                    d.write(v + bytes(pad_zero))
                    d.seek(r["rec_fields_off"] + 8)
                    d.write(struct.pack("<I", len(v)) + struct.pack(">I", len(v)))

        # Full ISO readback verification
        with dest_iso.open("rb") as d:
            _, after = collect_iso_files(d)
            assert set(files.keys()) == set(after.keys())
            for k, recs in after.items():
                assert all(t["lba"] == files[k][0]["lba"] for t in recs)
                r0 = recs[0]
                d.seek(r0["lba"] * 2048)
                got = d.read(r0["size"])
                if k in changes:
                    assert got == changes[k], f"Modified file mismatch: {k}"
                else:
                    orig_r = files[k][0]
                    f.seek(orig_r["lba"] * 2048)
                    assert got == f.read(orig_r["size"]), f"Unmodified file drift: {k}"
            d.seek(0)
            out_sha = hashlib.file_digest(d, "sha256").hexdigest()
    return {"files": len(after), "sha256": out_sha, "size_deltas": size_deltas}


def build_carbon_r2() -> dict:
    src = SRC_DIR / "carbon_CHS.iso"
    expected_sha = json.loads((SRC_DIR / "carbon.json").read_text("utf8"))["sha"]
    dest = OUT_DIR / "carbon_CHS.iso"

    with src.open("rb") as f:
        _, files = collect_iso_files(f)

        def read_iso(k: str) -> bytes:
            r = files[k][0]
            f.seek(r["lba"] * 2048)
            return f.read(r["size"])

        # Load reference fonts
        rf_raw = unwrap(read_iso("psp_game/usrdir/frontend/fonts/realfonts.viv"))[0]
        rf_m = {n.lower(): unwrap(rf_raw[p : p + sz])[0] for n, p, sz in entries(rf_raw)[0]}
        bd11_g = {chr(r["ch"]): r for r in fc.parse_fntm_full(rf_m["bd11.mfn"])["recs"]}
        ob_g = {chr(r["ch"]): r for r in fc.parse_fntm_full(rf_m["online_body.mfn"])["recs"]}

        # 1. Patch main locale/english.loc
        main_orig_blob = read_iso("psp_game/usrdir/locale/english.loc")
        main_raw, main_mode = unwrap(main_orig_blob)
        loc = ext.parse_ea_loc(main_raw)
        rows = list(loc["rows"])
        main_edits: dict[int, str] = {
            # Bug C1: EBOOT 160px / eventselection 143px / map 85px
            1998: "准备就绪！\r\n可向 %s\r\n发起地盘战。",
            1982: "挑战 %s：\r\n须赢下 %d 场\r\n%s比赛。",
            # Bug C4: addmemberconfirm 177px, buypopup 177px orphan tails, 184px popup
            1549: "确定要将 %s\r\n替换为 %s 吗？",
            1835: "达成 %s 次撞毁\r\n即可完成本场赛事！",
            1838: "你的现金不足，\r\n无法购买这辆车。",
            1893: "你的现金不足，\r\n无法购买此部件。",
            # Bug C6: KM/H untranslated unit (HUD_KPH & menu option; 公/里///时 all exist in hudenglish!)
            1468: "公里/时",
            2257: "公里/时",
        }
        # Bug C2: mcaddmusicinfo.big ($T_MediaWelcome = #2415, 268x132px online_body)
        main_edits[2415] = wrap_text(rows[2415], ob_g, 248)
        assert len(main_edits[2415].splitlines()) <= 8, main_edits[2415]

        # Bug C3: faqtemplate.big (#1756..#1767, 294x171px BD11)
        for idx in (1756, 1757, 1759, 1760, 1761, 1762, 1763, 1765, 1766, 1767):
            wrapped = wrap_text(rows[idx], bd11_g, 282)
            assert max(px_width(ln, bd11_g) for ln in wrapped.splitlines()) <= 282, idx
            assert len(wrapped.splitlines()) <= 10, (idx, len(wrapped.splitlines()))
            main_edits[idx] = wrapped

        for idx, new_txt in main_edits.items():
            assert extract_tokens(rows[idx]) == extract_tokens(new_txt), f"Carbon main#{idx} token mismatch"
            rows[idx] = new_txt
        new_main_raw = build_loc_bytes(rows, loc["prefix"])
        new_main_blob = encode_mode(new_main_raw, main_mode)

        # 2. Patch netcore/locale/english.loc (4 orphan-tail fixes)
        nc_orig_blob = read_iso("psp_game/usrdir/netcore/locale/english.loc")
        nc_raw, nc_mode = unwrap(nc_orig_blob)
        nc_loc = ext.parse_ea_loc(nc_raw)
        nc_rows = list(nc_loc["rows"])
        nc_edits = {
            283: "此 EA 登录文件已损坏，\r\n无法使用。",
            527: "请输入 1-128 个字符\r\n的描述。",
            533: "请输入 4-16 个字符\r\n的密码。",
            556: "确定要将“%s”踢出\r\n此游戏房间吗？",
        }
        for idx, new_txt in nc_edits.items():
            assert extract_tokens(nc_rows[idx]) == extract_tokens(new_txt), f"Carbon netcore#{idx} token mismatch"
            nc_rows[idx] = new_txt
        new_nc_raw = build_loc_bytes(nc_rows, nc_loc["prefix"])
        new_nc_blob = encode_mode(new_nc_raw, nc_mode)

        # 3. Patch hud/fontbootup.viv::BD11.mfn (+7 missing EBOOT chars: 峡谷延均户端络)
        fb_orig_blob = read_iso("psp_game/usrdir/hud/fontbootup.viv")
        fb_raw, _ = unwrap(fb_orig_blob)
        fb_items = {n.lower(): fb_raw[p : p + sz] for n, p, sz in entries(fb_raw)[0]}
        bd11_fb_raw, bd11_fb_mode = unwrap(fb_items["bd11.mfn"])
        # Note: fontbootup::BD11 uses pad=0 (nearest sampling, established in build_carbon.py)
        new_bd11_fb_raw = add_glyphs_from_donor(
            bd11_fb_raw,
            rf_m["bd11.mfn"],
            list("峡谷延均户端络"),
            yoff_delta=0,
            pad=0,
            reinforce_vertical=True,
        )
        new_bd11_fb_blob = encode_mode(new_bd11_fb_raw, bd11_fb_mode)
        new_fb_blob = repack_big_members(fb_orig_blob, {"bd11.mfn": new_bd11_fb_blob})

        # 4. Sync bundle mirrors: bootbundle.viv, netcoreadhocboot.viv, netcoreinetboot.viv
        boot_orig = read_iso("psp_game/usrdir/bundle/bootbundle.viv")
        boot_raw = unwrap(boot_orig)[0]
        boot_m = {n.lower().replace("\\", "/"): boot_raw[p : p + sz] for n, p, sz in entries(boot_raw)[0]}
        new_boot_blob = repack_big_members(
            boot_orig,
            {
                "locale/english.loc": encode_mode(new_main_raw, unwrap(boot_m["locale/english.loc"])[1]),
                "hud/fontbootup.viv": encode_mode(unwrap(new_fb_blob)[0], unwrap(boot_m["hud/fontbootup.viv"])[1]),
            },
        )

        nc_adhoc_orig = read_iso("psp_game/usrdir/netcore/netcoreadhocboot.viv")
        nc_adhoc_m = {n.lower(): unwrap(nc_adhoc_orig)[0][p : p + sz] for n, p, sz in entries(unwrap(nc_adhoc_orig)[0])[0]}
        new_nc_adhoc = repack_big_members(
            nc_adhoc_orig,
            {"english.loc": encode_mode(new_nc_raw, unwrap(nc_adhoc_m["english.loc"])[1])},
        )

        nc_inet_orig = read_iso("psp_game/usrdir/netcore/netcoreinetboot.viv")
        nc_inet_m = {n.lower(): unwrap(nc_inet_orig)[0][p : p + sz] for n, p, sz in entries(unwrap(nc_inet_orig)[0])[0]}
        new_nc_inet = repack_big_members(
            nc_inet_orig,
            {"english.loc": encode_mode(new_nc_raw, unwrap(nc_inet_m["english.loc"])[1])},
        )

        changes = {
            "psp_game/usrdir/locale/english.loc": new_main_blob,
            "psp_game/usrdir/netcore/locale/english.loc": new_nc_blob,
            "psp_game/usrdir/hud/fontbootup.viv": new_fb_blob,
            "psp_game/usrdir/bundle/bootbundle.viv": new_boot_blob,
            "psp_game/usrdir/netcore/netcoreadhocboot.viv": new_nc_adhoc,
            "psp_game/usrdir/netcore/netcoreinetboot.viv": new_nc_inet,
        }

    iso_info = patch_iso_in_place(src, dest, changes, expected_sha)
    iso_info["main_edits"] = len(main_edits)
    iso_info["netcore_edits"] = len(nc_edits)
    iso_info["fontbootup_bd11_added_chars"] = "峡谷延均户端络"
    iso_info["fontbootup_bd11_tex"] = (
        fc.parse_fntm_full(new_bd11_fb_raw)["tex_w"],
        fc.parse_fntm_full(new_bd11_fb_raw)["tex_h"],
    )
    print(f"[CARBON R2] DONE: sha={iso_info['sha256']} edits=main:{len(main_edits)},netcore:{len(nc_edits)} bd11_fb={iso_info['fontbootup_bd11_tex']}")
    return iso_info


def build_mw510_r2() -> dict:
    src = SRC_DIR / "mw_CHS.iso"
    expected_sha = json.loads((SRC_DIR / "mw.json").read_text("utf8"))["sha"]
    dest = OUT_DIR / "mw_CHS.iso"

    with src.open("rb") as f:
        _, files = collect_iso_files(f)

        def read_iso(k: str) -> bytes:
            r = files[k][0]
            f.seek(r["lba"] * 2048)
            return f.read(r["size"])

        rf_raw = unwrap(read_iso("psp_game/usrdir/frontend/fe2be/fonts/realfonts.viv"))[0]
        rf_m = {n.lower(): unwrap(rf_raw[p : p + sz])[0] for n, p, sz in entries(rf_raw)[0]}
        b12_g = {chr(r["ch"]): r for r in fc.parse_fntm_full(rf_m["nfsbody12.mfn"])["recs"]}

        # 1. Patch main locale/english.loc
        main_orig_blob = read_iso("psp_game/usrdir/locale/english.loc")
        main_raw, main_mode = unwrap(main_orig_blob)
        loc = ext.parse_ea_loc(main_raw)
        rows = list(loc["rows"])

        main_edits: dict[int, str] = {
            # Bug M4: speed units (all 5 chars 公/里///时/英 exist in hudenglish + realfonts + loadingbootup!)
            1092: "公里/时",
            1094: "英里/时",
            1832: "公里/时",
            1841: "英里/时",
        }

        # Bug M2: M_Event_Template (#1515..#1605) for careereventdetails.big (191x96px -> safe 182px)
        # Account for worst-case runtime placeholder widths!
        # <BN> up to 114px (most bosses <= 114px, 3 are 126px -> budget 114px, 191px box still accommodates 126px with 12px slack!)
        event_tok_w = {
            "<BN>": 114,
            "<TN>": 60,
            "<TM>": 52,
            "<ET>": 60,
            "<LP>": 12,
            "<HL>": 12,
            "<NR>": 12,
        }
        event_reflowed = 0
        for idx in range(1515, 1606):
            orig = rows[idx]
            if not re.search(r"[\u4e00-\u9fff]", orig):
                continue
            # Check if raw > 182 or expanded > 182
            raw_w = max(px_width(ln, b12_g) for ln in orig.splitlines())
            def exp_w(txt: str) -> int:
                mx = 0
                for ln in txt.splitlines():
                    tmp = ln
                    ex = 0
                    for tok, tw in event_tok_w.items():
                        c = tmp.count(tok)
                        if c:
                            tmp = tmp.replace(tok, "")
                            ex += c * tw
                    mx = max(mx, px_width(tmp, b12_g) + ex)
                return mx
            if raw_w > 182 or exp_w(orig) > 182:
                wrapped = wrap_text(orig, b12_g, 180, event_tok_w)
                assert exp_w(wrapped) <= 182, (idx, exp_w(wrapped), wrapped)
                assert len(wrapped.splitlines()) <= 5, (idx, len(wrapped.splitlines()), wrapped)
                main_edits[idx] = wrapped
                event_reflowed += 1

        # Bug M3: pspstdpopup.big (180x197px -> safe 172px) & PopupLine (168px)
        popup_tok_w = {"%s": 66, "%d": 18}
        popup_rows = (
            791, 794, 800, 816, 817, 821, 826, 831, 834, 838,
            844, 847, 850, 920, 923, 936, 940, 957, 1068, 1076,
            1103, 1120, 1129, 1347, 1382, 1689, 1747,
        )
        for idx in popup_rows:
            orig = rows[idx]
            if idx == 1120:
                wrapped = "第 %d 关\r\n抓获 %d 辆改装车\r\n（限时 %s）！"
            elif idx == 1103:
                wrapped = "热度升至 %d 级\r\n（限时 %s）"
            elif idx == 816:
                wrapped = "%s 已暂停游戏，\r\n请稍候。"
            elif idx == 1747:
                wrapped = "%s\r\n诞生新单圈纪录！"
            elif idx == 1347:
                wrapped = "挑战门槛：\r\n%s 声望值"
            elif idx == 1382:
                wrapped = "必须先击败 Boss\r\n%s"
            else:
                wrapped = wrap_text(orig, b12_g, 172, popup_tok_w)
            main_edits[idx] = wrapped

        # FAQ tight margin in faqtemplate.big (236x118px -> safe 228px, <= 7 lines)
        for idx in (1619, 1620, 1622, 1627):
            wrapped = wrap_text(rows[idx], b12_g, 228)
            assert max(px_width(ln, b12_g) for ln in wrapped.splitlines()) <= 228, idx
            assert len(wrapped.splitlines()) <= 7, (idx, len(wrapped.splitlines()))
            main_edits[idx] = wrapped

        for idx, new_txt in main_edits.items():
            assert extract_tokens(rows[idx]) == extract_tokens(new_txt), f"MW510 main#{idx} token mismatch: {rows[idx]!r} -> {new_txt!r}"
            rows[idx] = new_txt
        new_main_raw = build_loc_bytes(rows, loc["prefix"])
        new_main_blob = encode_mode(new_main_raw, main_mode)

        # 2. Patch hud/loadingbootup.viv::NFSBody10.mfn & NFSBody12.mfn (+22 missing TRC & EBOOT chars)
        # Critical TRC chars: 勿, 况; EBOOT keys: 些状判若肉肌轿旅很队他其互并悉且尝供彩谢
        add_chars = list("勿况些状判若肉肌轿旅很队他其互并悉且尝供彩谢")
        lb_orig_blob = read_iso("psp_game/usrdir/hud/loadingbootup.viv")
        lb_raw, _ = unwrap(lb_orig_blob)
        lb_items = {n.lower(): lb_raw[p : p + sz] for n, p, sz in entries(lb_raw)[0]}

        boot_orig = read_iso("psp_game/usrdir/bundle/bootbundle.viv")
        boot_raw = unwrap(boot_orig)[0]
        boot_m = {n.lower().replace("\\", "/"): boot_raw[p : p + sz] for n, p, sz in entries(boot_raw)[0]}

        b10_raw, b10_mode = unwrap(lb_items["nfsbody10.mfn"])
        b12_raw, b12_mode = unwrap(lb_items["nfsbody12.mfn"])
        # Try pad=1 first; if either loadingbootup.viv or bootbundle.viv exceeds LBA headroom, use pad=0 (nearest sampling)
        for try_pad in (1, 0):
            new_b10_raw = add_glyphs_from_donor(b10_raw, rf_m["nfsbody12.mfn"], add_chars, yoff_delta=-1, pad=try_pad)
            new_b12_raw = add_glyphs_from_donor(b12_raw, rf_m["nfsbody12.mfn"], add_chars, yoff_delta=0, pad=try_pad)
            cand_lb = repack_big_members(
                lb_orig_blob,
                {
                    "nfsbody10.mfn": encode_mode(new_b10_raw, b10_mode),
                    "nfsbody12.mfn": encode_mode(new_b12_raw, b12_mode),
                },
            )
            cand_boot = repack_big_members(
                boot_orig,
                {
                    "locale/english.loc": encode_mode(new_main_raw, unwrap(boot_m["locale/english.loc"])[1]),
                    "hud/loadingbootup.viv": encode_mode(unwrap(cand_lb)[0], unwrap(boot_m["hud/loadingbootup.viv"])[1]),
                },
            )
            if len(cand_lb) <= len(lb_orig_blob) + 3584 and len(cand_boot) <= len(boot_orig) + 7654:
                new_lb_blob = cand_lb
                new_boot_blob = cand_boot
                used_pad = try_pad
                break
        else:
            raise RuntimeError(
                f"MW510 loadingbootup/bootbundle exceeded headroom: lb_delta={len(cand_lb)-len(lb_orig_blob)} boot_delta={len(cand_boot)-len(boot_orig)}"
            )

        changes = {
            "psp_game/usrdir/locale/english.loc": new_main_blob,
            "psp_game/usrdir/hud/loadingbootup.viv": new_lb_blob,
            "psp_game/usrdir/bundle/bootbundle.viv": new_boot_blob,
        }

    iso_info = patch_iso_in_place(src, dest, changes, expected_sha)
    iso_info["main_edits"] = len(main_edits)
    iso_info["event_templates_reflowed"] = event_reflowed
    iso_info["loadingbootup_added_chars"] = "".join(add_chars)
    iso_info["loadingbootup_pad"] = used_pad
    iso_info["loadingbootup_tex"] = {
        "NFSBody10": (fc.parse_fntm_full(new_b10_raw)["tex_w"], fc.parse_fntm_full(new_b10_raw)["tex_h"]),
        "NFSBody12": (fc.parse_fntm_full(new_b12_raw)["tex_w"], fc.parse_fntm_full(new_b12_raw)["tex_h"]),
    }
    print(f"[MW510 R2] DONE: sha={iso_info['sha256']} edits=main:{len(main_edits)} (events:{event_reflowed}) lb_pad={used_pad} tex={iso_info['loadingbootup_tex']}")
    return iso_info


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    report = {
        "carbon": build_carbon_r2(),
        "mw510": build_mw510_r2(),
    }
    (OUT_DIR / "r2_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), "utf8")
    print("Report written to", OUT_DIR / "r2_report.json")


if __name__ == "__main__":
    main()
