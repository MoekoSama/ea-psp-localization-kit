#!/usr/bin/env python3
"""Universal EA FntM (PSP) codec supporting 16B/12B glyph tables and 4bpp (0x5c) / 8bpp (0x5d) CLUTs."""
import statistics
import struct
import numpy as np
from PIL import Image, ImageDraw

PIXEL_HEADER = 16
TAR_HEADER = 32
CLUT_HEADER = 48


def _s8(b: int) -> int:
    return b - 256 if b >= 128 else b


def _u8_s(v: int) -> int:
    return max(-128, min(127, int(round(v)))) & 0xFF


def _decode_4bpp(data: bytes, tex_w: int, tex_h: int) -> np.ndarray:
    need = (tex_w // 2) * tex_h
    pix = np.frombuffer(data[:need], dtype=np.uint8)
    img = np.empty(len(pix) * 2, dtype=np.uint8)
    img[0::2] = pix & 0x0F
    img[1::2] = pix >> 4
    return img.reshape(tex_h, tex_w)


def _encode_4bpp(atlas: np.ndarray, bg_idx: int) -> bytes:
    h, w = atlas.shape
    assert w % 2 == 0
    even = atlas[:, 0::2] & 0x0F
    odd = (atlas[:, 1::2] & 0x0F) << 4
    packed = (even | odd).astype(np.uint8)
    return packed.tobytes()


def _decode_8bpp(data: bytes, tex_w: int, tex_h: int) -> np.ndarray:
    need = tex_w * tex_h
    return np.frombuffer(data[:need], dtype=np.uint8).reshape(tex_h, tex_w).copy()


def parse_fntm_full(d: bytes) -> dict:
    assert d[:4] == b'FntM', f'Not FntM: {d[:4]!r}'
    version, count, h0C, h0E = struct.unpack_from('<HHHH', d, 8)
    asc, desc = d[0x12], d[0x13]
    kern_off, _, pix_block = struct.unpack_from('<HHI', d, 0x18)
    line_h = struct.unpack_from('<I', d, 0x24)[0]
    tar_off = struct.unpack_from('<I', d, 0x30)[0]
    tex_w = round(1.0 / struct.unpack_from('<f', d, 0x40)[0])
    tex_h = round(1.0 / struct.unpack_from('<f', d, 0x44)[0])

    stride = None
    for cand in (16, 12):
        if 128 + count * cand <= len(d):
            chs = [struct.unpack_from('<H', d, 128 + i * cand)[0] for i in range(count)]
            if chs == sorted(chs) and len(set(chs)) == count:
                stride = cand
                break
    assert stride is not None, 'Failed to detect glyph record stride (16B or 12B)'

    recs = []
    for i in range(count):
        r = d[128 + i * stride: 128 + (i + 1) * stride]
        ch, w, h, x, y = struct.unpack_from('<HBBHH', r, 0)
        if stride == 16:
            recs.append(dict(
                ch=ch, w=w, h=h, x=x, y=y,
                r8=r[8], xoff=_s8(r[9]), yoff=_s8(r[10]),
                num_kerns=r[11], kern_idx=struct.unpack_from('<H', r, 12)[0],
                adv=struct.unpack_from('<H', r, 14)[0],
            ))
        else:
            recs.append(dict(
                ch=ch, w=w, h=h, x=x, y=y,
                r8=0, adv=r[8], xoff=_s8(r[9]), yoff=_s8(r[10]),
                num_kerns=r[11], kern_idx=0,
            ))

    sub0 = d[pix_block]
    assert sub0 in (0x5C, 0x5D), f'Unsupported FntM pixel format sub0=0x{sub0:02x}'
    if sub0 == 0x5C:
        atlas = _decode_4bpp(d[pix_block + PIXEL_HEADER:], tex_w, tex_h)
        pbytes = (tex_w // 2) * tex_h
        n_pal = 16
    else:
        atlas = _decode_8bpp(d[pix_block + PIXEL_HEADER:], tex_w, tex_h)
        pbytes = tex_w * tex_h
        n_pal = 256

    tail = d[pix_block + PIXEL_HEADER + pbytes:]
    assert len(tail) >= CLUT_HEADER + n_pal * 4 + 32, f'Unexpected tail len {len(tail)} for sub0=0x{sub0:02x}'
    clut_hdr = tail[:CLUT_HEADER]
    pal = [tuple(tail[CLUT_HEADER + i * 4: CLUT_HEADER + (i + 1) * 4]) for i in range(n_pal)]
    eagl_footer = tail[CLUT_HEADER + n_pal * 4:]

    # Empirical baseline from template uppercase Latin & digits
    caps = [r['yoff'] + r['h'] for r in recs if r['ch'] in (65, 69, 72, 77, 84, 48, 56) and r['h'] > 0]
    baseline_row = int(round(statistics.median(caps))) if caps else max(1, asc)

    return dict(
        size=len(d), version=version, count=count, h0C=h0C, h0E=h0E,
        asc=asc, desc=desc, kern_off=kern_off, pix_block=pix_block,
        line_h=line_h, tar_off=tar_off, tex_w=tex_w, tex_h=tex_h,
        stride=stride, sub0=sub0, recs=recs, atlas=atlas,
        clut_hdr=clut_hdr, pal=pal, eagl_footer=eagl_footer,
        baseline_row=baseline_row, header128=d[:128],
        kerning=d[kern_off:tar_off] if kern_off else b'',
    )


def build_fntm_full(tpl_info: dict, glyphs: list[dict], tex_w: int, tex_h: int,
                    pal: list[tuple[int, int, int, int]], bg_idx: int = 0,
                    line_h_override: int | None = None) -> bytes:
    """Build a complete FntM file (16B or 12B, 4bpp 0x5c or 8bpp 0x5d) with TAR + CLUT + EAGL64 footer."""
    glyphs = sorted(glyphs, key=lambda g: g['ch'])
    n = len(glyphs)
    stride = tpl_info['stride']
    sub0 = tpl_info['sub0']
    ge = 128 + n * stride

    # The original kerning records refer to codepoints. Keep their table and record metadata.
    kerning = tpl_info['kerning']
    tar_off = ((ge + len(kerning) + 16) + 15) // 16 * 16
    pix_block = tar_off + TAR_HEADER

    # Allocate & populate pixel index atlas
    atlas = np.full((tex_h, tex_w), bg_idx, dtype=np.uint8)
    for g in glyphs:
        if g['w'] > 0 and g['h'] > 0 and not g.get('is_alias'):
            atlas[g['y']: g['y'] + g['h'], g['x']: g['x'] + g['w']] = g['bits']

    if sub0 == 0x5C:
        pix_bytes = _encode_4bpp(atlas, bg_idx)
        assert len(pal) == 16
    else:
        pix_bytes = atlas.astype(np.uint8).tobytes()
        assert len(pal) == 256
    pbytes = len(pix_bytes)

    out = bytearray(tpl_info['header128'])
    struct.pack_into('<H', out, 0x0A, n)
    struct.pack_into('<H', out, 0x18, ge if kerning else 0)
    struct.pack_into('<I', out, 0x1C, pix_block)
    if line_h_override is not None:
        struct.pack_into('<I', out, 0x24, int(line_h_override))
        extra_lead = max(0, int(line_h_override) - int(tpl_info['line_h']))
        if extra_lead > 0:
            out[0x13] = min(255, int(tpl_info['desc']) + extra_lead)
    struct.pack_into('<I', out, 0x30, tar_off)
    struct.pack_into('<f', out, 0x40, 1.0 / tex_w)
    struct.pack_into('<f', out, 0x44, 1.0 / tex_h)

    # Glyph records
    for g in glyphs:
        xoff_b = _u8_s(g['xoff'])
        yoff_b = _u8_s(g['yoff'])
        if stride == 16:
            out += struct.pack(
                '<HBBHHBBBBBBH',
                g['ch'], g['w'], g['h'], g['x'], g['y'],
                g.get('r8', 0), xoff_b, yoff_b, g.get('num_kerns', 0) if kerning else 0,
                g.get('kern_idx', 0) & 255 if kerning else 0,
                g.get('kern_idx', 0) >> 8 if kerning else 0, min(65535, max(0, int(g['adv'])))
            )
        else:
            out += struct.pack(
                '<HBBHHBBBB',
                g['ch'], g['w'], g['h'], g['x'], g['y'],
                min(255, max(0, int(g['adv']))), xoff_b, yoff_b, g.get('num_kerns', 0) if kerning else 0
            )
    assert len(out) == ge

    # Gap with 'Buy ERTS' padded to tar_off
    out += kerning
    gap_len = tar_off - len(out)
    pad_block = bytearray(gap_len)
    sig = b'Buy ERTS'
    pad_block[:len(sig)] = sig
    out += pad_block
    assert len(out) == tar_off

    # 32-byte TAR header
    out += struct.pack('<IIIIIIII', 0x100 | sub0, pbytes + 48, 48, pbytes, 0, 0, tex_w, tex_h)
    assert len(out) == pix_block

    # 16-byte pixel subheader + pixels + 48-byte CLUT header + CLUT + EAGL64 footer
    out += bytes([sub0]) + (pbytes + 48).to_bytes(3, 'little') + struct.pack('<HH', tex_w, tex_h) + b'\x00' * 8
    out += pix_bytes
    assert len(tpl_info['clut_hdr']) == CLUT_HEADER
    out += tpl_info['clut_hdr']
    for rgba in pal:
        out += bytes(rgba)
    out += tpl_info['eagl_footer']

    struct.pack_into('<I', out, 0x04, len(out))
    return bytes(out)


def _is_mono_white_pal(pal: list[tuple[int, int, int, int]]) -> bool:
    for r, g, b, a in pal:
        if a > 0 and (r < 245 or g < 245 or b < 245):
            return False
    return True


def _rgba_dist_match(rgba: tuple[int, int, int, int], pal: list[tuple[int, int, int, int]], bg_idx: int) -> int:
    r, g, b, a = rgba
    if a < 10:
        return bg_idx
    best_i = bg_idx
    best_d = 10**12
    for i, (pr, pg, pb, pa) in enumerate(pal):
        if pa == 0:
            continue
        # Weight alpha strongly so edge anti-aliasing stays crisp
        d = (r - pr) ** 2 + (g - pg) ** 2 + (b - pb) ** 2 + 4 * ((a - pa) ** 2)
        if d < best_d:
            best_d = d
            best_i = i
    return best_i


def _build_rgba_lut_from_alpha(pal: list[tuple[int, int, int, int]], fg_rgb: tuple[int, int, int], bg_idx: int) -> np.ndarray:
    """Precompute 256-entry LUT mapping alpha 0..255 -> closest pure-foreground palette index."""
    fr, fg, fb = fg_rgb
    lut = np.empty(256, dtype=np.uint8)
    for a in range(256):
        if a < 10:
            lut[a] = bg_idx
        else:
            best_i = bg_idx
            best_d = 10**12
            for i, (pr, pg, pb, pa) in enumerate(pal):
                if pa == 0:
                    continue
                d = (fr - pr) ** 2 + (fg - pg) ** 2 + (fb - pb) ** 2 + 4 * ((a - pa) ** 2)
                if d < best_d:
                    best_d = d
                    best_i = i
            lut[a] = best_i
    return lut


def rebuild_with_charset(
    template_bytes: bytes,
    target_chars: list[str],
    pil_font,
    tex_w: int = 512,
    pad: int = 2,
    add_shadow: bool = False,
    alias_map: dict[int, int] | None = None,
    drop_unused_latin1: bool = False,
    quantize_levels: int = 0,
    center_to_caps: bool = False,
    replace_ascii: bool = False,
    fallback_font=None,
    line_h_override: int | None = None,
    min_new_ink_y: int | None = None,
    heading_ink_height: int | None = None,
    heading_rise: int = 0,
    font_overrides=None,
) -> tuple[bytes, dict]:
    """Preserve or replace ASCII glyphs, optionally prune unused >=0x80, and inject target chars + aliases."""
    tpl = parse_fntm_full(template_bytes)
    sub0 = tpl['sub0']
    old_pal = list(tpl['pal'])
    old_atlas = tpl['atlas']

    # Optional glyph-coverage check for pil_font when fallback_font is provided
    primary_cmap = None
    if fallback_font is not None:
        try:
            from fontTools.ttLib import TTFont
            fp = getattr(pil_font, 'path', None)
            if fp:
                idx = getattr(pil_font, 'index', 0) or 0
                tt = TTFont(fp, fontNumber=idx)
                primary_cmap = set(tt.getBestCmap().keys())
                tt.close()
        except Exception:
            primary_cmap = None

    # Determine transparent bg_idx and target palette mode
    bg_cands = [i for i, c in enumerate(old_pal) if c[3] == 0]
    old_bg = bg_cands[0] if bg_cands else 0

    if sub0 == 0x5C:
        if _is_mono_white_pal(old_pal):
            new_pal = old_pal
            bg_idx = old_bg
            mono_indices = np.array([bg_idx] + [min(range(16), key=lambda idx: abs(old_pal[idx][3] - i * 17))
                                               for i in range(1, 16)], dtype=np.uint8)
            mode = 'mono4'
        else:
            # Shadowed/multicolor 4bpp (e.g., nfsHudSecondary, online_body, online_bodyDark)
            new_pal = old_pal
            bg_idx = old_bg
            idx_remap = np.arange(16, dtype=np.uint8)
            mode = 'pal4'
            add_shadow = True
    else:
        # 8bpp (0x5d): keep old_pal entries used by original glyphs untouched!
        new_pal = list(old_pal)
        bg_idx = old_bg
        used = np.unique(old_atlas)
        max_used = int(used.max()) if len(used) else 0
        if max_used <= 239 and all(c == (0, 0, 0, 0) for c in new_pal[240:256]):
            # Clean 16-step white ramp in free upper slots 240..255 (e.g., Carbon BD11)
            for i in range(16):
                new_pal[240 + i] = (255, 255, 255, round(i * 255 / 15))
            ramp_indices = [bg_idx] + [240 + i for i in range(1, 16)]
            mode = 'slot8'
        else:
            # Full 256-color palette (e.g., MW nfsHudMain): match bright foreground RGB
            fg_cands = [c[:3] for c in new_pal if c[3] >= 240 and c[0] >= 180 and c[1] >= 180 and c[2] >= 180]
            fg_rgb = fg_cands[0] if fg_cands else (255, 255, 255)
            fg_lut = _build_rgba_lut_from_alpha(new_pal, fg_rgb, bg_idx)
            mode = 'pal8'

    # Collect glyphs: keep original template glyphs (optionally replacing ASCII 32..126 with pil_font!)
    target_code_set = set(ord(c) for c in target_chars)
    alias_keys = set(alias_map.keys()) if alias_map else set()
    glyphs = []
    seen_ch = set()
    for r in tpl['recs']:
        ch = r['ch']
        if ch in alias_keys:
            continue
        if replace_ascii and 32 <= ch <= 126 and ch in target_code_set:
            continue
        if drop_unused_latin1 and ch >= 128 and ch not in target_code_set:
            continue
        w, h, x, y = r['w'], r['h'], r['x'], r['y']
        if w > 0 and h > 0:
            crop = old_atlas[y:y + h, x:x + w]
            if font_overrides is not None and ch in target_code_set and not any(old_pal[int(index)][3] for index in np.unique(crop)):
                continue
            bits = crop.copy()
        else:
            bits = np.zeros((0, 0), dtype=np.uint8)
        seen_ch.add(ch)
        glyphs.append({**r, 'bits': bits})

    # Measure & rasterize target characters (missing CJK + replaced ASCII when replace_ascii=True)
    measure = ImageDraw.Draw(Image.new('L', (64, 64)))
    baseline_row = tpl['baseline_row']
    if center_to_caps:
        # Center CJK vertical midpoint to template uppercase/digit midpoint so all Hanzi & ASCII sit dead-level & centered!
        caps = [r for r in tpl['recs'] if r['ch'] in (65, 69, 72, 77, 84, 48, 56) and r['h'] > 0]
        if caps:
            cap_mid = statistics.median([r['yoff'] + r['h'] / 2.0 for r in caps])
            cjk_mids = []
            for sample_c in ('中', '国', '赛', '道', '车'):
                sb = measure.textbbox((0, 0), sample_c, font=pil_font, anchor='ls')
                if sb[3] > sb[1]:
                    cjk_mids.append((sb[1] + sb[3]) / 2.0)
            if cjk_mids:
                baseline_row = int(round(cap_mid - statistics.median(cjk_mids)))
    # Reference CJK bottom row (ink bottom exclusive) so bottom-aligned CJK punctuation (，。、：；！) sits flush with Hanzi!
    cjk_bottoms = []
    for sample_c in ('国', '中', '多', '车', '赛'):
        sb = measure.textbbox((0, 0), sample_c, font=pil_font, anchor='ls')
        if sb[3] > sb[1]:
            # Measure actual non-zero ink bottom row
            _gw, _gh = sb[2] - sb[0], sb[3] - sb[1]
            _im = Image.new('L', (_gw + 4, _gh + 4), 0)
            ImageDraw.Draw(_im).text((2 - sb[0], 2 - sb[1]), sample_c, font=pil_font, fill=255, anchor='ls')
            _arr = np.asarray(_im, dtype=np.uint8)[2:2 + _gh, 2:2 + _gw]
            _ys = np.where(_arr.max(axis=1) > 15)[0]
            if len(_ys):
                cjk_bottoms.append(baseline_row + sb[1] + int(_ys[-1]) + 1)
    hanzi_bottom = int(round(statistics.median(cjk_bottoms))) if cjk_bottoms else baseline_row
    BOTTOM_ALIGN_PUNCT = set("，。、：；！？")
    sh_off = 1 if add_shadow else 0

    preserved_count = len(glyphs)
    for ch_str in target_chars:
        code = ord(ch_str)
        if code in seen_ch or code < 32 or code >= 65535:
            continue
        seen_ch.add(code)

        use_font = pil_font
        if primary_cmap is not None and code not in primary_cmap and fallback_font is not None:
            use_font = fallback_font
        if font_overrides and ch_str in font_overrides:
            use_font = font_overrides[ch_str]

        # Measure with baseline anchor 'ls'
        bbox = measure.textbbox((0, 0), ch_str, font=use_font, anchor='ls')
        bx0, by0, bx1, by1 = bbox
        adv = max(1, int(round(measure.textlength(ch_str, font=use_font))))
        if bx1 <= bx0 or by1 <= by0:
            glyphs.append(dict(ch=code, w=0, h=0, xoff=0, yoff=baseline_row, adv=adv, bits=np.zeros((0, 0), dtype=np.uint8)))
            continue
        gw = bx1 - bx0
        gh = by1 - by0

        if add_shadow and mode == 'pal4':
            # Render RGBA canvas with subtle 1px black shadow + crisp white fg
            cw, ch_h = gw + 4 + sh_off, gh + 4 + sh_off
            im_sh = Image.new('L', (cw, ch_h), 0)
            ImageDraw.Draw(im_sh).text((2 - bx0 + 1, 2 - by0 + 1), ch_str, font=use_font, fill=255, anchor='ls')
            im_fg = Image.new('L', (cw, ch_h), 0)
            ImageDraw.Draw(im_fg).text((2 - bx0, 2 - by0), ch_str, font=use_font, fill=255, anchor='ls')
            sh_a = np.asarray(im_sh, dtype=np.float32)[2:2 + gh + sh_off, 2:2 + gw + sh_off] / 255.0 * 0.85
            fg_a = np.asarray(im_fg, dtype=np.float32)[2:2 + gh + sh_off, 2:2 + gw + sh_off] / 255.0
            # Alpha-over compositing: white fg over black shadow
            out_a = fg_a + sh_a * (1.0 - fg_a)
            safe_a = np.where(out_a > 1e-4, out_a, 1.0)
            rgb_v = np.clip((fg_a * 255.0) / safe_a, 0, 255).astype(np.uint8)
            a_u8 = np.clip(out_a * 255.0, 0, 255).astype(np.uint8)
            gw_eff, gh_eff = gw + sh_off, gh + sh_off
            bits = np.full((gh_eff, gw_eff), bg_idx, dtype=np.uint8)
            for yy in range(gh_eff):
                for xx in range(gw_eff):
                    v, aa = int(rgb_v[yy, xx]), int(a_u8[yy, xx])
                    bits[yy, xx] = _rgba_dist_match((v, v, v, aa), new_pal, bg_idx)
        else:
            im = Image.new('L', (gw + 4, gh + 4), 0)
            ImageDraw.Draw(im).text((2 - bx0, 2 - by0), ch_str, font=use_font, fill=255, anchor='ls')
            arr = np.asarray(im, dtype=np.uint8)[2:2 + gh, 2:2 + gw]
            if mode == 'mono4':
                bits = np.round(arr.astype(np.float32) * (15.0 / 255.0)).astype(np.uint8)
                if quantize_levels == 2:
                    bits = np.where(bits >= 7, 15, 0).astype(np.uint8)
                elif quantize_levels == 3:
                    bits = np.where(bits < 4, 0, np.where(bits < 10, 8, 15)).astype(np.uint8)
                elif quantize_levels == 4:
                    bits = ((bits // 4) * 5).astype(np.uint8)
                bits = mono_indices[bits]
            elif mode == 'pal4':
                bits = np.full((gh, gw), bg_idx, dtype=np.uint8)
                for yy in range(gh):
                    for xx in range(gw):
                        bits[yy, xx] = _rgba_dist_match((255, 255, 255, int(arr[yy, xx])), new_pal, bg_idx)
            elif mode == 'slot8':
                q4 = np.round(arr.astype(np.float32) * (15.0 / 255.0)).astype(np.uint8)
                lut = np.array(ramp_indices, dtype=np.uint8)
                bits = lut[q4]
            else:  # pal8
                bits = fg_lut[arr]
            gw_eff, gh_eff = gw, gh

        # Tight-crop empty transparent border rows/cols (saves ~15-20% atlas RAM & removes blank padding under '。'/'国')
        nz_y = np.where((bits != bg_idx).any(axis=1))[0]
        nz_x = np.where((bits != bg_idx).any(axis=0))[0]
        if len(nz_y) == 0 or len(nz_x) == 0:
            glyphs.append(dict(ch=code, w=0, h=0, xoff=0, yoff=baseline_row, adv=adv, bits=np.zeros((0, 0), dtype=np.uint8)))
            continue
        ty0, ty1 = int(nz_y[0]), int(nz_y[-1]) + 1
        tx0, tx1 = int(nz_x[0]), int(nz_x[-1]) + 1
        bits = bits[ty0:ty1, tx0:tx1].copy()
        gw_eff, gh_eff = tx1 - tx0, ty1 - ty0

        xoff = max(-128, min(127, int(round(bx0 + tx0))))
        yoff = max(-128, min(127, int(round(baseline_row + by0 + ty0))))
        if (heading_ink_height is not None and 0x4E00 <= code <= 0x9FFF
                and gh_eff >= heading_ink_height - 2):
            # Align full-size ideographs while retaining intentionally short glyphs such as 一.
            if gh_eff != heading_ink_height:
                bits = np.asarray(Image.fromarray(bits).resize((gw_eff, heading_ink_height), Image.Resampling.NEAREST))
                gh_eff = heading_ink_height
            if code == 0x7f6e and (gw_eff, gh_eff) == (13, 13):
                # Keep the counters in 罒 and the strokes in 直 distinct at 13 px.
                mask = ('0111111111110', '0100100010010', '0111111111110', '0000001000000',
                        '1111111111111', '0000001000000', '0001111111000', '0001000001000',
                        '0001111111000', '0001000001000', '0001111111000', '0001000001000',
                        '1111111111111')
                foreground = max(range(len(new_pal)), key=lambda index: (new_pal[index][3], sum(new_pal[index][:3])))
                bits = np.array([[foreground if pixel == '1' else bg_idx for pixel in line] for line in mask],
                                dtype=np.uint8)
            yoff = max(0, min(tpl['line_h'], hanzi_bottom) - gh_eff)
        # Snap Mainland CJK bottom punctuation (，。、：；！？) flush to Hanzi bottom baseline!
        if ch_str in BOTTOM_ALIGN_PUNCT:
            yoff = max(-128, min(127, hanzi_bottom - gh_eff))
        if heading_rise and (0x4E00 <= code <= 0x9FFF or ch_str in BOTTOM_ALIGN_PUNCT):
            # Keep the compact heading clear of the pause footer's bottom edge / HUD /9 counter.
            floor_y = min_new_ink_y if min_new_ink_y is not None else 0
            yoff = max(floor_y, yoff - heading_rise)
        # Keep tight natural advance (12px for 11px-cropped SimSun Hanzi, +1 only when ink fills full advance)
        final_adv = adv + (1 if adv <= gw_eff else 0)
        glyphs.append(dict(ch=code, w=gw_eff, h=gh_eff, xoff=xoff, yoff=yoff, adv=final_adv, bits=bits))

    if min_new_ink_y is not None:
        new_ink = [g for g in glyphs[preserved_count:] if g['h']]
        top = min((g['yoff'] for g in new_ink), default=min_new_ink_y)
        # Shift the whole injected face so the first line clears the text scissor.
        shift = max(0, min_new_ink_y - top)
        for glyph in new_ink:
            glyph['yoff'] += shift

    # Shelf-pack into atlas (sort taller glyphs cleanly or keep codepoint order; shelf-pack by height minimizes tex_h!)
    pack_order = sorted(range(len(glyphs)), key=lambda idx: (-glyphs[idx]['h'], -glyphs[idx]['w'], glyphs[idx]['ch']))
    cx, cy, row_h = pad, pad, 0
    for idx in pack_order:
        g = glyphs[idx]
        if g['w'] == 0 or g['h'] == 0:
            g['x'] = 1
            g['y'] = 1
            continue
        if cx + g['w'] + pad > tex_w:
            cx = pad
            cy += row_h + pad
            row_h = 0
        g['x'] = cx
        g['y'] = cy
        cx += g['w'] + pad
        row_h = max(row_h, g['h'])
    tex_h = cy + row_h + pad
    if tex_h % 2 == 1:
        tex_h += 1

    # Reuse shelf tails without changing ink or gutters. Keep the original
    # placement if the alternative fails to reduce texture memory.
    shelves, locations = [], {}
    bottom = pad
    for idx in pack_order:
        w, h = glyphs[idx]['w'], glyphs[idx]['h']
        if not w or not h:
            continue
        shelf = max((s for s in shelves if s[0]+w+pad<=tex_w),
                    key=lambda s:s[0], default=None)
        if shelf is None:
            shelf = [pad,bottom]
            shelves.append(shelf)
            bottom += h+pad
        locations[idx] = tuple(shelf)
        shelf[0] += w+pad
    if bottom+(bottom%2)<tex_h:
        tex_h=bottom+(bottom%2)
        for idx,(x,y) in locations.items():
            glyphs[idx]['x'],glyphs[idx]['y']=x,y

    # Add zero-pixel alias records pointing to existing atlas tiles (e.g., 1-byte rival name mapping)
    if alias_map:
        by_ch = {g['ch']: g for g in glyphs}
        for alias_ch, target_ch in sorted(alias_map.items()):
            if alias_ch in by_ch:
                continue
            src = by_ch.get(target_ch)
            if src is None:
                continue
            glyphs.append(dict(
                ch=alias_ch, w=src['w'], h=src['h'], x=src['x'], y=src['y'],
                xoff=src['xoff'], yoff=src['yoff'], adv=src['adv'],
                bits=src['bits'], is_alias=True,
            ))

    if not {r['ch'] for r in tpl['recs']} <= {g['ch'] for g in glyphs if 'num_kerns' in g}:
        tpl['kerning'] = b''
    out_bytes = build_fntm_full(tpl, glyphs, tex_w, tex_h, new_pal, bg_idx=bg_idx, line_h_override=line_h_override)

    # Full round-trip pixel + metric validation!
    chk = parse_fntm_full(out_bytes)
    assert chk['count'] == len(glyphs)
    assert chk['stride'] == tpl['stride']
    assert chk['sub0'] == tpl['sub0']
    chk_by_ch = {r['ch']: r for r in chk['recs']}
    for g in glyphs:
        r = chk_by_ch[g['ch']]
        assert (r['w'], r['h'], r['xoff'], r['yoff'], r['adv']) == (g['w'], g['h'], _s8(_u8_s(g['xoff'])), _s8(_u8_s(g['yoff'])), min(255 if chk['stride'] == 12 else 65535, g['adv']))
        if g['w'] > 0 and g['h'] > 0:
            cell = chk['atlas'][r['y']:r['y'] + r['h'], r['x']:r['x'] + r['w']]
            assert np.array_equal(cell, g['bits']), f"Round-trip pixel mismatch for U+{g['ch']:04X}"

    meta = dict(orig_count=tpl['count'], preserved=tpl['count'], count=chk['count'],
                added=chk['count'] - tpl['count'], tex_w=tex_w, tex_h=tex_h,
                stride=chk['stride'], sub0=f"0x{chk['sub0']:02x}", size=len(out_bytes), mode=mode)
    return out_bytes, meta


def render_text_sample(fntm_bytes: bytes, text: str, bg=(18, 22, 28, 255)) -> Image.Image:
    """Render a text string using the actual decoded FntM glyphs + CLUT palette + xoff/yoff/adv."""
    inf = parse_fntm_full(fntm_bytes)
    rec_map = {r['ch']: r for r in inf['recs']}
    pal = inf['pal']
    atlas = inf['atlas']
    line_h = max(inf['line_h'], inf['asc'] + inf['desc'] + 4, 18)

    width = 16
    for c in text:
        r = rec_map.get(ord(c)) or rec_map.get(32)
        if r:
            width += r['adv']
    height = line_h + 10
    canvas = Image.new('RGBA', (max(64, width), height), bg)
    pen_x = 8
    top_y = 4
    for c in text:
        r = rec_map.get(ord(c)) or rec_map.get(32)
        if not r:
            continue
        if r['w'] > 0 and r['h'] > 0:
            crop = atlas[r['y']:r['y'] + r['h'], r['x']:r['x'] + r['w']]
            glyph_rgba = np.zeros((r['h'], r['w'], 4), dtype=np.uint8)
            for yy in range(r['h']):
                for xx in range(r['w']):
                    glyph_rgba[yy, xx] = pal[int(crop[yy, xx])]
            g_im = Image.fromarray(glyph_rgba, 'RGBA')
            canvas.alpha_composite(g_im, (pen_x + r['xoff'], max(0, top_y + r['yoff'])))
        pen_x += r['adv']
    return canvas
