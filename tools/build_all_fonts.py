#!/usr/bin/env python3
"""Build and roundtrip-verify Chinese font packs for all 4 Need for Speed PSP games.
Outputs built binary fonts, atlas PNGs, rendered Chinese sample strips, and a full audit JSON
under E:\\汉化工程\\ea-psp-localization-kit\\deliver\\fonts\\.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(r"E:\汉化工程\ea-psp-localization-kit")
TOOLS = ROOT / "tools"
sys.path.insert(0, str(TOOLS))

import common_charset
import extract_all_texts as ext
import font_codec
import shift_codec

SIMSUN = Path(r"C:\Windows\Fonts\simsun.ttc")
MSYHBD = Path(r"C:\Windows\Fonts\msyhbd.ttc")

OUT_DIR = ROOT / "deliver" / "fonts"
OUT_DIR.mkdir(parents=True, exist_ok=True)

SAMPLE_LINES = [
    "极品飞车：地下狂飙 / 街头狂飙 / 无间风云 / 变速",
    "请按 START 键继续游戏！快速比赛、生涯模式、选项设置。",
    "改装商店：现金 22,000，性能提升 100%，中文标点底对齐测试。",
]


def load_font(path: Path, size: int):
    return ImageFont.truetype(str(path), size)


def render_fntm_preview(fntm_bytes: bytes, lines: list[str], out_atlas: Path, out_sample: Path):
    pf = font_codec.parse_fntm_full(fntm_bytes)
    pal = np.array(pf["pal"], dtype=np.uint8)
    rgba = pal[pf["atlas"]]
    Image.fromarray(rgba, "RGBA").save(out_atlas)

    by_ch = {r["ch"]: r for r in pf["recs"]}
    lh = max(16, pf["line_h"] + 4)
    w_img = 680
    h_img = 20 + lh * len(lines)
    canvas = Image.new("RGBA", (w_img, h_img), (20, 24, 34, 255))
    for li, line in enumerate(lines):
        cx = 12
        cy = 10 + li * lh
        for ch in line:
            r = by_ch.get(ord(ch))
            if not r:
                cx += 8
                continue
            gw, gh = r["w"], r["h"]
            if gw > 0 and gh > 0:
                tile = Image.fromarray(rgba[r["y"] : r["y"] + gh, r["x"] : r["x"] + gw], "RGBA")
                canvas.alpha_composite(tile, (max(0, cx + r["xoff"]), max(0, cy + r["yoff"])))
            cx += max(1, r["adv"])
    canvas.save(out_sample)


def render_neko_preview(neko_bytes: bytes, lines: list[str], out_atlas: Path, out_sample: Path):
    nf = shift_codec.parse_neko_font(neko_bytes)
    pal = np.array(nf["clut"], dtype=np.uint8)
    rgba = pal[nf["atlas"]]
    Image.fromarray(rgba, "RGBA").save(out_atlas)

    cmap = {cp: gi for cp, gi in nf["cmap"]}
    glyphs = nf["glyphs"]
    lh = max(22, int(round(nf["line_h"])) + 6)
    w_img = 680
    h_img = 24 + lh * len(lines)
    canvas = Image.new("RGBA", (w_img, h_img), (20, 24, 34, 255))
    for li, line in enumerate(lines):
        cx = 12.0
        baseline = 12.0 + li * lh + nf["cap_yb"] + 4.0
        for ch in line:
            gi = cmap.get(ord(ch))
            if gi is None:
                cx += 8.0
                continue
            g = glyphs[gi]
            gw, gh = int(round(g["w"])), int(round(g["h"]))
            if gw > 0 and gh > 0:
                x0 = int(round(g["x"] + g["xb"]))
                y0 = int(round(g["y"] - g["yb"]))
                tile = Image.fromarray(rgba[y0 : y0 + gh, x0 : x0 + gw], "RGBA")
                dx = int(round(cx + g["xb"]))
                dy = int(round(baseline - g["yb"]))
                canvas.alpha_composite(tile, (max(0, dx), max(0, dy)))
            cx += max(1.0, g["adv"])
    canvas.save(out_sample)


def extract_ea_font_template(iso_path: Path, fmap: dict, container_path: str | None, member_name: str) -> bytes:
    with iso_path.open("rb") as f:
        if container_path is None:
            raw = ext.read_iso_file(f, fmap, member_name.lower())
            dec, _ = ext.unwrap_ea(raw)
            return dec
        raw_c = ext.read_iso_file(f, fmap, container_path.lower())
        dec_c, _ = ext.unwrap_ea(raw_c)
        members = ext.parse_big_mem(dec_c)
        key = next(k for k in members if k.lower() == member_name.lower())
        dec, _ = ext.unwrap_ea(members[key])
        return dec


def build_ea_game_fonts(slug: str, iso_name: str, specs: list[dict], full_cs: list[str]) -> list[dict]:
    iso_path = ROOT / iso_name
    _, fmap = ext.read_iso_index(iso_path)
    gdir = OUT_DIR / slug
    pdir = gdir / "previews"
    pdir.mkdir(parents=True, exist_ok=True)
    report = []

    for sp in specs:
        name = sp["name"]
        tpl_bytes = extract_ea_font_template(iso_path, fmap, sp["container"], name)
        cs = full_cs[: sp["max_chars"]]
        pil_f = load_font(sp["ttf"], sp["size"])
        fb_f = load_font(MSYHBD, sp["size"]) if sp["ttf"] != MSYHBD else load_font(SIMSUN, 12)
        built, stats = font_codec.rebuild_with_charset(
            tpl_bytes,
            cs,
            pil_f,
            tex_w=512,
            pad=1,
            center_to_caps=sp.get("center_to_caps", True),
            replace_ascii=False,
            fallback_font=fb_f,
            line_h_override=sp.get("line_h_override"),
        )
        # Hard PSP GU hardware texture ceiling check!
        rep = font_codec.parse_fntm_full(built)
        assert rep["tex_w"] <= 512 and rep["tex_h"] <= 512, f"{slug}/{name} exceeded 512x512: {rep['tex_w']}x{rep['tex_h']}"
        # Verify all sample Chinese chars exist and have non-zero ink
        by_ch = {r["ch"]: r for r in rep["recs"]}
        for ch in "极品飞车汉化测试，。":
            r = by_ch.get(ord(ch))
            assert r is not None and r["w"] > 0 and r["h"] > 0, f"{slug}/{name} missing glyph {ch!r}"

        out_mfn = gdir / name
        out_mfn.write_bytes(built)
        render_fntm_preview(
            built,
            SAMPLE_LINES,
            pdir / f"{Path(name).stem}_atlas.png",
            pdir / f"{Path(name).stem}_sample.png",
        )
        orig_count = stats.get("orig_count") or font_codec.parse_fntm_full(tpl_bytes)["count"]
        entry = {
            "game": slug,
            "font": name,
            "source_container": sp["container"] or "LOOSE",
            "ttf": f"{sp['ttf'].name}@{sp['size']}px",
            "orig_size": len(tpl_bytes),
            "new_size": len(built),
            "orig_glyphs": orig_count,
            "new_glyphs": rep["count"],
            "added_chars": stats.get("added", rep["count"] - orig_count),
            "cjk_ideographs": sum(1 for r in rep["recs"] if 0x4E00 <= r["ch"] <= 0x9FFF),
            "tex": f"{rep['tex_w']}x{rep['tex_h']}",
            "sub0": hex(rep["sub0"]),
            "mode": stats.get("mode"),
            "line_h": rep["line_h"],
            "roundtrip_ok": True,
            "out_path": str(out_mfn),
        }
        report.append(entry)
        print(f"  OK {slug:<18} {name:<26} {entry['tex']:<9} glyphs={entry['new_glyphs']:4d} sz={entry['new_size']:7,d}B mode={entry['mode']}")
    return report


def build_shift_fonts(full_cs: list[str]) -> list[dict]:
    slug = "shift"
    iso_path = ROOT / "Need for Speed - Shift (Asia) (En,Fr,Es).iso"
    _, fmap = ext.read_iso_index(iso_path)
    _, fxp0_lba, _ = fmap["psp_game/usrdir/data.fxp"]
    _, fxp1_lba, _ = fmap["psp_game/usrdir/data1.fxp"]
    gdir = OUT_DIR / slug
    pdir = gdir / "previews"
    pdir.mkdir(parents=True, exist_ok=True)

    specs = [
        {"member": "Frontend/FrontendFont.arena", "ttf": MSYHBD, "size": 14, "max_chars": 750, "tfmt": 2},
        {"member": "Frontend/FrontendFontSmall.arena", "ttf": SIMSUN, "size": 12, "max_chars": 1000, "tfmt": 2},
        {"member": "Frontend/TradeFont.arena", "ttf": MSYHBD, "size": 13, "max_chars": 850, "tfmt": 2},
        {"member": "Frontend/JapanFont.arena", "ttf": MSYHBD, "size": 13, "max_chars": 950, "tfmt": 2, "drop_orig_cjk": True},
        {"member": "Frontend/SystemFont.arena", "ttf": MSYHBD, "size": 13, "max_chars": 800, "tfmt": 2},
    ]

    report = []
    with iso_path.open("rb") as f:
        idx = shift_codec.parse_fxp_index(f, fxp0_lba * ext.SECTOR)
        for sp in specs:
            member = sp["member"]
            e = idx["by_lower"][member.lower()]
            tpl_bytes = shift_codec.read_fxp_member(f, fxp0_lba * ext.SECTOR, fxp1_lba * ext.SECTOR, e)
            cs = full_cs[: sp["max_chars"]]
            pil_f = load_font(sp["ttf"], sp["size"])
            fb_f = load_font(MSYHBD, sp["size"]) if sp["ttf"] != MSYHBD else load_font(SIMSUN, 12)
            built, stats = shift_codec.rebuild_neko_font_with_charset(
                tpl_bytes, cs, pil_f, fallback_font=fb_f,
                tex_w=512, tex_h=512, pad=2, target_tfmt=sp["tfmt"],
                drop_orig_cjk=sp.get("drop_orig_cjk", False),
            )
            rep = shift_codec.parse_neko_font(built)
            assert rep["tex_w"] <= 512 and rep["tex_h"] <= 512
            cmap = {cp: gi for cp, gi in rep["cmap"]}
            for ch in "极品飞车汉化测试，。":
                gi = cmap.get(ord(ch))
                assert gi is not None and rep["glyphs"][gi]["w"] > 0

            fname = Path(member).name
            out_arena = gdir / fname
            out_arena.write_bytes(built)
            render_neko_preview(
                built,
                SAMPLE_LINES,
                pdir / f"{Path(fname).stem}_atlas.png",
                pdir / f"{Path(fname).stem}_sample.png",
            )
            entry = {
                "game": slug,
                "font": fname,
                "source_container": f"Data.fxp::{member}",
                "ttf": f"{sp['ttf'].name}@{sp['size']}px",
                "orig_size": stats["orig_size"],
                "new_size": stats["new_size"],
                "orig_glyphs": stats["orig_glyphs"],
                "new_glyphs": stats["new_glyphs"],
                "cmap_count": len(rep["cmap"]),
                "cjk_ideographs": sum(1 for cp, _ in rep["cmap"] if 0x4E00 <= cp <= 0x9FFF),
                "added_chars": stats["added_chars"],
                "tex": stats["new_tex"],
                "used_h": stats["used_h"],
                "tfmt": stats["tfmt"],
                "roundtrip_ok": True,
                "out_path": str(out_arena),
            }
            report.append(entry)
            print(f"  OK {slug:<18} {fname:<26} {entry['tex']:<9} (used_h={entry['used_h']:3d}) glyphs={entry['new_glyphs']:4d} sz={entry['new_size']:7,d}B")
    return report


def main():
    full_cs = common_charset.get_starter_charset(1200)
    print(f"Starter Chinese charset loaded: {len(full_cs)} chars")
    all_reports = []

    print("\n=== 1. Underground Rivals (ULUS10007) ===")
    all_reports += build_ea_game_fonts(
        "underground_rivals",
        "Need for Speed - Underground Rivals (USA).iso",
        [
            {"name": "FSBlack14.mfn", "container": "PSP_GAME/USRDIR/frontend/fe2be/fonts/realfonts.viv", "ttf": SIMSUN, "size": 12, "max_chars": 1200},
            {"name": "FSBlack18.mfn", "container": "PSP_GAME/USRDIR/frontend/fe2be/fonts/realfonts.viv", "ttf": MSYHBD, "size": 14, "max_chars": 850},
            {"name": "Transmission18.mfn", "container": "PSP_GAME/USRDIR/frontend/fe2be/fonts/realfonts.viv", "ttf": MSYHBD, "size": 14, "max_chars": 850},
            {"name": "FranklinGothicDemi11.mfn", "container": "PSP_GAME/USRDIR/frontend/fe2be/fonts/realfonts.viv", "ttf": SIMSUN, "size": 12, "max_chars": 1200},
            {"name": "FSBlack24DS.mfn", "container": "PSP_GAME/USRDIR/hud/hudenglish.viv", "ttf": MSYHBD, "size": 16, "max_chars": 550},
            {"name": "FSBlack30DS.mfn", "container": "PSP_GAME/USRDIR/hud/hudenglish.viv", "ttf": MSYHBD, "size": 18, "max_chars": 420},
        ],
        full_cs,
    )

    print("\n=== 2. ProStreet (ULAS42129) ===")
    all_reports += build_ea_game_fonts(
        "prostreet",
        "Need for Speed - ProStreet (Asia).iso",
        [
            {"name": "Nfs4_body_11.mfn", "container": "PSP_GAME/USRDIR/frontend/fonts/realfonts.viv", "ttf": SIMSUN, "size": 12, "max_chars": 1200},
            {"name": "Nfs4_help_12.mfn", "container": "PSP_GAME/USRDIR/frontend/fonts/realfonts.viv", "ttf": SIMSUN, "size": 12, "max_chars": 1200},
            {"name": "Nfs4_info_9.mfn", "container": "PSP_GAME/USRDIR/frontend/fonts/realfonts.viv", "ttf": SIMSUN, "size": 12, "max_chars": 1200},
            {"name": "Nfs4_oblique_11.mfn", "container": "PSP_GAME/USRDIR/frontend/fonts/realfonts.viv", "ttf": SIMSUN, "size": 12, "max_chars": 1200},
            {"name": "BD11.mfn", "container": "PSP_GAME/USRDIR/frontend/fonts/realfonts.viv", "ttf": SIMSUN, "size": 12, "max_chars": 1200},
            {"name": "HD13.mfn", "container": "PSP_GAME/USRDIR/frontend/fonts/realfonts.viv", "ttf": MSYHBD, "size": 13, "max_chars": 950},
            {"name": "Nfs4_selection_13.mfn", "container": "PSP_GAME/USRDIR/frontend/fonts/realfonts.viv", "ttf": MSYHBD, "size": 13, "max_chars": 950},
            {"name": "Nfs4_sxb_13.mfn", "container": "PSP_GAME/USRDIR/frontend/fonts/realfonts.viv", "ttf": MSYHBD, "size": 13, "max_chars": 950},
            {"name": "Nfs4_sxb_ds_13.mfn", "container": "PSP_GAME/USRDIR/frontend/fonts/realfonts.viv", "ttf": MSYHBD, "size": 13, "max_chars": 650},
            {"name": "Nfs4_title_15.mfn", "container": "PSP_GAME/USRDIR/frontend/fonts/realfonts.viv", "ttf": MSYHBD, "size": 14, "max_chars": 850},
            {"name": "Nfs4_messaging_21.mfn", "container": "PSP_GAME/USRDIR/hud/copy1/hudeng_us.viv", "ttf": MSYHBD, "size": 16, "max_chars": 650},
            {"name": "online_body.mfn", "container": "PSP_GAME/USRDIR/frontend/fonts/realfonts.viv", "ttf": SIMSUN, "size": 12, "max_chars": 900},
            {"name": "online_bodyDark.mfn", "container": "PSP_GAME/USRDIR/frontend/fonts/realfonts.viv", "ttf": SIMSUN, "size": 12, "max_chars": 900},
            {"name": "online_headerHeavy.mfn", "container": "PSP_GAME/USRDIR/frontend/fonts/realfonts.viv", "ttf": MSYHBD, "size": 13, "max_chars": 900},
        ],
        full_cs,
    )

    print("\n=== 3. Undercover (ULUS10376) ===")
    all_reports += build_ea_game_fonts(
        "undercover",
        "Need for Speed - Undercover (Asia) (En,Fr).iso",
        [
            {"name": "MyriadPro-Regular11.mfn", "container": "PSP_GAME/USRDIR/frontend/fonts/realfonts.viv", "ttf": SIMSUN, "size": 12, "max_chars": 1200},
            {"name": "MyriadPro-Regular12.mfn", "container": "PSP_GAME/USRDIR/frontend/fonts/realfonts.viv", "ttf": SIMSUN, "size": 12, "max_chars": 1200},
            {"name": "MyriadPro-Regular13.mfn", "container": "PSP_GAME/USRDIR/frontend/fonts/realfonts.viv", "ttf": SIMSUN, "size": 12, "max_chars": 1200},
            {"name": "MyriadPro-Cond10.mfn", "container": "PSP_GAME/USRDIR/frontend/fonts/realfonts.viv", "ttf": SIMSUN, "size": 12, "max_chars": 1200},
            {"name": "MyriadPro-Cond.mfn", "container": "PSP_GAME/USRDIR/frontend/fonts/realfonts.viv", "ttf": SIMSUN, "size": 12, "max_chars": 1200},
            {"name": "MyriadPro-Cond13.mfn", "container": "PSP_GAME/USRDIR/frontend/fonts/realfonts.viv", "ttf": SIMSUN, "size": 12, "max_chars": 1200},
            {"name": "MyriadPro-Regular14.mfn", "container": "PSP_GAME/USRDIR/frontend/fonts/realfonts.viv", "ttf": MSYHBD, "size": 13, "max_chars": 900},
            {"name": "MyriadPro-Regular15.mfn", "container": "PSP_GAME/USRDIR/frontend/fonts/realfonts.viv", "ttf": MSYHBD, "size": 14, "max_chars": 850},
            {"name": "MyriadPro-Bold15.mfn", "container": "PSP_GAME/USRDIR/frontend/fonts/realfonts.viv", "ttf": MSYHBD, "size": 14, "max_chars": 850},
            {"name": "MyriadPro-It16.mfn", "container": "PSP_GAME/USRDIR/frontend/fonts/realfonts.viv", "ttf": MSYHBD, "size": 14, "max_chars": 850},
            {"name": "MyriadPro-BoldIt18.mfn", "container": "PSP_GAME/USRDIR/frontend/fonts/realfonts.viv", "ttf": MSYHBD, "size": 15, "max_chars": 750},
            {"name": "MyriadPro-Regular20.mfn", "container": "PSP_GAME/USRDIR/frontend/fonts/realfonts.viv", "ttf": MSYHBD, "size": 16, "max_chars": 650},
            {"name": "MyriadPro-BoldIt24.mfn", "container": "PSP_GAME/USRDIR/frontend/fonts/realfonts.viv", "ttf": MSYHBD, "size": 17, "max_chars": 550},
            {"name": "online_body.mfn", "container": "PSP_GAME/USRDIR/frontend/fonts/realfonts.viv", "ttf": SIMSUN, "size": 12, "max_chars": 850},
            {"name": "online_bodyDark.mfn", "container": "PSP_GAME/USRDIR/frontend/fonts/realfonts.viv", "ttf": SIMSUN, "size": 12, "max_chars": 850},
            {"name": "online_headerHeavy.mfn", "container": "PSP_GAME/USRDIR/frontend/fonts/realfonts.viv", "ttf": MSYHBD, "size": 13, "max_chars": 850},
        ],
        full_cs,
    )

    print("\n=== 4. Shift (ULUS10462) ===")
    all_reports += build_shift_fonts(full_cs)

    rep_path = OUT_DIR / "font_build_report.json"
    rep_path.write_text(json.dumps(all_reports, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nDONE! Built & roundtrip-verified {len(all_reports)} Chinese fonts -> {rep_path}")


if __name__ == "__main__":
    main()
