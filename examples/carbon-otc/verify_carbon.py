"""Read back every Carbon payload and prove that original movies stayed byte-identical."""
import argparse
import csv
import hashlib
import json
import struct
from pathlib import Path

import numpy as np

from build_carbon import (BACKEND_BODY_ROWS, BACKEND_HEADING_ROWS, BOOT, EVENT_BODY_ROWS, EVENT_HEADING_ROWS,
                          EVENT_TRACK_Y_OFFSET,
                          FAQ_HEADING_ROWS, FRONTEND, HERE, HUD_ALERT_ROWS, NETCORE_BOOT,
                          ORIGINAL_EBOOT_SHA256, ORIGINAL_ISO,
                          RENDER_POOL_OFFSET, SOURCE_TABLES, members, patched_eboot)
from build_loc import read_loc_bytes
from build_psp_iso import ALIGN_SECTORS, SECTOR, collect_iso_files
from carbon_wrap import (CIS_LABEL_ROWS, CIS_LINES, CIS_ROWS, CIS_WIDTH, EVENT_DESCRIPTION_PX,
                         EVENT_DESCRIPTION_ROWS, FAQ_DESCRIPTION_PX, FAQ_DESCRIPTION_ROWS, FRONTEND_DIALOG_PX,
                         FRONTEND_DIALOG_ROWS, NATIVE_DIALOG_PX,
                         NATIVE_DIALOG_ROWS, PAUSE_OPTION_ROWS, PAUSE_OPTION_WIDTH, line_metrics)
from inventory import SOURCE, entries, font_codec, unwrap


def read_file(stream, record):
    stream.seek(record['lba'] * SECTOR)
    data = stream.read(record['size'])
    assert len(data) == record['size']
    return data


def glyph_coverage(font, strings):
    info = font_codec.parse_fntm_full(unwrap(font)[0])
    alpha = np.asarray(info['pal'])[:, 3]
    ink = alpha[info['atlas']] != 0
    available = {r['ch'] for r in info['recs']
                 if ink[r['y']:r['y'] + r['h'], r['x']:r['x'] + r['w']].any()}
    required = {ord(c) for s in strings for c in s if c.isprintable() and not c.isspace()}
    assert required <= available, ''.join(chr(c) for c in sorted(required - available))
    return len(required)


def verify(output):
    iso = output / 'NFS_Carbon_OTC_Asia_CHS_candidate.iso'
    patch = output / 'assets'
    staged = {f'psp_game/{p.relative_to(patch).as_posix().lower()}': p
              for p in patch.rglob('*') if p.is_file()}
    archives = json.loads((output / 'assets-audit.json').read_text(encoding='utf-8'))['archives']
    report = {'iso_bytes': iso.stat().st_size, 'payload_alignment_bytes': SECTOR * ALIGN_SECTORS,
              'payloads': {}, 'archive_alignment': {}, 'unchanged_video': {}, 'subtitles': {}}
    with ORIGINAL_ISO.open('rb') as src, iso.open('rb') as dest:
        descriptors, old = collect_iso_files(src)
        new_descriptors, new = collect_iso_files(dest)
        assert report['iso_bytes'] % SECTOR == 0
        for _, descriptor in new_descriptors:
            assert struct.unpack_from('<I', descriptor, 80)[0] == report['iso_bytes'] // SECTOR
            assert struct.unpack_from('>I', descriptor, 84)[0] == report['iso_bytes'] // SECTOR
        assert new.keys() == old.keys() | staged.keys()
        src.seek(0, 2)
        end = src.tell()
        staged_extents = sorted((rec['lba'] * SECTOR, rec['size'], name)
                                for name in staged for rec in new[name] if not rec['joliet'])
        for offset, size, name in staged_extents:
            assert end <= offset and offset % report['payload_alignment_bytes'] == 0, name
            end = offset + size
        assert end <= report['iso_bytes']
        for name in new.keys() - old.keys():
            rec = new[name][0]
            identifier = name.rsplit('/', 1)[-1]
            assert rec['path'].rsplit('/', 1)[-1] == identifier, name
            dest.seek(rec['rec_fields_off'] - 2 + 33)
            assert dest.read(len(identifier) + 1) == identifier.encode('ascii') + b'\0', name
        for name in old.keys() - staged.keys():
            assert [(x['lba'], x['size']) for x in old[name]] == [(x['lba'], x['size']) for x in new[name]], name
            if name.endswith('.pmf') or name in ('psp_game/param.sfo', 'psp_game/sysdir/eboot.bin', 'psp_game/sysdir/boot.bin'):
                a = hashlib.sha256(read_file(src, old[name][0])).hexdigest()
                b = hashlib.sha256(read_file(dest, new[name][0])).hexdigest()
                assert a == b, name
                if name.endswith('.pmf'):
                    report['unchanged_video'][name] = b
                else:
                    report['guard_' + name.rsplit('/', 1)[-1]] = b
        for name, local in staged.items():
            data = read_file(dest, new[name][0])
            assert new[name][0]['lba'] % ALIGN_SECTORS == 0 and data == local.read_bytes(), name
            if name == 'psp_game/sysdir/eboot.bin':
                assert hashlib.sha256(read_file(src, old[name][0])).hexdigest() == ORIGINAL_EBOOT_SHA256
                assert data == patched_eboot(), name
                assert struct.unpack_from('<I', data, RENDER_POOL_OFFSET)[0] == 0x3c05003b
                assert struct.unpack_from('<I', data, EVENT_TRACK_Y_OFFSET)[0] == 0x3c0442da
                report['render_pool'] = {'original_bytes': 0x380000, 'rebuilt_bytes': 0x3b0000}
                report['event_track_y'] = {'original_px': 107, 'rebuilt_px': 109}
            relative = name.removeprefix('psp_game/usrdir/')
            original = SOURCE / relative
            if name in old and original.is_file():
                source_data = read_file(src, old[name][0])
                assert source_data == original.read_bytes(), name
            report['payloads'][name] = {'lba': new[name][0]['lba'], 'bytes': len(data),
                                        'sha256': hashlib.sha256(data).hexdigest()}
            if relative in archives:
                assert name in old and original.is_file(), relative
                old_raw, old_packing = unwrap(original.read_bytes())
                raw, packing = unwrap(data)
                old_members, alignment = entries(old_raw)
                new_members, new_alignment = entries(raw)
                assert packing == old_packing and new_alignment >= alignment, relative
                assert struct.unpack_from('<I', raw, 4)[0] == len(raw), relative
                assert [member[0] for member in old_members] == [member[0] for member in new_members], relative
                cursor = struct.unpack_from('>I', raw, 12)[0]
                changed = set(archives[relative]['replacements'])
                for (member, old_offset, old_size), (_, offset, size) in zip(old_members, new_members):
                    assert cursor <= offset and offset % alignment == 0, (relative, member)
                    assert not any(raw[cursor:offset]), (relative, member, 'nonzero alignment padding')
                    if member not in changed:
                        assert old_raw[old_offset:old_offset + old_size] == raw[offset:offset + size], (relative, member)
                    cursor = offset + size
                assert not any(raw[cursor:]), relative
                report['archive_alignment'][relative] = {'bytes': alignment, 'members': len(new_members)}
        assert report['archive_alignment'].keys() == archives.keys()
        outer = 'psp_game/usrdir/'
        boot_fonts = members(read_file(dest, new[outer + BOOT][0]))[0]
        front_fonts = members(read_file(dest, new[outer + FRONTEND][0]))[0]
        tables = {table: read_loc_bytes(read_file(dest, new[outer + path][0]))
                  for table, path in SOURCE_TABLES.items()}
        main = tables['main']
        trc = tables['trc_be2fe'] + tables['trc_fe2be']
        modal = [main[i] for i in (1543, 1546, 1547, 1548, 1549, 1550, 1953, 1954, 1955, 1958)]
        event_headings = [main[i] for i in EVENT_HEADING_ROWS]
        event_body = [main[i] for i in EVENT_BODY_ROWS]
        backend_headings = [main[i] for i in BACKEND_HEADING_ROWS]
        backend_body = [main[i] for i in BACKEND_BODY_ROWS]
        native = {
            'event_hd13': glyph_coverage(boot_fonts['HD13.mfn'], event_headings),
            'event_bd11': glyph_coverage(boot_fonts['BD11.mfn'], event_body),
            'faq_hd13': glyph_coverage(boot_fonts['HD13.mfn'], [main[i] for i in FAQ_HEADING_ROWS]),
            'faq_bd11': glyph_coverage(boot_fonts['BD11.mfn'], [main[i] for i in FAQ_DESCRIPTION_ROWS]),
            'backend_hd13': glyph_coverage(boot_fonts['HD13.mfn'], backend_headings),
            'backend_bd11': glyph_coverage(boot_fonts['BD11.mfn'], backend_body),
        }
        assert main[1535] == '\u8f66\u961f\u4fe1\u606f\u7cfb\u7edf'
        labels = [main[i] for i in (*CIS_LABEL_ROWS, *PAUSE_OPTION_ROWS)]
        scope = {name: glyph_coverage(font, labels)
                 for name, font in boot_fonts.items() if name != 'auxgraph.mfn'}
        report['glyph_coverage'] = {
            **native,
            'pause_and_cis_labels_by_boot_font': scope,
            'boot_bd11_story_control_modal_trc': glyph_coverage(boot_fonts['BD11.mfn'], main[:211] + main[2030:2034] + modal + trc),
            'boot_bd12_modal_trc': glyph_coverage(boot_fonts['BD12.mfn'], modal + trc),
            'frontend_bd11_main_trc': glyph_coverage(front_fonts['BD11.mfn'], main + trc),
            'frontend_bd12_main_trc': glyph_coverage(front_fonts['BD12.mfn'], main + trc),
        }
        report['glyph_coverage']['frontend_event_headings'] = {
            name: glyph_coverage(front_fonts[name], event_headings + backend_headings)
            for name in ('HD13.mfn', 'HD14.mfn')
        }
        frontend_body = font_codec.parse_fntm_full(unwrap(front_fonts['BD11.mfn'])[0])
        frontend_glyphs = {r['ch']: r for r in frontend_body['recs']}
        for i in FRONTEND_DIALOG_ROWS:
            assert len(main[i].splitlines()) == 1
            metrics = line_metrics(main[i], frontend_glyphs)
            assert max(metrics['ink_right_px'], metrics['px']) <= FRONTEND_DIALOG_PX, (i, metrics)
        network_fonts = {path: members(read_file(dest, new[outer + path][0]))[0] for path in NETCORE_BOOT}
        network_fonts[FRONTEND] = front_fonts
        report['glyph_coverage']['network_body'] = {
            f'{path}::{name}': glyph_coverage(fonts[name], tables['netcore'])
            for path, fonts in network_fonts.items()
            for name in fonts if name.lower() in ('online_body.mfn', 'online_bodydark.mfn', 'espntkr.mfn')
        }
        wrap_audit = json.loads((output / 'wrap-audit.json').read_text(encoding='utf-8'))
        if any(e['table'] == 'main' and e['index'] == 1903 for e in wrap_audit.get('editorial_exceptions', [])):
            assert main[1903] == '\u827e\u8fea'
            assert main[2290:2294] == [f'\u73a9\u5bb6 {i}' for i in range(1, 5)]
            wingmen = [main[i] for i in (*HUD_ALERT_ROWS, 1576, 1577, 1578, 1768, 1903, 2397, 2398, 2399)]
            for copy in (1, 2):
                race_fonts = members(read_file(dest, new[f'{outer}hud/copy{copy}/hudenglish.viv'][0]))[0]
                for name in ('nfsHudMain.mfn', 'nfsHudSecondary.mfn'):
                    report['glyph_coverage'][f'hud_copy{copy}_{name}'] = glyph_coverage(race_fonts[name], wingmen)
        body = font_codec.parse_fntm_full(unwrap(boot_fonts['BD11.mfn'])[0])
        body_glyphs = {r['ch']: r for r in body['recs']}
        for c in '\u9009\u62e9\u8fd4\u56de':
            glyph = body_glyphs[ord(c)]
            x, y, w, h = (glyph[key] for key in ('x', 'y', 'w', 'h'))
            indices = np.unique(body['atlas'][y:y + h, x:x + w])
            assert {body['pal'][i][3] for i in indices} == {0, 255}, c
        measured_boxes = ((CIS_ROWS, CIS_WIDTH), (PAUSE_OPTION_ROWS, PAUSE_OPTION_WIDTH), (CIS_LABEL_ROWS, 72),
                          (EVENT_DESCRIPTION_ROWS, EVENT_DESCRIPTION_PX), (FAQ_DESCRIPTION_ROWS, FAQ_DESCRIPTION_PX),
                          (NATIVE_DIALOG_ROWS, NATIVE_DIALOG_PX))
        for rows, limit in measured_boxes:
            for i in rows:
                lines = main[i].rstrip().splitlines()
                if i in CIS_ROWS:
                    assert len(lines) <= CIS_LINES, i
                for line in lines:
                    metrics = line_metrics(line, body_glyphs)
                    assert max(metrics['ink_right_px'], metrics['px']) <= limit, (i, metrics, line)
        for fonts in (boot_fonts, front_fonts):
            for name in ('HD13.mfn', 'HD14.mfn'):
                heading = font_codec.parse_fntm_full(unwrap(fonts[name])[0])
                aligned = [(r['yoff'], r['h']) for r in heading['recs'] if chr(r['ch']) in main[122]]
                assert len(aligned) == len(set(main[122])) and len(set(aligned)) == 1 and aligned[0][1] == 13, (name, aligned)
        info = font_codec.parse_fntm_full(unwrap(boot_fonts['HD13.mfn'])[0])
        glyph = next(r for r in info['recs'] if r['ch'] == 0x7f6e)
        x, y = glyph['x'], glyph['y']
        assert (glyph['w'], glyph['h']) == (13, 13)
        top_middle = info['atlas'][y + 1, x + 1:x + 12]
        assert [info['pal'][i][3] for i in top_middle].count(0) == 7, 'Closed counters in 置'
        adv = {r['ch']: r['adv'] for r in info['recs']}
        for i in range(10):
            name = f'psp_game/usrdir/video/video_{i:02}'
            if name + 'english.loc' not in new:
                continue
            texts = read_loc_bytes(read_file(dest, new[name + 'english.loc'][0]))
            rows = list(csv.reader(read_file(dest, new[name + '.stf'][0]).decode('ascii').splitlines(), delimiter='\t'))
            frames = [(int(r[0]), int(r[1])) for r in rows[1:]]
            assert all(len(r) == 13 for r in rows) and frames[0][0] == 0
            assert all(a[0] < b[0] for a, b in zip(frames, frames[1:]))
            assert set(idx for _, idx in frames) == set(range(len(texts)))
            widths = [sum(adv[ord(c)] for c in line) for text in texts for line in text.splitlines()]
            assert widths and max(widths) <= int(rows[1][4]), (name, max(widths))
            report['subtitles'][name] = {'cues': sum(bool(t) for t in texts), 'events': len(frames), 'width_px_max': max(widths)}
        report['original_records'] = len(old)
        report['added_records'] = len(new.keys() - old.keys())
        allowed = [(sector * SECTOR + 80, sector * SECTOR + 88) for sector, _ in descriptors]
        allowed += [(r['rec_fields_off'], r['rec_fields_off'] + 16) for key in staged.keys() & old.keys() for r in old[key]]
        if report['added_records']:
            rec = old['psp_game/usrdir/video/video_00.stf'][0]
            video_directory = (rec['rec_fields_off'] // SECTOR) * SECTOR
            allowed.append((video_directory, video_directory + SECTOR))
        src.seek(0)
        dest.seek(0)
        original_hash = hashlib.sha256()
        offset = 0
        for original in iter(lambda: src.read(8 * 1024 * 1024), b''):
            original_hash.update(original)
            new_bytes = bytearray(dest.read(len(original)))
            for start, end in allowed:
                lo = max(0, start - offset)
                hi = min(len(original), end - offset)
                if lo < hi:
                    new_bytes[lo:hi] = original[lo:hi]
            assert new_bytes == original, f'Unexpected change in original ISO sectors at {offset:#x}'
            offset += len(original)
        report['original_iso_sha256'] = original_hash.hexdigest()
        report['original_prefix_bytes_verified'] = offset
    with iso.open('rb') as stream:
        digest = hashlib.sha256()
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b''):
            digest.update(chunk)
    report['sha256'] = digest.hexdigest()
    (output / 'iso-verification.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(f"Verified {len(staged)} payloads, {len(report['unchanged_video'])} original PMFs, "
          f"{len(report['subtitles'])} subtitle tracks, SHA-256 {report['sha256']}")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path, default=HERE / 'candidate-subtitles', nargs='?')
    verify(parser.parse_args().output)
