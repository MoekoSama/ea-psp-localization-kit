"""Build the ULAS-42080 Chinese asset set from immutable Carbon sources."""
import argparse
import hashlib
import json
import shutil
import struct
import sys
import zlib
from pathlib import Path

import numpy as np
from PIL import ImageFont
from fontTools.ttLib import TTFont

from inventory import HERE, ORIGINAL_ISO, PROJECT, SOURCE, big_parse, entries, font_codec, refpack, unwrap
from build_psp_iso import patch_psp_iso

sys.path.insert(0, str(HERE / 'layout'))
from carbon_wrap import (CIS_LABEL_ROWS, EDITORIAL_OVERRIDES, EVENT_DESCRIPTION_ROWS, FAQ_DESCRIPTION_ROWS,
                         PAUSE_OPTION_ROWS, build_tables)

SOURCE_TABLES = {
    'main': 'locale/english.loc', 'trc_be2fe': 'locale/trc/be2fe/english.loc',
    'trc_fe2be': 'locale/trc/fe2be/english.loc', 'netcore': 'netcore/locale/english.loc',
}
FRONTEND = 'frontend/fonts/realfonts.viv'
BOOT = 'hud/fontbootup.viv'
ARCHIVES = (FRONTEND, BOOT, 'frontend/backendscreens/backendscreenfonts.viv',
            'hud/copy1/hudenglish.viv', 'hud/copy2/hudenglish.viv')
NETCORE_BOOT = ('netcore/netcoreadhocboot.viv', 'netcore/netcoreinetboot.viv')
SIMSUN = Path('C:/Windows/Fonts/simsun.ttc')
FALLBACK = Path('C:/Windows/Fonts/msyhbd.ttc')
FONT_FILES = PROJECT / 'work' / 'fonts'
BOLD = FONT_FILES / 'FZLanTingZhongHei_GB18030.ttf'
PIXEL = FONT_FILES / 'GuanZhi-8px.ttf'
RENDER_POOL_OFFSET = 0x1d913c
EVENT_TRACK_Y_OFFSET = 0x11cc50
ORIGINAL_EBOOT_SHA256 = '0d46274048401f20ed8cf8677f994812aaf7392a7f9d13d9822215e42f135f4a'

# Track-label keys referenced by the executable and used as dynamic event names.
TRACK_ROWS = (505, 551, 1168, 1169, 1172, 1329, 1332, 1357, 1390, 1482, 1483, 1484, 1487,
              1488, 2212, 2227, 2289, 2317, 2319, 2324, 2327, 2330, 2333, 2335, 2338,
              2486, 2487, 2488, 2713, 2714)
# The native event panel uses HD13 for names and BD11 for race types and descriptions.
EVENT_HEADING_ROWS = (2021, *range(2062, 2077), *TRACK_ROWS)
EVENT_BODY_ROWS = (1527, 1534, 1620, 1627, 1628, 1629, *EVENT_DESCRIPTION_ROWS, *range(1748, 1755),
                   1962, 1969, 1983, 1998, 2061, 2080, 2081)
FAQ_HEADING_ROWS = (2359, *range(2384, 2387), *range(2390, 2394), *range(2396, 2402), 2423, *range(2475, 2480))
BACKEND_HEADING_ROWS = (1393, 1412, 1419, 1445, 1446, 2355, 2366, 2377, 2382, 2409, 2435, 2444, 2453, 2474)
BACKEND_BODY_ROWS = (1412, 1446, 1501, 1528, 1529, 1769, 2213, 2217, *BACKEND_HEADING_ROWS)
HUD_ALERT_ROWS = (1387, 1388, 1389, 1626, 2081)


def patched_eboot():
    elf = bytearray((HERE / 'carbon_boot.bin').read_bytes())
    assert hashlib.sha256(elf).hexdigest() == '13390704e5a741fcb97589a6c2eb382b934f40ba186b91c5930b80713c4be74b'
    assert struct.unpack_from('<II', elf, RENDER_POOL_OFFSET - 4) == (0x0c0106b7, 0x3c050038)
    # Keep room for streaming in the 32 MB parent heap while covering free-roam textures.
    struct.pack_into('<I', elf, RENDER_POOL_OFFSET, 0x3c05003b)
    assert struct.unpack_from('<III', elf, EVENT_TRACK_Y_OFFSET) == (0x3c0442d6, 0x44846800, 0xe64d0fd4)
    # Leave two pixels between the event type and the shared track-name row.
    struct.pack_into('<I', elf, EVENT_TRACK_Y_OFFSET, 0x3c0442da)
    return bytes(elf)


def charset(rows):
    return {c for row in rows for c in (row['zh'] or row['en']) if c.isprintable() and ord(c) >= 32}


def encode(raw, packing):
    if packing == 'refpack':
        return refpack.recompress(raw)
    if packing == 'zlib':
        return struct.pack('<I', len(raw)) + zlib.compress(raw, 9)
    return raw


def members(data):
    raw, _ = unwrap(data)
    names, align = entries(raw)
    return {n: raw[o:o + s] for n, o, s in names}, align


def repack(original, replacements, label, report):
    raw, packing = unwrap(original)
    old, align = members(raw)
    assert replacements.keys() <= old.keys(), (label, replacements.keys() - old.keys())
    packed = encode(big_parse.repack_big_bytes(raw, replacements, align), packing)
    new, new_align = members(packed)
    assert list(new) == list(old) and new_align >= align, label
    assert all(new[n] == replacements.get(n, b) for n, b in old.items()), label
    new_raw, _ = unwrap(packed)
    report[label] = dict(original=len(original), built=len(packed), original_unpacked=len(raw),
                         built_unpacked=len(new_raw), alignment=align, rebuilt_alignment=new_align,
                         replacements=list(replacements))
    if label in ARCHIVES or label in NETCORE_BOOT:
        for key, listing in (('original', old), ('built', new)):
            report[label][f'{key}_font_bytes'] = sum(len(unwrap(b)[0]) for n, b in listing.items() if n.lower().endswith('.mfn'))
    return packed


def compact_boot_body(font, clut_header, added_codes):
    palette = [(0, 0, 0, 0)]
    palette += [(v, v, v, 255) for v in (0, 64, 112, 160, 208)]
    palette += [(255, 255, 255, a) for a in (24, 48, 72, 96, 120, 148, 176, 204, 232, 255)]
    lut = np.array([font_codec._rgba_dist_match(c, palette, 0) for c in font['pal']], dtype=np.uint8)
    atlas = lut[font['atlas']]
    footer_codes = {ord(c) for c in '\u9009\u62e9\u8fd4\u56de'}
    for r in font['recs']:
        if r['ch'] not in added_codes or r['ch'] in footer_codes or not 0x3400 <= r['ch'] <= 0x9fff:
            continue
        tile = atlas[r['y']:r['y'] + r['h'], r['x']:r['x'] + r['w']]
        # Reinforce one-pixel vertical strokes inside the existing glyph box.
        opaque = tile == 15
        vertical = opaque[:-2, :-1] & opaque[1:-1, :-1] & opaque[2:, :-1]
        gap = ~(opaque[:-2, 1:] | opaque[1:-1, 1:] | opaque[2:, 1:])
        target = tile[1:-1, 1:]
        target[vertical & gap & (target == 0)] = 9
    glyphs = [{**r, 'bits': atlas[r['y']:r['y'] + r['h'], r['x']:r['x'] + r['w']]} for r in font['recs']]
    template = {**font, 'sub0': 0x5C, 'clut_hdr': clut_header}
    raw = font_codec.build_fntm_full(template, glyphs, font['tex_w'], font['tex_h'], palette)
    checked = font_codec.parse_fntm_full(raw)
    assert checked['recs'] == font['recs'] and np.array_equal(checked['atlas'], atlas)
    assert len(raw) < font['size']
    return raw


def rebuild(output, subtitle_chars):
    json_path, = PROJECT.glob('deliver/*/json/CarbonOTC*_*_*.json')
    tables = {t['name']: t['strings'] for t in json.loads(json_path.read_text(encoding='utf-8'))['tables']}
    main = tables['main']
    trc = tables['trc_fe2be'] + tables['trc_be2fe']
    net = tables['netcore']
    edited = {c for item in EDITORIAL_OVERRIDES.values() for c in item['text'] if c.isprintable()}
    full = charset(main + trc) | edited
    short = charset([r for r in main if len(r['zh'] or r['en']) <= 38] + trc)
    # Race HUD banners resolve through a separate font package from the C.I.S. body.
    hud = charset(main[1365:1386] + main[1447:1479] + main[1842:1852] + main[1957:1978] + [
        r for r in main if r['en'].strip().upper() in {
            'PLAYER %D', 'PLAYER 1', 'PLAYER 2', 'PLAYER 3', 'PLAYER 4', 'MPH', 'KM/H',
            'LOADING', 'SPLIT TIME', 'WRONG WAY', 'NITROUS', 'RACE', 'PAUSE MENU',
            'TUTORIAL', 'CHECKPOINT', 'FINISH', 'START', 'GO!', 'READY',
        }
    ])
    hud |= charset(main[1576:1579] + main[1768:1769] + main[2397:2400])
    hud |= charset([main[i] for i in HUD_ALERT_ROWS])
    hud |= set(EDITORIAL_OVERRIDES['main', 1903]['text'])
    # Keep all C.I.S. messages, race and pause screens, and system prompts in the race pool.
    runtime_rows = (main[:211] + main[1365:1386] + main[1447:1479] + main[1540:1620]
                    + main[1835:1916] + main[1939:2059] + main[2394:2414] + main[2476:2484])
    boot_body = charset(runtime_rows + trc) | edited
    boot_body |= charset([main[i] for i in (*EVENT_BODY_ROWS, *BACKEND_BODY_ROWS, *EVENT_HEADING_ROWS, *FAQ_DESCRIPTION_ROWS)])
    boot_dialog = charset(main[1541:1552] + main[1953:1959] + trc + [
        r for r in main[1350:] if '?' in r['en'] and len(r['en']) <= 120
    ])
    boot_labels = charset([main[i] for i in (*CIS_LABEL_ROWS, *PAUSE_OPTION_ROWS, 1953, 1954, 1955)])
    boot_headings = charset([r for r in main[:211] + main[1365:1386] + main[1447:1479]
                             + main[1540:1618] + main[1837:2058] + main[2394:2414] + main[2476:2484]
                             if len(r['zh'] or r['en']) <= 14])
    small = charset([r for r in main if len(r['zh'] or r['en']) <= 8])
    boot_headings |= boot_labels
    native_headings = charset([main[i] for i in (*EVENT_HEADING_ROWS, *BACKEND_HEADING_ROWS, *FAQ_HEADING_ROWS)])
    boot_small = hud | boot_labels | charset(main[1842:1853] + main[1894:1906] + main[2034:2051])
    network = charset(net)
    network_heading = charset([r for r in net if len(r['zh'] or r['en']) <= 32])

    common = {'hd13.mfn': (BOLD, 13, short, None),
              'hd14.mfn': (BOLD, 13, short, None), 'px8.mfn': (PIXEL, 8, small, None)}
    frontend_fonts = {**common, 'bd11.mfn': (SIMSUN, 12, full, 15), 'bd12.mfn': (SIMSUN, 12, full, 15),
                      'online_body.mfn': (SIMSUN, 11, network, None),
                      'online_bodydark.mfn': (SIMSUN, 11, network, None),
                      'online_headerheavy.mfn': (BOLD, 12, network_heading, None)}
    # C.I.S. story and in-race alerts consume the main table after the frontend pool is released.
    # The in-race C.I.S. and wide modal use BD11; BD12 retains system prompts and controls.
    boot_fonts = {'bd11.mfn': (SIMSUN, 12, boot_body | boot_dialog | boot_labels, 15),
                  'bd12.mfn': (SIMSUN, 12, boot_dialog | boot_labels, 15),
                  'hd13.mfn': (BOLD, 13, boot_headings | native_headings | subtitle_chars, None),
                  'hd14.mfn': (BOLD, 13, boot_headings, None), 'px8.mfn': (PIXEL, 8, boot_small, None),
                  'helveticaneue14.mfn': (BOLD, 12, hud | boot_headings, None),
                  'kroeger8.mfn': (PIXEL, 8, boot_small, None)}
    hud_fonts = {'nfshudmain.mfn': (BOLD, 12, hud, None), 'nfshudsecondary.mfn': (BOLD, 11, hud, None)}
    net_fonts = {n: (SIMSUN, 11, network, None) for n in ('espntkr.mfn', 'online_body.mfn', 'online_bodydark.mfn')}
    net_fonts.update({n: (BOLD, px, network_heading, None) for n, px in
                      (('online_headerbig.mfn', 14), ('online_headerbold.mfn', 13), ('online_headerheavy.mfn', 12))})
    cache = {}
    fonts = {}
    assets = {}
    archives = {}
    fallback_cmap = set(TTFont(FALLBACK, fontNumber=0).getBestCmap())
    cmaps = {path: set(TTFont(path, fontNumber=0).getBestCmap()) for path in (SIMSUN, BOLD, PIXEL)}
    boot_members = members((SOURCE / BOOT).read_bytes())[0]
    boot_clut4 = font_codec.parse_fntm_full(unwrap(boot_members['BD12.mfn'])[0])['clut_hdr']

    def bake(blob, spec, label):
        raw, packing = unwrap(blob)
        font, size, repertoire, line_height = spec
        template = font_codec.parse_fntm_full(raw)
        previous = {r['ch']: r for r in template['recs']}
        codes = {ord(c) for c in repertoire} - previous.keys()
        missing = codes - cmaps[font] - fallback_cmap
        assert not missing, (label, ''.join(chr(c) for c in sorted(missing)))
        body_face = label.lower().endswith(('bd11.mfn', 'bd12.mfn'))
        compact_body = label == f'{BOOT}::BD11.mfn'
        heading_height = size if label.lower().endswith(('hd13.mfn', 'hd14.mfn')) else None
        heading_rise = int(label == f'{BOOT}::HD13.mfn')
        # The boot body uses nearest sampling. Tight packing preserves its glyph pixels and 12px advances.
        padding = 0 if body_face and label.startswith(f'{BOOT}::') else 1
        key = (hashlib.sha256(raw).digest(), font, size, frozenset(codes), line_height, body_face, padding, compact_body,
               heading_height, heading_rise)
        if key not in cache:
            width = 512 if len(codes) >= 280 else 256
            assert line_height is None or line_height >= template['line_h']
            rebuilt, meta = font_codec.rebuild_with_charset(
                raw, [chr(c) for c in sorted(codes)], ImageFont.truetype(str(font), size),
                tex_w=width, pad=padding, center_to_caps=True, fallback_font=ImageFont.truetype(str(FALLBACK), size),
                line_h_override=line_height, min_new_ink_y=0 if body_face else None,
                heading_ink_height=heading_height, heading_rise=heading_rise,
            )
            checked = font_codec.parse_fntm_full(rebuilt)
            assert checked['tex_w'] <= 512 and checked['tex_h'] <= 512, (label, meta)
            pixels = checked['pix_block'] + font_codec.PIXEL_HEADER
            pixel_bytes = checked['atlas'].size // (2 if checked['sub0'] == 0x5C else 1)
            palette = pixels + pixel_bytes + font_codec.CLUT_HEADER
            assert all(offset % 16 == 0 for offset in (checked['tar_off'], pixels, palette)), label
            current = {r['ch']: r for r in checked['recs']}
            assert codes <= current.keys() and previous.keys() <= current.keys(), label
            assert checked['kerning'].startswith(template['kerning']), label
            for code, r in previous.items():
                new = current[code]
                for field in ('w', 'h', 'adv', 'xoff', 'yoff', 'r8', 'num_kerns', 'kern_idx'):
                    assert new[field] == r[field], (label, code, field)
                w, h = r['w'], r['h']
                old_tile = template['atlas'][r['y']:r['y'] + h, r['x']:r['x'] + w]
                new_tile = checked['atlas'][new['y']:new['y'] + h, new['x']:new['x'] + w]
                assert np.array_equal(old_tile, new_tile), (label, code)
            if label.lower().endswith('bd11.mfn'):
                assert meta['mode'] == 'slot8' and checked['pal'][:240] == template['pal'][:240], label
                assert {ord(c) for c in '·¸¹º»¼½¾∞'} <= previous.keys(), label
            for code in codes - {0xA0, 0x3000}:
                assert current[code]['w'] and current[code]['h'], (label, hex(code), 'blank glyph')
                if body_face:
                    glyph = current[code]
                    assert 0 <= glyph['yoff'] and glyph['yoff'] + glyph['h'] <= checked['line_h'], (label, hex(code), glyph)
            if compact_body:
                rebuilt = compact_boot_body(checked, boot_clut4, codes)
                meta.update(size=len(rebuilt), sub0='0x5c', mode='compact4')
            cache[key] = (rebuilt, meta, {})
        rebuilt, meta, encodings = cache[key]
        if packing not in encodings:
            encodings[packing] = encode(rebuilt, packing)
        packed = encodings[packing]
        fonts[label] = {**meta, 'old_raw': len(raw), 'new_raw': len(rebuilt), 'packing': packing,
                        'old_packed': len(blob), 'new_packed': len(packed), 'face': font.name,
                        'pixels': size, 'required_codepoints': len(repertoire)}
        print(f'[FONT] {label}: {meta["tex_w"]}x{meta["tex_h"]}, {meta["count"]} glyphs, {len(rebuilt)} B', flush=True)
        return packed

    specs = (frontend_fonts, boot_fonts, {'kroeger8.mfn': (PIXEL, 8, hud | small, None)}, hud_fonts, hud_fonts)
    for path, font_specs in zip(ARCHIVES, specs):
        original = (SOURCE / path).read_bytes()
        original_members, _ = members(original)
        selected = {n: bake(b, font_specs[n.lower()], f'{path}::{n}') for n, b in original_members.items()
                    if n.lower() in font_specs}
        assert {n.lower() for n in selected} == font_specs.keys(), path
        assets[path] = repack(original, selected, path, archives)

    font_dir = output / 'fonts'
    font_dir.mkdir(parents=True, exist_ok=True)
    frontend_mfns = members(assets[FRONTEND])[0]
    for name in ('BD11.mfn', 'BD12.mfn', 'PX8.mfn', 'HD13.mfn', 'HD14.mfn'):
        (font_dir / name).write_bytes(unwrap(frontend_mfns[name])[0])
    translated = build_tables(json_path, {t: SOURCE / p for t, p in SOURCE_TABLES.items()},
                              font_dir / 'BD11.mfn', output / 'wrap-audit.json')
    assets.update({SOURCE_TABLES[t]: b for t, b in translated.items()})

    for name, spec in net_fonts.items():
        path = f'netcore/fonts/{name}'
        assets[path] = bake((SOURCE / path).read_bytes(), spec, path)
    for path in NETCORE_BOOT:
        original = (SOURCE / path).read_bytes()
        original_members, _ = members(original)
        selected = {}
        for name, blob in original_members.items():
            key = name.lower()
            raw, packing = unwrap(blob)
            if key == 'english.loc':
                assert raw == (SOURCE / SOURCE_TABLES['netcore']).read_bytes(), (path, name)
                selected[name] = encode(translated['netcore'], packing)
            elif key in net_fonts:
                loose = f'netcore/fonts/{key}'
                assert raw == (SOURCE / loose).read_bytes(), (path, name)
                selected[name] = encode(assets[loose], packing)
        assert {name.lower() for name in selected} == net_fonts.keys() | {'english.loc'}, path
        assets[path] = repack(original, selected, path, archives)

    for source in sorted((SOURCE / 'bundle').glob('*.viv')):
        original = source.read_bytes()
        original_members, _ = members(original)
        selected = {}
        for name, blob in original_members.items():
            key = name.lower().replace('\\', '/')
            if key in assets:
                raw, packing = unwrap(blob)
                assert raw == unwrap((SOURCE / key).read_bytes())[0], (source.name, name)
                if blob == (SOURCE / key).read_bytes():
                    selected[name] = assets[key]
                else:
                    selected[name] = encode(unwrap(assets[key])[0], packing)
        if selected:
            path = source.relative_to(SOURCE).as_posix()
            assets[path] = repack(original, selected, path, archives)

    for path, content in assets.items():
        dest = output / 'assets' / 'USRDIR' / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(content)
    (output / 'assets-audit.json').write_text(json.dumps({'fonts': fonts, 'archives': archives}, indent=2), encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--subtitles', type=Path)
    parser.add_argument('--iso', action='store_true')
    parser.add_argument('--render-pool-fix', action='store_true')
    args = parser.parse_args()
    eboot = args.output / 'assets' / 'SYSDIR' / 'EBOOT.BIN'
    if eboot.exists() and not args.render_pool_fix:
        parser.error('Use an output without a staged EBOOT.BIN for a stock-pool build')
    chars = set()
    if args.subtitles:
        chars = {c for c in (args.subtitles / 'subtitle_chars.txt').read_text(encoding='utf-8-sig') if c.isprintable()}
        assert chars, 'Missing subtitle character repertoire'
    rebuild(args.output, chars)
    if args.render_pool_fix:
        eboot.parent.mkdir(parents=True, exist_ok=True)
        eboot.write_bytes(patched_eboot())
    if args.subtitles:
        video_dir = args.output / 'assets' / 'USRDIR' / 'video'
        video_dir.mkdir(parents=True, exist_ok=True)
        source_video = args.subtitles / 'assets' / 'USRDIR' / 'video'
        for index in range(10):
            for suffix in ('.stf', 'English.loc'):
                name = f'video_{index:02}{suffix}'
                shutil.copyfile(source_video / name, video_dir / name)
    if args.iso:
        patch_psp_iso(ORIGINAL_ISO, args.output / 'assets', args.output / 'NFS_Carbon_OTC_Asia_CHS_candidate.iso',
                      'Carbon OTC', allow_carbon_video_additions=bool(args.subtitles))
