#!/usr/bin/env python3
"""Build 4 isolated PPSSPP smoke-test candidate ISOs (never touching original ISOs)
to prove end-to-end runtime Chinese text & font rendering across all 4 NFS PSP titles."""
from __future__ import annotations

import hashlib
import json
import shutil
import struct
import sys
import zlib
from pathlib import Path

from PIL import ImageFont

ROOT = Path(r"E:\汉化工程\ea-psp-localization-kit")
TOOLS = ROOT / "tools"
sys.path.insert(0, str(TOOLS))

import big_parse
import build_psp_iso
import common_charset
import extract_all_texts as ext
import font_codec
import refpack
import shift_codec

FONTS_DIR = ROOT / "deliver" / "fonts"
WORK_ASSETS = ROOT / "work" / "smoke_assets"
SMOKE_ISOS = ROOT / "work" / "smoke_isos"
SMOKE_ISOS.mkdir(parents=True, exist_ok=True)

SIMSUN = Path(r"C:\Windows\Fonts\simsun.ttc")
MSYHBD = Path(r"C:\Windows\Fonts\msyhbd.ttc")


def detect_big_align(raw_big: bytes) -> int:
    count, _ = struct.unpack_from(">II", raw_big, 8)
    off = 16
    align = 0
    for _ in range(count):
        eoff, _ = struct.unpack_from(">II", raw_big, off)
        off += 8
        off = raw_big.index(b"\x00", off) + 1
        if eoff > 0:
            a = eoff & -eoff
            align = a if align == 0 else min(align, a)
    return align or 4


def wrap_layers(raw: bytes, layers: list[str]) -> bytes:
    cur = raw
    for lyr in reversed(layers):
        if lyr == "refpack":
            cur = refpack.recompress(cur)
        elif lyr == "zlib":
            cur = struct.pack("<I", len(cur)) + zlib.compress(cur, 9)
        else:
            raise ValueError(f"Unsupported layer: {lyr}")
    return cur


def repack_ea_container(orig_bytes: bytes, replacements: dict[str, bytes], strict: bool = True) -> tuple[bytes, dict]:
    """Repack a BIGF container (optionally zlib/refpack wrapped), preserving exact
    member order, member compression layers, and original BIGF alignment.
    When strict=True (default), every requested replacement key MUST exist in the container."""
    dec_big, outer_layers = ext.unwrap_ea(orig_bytes)
    align = detect_big_align(dec_big)
    members = ext.parse_big_mem(dec_big)
    # Match replacement keys case-insensitively and slash-insensitively
    norm_to_real = {k.lower().replace("/", "\\"): k for k in members}
    actual_repl: dict[str, bytes] = {}
    missing_keys: list[str] = []
    for k, new_unwrapped in replacements.items():
        nk = k.lower().replace("/", "\\")
        if nk not in norm_to_real:
            missing_keys.append(k)
            continue
        real_k = norm_to_real[nk]
        _, inner_layers = ext.unwrap_ea(members[real_k])
        actual_repl[real_k] = wrap_layers(new_unwrapped, inner_layers)

    if strict and missing_keys:
        raise KeyError(f"Requested BIGF replacement keys not found in container: {missing_keys} (available: {list(members.keys())})")

    rebuilt_big = big_parse.repack_big_bytes(dec_big, actual_repl, align=align)
    new_align = detect_big_align(rebuilt_big)
    assert new_align >= align, f"BIGF alignment degraded: {new_align} < {align}"
    out = wrap_layers(rebuilt_big, outer_layers)
    # Roundtrip verify
    chk_big, _ = ext.unwrap_ea(out)
    chk_m = ext.parse_big_mem(chk_big)
    assert list(chk_m.keys()) == list(members.keys())
    for rk, rv in actual_repl.items():
        assert chk_m[rk] == rv
    return out, {"align": align, "new_align": new_align, "orig": len(orig_bytes), "built": len(out), "replaced": sorted(actual_repl.keys())}


def verify_font_coverage(label: str, texts: list[str], font_blobs: dict[str, bytes], kind: str = "fntm") -> None:
    """Assert every non-whitespace character in every rewritten text exists with non-zero ink
    in EVERY bound font binary for that slot (zero missing glyphs gate)."""
    needed = sorted({ch for s in texts for ch in s if ch.isprintable() and not ch.isspace()})
    for fname, blob in font_blobs.items():
        if kind == "fntm":
            rep = font_codec.parse_fntm_full(blob)
            by_ch = {r["ch"]: r for r in rep["recs"]}
            missing = [ch for ch in needed if ord(ch) not in by_ch or by_ch[ord(ch)]["w"] <= 0 or by_ch[ord(ch)]["h"] <= 0]
        elif kind == "neko":
            rep = shift_codec.parse_neko_font(blob)
            cmap = {cp: gi for cp, gi in rep["cmap"]}
            missing = [
                ch for ch in needed
                if ord(ch) not in cmap or rep["glyphs"][cmap[ord(ch)]]["w"] <= 0 or rep["glyphs"][cmap[ord(ch)]]["h"] <= 0
            ]
        else:
            raise ValueError(f"Unknown font kind: {kind}")
        assert not missing, f"[{label}] Font {fname} missing {len(missing)} glyph(s): {''.join(missing)}"
    print(f"  [{label}] Glyph coverage gate PASS: {len(needed)} unique chars verified across {len(font_blobs)} font(s) (0 missing)")


def patch_ea_loc_bytes(raw_loc: bytes, exact_map: dict[str, str], substr_map: list[tuple[str, str]] | None = None) -> tuple[bytes, int]:
    parsed = ext.parse_ea_loc(raw_loc)
    rows = list(parsed["rows"])
    hits = 0
    for i, s in enumerate(rows):
        su = s.strip().upper()
        if su in exact_map:
            rows[i] = exact_map[su]
            hits += 1
        elif substr_map:
            for needle, repl in substr_map:
                if needle.upper() in su:
                    rows[i] = repl
                    hits += 1
                    break
    out = ext.build_ea_loc(parsed, rows)
    chk = ext.parse_ea_loc(out)
    assert chk["rows"] == rows
    return out, hits


def build_compact_mfn(tpl_bytes: bytes, chars: list[str], ttf: Path, size: int) -> bytes:
    pil_f = ImageFont.truetype(str(ttf), size)
    fb_f = ImageFont.truetype(str(MSYHBD if ttf != MSYHBD else SIMSUN), size if ttf != MSYHBD else 12)
    built, _ = font_codec.rebuild_with_charset(
        tpl_bytes, chars, pil_f, tex_w=512, pad=1, center_to_caps=True, replace_ascii=False, fallback_font=fb_f
    )
    rep = font_codec.parse_fntm_full(built)
    assert rep["tex_w"] <= 512 and rep["tex_h"] <= 512
    return built


def save_asset(base_dir: Path, rel_usrdir: str, data: bytes):
    dst = base_dir / "USRDIR" / Path(rel_usrdir)
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(data)


# ---------------------------------------------------------------------------
# 1. Underground Rivals (ULUS10007)
# ---------------------------------------------------------------------------

def build_underground_rivals():
    slug = "underground_rivals"
    iso_path = ROOT / "Need for Speed - Underground Rivals (USA).iso"
    _, fmap = ext.read_iso_index(iso_path)
    adir = WORK_ASSETS / slug
    if adir.exists():
        shutil.rmtree(adir)

    exact_map = {
        "PRESS START BUTTON": "极品飞车：地下狂飙 汉化字库测试 · 请按 START 键",
        "LOADING": "正在读取中...",
        "LOADING EVENT": "正在读取赛事...",
        "MAIN MENU": "主菜单 · 地下狂飙汉化测试",
        "QUICK PLAY BATTLE": "快速比赛对决",
        "OPTIONS": "选项设置",
        "CONTINUE": "继续游戏",
        "CIRCUIT": "环道赛",
        "DRIFT": "漂移赛",
        "DRAG": "直线加速赛",
        "NEW PROFILE": "新建档案",
        "LOAD PROFILE": "读取档案",
    }
    trc_substr = [
        ("CONTINUE WITHOUT", "不保存继续游戏（汉化字库测试）"),
        ("NO MEMORY STICK", "未检测到记忆棒（地下狂飙汉化测试）"),
        ("DO YOU WISH TO", "是否继续？（地下狂飙汉化测试）"),
        ("SAVING", "正在保存数据..."),
        ("LOADING", "正在读取数据..."),
    ]
    boot_cs = common_charset.get_starter_charset(350)

    with iso_path.open("rb") as f:
        for rel in ("locale/english.loc", "locale/trc/be2fe/english.loc", "locale/trc/fe2be/english.loc"):
            raw = ext.read_iso_file(f, fmap, f"psp_game/usrdir/{rel}")
            patched, hits = patch_ea_loc_bytes(raw, exact_map, trc_substr if "trc" in rel else None)
            save_asset(adir, rel, patched)
            print(f"  [{slug}] {rel}: patched {hits} strings")

        rf_repl = {
            fn: (FONTS_DIR / slug / fn).read_bytes()
            for fn in ("FSBlack14.mfn", "FSBlack18.mfn", "Transmission18.mfn", "FranklinGothicDemi11.mfn")
        }
        for rel in ("frontend/fe2be/fonts/realfonts.viv", "frontend/be2fe/fonts/realfonts.viv"):
            raw = ext.read_iso_file(f, fmap, f"psp_game/usrdir/{rel}")
            rebuilt, info = repack_ea_container(raw, rf_repl)
            save_asset(adir, rel, rebuilt)
            print(f"  [{slug}] {rel}: {info['orig']:,} -> {info['built']:,} B (align={info['new_align']})")

        # Keep loadingbootup.viv compact (~100 KB total uncompressed)
        lb_raw = ext.read_iso_file(f, fmap, "psp_game/usrdir/hud/loadingbootup.viv")
        lb_dec, _ = ext.unwrap_ea(lb_raw)
        lb_mem = ext.parse_big_mem(lb_dec)
        lb_repl = {
            "FSBlack14.mfn": build_compact_mfn(ext.unwrap_ea(lb_mem["FSBlack14.mfn"])[0], boot_cs, SIMSUN, 12),
            "FSBlack18.mfn": build_compact_mfn(ext.unwrap_ea(lb_mem["FSBlack18.mfn"])[0], boot_cs, MSYHBD, 13),
        }
        lb_rebuilt, info = repack_ea_container(lb_raw, lb_repl)
        save_asset(adir, "hud/loadingbootup.viv", lb_rebuilt)
        print(f"  [{slug}] hud/loadingbootup.viv: {info['orig']:,} -> {info['built']:,} B (align={info['new_align']})")

        # HUD fonts
        hud_raw = ext.read_iso_file(f, fmap, "psp_game/usrdir/hud/hudenglish.viv")
        hud_repl = {
            "FSBlack24DS.mfn": (FONTS_DIR / slug / "FSBlack24DS.mfn").read_bytes(),
            "FSBlack30DS.mfn": (FONTS_DIR / slug / "FSBlack30DS.mfn").read_bytes(),
        }
        hud_rebuilt, info = repack_ea_container(hud_raw, hud_repl)
        save_asset(adir, "hud/hudenglish.viv", hud_rebuilt)
        print(f"  [{slug}] hud/hudenglish.viv: {info['orig']:,} -> {info['built']:,} B (align={info['new_align']})")

        all_rewritten = list(exact_map.values()) + [r for _, r in trc_substr]
        verify_font_coverage(f"{slug}/frontend", all_rewritten, rf_repl, kind="fntm")
        verify_font_coverage(f"{slug}/bootup", all_rewritten, lb_repl, kind="fntm")
        verify_font_coverage(f"{slug}/hud", all_rewritten, hud_repl, kind="fntm")

    out_iso = SMOKE_ISOS / f"{slug}_smoke.iso"
    build_psp_iso.patch_psp_iso(iso_path, adir, out_iso, label=f"{slug} smoke")
    return out_iso


# ---------------------------------------------------------------------------
# 2. ProStreet (ULAS42129)
# ---------------------------------------------------------------------------

def build_prostreet():
    slug = "prostreet"
    iso_path = ROOT / "Need for Speed - ProStreet (Asia).iso"
    _, fmap = ext.read_iso_index(iso_path)
    adir = WORK_ASSETS / slug
    if adir.exists():
        shutil.rmtree(adir)

    exact_map = {
        "PRESS START BUTTON": "极品飞车：街头狂飙 汉化字库测试 · 请按 START 键",
        "AUTOLOADING": "自动读取中...",
        "LOADING": "正在读取中...",
        "CONTINUE": "继续游戏",
        "OPTIONS": "选项设置",
        "RACE OPTIONS": "比赛选项",
        "CAREER STATS": "生涯统计",
        "START A NEW CAREER?": "极品飞车：街头狂飙 · 开始新的生涯？",
        "YOU MUST CREATE A PROFILE IN ORDER TO SAVE.": "极品飞车：街头狂飙 · 请先新建档案以保存进度。",
        "CONTINUE WITHOUT LOADING": "不读取直接继续（街头狂飙汉化测试）",
    }
    trc_substr = [
        ("CONTINUE WITHOUT", "不保存直接继续（街头狂飙汉化测试）"),
        ("MEMORY STICK", "记忆棒检测中（街头狂飙汉化字库测试）"),
        ("AUTOSAVE", "自动存档提示（街头狂飙汉化字库测试）"),
        ("LOADING", "正在读取数据..."),
        ("SAVING", "正在保存数据..."),
    ]
    boot_cs = common_charset.get_starter_charset(350)

    # Smart 1:1 FontTable.txt consolidation (keeps realfonts.viv light for PSP-1000 32MB!)
    prostreet_ft = (
        "// flash font name, flash point size, realfont name, realfont point size, x offset, y offset, x scale, y scale, button x offset, button y offset, filter method\r\n"
        "Nfs4_selection_13,\t13,\tNfs4_selection_13,\t13,\t4.0, 5.0,\t1.0, 1.0,\t0.0, 0.0,\t0\r\n"
        "Nfs4_sxb_13,\t\t13,\tNfs4_selection_13,\t13,\t4.0, 5.0,\t1.0, 1.0,\t0.0, 0.0,\t0\r\n"
        "Nfs4_sxb_ds_13,\t\t13,\tNfs4_selection_13,\t13,\t3.0, 2.0,\t1.0, 1.0,\t0.0, 0.0,\t0\r\n"
        "Nfs4_help_12,\t\t12,\tNfs4_body_11,\t\t11,\t1.0, 4.0,\t1.0, 1.0,\t0.0, 0.0,\t0\r\n"
        "Nfs4_body_11,\t\t11,\tNfs4_body_11,\t\t11,\t1.0, 4.0,\t1.0, 1.0,\t0.0, 0.0,\t0\r\n"
        "Nfs4_oblique_11,\t11,\tNfs4_body_11,\t\t11,\t1.0, 4.0,\t1.0, 1.0,\t0.0, 0.0,\t0\r\n"
        "Nfs4_info_9,\t\t9,\tNfs4_body_11,\t\t11,\t1.0, 4.0,\t1.0, 1.0,\t0.0, 0.0,\t0\r\n"
        "Nfs4_title_15,\t\t15,\tNfs4_title_15,\t\t15,\t4.0, 4.0,\t1.0, 1.0,\t0.0, 0.0,\t0\r\n"
        "Nfs_0_9_26,\t\t26,\tNfs_0_9_26,\t\t26,\t2.0, 8.0,\t1.0, 1.0,\t0.0, 0.0,\t0\r\n"
        "online_body,\t\t11,\tNfs4_body_11,\t\t11,\t3.0, 4.0,\t1.0, 1.0,\t0.0, 0.0,\t0\r\n"
        "online_bodyDark,\t11,\tNfs4_body_11,\t\t11,\t3.0, 4.0,\t1.0, 1.0,\t0.0, 0.0,\t0\r\n"
        "online_headerHeavy,\t14,\tNfs4_selection_13,\t13,\t2.0, 5.0,\t1.0, 1.0,\t0.0, 0.0,\t0\r\n"
    ).encode("ascii")

    with iso_path.open("rb") as f:
        main_loc, h1 = patch_ea_loc_bytes(ext.read_iso_file(f, fmap, "psp_game/usrdir/locale/eng_us.loc"), exact_map)
        trc_be, h2 = patch_ea_loc_bytes(ext.read_iso_file(f, fmap, "psp_game/usrdir/locale/trc/be2fe/eng_us.loc"), exact_map, trc_substr)
        trc_fe, h3 = patch_ea_loc_bytes(ext.read_iso_file(f, fmap, "psp_game/usrdir/locale/trc/fe2be/eng_us.loc"), exact_map, trc_substr)
        save_asset(adir, "locale/eng_us.loc", main_loc)
        save_asset(adir, "locale/trc/be2fe/eng_us.loc", trc_be)
        save_asset(adir, "locale/trc/fe2be/eng_us.loc", trc_fe)
        print(f"  [{slug}] LOC hits: main={h1}, trc_be2fe={h2}, trc_fe2be={h3}")

        # Rebuild realfonts.viv with primary built Chinese fonts + consolidated FontTable.txt
        rf_raw = ext.read_iso_file(f, fmap, "psp_game/usrdir/frontend/fonts/realfonts.viv")
        rf_repl = {
            "FontTable.txt": prostreet_ft,
            "Nfs4_body_11.mfn": (FONTS_DIR / slug / "Nfs4_body_11.mfn").read_bytes(),
            "Nfs4_selection_13.mfn": (FONTS_DIR / slug / "Nfs4_selection_13.mfn").read_bytes(),
            "Nfs4_title_15.mfn": (FONTS_DIR / slug / "Nfs4_title_15.mfn").read_bytes(),
            "HD13.mfn": (FONTS_DIR / slug / "HD13.mfn").read_bytes(),
            "BD11.mfn": (FONTS_DIR / slug / "BD11.mfn").read_bytes(),
        }
        rf_rebuilt, info = repack_ea_container(rf_raw, rf_repl)
        save_asset(adir, "frontend/fonts/realfonts.viv", rf_rebuilt)
        print(f"  [{slug}] realfonts.viv: {info['orig']:,} -> {info['built']:,} B")

        # Keep hud/fontbootup.viv compact (~180 KB total uncompressed)
        fb_raw = ext.read_iso_file(f, fmap, "psp_game/usrdir/hud/fontbootup.viv")
        fb_dec, _ = ext.unwrap_ea(fb_raw)
        fb_mem = ext.parse_big_mem(fb_dec)
        fb_repl = {
            "Nfs4_body_11.mfn": build_compact_mfn(ext.unwrap_ea(fb_mem["Nfs4_body_11.mfn"])[0], boot_cs, SIMSUN, 12),
            "Nfs4_selection_13.mfn": build_compact_mfn(ext.unwrap_ea(fb_mem["Nfs4_selection_13.mfn"])[0], boot_cs, MSYHBD, 13),
            "Nfs4_title_15.mfn": build_compact_mfn(ext.unwrap_ea(fb_mem["Nfs4_title_15.mfn"])[0], boot_cs, MSYHBD, 14),
            "HD13.mfn": build_compact_mfn(ext.unwrap_ea(fb_mem["HD13.mfn"])[0], boot_cs, MSYHBD, 13),
        }
        fb_rebuilt, info = repack_ea_container(fb_raw, fb_repl)
        save_asset(adir, "hud/fontbootup.viv", fb_rebuilt)
        print(f"  [{slug}] hud/fontbootup.viv: {info['orig']:,} -> {info['built']:,} B")

        # Sync bundle/bootbundle.viv & bundle/be_to_febundle.viv!
        bb_raw = ext.read_iso_file(f, fmap, "psp_game/usrdir/bundle/bootbundle.viv")
        bb_rebuilt, info = repack_ea_container(bb_raw, {
            r"locale\ENG_US.loc": main_loc,
            r"locale\trc\be2fe\ENG_US.loc": trc_be,
            r"frontend\fonts\realfonts.viv": rf_rebuilt,
            r"hud\fontbootup.viv": fb_rebuilt,
        })
        save_asset(adir, "bundle/bootbundle.viv", bb_rebuilt)
        print(f"  [{slug}] bundle/bootbundle.viv: {info['orig']:,} -> {info['built']:,} B replaced={info['replaced']}")

        b2f_raw = ext.read_iso_file(f, fmap, "psp_game/usrdir/bundle/be_to_febundle.viv")
        b2f_rebuilt, info = repack_ea_container(b2f_raw, {
            r"locale\trc\be2fe\ENG_US.loc": trc_be,
            r"frontend\fonts\realfonts.viv": rf_rebuilt,
        })
        save_asset(adir, "bundle/be_to_febundle.viv", b2f_rebuilt)
        print(f"  [{slug}] bundle/be_to_febundle.viv: {info['orig']:,} -> {info['built']:,} B replaced={info['replaced']}")

        all_rewritten = list(exact_map.values()) + [r for _, r in trc_substr]
        verify_font_coverage(f"{slug}/frontend", all_rewritten, {k: v for k, v in rf_repl.items() if k.endswith(".mfn")}, kind="fntm")
        verify_font_coverage(f"{slug}/bootup", all_rewritten, fb_repl, kind="fntm")

    out_iso = SMOKE_ISOS / f"{slug}_smoke.iso"
    build_psp_iso.patch_psp_iso(iso_path, adir, out_iso, label=f"{slug} smoke")
    return out_iso


# ---------------------------------------------------------------------------
# 3. Undercover (ULUS10376)
# ---------------------------------------------------------------------------

def build_undercover():
    slug = "undercover"
    iso_path = ROOT / "Need for Speed - Undercover (Asia) (En,Fr).iso"
    _, fmap = ext.read_iso_index(iso_path)
    adir = WORK_ASSETS / slug
    if adir.exists():
        shutil.rmtree(adir)

    exact_map = {
        "SELECT LANGUAGE": "极品飞车：无间风云 汉化测试 · 选择语言",
        "ENGLISH": "简体中文（无间风云汉化测试）",
        "FRANÇAIS": "法语（汉化字库测试）",
        "PRESS START BUTTON": "极品飞车：无间风云 汉化字库测试 · 请按 START 键",
        "AUTOLOADING": "自动读取中...",
        "LOADING": "正在读取中...",
        "CONTINUE": "继续游戏",
        "OPTIONS": "选项设置",
        "START A NEW CAREER?": "极品飞车：无间风云 · 开始新的生涯？",
    }
    trc_substr = [
        ("CONTINUE WITHOUT", "不保存直接继续（无间风云汉化测试）"),
        ("MEMORY STICK", "记忆棒检测中（无间风云汉化字库测试）"),
        ("AUTOSAVE", "自动存档提示（无间风云汉化字库测试）"),
        ("LOADING", "正在读取数据..."),
        ("SAVING", "正在保存数据..."),
    ]
    boot_cs = common_charset.get_starter_charset(300)

    # Smart 1:1 FontTable.txt consolidation across the 13 MyriadPro-* sizes -> 3 primary fonts!
    undercover_ft = (
        "//flash font name, flash point size, realfont name, realfont point size, x offset, y offset, x scale, y scale, button x offset, button y offset, filter method\r\n"
        "PX8,\t\t\t8,\tKroeger8,\t\t8,\t1.0, 4.0,\t1.0, 1.0,\t0.0, 0.0,\t0\r\n"
        "HD14,\t\t\t14,\tMyriadPro-Bold15,\t15,\t1.0, 1.0,\t1.0, 1.0,\t0.0, 0.0,\t0\r\n"
        "HD13,\t\t\t13,\tMyriadPro-Bold15,\t15,\t1.0, 2.0,\t1.0, 1.0,\t0.0, 0.0,\t0\r\n"
        "BD12,\t\t\t12,\tMyriadPro-Regular12,\t12,\t1.0, 5.0,\t1.0, 1.0,\t0.0, 0.0,\t0\r\n"
        "BD11,\t\t\t11,\tMyriadPro-Regular12,\t12,\t1.0, 5.0,\t1.0, 1.0,\t0.0, 0.0,\t0\r\n"
        "online_body,\t\t11,\tMyriadPro-Regular12,\t12,\t3.0, 4.0,\t1.0, 1.0,\t0.0, 0.0,\t0\r\n"
        "online_bodyDark,\t11,\tMyriadPro-Regular12,\t12,\t3.0, 4.0,\t1.0, 1.0,\t0.0, 0.0,\t0\r\n"
        "online_headerHeavy,\t14,\tMyriadPro-Bold15,\t15,\t2.0, 5.0,\t1.0, 1.0,\t0.0, 0.0,\t0\r\n"
        "Myriad Pro,\t\t11,\tMyriadPro-Regular12,\t12,\t1.0, 1.0,\t1.0, 1.0,\t0.0, 0.0,\t0\r\n"
        "Myriad Pro,\t\t12,\tMyriadPro-Regular12,\t12,\t1.0, 1.0,\t1.0, 1.0,\t0.0, 0.0,\t0\r\n"
        "Myriad Pro,\t\t13,\tMyriadPro-Regular12,\t12,\t1.0, 1.0,\t1.0, 1.0,\t0.0, 0.0,\t0\r\n"
        "Myriad Pro,\t\t14,\tMyriadPro-Bold15,\t15,\t1.0, 1.0,\t1.0, 1.0,\t0.0, 0.0,\t0\r\n"
        "Myriad Pro,\t\t15,\tMyriadPro-Bold15,\t15,\t1.0, 1.0,\t1.0, 1.0,\t0.0, 0.0,\t0\r\n"
        "Myriad Pro,\t\t20,\tMyriadPro-Regular20,\t20,\t1.0, 1.0,\t1.0, 1.0,\t0.0, 0.0,\t0\r\n"
        "Myriad Pro,\t\t16,\tMyriadPro-Bold15,\t15,\t1.0, 1.0,\t1.0, 1.0,\t0.0, 0.0,\t0\r\n"
        "Myriad Pro,\t\t18,\tMyriadPro-Regular20,\t20,\t1.0, 1.0,\t1.0, 1.0,\t0.0, 0.0,\t0\r\n"
        "MyriadPro-Cond,\t\t13,\tMyriadPro-Regular12,\t12,\t1.0, 1.0,\t1.0, 1.0,\t0.0, 0.0,\t0\r\n"
        "MyriadPro-Cond,\t\t13,\tMyriadPro-Regular12,\t12,\t1.0, 1.0,\t1.0, 1.0,\t0.0, 0.0,\t0\r\n"
        "Myriad Pro,\t\t24,\tMyriadPro-Regular20,\t20,\t1.0, 1.0,\t1.0, 1.0,\t0.0, 0.0,\t0\r\n"
        "Myriad Pro Bold,\t15,\tMyriadPro-Bold15,\t15,\t1.0, 1.0,\t1.0, 1.0,\t0.0, 0.0,\t0\r\n"
    ).encode("ascii")

    with iso_path.open("rb") as f:
        main_loc, h1 = patch_ea_loc_bytes(ext.read_iso_file(f, fmap, "psp_game/usrdir/locale/english.loc"), exact_map)
        trc_loc, h2 = patch_ea_loc_bytes(ext.read_iso_file(f, fmap, "psp_game/usrdir/locale/trc/eng_us.loc"), exact_map, trc_substr)
        trc_fe, h3 = patch_ea_loc_bytes(ext.read_iso_file(f, fmap, "psp_game/usrdir/locale/trc/fe2be/eng_us.loc"), exact_map, trc_substr)
        save_asset(adir, "locale/english.loc", main_loc)
        save_asset(adir, "locale/trc/eng_us.loc", trc_loc)
        save_asset(adir, "locale/trc/fe2be/eng_us.loc", trc_fe)
        print(f"  [{slug}] LOC hits: main={h1}, trc={h2}, trc_fe2be={h3}")

        rf_raw = ext.read_iso_file(f, fmap, "psp_game/usrdir/frontend/fonts/realfonts.viv")
        rf_repl = {
            "FontTable.txt": undercover_ft,
            "MyriadPro-Regular12.mfn": (FONTS_DIR / slug / "MyriadPro-Regular12.mfn").read_bytes(),
            "MyriadPro-Bold15.mfn": (FONTS_DIR / slug / "MyriadPro-Bold15.mfn").read_bytes(),
            "MyriadPro-Regular20.mfn": (FONTS_DIR / slug / "MyriadPro-Regular20.mfn").read_bytes(),
        }
        rf_rebuilt, info = repack_ea_container(rf_raw, rf_repl)
        save_asset(adir, "frontend/fonts/realfonts.viv", rf_rebuilt)
        print(f"  [{slug}] realfonts.viv: {info['orig']:,} -> {info['built']:,} B")

        # Keep hud/fontbootup.viv compact!
        fb_raw = ext.read_iso_file(f, fmap, "psp_game/usrdir/hud/fontbootup.viv")
        fb_dec, _ = ext.unwrap_ea(fb_raw)
        fb_mem = ext.parse_big_mem(fb_dec)
        fb_repl = {
            "MyriadPro-Regular12.mfn": build_compact_mfn(ext.unwrap_ea(fb_mem["MyriadPro-Regular12.mfn"])[0], boot_cs, SIMSUN, 12),
            "MyriadPro-Regular14.mfn": build_compact_mfn(ext.unwrap_ea(fb_mem["MyriadPro-Regular14.mfn"])[0], boot_cs, MSYHBD, 13),
            "MyriadPro-Bold15.mfn": build_compact_mfn(ext.unwrap_ea(fb_mem["MyriadPro-Bold15.mfn"])[0], boot_cs, MSYHBD, 14),
            "MyriadPro-Regular20.mfn": build_compact_mfn(ext.unwrap_ea(fb_mem["MyriadPro-Regular20.mfn"])[0], boot_cs, MSYHBD, 15),
        }
        fb_rebuilt, info = repack_ea_container(fb_raw, fb_repl)
        save_asset(adir, "hud/fontbootup.viv", fb_rebuilt)
        print(f"  [{slug}] hud/fontbootup.viv: {info['orig']:,} -> {info['built']:,} B")

        # Sync bundle/bootbundle.viv & bundle/be_to_febundle.viv!
        bb_raw = ext.read_iso_file(f, fmap, "psp_game/usrdir/bundle/bootbundle.viv")
        bb_rebuilt, info = repack_ea_container(bb_raw, {
            r"locale\english.loc": main_loc,
            r"locale\trc\eng_us.loc": trc_loc,
            r"frontend\fonts\realfonts.viv": rf_rebuilt,
            r"hud\fontbootup.viv": fb_rebuilt,
        })
        save_asset(adir, "bundle/bootbundle.viv", bb_rebuilt)
        print(f"  [{slug}] bundle/bootbundle.viv: {info['orig']:,} -> {info['built']:,} B replaced={info['replaced']}")

        b2f_raw = ext.read_iso_file(f, fmap, "psp_game/usrdir/bundle/be_to_febundle.viv")
        b2f_rebuilt, info = repack_ea_container(b2f_raw, {
            r"locale\trc\eng_us.loc": trc_loc,
            r"frontend\fonts\realfonts.viv": rf_rebuilt,
        })
        save_asset(adir, "bundle/be_to_febundle.viv", b2f_rebuilt)
        print(f"  [{slug}] bundle/be_to_febundle.viv: {info['orig']:,} -> {info['built']:,} B replaced={info['replaced']}")

        all_rewritten = list(exact_map.values()) + [r for _, r in trc_substr]
        verify_font_coverage(f"{slug}/frontend", all_rewritten, {k: v for k, v in rf_repl.items() if k.endswith(".mfn")}, kind="fntm")
        verify_font_coverage(f"{slug}/bootup", all_rewritten, fb_repl, kind="fntm")

    out_iso = SMOKE_ISOS / f"{slug}_smoke.iso"
    build_psp_iso.patch_psp_iso(iso_path, adir, out_iso, label=f"{slug} smoke")
    return out_iso


# ---------------------------------------------------------------------------
# 4. Shift (ULUS10462) — In-place Data.fxp update using the 7.33 MB zero gap!
# ---------------------------------------------------------------------------

def build_shift(*, translated=None, font=None, output=None, intro=None):
    slug = "shift"
    iso_path = ROOT / "Need for Speed - Shift (Asia) (En,Fr,Es).iso"
    _, fmap = ext.read_iso_index(iso_path)
    _, fxp0_lba, fxp0_sz = fmap["psp_game/usrdir/data.fxp"]
    _, fxp1_lba, fxp1_sz = fmap["psp_game/usrdir/data1.fxp"]
    gap_end_lba = fxp1_lba
    max_fxp0_bytes = (gap_end_lba - fxp0_lba) * ext.SECTOR

    exact_map = {
        "ENGLISH": "简体中文（变速汉化测试）",
        "LANGUAGE": "选择语言 · 极品飞车变速",
        "LOADING": "正在读取中...",
        "PRESS START BUTTON": "极品飞车：变速 汉化字库测试 · 请按 START 键",
        "PRESS X BUTTON": "请按 X 键继续（变速汉化测试）",
        "PRESS TO START": "请按开始键（极品飞车：变速 汉化测试）",
        "START GAME": "开始游戏",
        "WORLD TOUR": "世界巡回赛",
        "SINGLE RACE": "单人快速赛",
        "OPTIONS": "选项设置",
        "DRIVER PROFILE": "车手档案",
        "PROFILE": "档案",
        "PROFILE:": "档案：",
        "LOAD PROFILE": "读取档案",
        "CREATE PROFILE": "新建档案",
        "NEED FOR SPEED™ SHIFT NEEDS A PROFILE TO STORE YOUR PROGRESSION. WOULD YOU LIKE TO CREATE OR LOAD A PROFILE?": "极品飞车：变速 汉化字库测试 · 请读取或新建车手档案，保存游戏进度。",
        "CONTINUE WITHOUT SAVING": "不保存直接继续（变速汉化测试）",
        "DO YOU WISH TO SAVE YOUR PROFILE NOW?": "极品飞车：变速 汉化测试 · 是否立即保存车手档案？",
        "ARE YOU SURE YOU WANT TO CONTINUE WITHOUT THE AUTOSAVE FEATURE?": "确定关闭自动存档并继续？（变速汉化字库测试）",
    }

    with iso_path.open("rb") as f:
        idx = shift_codec.parse_fxp_index(f, fxp0_lba * ext.SECTOR)
        us_raw = shift_codec.read_fxp_member(f, fxp0_lba * ext.SECTOR, fxp1_lba * ext.SECTOR, idx["by_lower"]["language/strings/mainus.bin"])
        uk_raw = shift_codec.read_fxp_member(f, fxp0_lba * ext.SECTOR, fxp1_lba * ext.SECTOR, idx["by_lower"]["language/strings/mainuk.bin"])
        boot_raw = shift_codec.read_fxp_member(f, fxp0_lba * ext.SECTOR, fxp1_lba * ext.SECTOR, idx["by_lower"]["cache/boot.cache"])

    def patch_shift_bin(raw: bytes, tag: str) -> tuple[bytes, int]:
        p = shift_codec.parse_shift_strings(raw)
        texts = [r["text"] for r in p["records"]]
        hits = 0
        for i, s in enumerate(texts):
            if translated is not None:
                assert len(translated) == len(texts)
                texts[i] = translated[i] or s
                hits += texts[i] != s
                continue
            su = s.strip().upper()
            if su in exact_map:
                texts[i] = exact_map[su]
                hits += 1
            elif "AUTOSAVE" in su and len(s) < 90:
                texts[i] = f"极品飞车：变速 汉化测试（{tag}）· 自动存档提示"
                hits += 1
            elif "MEMORY STICK" in su and len(s) < 120:
                texts[i] = f"极品飞车：变速 汉化测试（{tag}）· 请勿拔出记忆棒"
                hits += 1
        out = shift_codec.build_shift_strings(p, texts)
        chk = shift_codec.parse_shift_strings(out)
        assert [r["text"] for r in chk["records"]] == texts
        return out, hits

    us_patched, h_us = patch_shift_bin(us_raw, "US")
    uk_patched, h_uk = patch_shift_bin(uk_raw, "UK")
    print(f"  [{slug}] mainUS hits={h_us}, mainUK hits={h_uk}")

    # Use Shift's native shared 512x512 CJK font (Frontend/JapanFont.arena, 1,100+ glyphs)
    # via 12 non-relocated MIPS instructions in decrypted EBOOT.BIN (same pattern as official JP build:
    # loads ONE 512x512 font for all 3 slots, zero memory bloat vs 3 separate 512x512 fonts!).
    jp_font = font or (FONTS_DIR / slug / "JapanFont.arena").read_bytes()
    shift_rewritten = list(exact_map.values()) + [
        "极品飞车：变速 汉化测试（US）· 自动存档提示",
        "极品飞车：变速 汉化测试（UK）· 自动存档提示",
        "极品飞车：变速 汉化测试（US）· 请勿拔出记忆棒",
        "极品飞车：变速 汉化测试（UK）· 请勿拔出记忆棒",
    ]
    verify_font_coverage(f"{slug}/JapanFont", translated or shift_rewritten, {"JapanFont.arena": jp_font}, kind="neko")

    # Patch decrypted Shift ELF (11 non-relocated MIPS instructions):
    # 1. Expand "Fonts" memory partition @0x1be3b4 from 0x28000 (160 KB) -> 0x38000 (224 KB)
    # 2-11. Force Shift's native shared 512x512 CJK font (Frontend/JapanFont.arena) across
    #       all 3 stages (StartLoad, IsLoaded, Finalize+Assign+PostSetup) in both FontSelect_1 & FontSelect_2.
    elf_path = ROOT / "work" / "eboots" / "shift_boot.bin"
    elf = bytearray(elf_path.read_bytes())
    assert hashlib.sha256(elf).hexdigest() == "f54ad0d3bb7a667129795d0d226be9aada17f05baa2cb52c2798199fec9ea699"
    eboot_patches = [
        # (file_offset, expected_word, patched_word, description)
        (0x1BE428, 0x3C070003, 0x3C070004, "VA 0x1be3b4: Fonts partition 160KB (0x28000) -> 224KB (0x38000)"),
        # FontSelect_1 (initial boot)
        (0x244BB8, 0x14960024, 0x00000000, "VA 0x244b44: FS1 Stage1 StartLoad -> always JapanFont.arena"),
        (0x244CA4, 0x14A40006, 0x00000000, "VA 0x244c30: FS1 Stage2 IsLoaded -> skip slots 2&3"),
        (0x244D10, 0x14930005, 0x00000000, "VA 0x244c9c: FS1 Stage3 Finalize -> skip slots 2&3"),
        (0x244D5C, 0x10930010, 0x10000010, "VA 0x244ce8: FS1 Stage3 Assign -> share JapanFont across 0x24/0x28/0x2c"),
        (0x244E0C, 0x1093001D, 0x1000001D, "VA 0x244d98: FS1 Stage4 PostSetup -> skip Latin-only triple scale"),
        # FontSelect_2 (language switch / reload)
        (0x245054, 0x2A44000C, 0x1000000B, "VA 0x244fe0: FS2 Stage1 StartLoad -> b 0x245010 (JapanFont.arena)"),
        (0x245058, 0x10800006, 0x00000000, "VA 0x244fe4: FS2 Stage1 delay slot -> nop"),
        (0x2451F8, 0x14850006, 0x00000000, "VA 0x245184: FS2 Stage2 IsLoaded -> skip slots 2&3"),
        (0x245280, 0x14920005, 0x00000000, "VA 0x24520c: FS2 Stage3 Finalize -> skip slots 2&3"),
        (0x2452DC, 0x14920007, 0x00000000, "VA 0x245268: FS2 Stage3 Assign -> share JapanFont across 0x24/0x28/0x2c"),
        (0x2453B0, 0x12720023, 0x10000023, "VA 0x24533c: FS2 Stage4 PostSetup -> skip Latin-only triple scale"),
    ]
    for foff, exp_w, new_w, desc in eboot_patches:
        got_w = struct.unpack_from("<I", elf, foff)[0]
        assert got_w == exp_w, f"Shift EBOOT mismatch @0x{foff:x} ({desc}): got 0x{got_w:08x}, expected 0x{exp_w:08x}"
        struct.pack_into("<I", elf, foff, new_w)
    patched_eboot = bytes(elf)

    # Strip MainUK.bin + old 3 fonts from Boot.cache so Boot.cache stays well under ~1.6 MB heap!
    boot_p = shift_codec.parse_boot_cache(boot_raw)
    boot_rebuilt = shift_codec.repack_boot_cache(
        boot_p,
        {},
        drop_names={
            "Frontend/FrontendFont.arena",
            "Frontend/FrontendFontSmall.arena",
            "Frontend/TradeFont.arena",
            "Language/Strings/MainUK.bin",
        },
    )
    print(f"  [{slug}] Cache/Boot.cache: {len(boot_raw):,} -> {len(boot_rebuilt):,} B (stripped 4 replaced entries)")

    replacements = {
        "Frontend/JapanFont.arena": jp_font,
        "Language/strings/mainUS.bin": us_patched,
        "Language/strings/mainUK.bin": uk_patched,
        "Cache/Boot.cache": boot_rebuilt,
    }
    patched_fxp0 = (output.with_suffix(".fxp") if output else WORK_ASSETS / slug / "Data.fxp")
    fxp_info = shift_codec.patch_fxp0_file(iso_path, fxp0_lba, fxp0_sz, fxp1_sz, replacements, patched_fxp0)
    if intro is not None:
        # Replace the movie inside its original allocation, keeping all sector indices.
        entry = idx['by_lower']['ovid/intro.pmf']
        assert entry['vol']==0 and len(intro)<=entry['size'] and intro.startswith(b'PSMF0014')
        assert int.from_bytes(intro[12:16],'big')+2048 == len(intro)
        with patched_fxp0.open('r+b') as dst:
            dst.seek(entry['sector']*2048)
            assert dst.read(8)==b'PSMF0014'
            dst.seek(entry['sector']*2048)
            dst.write(intro)
            dst.write(bytes(entry['size']-len(intro)))
            dst.seek(0xa4+16*entry['index']+4)
            dst.write(struct.pack('<I',len(intro)))
        replacements['ovid/intro.pmf'] = intro
    new_fxp0_sz = fxp_info["new_fxp0_size"]
    assert new_fxp0_sz <= max_fxp0_bytes, f"Data.fxp grew past free gap: {new_fxp0_sz:,} > {max_fxp0_bytes:,}"
    print(f"  [{slug}] Data.fxp: {fxp0_sz:,} -> {new_fxp0_sz:,} B (+{new_fxp0_sz - fxp0_sz:,} B, fits inside {max_fxp0_bytes - fxp0_sz:,} B zero gap!)")

    # Copy Shift ISO and write patched Data.fxp IN-PLACE at LBA 58560 + patched decrypted EBOOT.BIN at LBA 32 (smaller than encrypted EBOOT, ZERO ISO growth!)
    out_iso = output or SMOKE_ISOS / f"{slug}_smoke.iso"
    tmp_iso = out_iso.with_suffix(".iso.building")
    if tmp_iso.exists():
        tmp_iso.unlink()
    print(f"  Copying Shift base ISO ({iso_path.stat().st_size:,} B) -> {tmp_iso.name} ...")
    shutil.copyfile(iso_path, tmp_iso)

    with tmp_iso.open("r+b") as stream:
        descs, files_map = build_psp_iso.collect_iso_files(stream)
        # 1. Write patched Data.fxp in-place at LBA 58560
        recs = files_map["psp_game/usrdir/data.fxp"]
        assert recs[0]["lba"] == fxp0_lba
        stream.seek(fxp0_lba * ext.SECTOR)
        with patched_fxp0.open("rb") as pf:
            while chunk := pf.read(4 * 1024 * 1024):
                stream.write(chunk)
        fields = (
            struct.pack("<I", fxp0_lba) + struct.pack(">I", fxp0_lba)
            + struct.pack("<I", new_fxp0_sz) + struct.pack(">I", new_fxp0_sz)
        )
        for rec in recs:
            stream.seek(rec["rec_fields_off"])
            stream.write(fields)
        # 2. Write patched decrypted EBOOT.BIN in-place at original EBOOT LBA (decrypted is 339 B smaller!)
        eb_recs = files_map["psp_game/sysdir/eboot.bin"]
        eb_lba, eb_orig_sz = eb_recs[0]["lba"], eb_recs[0]["size"]
        assert len(patched_eboot) <= eb_orig_sz
        stream.seek(eb_lba * ext.SECTOR)
        stream.write(patched_eboot + bytes(eb_orig_sz - len(patched_eboot)))
        eb_fields = (
            struct.pack("<I", eb_lba) + struct.pack(">I", eb_lba)
            + struct.pack("<I", len(patched_eboot)) + struct.pack(">I", len(patched_eboot))
        )
        for rec in eb_recs:
            stream.seek(rec["rec_fields_off"])
            stream.write(eb_fields)
        stream.flush()

    # Independent readback verify!
    with tmp_iso.open("rb") as vf:
        _, fm2 = build_psp_iso.collect_iso_files(vf)
        r0 = fm2["psp_game/usrdir/data.fxp"][0]
        assert r0["lba"] == fxp0_lba and r0["size"] == new_fxp0_sz
        re0 = fm2["psp_game/sysdir/eboot.bin"][0]
        vf.seek(re0["lba"] * ext.SECTOR)
        assert vf.read(re0["size"]) == patched_eboot
        vidx = shift_codec.parse_fxp_index(vf, fxp0_lba * ext.SECTOR)
        for k, blob in replacements.items():
            ve = vidx["by_lower"][k.lower()]
            got = shift_codec.read_fxp_member(vf, fxp0_lba * ext.SECTOR, fxp1_lba * ext.SECTOR, ve)
            assert got == blob, f"Shift ISO readback mismatch on {k}"

    if out_iso.exists():
        out_iso.unlink()
    tmp_iso.rename(out_iso)
    # Remove large temporary Data.fxp copy to save disk space
    patched_fxp0.unlink()
    print(f"  [OK] Built & verified {out_iso} ({out_iso.stat().st_size:,} B, ZERO ISO growth!)")
    return out_iso


def main():
    targets = sys.argv[1:] or ["underground_rivals", "prostreet", "undercover", "shift"]
    builders = {
        "underground_rivals": build_underground_rivals,
        "prostreet": build_prostreet,
        "undercover": build_undercover,
        "shift": build_shift,
    }
    for t in targets:
        print(f"\n==================== {t} ====================")
        builders[t]()


if __name__ == "__main__":
    main()
