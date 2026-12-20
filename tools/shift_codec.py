#!/usr/bin/env python3
"""Codec for Need for Speed: Shift (PSP, Bright Light Fusion engine):
- FX1? split archive (Data.fxp + Data1.fxp)
- Cache/Boot.cache (4096-byte aligned preload archive)
- Language/strings/main*.bin (UTF-16LE + signed-i32-sorted hash table)
- Frontend/*.arena (Neko cBitmapFont, PSP 16x8 swizzled 4bpp/8bpp + RGBA CLUT)
"""
from __future__ import annotations

import hashlib
import math
import statistics
import struct
from pathlib import Path
from typing import BinaryIO

import numpy as np
from PIL import Image, ImageDraw

SECTOR = 2048
BOOT_CACHE_ALIGN = 4096

CN_BOTTOM_PUNCT = set("，。、：；！？")


# ---------------------------------------------------------------------------
# 1. Language/strings/main*.bin
# ---------------------------------------------------------------------------

def parse_shift_strings(data: bytes) -> dict:
    h0, h1, count, tbl_off = struct.unpack_from("<IIII", data, 0)
    assert tbl_off == 16, f"Unexpected tbl_off={tbl_off}"
    offs = struct.unpack_from(f"<{count}I", data, tbl_off)
    records = []
    for i in range(count):
        o = offs[i]
        nxt = offs[i + 1] if i + 1 < count else len(data)
        shash = struct.unpack_from("<I", data, o)[0]
        raw = data[o + 4 : nxt]
        nul = None
        for j in range(0, len(raw) - 1, 2):
            if raw[j] == 0 and raw[j + 1] == 0:
                nul = j
                break
        assert nul is not None, f"Missing UTF-16LE NUL at index {i}"
        text = raw[:nul].decode("utf-16-le")
        records.append({"index": i, "hash": f"{shash:08X}", "hash_u32": shash, "text": text})
    trailing_pad = (len(data) % 4) == 0
    return {
        "h0": h0,
        "h1": h1,
        "count": count,
        "tbl_off": tbl_off,
        "trailing_pad_4": trailing_pad,
        "records": records,
    }


def build_shift_strings(parsed: dict, new_texts: list[str] | None = None) -> bytes:
    recs = parsed["records"]
    count = len(recs)
    if new_texts is not None:
        assert len(new_texts) == count, f"Expected {count} texts, got {len(new_texts)}"
    tbl_off = 16
    pool_start = tbl_off + count * 4
    offsets = []
    pool = bytearray()
    for i, r in enumerate(recs):
        offsets.append(pool_start + len(pool))
        txt = recs[i]["text"] if new_texts is None else new_texts[i]
        pool += struct.pack("<I", r["hash_u32"])
        pool += txt.encode("utf-16-le") + b"\x00\x00"
        if i + 1 < count:
            while (pool_start + len(pool)) % 4 != 0:
                pool += b"\x00"
        elif parsed.get("trailing_pad_4", False):
            while (pool_start + len(pool)) % 4 != 0:
                pool += b"\x00"
    out = bytearray()
    out += struct.pack("<IIII", parsed["h0"], parsed["h1"], count, tbl_off)
    out += struct.pack(f"<{count}I", *offsets)
    out += pool
    return bytes(out)


# ---------------------------------------------------------------------------
# 2. Cache/Boot.cache (4096-byte aligned preload bundle)
# ---------------------------------------------------------------------------

def parse_boot_cache(data: bytes) -> dict:
    ver, count = struct.unpack_from("<II", data, 0)
    cur = ((8 + count * 260) + BOOT_CACHE_ALIGN - 1) // BOOT_CACHE_ALIGN * BOOT_CACHE_ALIGN
    members = []
    for i in range(count):
        off = 8 + i * 260
        raw_name = data[off : off + 256]
        name = raw_name.split(b"\x00", 1)[0].decode("ascii")
        size = struct.unpack_from("<I", data, off + 256)[0]
        payload = data[cur : cur + size]
        members.append({"index": i, "name": name, "raw_name": raw_name, "size": size, "offset": cur, "data": payload})
        cur = ((cur + size) + BOOT_CACHE_ALIGN - 1) // BOOT_CACHE_ALIGN * BOOT_CACHE_ALIGN
    assert cur == len(data), f"Boot.cache size mismatch: expected {cur}, got {len(data)}"
    return {"version": ver, "count": count, "members": members}


def repack_boot_cache(parsed: dict, replacements: dict[str, bytes], drop_names: set[str] | None = None) -> bytes:
    repl_lower = {k.lower().replace("\\", "/"): v for k, v in replacements.items()}
    drop_lower = {k.lower().replace("\\", "/") for k in (drop_names or set())}
    members = [m for m in parsed["members"] if m["name"].lower().replace("\\", "/") not in drop_lower]
    count = len(members)
    header = bytearray(struct.pack("<II", parsed["version"], count))
    payloads = []
    for m in members:
        key = m["name"].lower().replace("\\", "/")
        blob = repl_lower.get(key, m["data"])
        header += m["raw_name"]
        header += struct.pack("<I", len(blob))
        payloads.append(blob)
    pad = (-len(header)) % BOOT_CACHE_ALIGN
    out = bytearray(header) + bytes(pad)
    for blob in payloads:
        out += blob
        rem = (-len(out)) % BOOT_CACHE_ALIGN
        if rem:
            out += bytes(rem)
    return bytes(out)


# ---------------------------------------------------------------------------
# 3. FX1? Split Archive (Data.fxp + Data1.fxp)
# ---------------------------------------------------------------------------

def parse_fxp_index(f: BinaryIO, fxp0_byte_off: int) -> dict:
    f.seek(fxp0_byte_off)
    hdr = f.read(0xA4)
    magic, ver, u8, count, total_sz, u14, tbl_sz, str_sz, vols = struct.unpack_from("<4sIIIIIIII", hdr, 0)
    assert magic == b"FX1?", f"Unexpected FXP magic: {magic!r}"
    assert tbl_sz == count * 16
    raw_tbl = f.read(tbl_sz)
    raw_str = f.read(str_sz)
    entries = []
    for i in range(count):
        name_off, size, sector, vol_flags = struct.unpack_from("<IIII", raw_tbl, i * 16)
        end = raw_str.index(b"\x00", name_off)
        name = raw_str[name_off:end].decode("ascii", "replace")
        entries.append({
            "index": i,
            "name": name,
            "name_off": name_off,
            "size": size,
            "sector": sector,
            "vol": vol_flags & 0xFFFF,
            "flags": vol_flags >> 16,
            "vol_flags": vol_flags,
        })
    return {
        "header": hdr,
        "version": ver,
        "count": count,
        "total_size": total_sz,
        "tbl_size": tbl_sz,
        "str_size": str_sz,
        "vols": vols,
        "entries": entries,
        "by_lower": {e["name"].lower(): e for e in entries},
    }


def read_fxp_member(f: BinaryIO, fxp0_byte_off: int, fxp1_byte_off: int, entry: dict) -> bytes:
    base = fxp0_byte_off if entry["vol"] == 0 else fxp1_byte_off
    f.seek(base + entry["sector"] * SECTOR)
    return f.read(entry["size"])


def patch_fxp0_file(
    iso_path: Path,
    fxp0_lba: int,
    fxp0_size: int,
    fxp1_size: int,
    replacements: dict[str, bytes],
    out_fxp0_path: Path,
) -> dict:
    """Create a patched Data.fxp by copying the original Data.fxp, appending replaced
    members at 2048-byte sector boundaries, and updating their directory table records.
    Data1.fxp remains 100% untouched."""
    repl_lower = {k.lower().replace("\\", "/"): v for k, v in replacements.items()}
    fxp0_byte_off = fxp0_lba * SECTOR
    with iso_path.open("rb") as src:
        idx = parse_fxp_index(src, fxp0_byte_off)
        missing = [k for k in repl_lower if k not in idx["by_lower"]]
        assert not missing, f"FXP replacement keys not found: {missing}"

        out_fxp0_path.parent.mkdir(parents=True, exist_ok=True)
        src.seek(fxp0_byte_off)
        with out_fxp0_path.open("w+b") as dst:
            rem = fxp0_size
            buf_sz = 4 * 1024 * 1024
            while rem > 0:
                chunk = src.read(min(rem, buf_sz))
                if not chunk:
                    raise EOFError("Truncated Data.fxp read")
                dst.write(chunk)
                rem -= len(chunk)

            assert dst.tell() == fxp0_size
            pad0 = (-fxp0_size) % SECTOR
            if pad0:
                dst.write(bytes(pad0))

            patched_records = {}
            for key, blob in repl_lower.items():
                e = idx["by_lower"][key]
                cur_pos = dst.tell()
                assert cur_pos % SECTOR == 0
                new_sector = cur_pos // SECTOR
                dst.write(blob)
                pad = (-len(blob)) % SECTOR
                if pad:
                    dst.write(bytes(pad))
                new_vol_flags = (e["flags"] << 16) | 0  # vol=0 (Data.fxp)
                patched_records[e["index"]] = (e["name_off"], len(blob), new_sector, new_vol_flags)

            new_fxp0_size = dst.tell()
            new_total_size = new_fxp0_size + fxp1_size
            # Patch total_size @0x10
            dst.seek(0x10)
            dst.write(struct.pack("<I", new_total_size))
            # Patch updated table entries
            for eidx, tup in patched_records.items():
                dst.seek(0xA4 + eidx * 16)
                dst.write(struct.pack("<IIII", *tup))
            dst.flush()

            # Readback verify every replaced entry
            verify_idx = parse_fxp_index(dst, 0)
            for key, blob in repl_lower.items():
                ve = verify_idx["by_lower"][key]
                assert ve["vol"] == 0 and ve["size"] == len(blob)
                dst.seek(ve["sector"] * SECTOR)
                got = dst.read(ve["size"])
                assert got == blob, f"FXP readback mismatch for {key}"

    return {
        "out_path": str(out_fxp0_path),
        "orig_fxp0_size": fxp0_size,
        "new_fxp0_size": new_fxp0_size,
        "new_total_size": new_total_size,
        "replaced": sorted(repl_lower.keys()),
    }


# ---------------------------------------------------------------------------
# 4. Frontend/*.arena (Neko cBitmapFont, PSP 16x8 swizzled 4bpp/8bpp)
# ---------------------------------------------------------------------------

def unswizzle_psp(data: bytes, row_bytes: int, h: int) -> bytes:
    assert row_bytes % 16 == 0 and h % 8 == 0
    out = bytearray(row_bytes * h)
    row_blocks = row_bytes // 16
    src = 0
    for by in range(h // 8):
        for bx in range(row_blocks):
            for y in range(8):
                dst = (by * 8 + y) * row_bytes + bx * 16
                out[dst : dst + 16] = data[src : src + 16]
                src += 16
    return bytes(out)


def swizzle_psp(data: bytes, row_bytes: int, h: int) -> bytes:
    assert row_bytes % 16 == 0 and h % 8 == 0
    out = bytearray(row_bytes * h)
    row_blocks = row_bytes // 16
    dst = 0
    for by in range(h // 8):
        for bx in range(row_blocks):
            for y in range(8):
                src = (by * 8 + y) * row_bytes + bx * 16
                out[dst : dst + 16] = data[src : src + 16]
                dst += 16
    return bytes(out)


def parse_neko_font(data: bytes) -> dict:
    assert data[:4] == b"Neko", f"Not Neko font: {data[:4]!r}"
    file_hdr = data[:0x10]
    base = 0x10
    name_raw = data[base : base + 0x40]
    name = name_raw.split(b"\x00", 1)[0].decode("ascii", "replace")
    tex_rel, line_h, inv_line_h, u4c = struct.unpack_from("<IffI", data, base + 0x40)
    n_glyphs, glyph_rel, n_cmap, n_kerns = struct.unpack_from("<IIII", data, base + 0x50)
    f60, f64, f68, cmap_rel = struct.unpack_from("<fffI", data, base + 0x60)
    (kern_rel,) = struct.unpack_from("<I", data, base + 0x70)
    assert glyph_rel == 0x74
    assert cmap_rel == glyph_rel + n_glyphs * 32
    assert kern_rel == cmap_rel + n_cmap * 4
    assert tex_rel == kern_rel + n_kerns * 8

    glyphs = []
    for i in range(n_glyphs):
        x, y, w, h, xb, yb, adv, has_kern = struct.unpack_from("<fffffffI", data, base + glyph_rel + i * 32)
        glyphs.append({
            "index": i, "x": x, "y": y, "w": w, "h": h,
            "xb": xb, "yb": yb, "adv": adv, "has_kern": has_kern,
        })
    cmap = [struct.unpack_from("<HH", data, base + cmap_rel + i * 4) for i in range(n_cmap)]
    kerns = [struct.unpack_from("<HHf", data, base + kern_rel + i * 8) for i in range(n_kerns)]

    toff = base + tex_rel
    tex_name_raw = data[toff : toff + 0x40]
    t0, t1, tw, th, tfmt, tu0c = struct.unpack_from("<HHHHII", data, toff + 0x40)
    assert tfmt in (2, 3), f"Unsupported Neko texture format {tfmt}"
    pix_rel = struct.unpack_from("<I", data, toff + 0x80)[0]
    clut_rel = struct.unpack_from("<I", data, toff + 0xA0)[0]
    pix_off = toff + pix_rel
    clut_off = toff + clut_rel
    n_pal = 16 if tfmt == 2 else 256
    row_bytes = tw // 2 if tfmt == 2 else tw
    pbytes = row_bytes * th
    assert clut_off == pix_off + pbytes
    assert clut_off + n_pal * 4 == len(data)

    raw_pix = data[pix_off : pix_off + pbytes]
    unsw = unswizzle_psp(raw_pix, row_bytes, th)
    if tfmt == 2:
        arr = np.frombuffer(unsw, dtype=np.uint8)
        atlas = np.empty(len(arr) * 2, dtype=np.uint8)
        atlas[0::2] = arr & 0x0F
        atlas[1::2] = arr >> 4
        atlas = atlas.reshape(th, tw)
    else:
        atlas = np.frombuffer(unsw, dtype=np.uint8).reshape(th, tw).copy()

    clut = [tuple(data[clut_off + i * 4 : clut_off + (i + 1) * 4]) for i in range(n_pal)]

    # Compute median uppercase height/yb for baseline alignment
    cmap_d = {cp: gi for cp, gi in cmap}
    caps_yb = [glyphs[cmap_d[c]]["yb"] for c in (65, 69, 72, 77, 84, 48, 56) if c in cmap_d and glyphs[cmap_d[c]]["h"] > 0]
    caps_h = [glyphs[cmap_d[c]]["h"] for c in (65, 69, 72, 77, 84, 48, 56) if c in cmap_d and glyphs[cmap_d[c]]["h"] > 0]
    cap_yb = float(statistics.median(caps_yb)) if caps_yb else round(line_h * 0.75)
    cap_h = float(statistics.median(caps_h)) if caps_h else round(line_h * 0.70)

    return {
        "file_hdr": file_hdr,
        "name_raw": name_raw,
        "name": name,
        "line_h": line_h,
        "inv_line_h": inv_line_h,
        "u4c": u4c,
        "f60": f60,
        "f64": f64,
        "f68": f68,
        "glyphs": glyphs,
        "cmap": cmap,
        "kerns": kerns,
        "tex_name_raw": tex_name_raw,
        "t0": t0,
        "t1": t1,
        "tex_w": tw,
        "tex_h": th,
        "tfmt": tfmt,
        "tu0c": tu0c,
        "atlas": atlas,
        "clut": clut,
        "cap_yb": cap_yb,
        "cap_h": cap_h,
    }


def serialize_neko_font(
    tpl: dict,
    glyphs: list[dict],
    cmap: list[tuple[int, int]],
    kerns: list[tuple[int, int, float]],
    atlas: np.ndarray,
    clut: list[tuple[int, int, int, int]],
    tfmt: int = 2,
    line_h_override: float | None = None,
) -> bytes:
    th, tw = atlas.shape
    assert tw <= 512 and th <= 512, f"PSP GU hard limit exceeded: {tw}x{th}"
    assert tw in (64, 128, 256, 512) and th in (64, 128, 256, 512), f"Neko texture must be power-of-2: {tw}x{th}"
    assert tfmt in (2, 3)

    # Neko cBitmapFont binary-searches cmap using SIGNED int16 (MIPS lh),
    # so codepoints >= 0x8000 (-32768..-1) MUST precede 0x0000..0x7FFF (0..32767)!
    cmap_sorted = sorted(cmap, key=lambda p: p[0] - 65536 if p[0] >= 32768 else p[0])
    n_glyphs = len(glyphs)
    n_cmap = len(cmap_sorted)
    n_kerns = len(kerns)
    kern_firsts = {k[0] for k in kerns}

    glyph_rel = 0x74
    cmap_rel = glyph_rel + n_glyphs * 32
    kern_rel = cmap_rel + n_cmap * 4
    tex_rel = kern_rel + n_kerns * 8

    lh = float(line_h_override) if line_h_override is not None else float(tpl["line_h"])
    inv_lh = 1.0 / lh if lh > 0 else tpl["inv_line_h"]

    out = bytearray()
    out += tpl["file_hdr"]
    out += tpl["name_raw"]
    out += struct.pack("<IffI", tex_rel, lh, inv_lh, tpl["u4c"])
    out += struct.pack("<IIII", n_glyphs, glyph_rel, n_cmap, n_kerns)
    out += struct.pack("<fffI", tpl["f60"], tpl["f64"], tpl["f68"], cmap_rel)
    out += struct.pack("<I", kern_rel)
    assert len(out) == 0x10 + glyph_rel

    for i, g in enumerate(glyphs):
        has_k = 1 if i in kern_firsts else 0
        out += struct.pack(
            "<fffffffI",
            float(g["x"]), float(g["y"]), float(g["w"]), float(g["h"]),
            float(g["xb"]), float(g["yb"]), float(g["adv"]), has_k,
        )
    assert len(out) == 0x10 + cmap_rel

    for cp, gi in cmap_sorted:
        out += struct.pack("<HH", cp, gi)
    assert len(out) == 0x10 + kern_rel

    for g1, g2, kv in kerns:
        out += struct.pack("<HHf", g1, g2, float(kv))
    assert len(out) == 0x10 + tex_rel

    # Neko texture object (starts with 64-byte name + 0x68/0x70 header padded to 16B file alignment)
    toff = len(out)
    # Header is 0x40 (name) + 0x64 (min fields up to clut_rel+4) = 0xA4; align pixel data to 16B from file start
    min_pix_off = toff + 0xA4
    pix_off = (min_pix_off + 15) // 16 * 16
    pix_rel = pix_off - toff

    if tfmt == 2:
        assert len(clut) == 16
        even = atlas[:, 0::2] & 0x0F
        odd = (atlas[:, 1::2] & 0x0F) << 4
        linear = (even | odd).astype(np.uint8).tobytes()
        row_bytes = tw // 2
    else:
        assert len(clut) == 256
        linear = atlas.astype(np.uint8).tobytes()
        row_bytes = tw

    swiz = swizzle_psp(linear, row_bytes, th)
    clut_rel = pix_rel + len(swiz)

    tex_hdr = bytearray(pix_rel)
    tex_hdr[0:0x40] = tpl["tex_name_raw"]
    struct.pack_into("<HHHHII", tex_hdr, 0x40, tpl["t0"], tpl["t1"], tw, th, tfmt, tpl["tu0c"])
    struct.pack_into("<I", tex_hdr, 0x70, tw)
    struct.pack_into("<I", tex_hdr, 0x80, pix_rel)
    struct.pack_into("<I", tex_hdr, 0xA0, clut_rel)

    out += tex_hdr
    assert len(out) == pix_off
    out += swiz
    for rgba in clut:
        out += bytes(rgba)
    return bytes(out)


def _render_char_alpha(ch: str, pil_font, fallback_font=None) -> tuple[np.ndarray, int, int, int]:
    """Render a single character to an alpha bitmap using Pillow, returning
    (tight_alpha, x_bearing, y_bearing_above_baseline, advance)."""
    font = pil_font
    # Check if glyph exists via getbbox; fallback if empty for visible char
    if ch.strip():
        bb = font.getbbox(ch, anchor="ls")
        if bb is None and fallback_font is not None:
            font = fallback_font
            bb = font.getbbox(ch, anchor="ls")
        if bb is None:
            return np.zeros((0, 0), dtype=np.uint8), 0, 0, int(round(font.getlength(ch)))
    else:
        return np.zeros((0, 0), dtype=np.uint8), 0, 0, max(1, int(round(font.getlength(ch))))

    pad = 8
    size_hint = getattr(font, "size", 16)
    cw = max(64, int(size_hint * 3) + pad * 2)
    ch_h = max(64, int(size_hint * 3) + pad * 2)
    bx, by = pad + size_hint, pad + int(size_hint * 1.5)
    img = Image.new("L", (cw, ch_h), 0)
    draw = ImageDraw.Draw(img)
    draw.text((bx, by), ch, fill=255, font=font, anchor="ls")
    arr = np.array(img, dtype=np.uint8)
    ys, xs = np.nonzero(arr > 0)
    if len(xs) == 0:
        if fallback_font is not None and font is not fallback_font:
            return _render_char_alpha(ch, fallback_font, None)
        return np.zeros((0, 0), dtype=np.uint8), 0, 0, max(1, int(round(font.getlength(ch))))
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    crop = arr[y0:y1, x0:x1]
    xb = x0 - bx
    yb = by - y0  # distance from baseline up to top of bitmap
    adv = max(crop.shape[1] + max(0, xb), int(round(font.getlength(ch))))
    return crop, xb, yb, adv


def rebuild_neko_font_with_charset(
    template_bytes: bytes,
    target_chars: list[str],
    pil_font,
    fallback_font=None,
    tex_w: int = 512,
    tex_h: int = 512,
    pad: int = 1,
    replace_ascii: bool = False,
    target_tfmt: int = 2,
    line_h_override: float | None = None,
    drop_orig_cjk: bool = False,
) -> tuple[bytes, dict]:
    """Rebuild a Neko .arena font preserving original glyphs/kerning and appending CJK chars.
    Always outputs 4bpp (tfmt=2) with monotonic 16-level white-alpha CLUT by default for minimal VRAM."""
    tpl = parse_neko_font(template_bytes)
    assert tex_w <= 512 and tex_h <= 512

    # Build clean monotonic 16-level white-alpha CLUT (matching JapanFont/FrontendFont style)
    if target_tfmt == 2:
        new_clut = [(255, 255, 255, int(round(i * 255 / 15))) for i in range(16)]
    else:
        new_clut = [(255, 255, 255, i) for i in range(256)]

    # Decode original alpha atlas (0..255)
    old_alpha_lut = np.array([c[3] for c in tpl["clut"]], dtype=np.uint8)
    old_alpha_atlas = old_alpha_lut[tpl["atlas"]]

    # Collect preserved original glyphs (remapping indices cleanly when drop_orig_cjk=True)
    orig_cmap_d = {cp: gi for cp, gi in tpl["cmap"]}
    keep_gis: set[int] = set()
    if drop_orig_cjk:
        for cp, gi in tpl["cmap"]:
            if cp < 0x3000:
                keep_gis.add(gi)
        keep_gis.add(0)  # always keep space / glyph 0
    else:
        keep_gis = set(range(len(tpl["glyphs"])))

    old_to_new_gi: dict[int, int] = {}
    glyph_tiles: list[tuple[dict, np.ndarray]] = []
    for old_gi, g in enumerate(tpl["glyphs"]):
        if old_gi not in keep_gis:
            continue
        new_gi = len(glyph_tiles)
        old_to_new_gi[old_gi] = new_gi
        w, h = int(round(g["w"])), int(round(g["h"]))
        if w > 0 and h > 0:
            # Neko stores atlas PEN ORIGIN in (g["x"], g["y"]), so ink box is [x+xb, y-yb]..[+w, +h].
            x0 = int(round(g["x"] + g["xb"]))
            y0 = int(round(g["y"] - g["yb"]))
            tile_a = np.zeros((h, w), dtype=np.uint8)
            sx0, sy0 = max(0, x0), max(0, y0)
            sx1, sy1 = min(tpl["tex_w"], x0 + w), min(tpl["tex_h"], y0 + h)
            if sx1 > sx0 and sy1 > sy0:
                tile_a[sy0 - y0 : sy1 - y0, sx0 - x0 : sx1 - x0] = old_alpha_atlas[sy0:sy1, sx0:sx1]
        else:
            tile_a = np.zeros((0, 0), dtype=np.uint8)
        g_copy = dict(g)
        g_copy["index"] = new_gi
        glyph_tiles.append((g_copy, tile_a))

    new_cmap_d = {cp: old_to_new_gi[gi] for cp, gi in orig_cmap_d.items() if gi in old_to_new_gi}
    new_kerns = [
        (old_to_new_gi[g1], old_to_new_gi[g2], kv)
        for g1, g2, kv in tpl["kerns"]
        if g1 in old_to_new_gi and g2 in old_to_new_gi
    ]

    # Measure sample Hanzi bottom relative to baseline for CN punctuation alignment
    hanzi_samples = []
    for hc in "国中多车赛":
        crop, xb, yb, adv = _render_char_alpha(hc, pil_font, fallback_font)
        if crop.size > 0:
            hanzi_samples.append((yb, crop.shape[0]))
    if hanzi_samples:
        # Compute a uniform baseline shift from Pillow Hanzi baseline to template cap baseline
        sample_h = statistics.median(h for _, h in hanzi_samples)
        sample_yb = statistics.median(y for y, _ in hanzi_samples)
        target_hanzi_yb = round(tpl["cap_yb"] + (sample_h - tpl["cap_h"]) * 0.5)
        cjk_yb_delta = target_hanzi_yb - sample_yb
        hanzi_bottom_from_base = target_hanzi_yb - sample_h  # usually -1 or 0
    else:
        cjk_yb_delta = 0.0
        hanzi_bottom_from_base = 0.0

    added = 0
    for ch in sorted(set(target_chars)):
        cp = ord(ch)
        if cp < 32 or cp > 0xFFFF:
            continue
        if cp in new_cmap_d and (not replace_ascii or cp >= 0x80):
            continue
        crop, xb, yb, adv = _render_char_alpha(ch, pil_font, fallback_font)
        h, w = crop.shape
        if ch in CN_BOTTOM_PUNCT and h > 0:
            # Align Chinese punctuation bottom flush with Hanzi bottom
            yb_adj = float(hanzi_bottom_from_base + h)
            xb_adj = max(0.0, float(xb))
            adv_adj = max(float(w + 2), float(adv))
        elif cp >= 0x2E80 and h > 0:
            # Uniform baseline shift preserves each glyph's natural optical vertical position
            yb_adj = float(yb + cjk_yb_delta)
            # Keep opening fullwidth marks flush-left; all other glyphs use g["x"] = cx - xb for exact sampling.
            xb_adj = 0.0 if ch in '《〈「『【（' else max(0.0, float(xb))
            adv_adj = float(w + 1) if ch in '《〈「『【（》〉」』】）' else max(float(w) + xb_adj + 1.0, float(adv))
        else:
            yb_adj = float(yb)
            xb_adj = float(xb)
            adv_adj = float(adv)

        gi = len(glyph_tiles)
        glyph_tiles.append((
            {"index": gi, "x": 1.0, "y": 1.0, "w": float(w), "h": float(h),
             "xb": xb_adj, "yb": yb_adj, "adv": adv_adj, "has_kern": 0},
            crop,
        ))
        new_cmap_d[cp] = gi
        added += 1

    # Shelf-pack all glyphs (height-sorted for dense packing while preserving glyph indices!)
    order = sorted(range(len(glyph_tiles)), key=lambda i: (-glyph_tiles[i][1].shape[0], -glyph_tiles[i][1].shape[1], i))
    atlas_alpha = np.zeros((tex_h, tex_w), dtype=np.uint8)
    cx, cy, row_h = pad, pad, 0
    for gi in order:
        g, tile = glyph_tiles[gi]
        h, w = tile.shape
        if w == 0 or h == 0:
            g["x"], g["y"], g["w"], g["h"] = 1.0, 1.0, 0.0, 0.0
            continue
        if cx + w + pad > tex_w:
            cx = pad
            cy += row_h + pad
            row_h = 0
        assert cy + h + pad <= tex_h, f"Neko atlas overflow ({tex_w}x{tex_h}) at glyph #{gi} ({len(glyph_tiles)} total)"
        atlas_alpha[cy : cy + h, cx : cx + w] = tile
        # Neko samples atlas at (g["x"] + g["xb"], g["y"] - g["yb"]), so store atlas pen origin!
        g["x"] = float(cx - g["xb"])
        g["y"] = float(cy + g["yb"])
        g["w"] = float(w)
        g["h"] = float(h)
        cx += w + pad
        if h > row_h:
            row_h = h
    used_h = cy + row_h + pad

    # Shrink texture height to smallest power-of-2 >= used_h (min 64, max 512)
    final_th = 64
    while final_th < used_h and final_th < tex_h:
        final_th *= 2
    assert final_th <= 512 and used_h <= final_th
    atlas_alpha = atlas_alpha[:final_th, :tex_w]

    if target_tfmt == 2:
        atlas_idx = np.clip(np.round(atlas_alpha.astype(np.float32) * 15.0 / 255.0), 0, 15).astype(np.uint8)
    else:
        atlas_idx = atlas_alpha.copy()

    out_glyphs = [g for g, _ in glyph_tiles]
    out_cmap = sorted(new_cmap_d.items())
    blob = serialize_neko_font(
        tpl, out_glyphs, out_cmap, new_kerns, atlas_idx, new_clut,
        tfmt=target_tfmt, line_h_override=line_h_override,
    )

    # Mandatory roundtrip verification (including exact Neko (x+xb, y-yb) sampling bounds!)
    rep = parse_neko_font(blob)
    assert len(rep["glyphs"]) == len(out_glyphs)
    assert len(rep["cmap"]) == len(out_cmap)
    assert rep["tex_w"] == tex_w and rep["tex_h"] == final_th
    assert np.array_equal(rep["atlas"], atlas_idx)
    for g in rep["glyphs"]:
        gw, gh = int(round(g["w"])), int(round(g["h"]))
        if gw > 0 and gh > 0:
            gx0 = int(round(g["x"] + g["xb"]))
            gy0 = int(round(g["y"] - g["yb"]))
            assert 0 <= gx0 and gx0 + gw <= tex_w and 0 <= gy0 and gy0 + gh <= final_th, (
                f"Neko glyph out of atlas bounds: idx={g['index']} ({gx0},{gy0},{gw},{gh})"
            )

    stats = {
        "name": tpl["name"],
        "orig_glyphs": len(tpl["glyphs"]),
        "new_glyphs": len(out_glyphs),
        "added_chars": added,
        "orig_tex": f"{tpl['tex_w']}x{tpl['tex_h']}",
        "new_tex": f"{tex_w}x{final_th}",
        "used_h": used_h,
        "orig_size": len(template_bytes),
        "new_size": len(blob),
        "tfmt": target_tfmt,
    }
    return blob, stats
