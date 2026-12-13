"""Inventory Carbon's original and v1 archive hierarchy and font footprint."""
import json
import re
import struct
import sys
import zlib
from pathlib import Path

PROJECT = Path('E:/deepseek-harness/nfs_psp_feasibility')
SOURCE = PROJECT / 'carbon_otc' / 'USRDIR'
MEDIA = Path('E:/\u6c49\u5316\u5de5\u7a0b/\u6781\u54c1\u98de\u8f66\u7cfb\u5217')
ORIGINAL_ISO = MEDIA / 'Need for Speed - Carbon - Own the City (Asia).iso'
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'upstream'))

import big_parse
import font_codec
import refpack
from build_psp_iso import SECTOR, collect_iso_files


def unwrap(data):
    if len(data) >= 5 and data[1] == 0xFB and data[0] in (0x10, 0x11, 0x90, 0x91):
        return refpack.decompress(data), 'refpack'
    if len(data) >= 6 and data[4:6] in (b'\x78\xda', b'\x78\x9c', b'\x78\x01'):
        raw = zlib.decompress(data[4:])
        assert len(raw) == struct.unpack_from('<I', data)[0]
        return raw, 'zlib'
    return data, 'raw'


def entries(data):
    parsed = big_parse.parse_big_bytes(data)
    assert parsed is not None, 'Invalid BIGF directory'
    _, members, _ = parsed
    assert len(members) == struct.unpack_from('>I', data, 8)[0], 'Incomplete BIGF directory'
    return members, min(offset & -offset for _, offset, _ in members)


def walk(name, data, summary):
    raw, packing = unwrap(data)
    if raw.startswith(b'BIGF'):
        members, align = entries(raw)
        summary[name] = {'packed': len(data), 'raw': len(raw), 'packing': packing,
                         'align': align, 'members': [k for k, _, _ in members]}
        for leaf, offset, size in members:
            if leaf.lower().endswith(('.big', '.viv', '.mfn', '.loc', 'fonts.txt', 'fonttable.txt')):
                walk(f'{name}::{leaf}', raw[offset:offset + size], summary)
    elif raw.startswith(b'FntM'):
        pixel_format = raw[struct.unpack_from('<I', raw, 0x1C)[0]]
        if pixel_format not in (0x5C, 0x5D):
            summary[name] = {'packed': len(data), 'raw': len(raw), 'packing': packing,
                             'sub0': pixel_format, 'passthrough': True}
            return
        f = font_codec.parse_fntm_full(raw)
        summary[name] = {'packed': len(data), 'raw': len(raw), 'packing': packing,
                         **{k: f[k] for k in ('count', 'tex_w', 'tex_h', 'sub0', 'line_h', 'asc', 'desc', 'stride')},
                         'max_palette_index': int(f['atlas'].max()),
                         'codepoints': [r['ch'] for r in f['recs']]}
    elif raw.startswith((b'LOCH', b'LOCL')):
        summary[name] = {'packed': len(data), 'raw': len(raw), 'packing': packing}
    elif name.lower().endswith(('fonts.txt', 'fonttable.txt')):
        summary[name] = {'text': raw.decode('ascii', errors='replace').splitlines()}


if __name__ == '__main__':
    result = {}
    candidates = [p for p in SOURCE.rglob('*') if p.suffix.lower() in ('.big', '.viv', '.mfn', '.loc')]
    for file in sorted(candidates):
        try:
            walk(file.relative_to(SOURCE).as_posix(), file.read_bytes(), result)
        except (AssertionError, ValueError, zlib.error, struct.error) as error:
            result.setdefault(file.relative_to(SOURCE).as_posix(), {})['unparsed'] = str(error)
    v1 = next(PROJECT.glob('deliver/*/CarbonOTC/USRDIR'))
    v1_result = {}
    for file in sorted(v1.rglob('*')):
        if file.is_file():
            walk(file.relative_to(v1).as_posix(), file.read_bytes(), v1_result)
    data = {'original': result, 'v1': v1_result}
    with ORIGINAL_ISO.open('rb') as stream:
        _, files = collect_iso_files(stream)
        data['iso'] = {k: [r['size'] for r in reps] for k, reps in files.items()}
    boot_file = HERE / 'carbon_boot.bin'
    if boot_file.exists():
        boot = boot_file.read_bytes()
        assert boot[:4] == b'\x7fELF'
        data['pool_strings'] = [(m.start(), m[0].decode('ascii')) for m in
                                re.finditer(rb'[ -~]{3,50}(?:Heap|Pool)\x00', boot)]
    (HERE / 'inventory.json').write_text(json.dumps(data, indent=2), encoding='utf-8')
