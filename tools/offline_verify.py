"""Independent readback of packed text, subtitle tracks, and unchanged ISO extents."""
import json
import re
import shutil
import struct

from offline_build import OUT, ROOT, WORK, POOLS, PREFIX, digest, ext, sc
from offline_text import CONTROL
from offline_build import STAGE
from screen_fixes import screen_rows, subtitle_gate


def check(expected, actual, key):
    assert re.sub(r'\s+', '', expected) == re.sub(r'\s+', '', actual), (key, expected, actual)
    def tokens(s):
        return [v for v in CONTROL.findall(s) if v.strip('\r\n')]
    assert tokens(expected) == tokens(actual), (key, expected, actual)


def verify(game):
    out = OUT/(game+'_CHS.iso')
    src = next(ROOT.glob('*'+game.replace('_',' ')+'*.iso'))
    doc = json.loads((WORK/'translated'/f'{game}_text.json').read_text('utf8'))
    _, before = ext.read_iso_index(src)
    sfo, fm = ext.read_iso_index(out)
    assert sfo['DISC_ID'] == doc['disc_id'] and before.keys() <= fm.keys()
    changed = [k for k in fm if k not in before or fm[k][1:] != before[k][1:]]
    count = cues = tracks = 0
    with out.open('rb') as f, src.open('rb') as original:
        def read(k):
            return ext.read_iso_file(f, fm, k)
        for k in changed:
            assert fm[k][1] % 16 == 0 or game == 'shift' and k == PREFIX+'data.fxp'
            assert not k.endswith('.pmf')
        if game in POOLS:
            elf = bytearray(read('psp_game/sysdir/eboot.bin'))
            if game == 'undercover':
                subtitle_gate(elf, reverse=True)
            for va, old, new, _ in POOLS[game][1]:
                assert struct.unpack_from('<I', elf, va+256)[0] == 0x3c060000+new
                struct.pack_into('<I', elf, va+256, 0x3c060000+old)
            assert elf == (WORK/'eboots'/f'{game}_boot.bin').read_bytes()
        for t in doc['tables']:
            if game == 'shift':
                start, end = [fm[PREFIX+k][1]*2048 for k in ('data.fxp','data1.fxp')]
                idx = sc.parse_fxp_index(f, start)['by_lower']
                versions = []
                for region in ('us','uk'):
                    raw = sc.read_fxp_member(f, start, end, idx['language/strings/main'+region+'.bin'])
                    versions.append([r['text'] for r in sc.parse_shift_strings(raw)['records']])
            else:
                versions = [ext.parse_ea_loc(read(t['sources']['en'].lower()))['rows']]
            for texts in versions:
                for row, text in zip(screen_rows(game, t), texts, strict=True):
                    check(row['zh'] or row.get('en',row.get('en_us')), text, row['stable_id'])
            count += len(texts)
        for srt in sorted((WORK/'listening'/game).glob('*.srt')):
            stem = PREFIX+'video/'+srt.stem
            assert stem+'.pmf' in before
            rows = ext.parse_ea_loc(read(stem+'english.loc'))['rows']
            table = [r.split('\t') for r in read(stem+'.stf').decode('ascii').splitlines()[1:]]
            assert all(len(r)==13 for r in table)
            assert [int(r[1]) for r in table if int(r[1])] == list(range(1,len(rows)))
            frames = [int(r[0]) for r in table]
            assert frames == sorted(frames) and not rows[0]
            schedule = {0: 0}
            def frame(stamp):
                h, m, s, ms = map(int, re.split('[:,]', stamp))
                return round((((h*60+m)*60+s)*1000+ms)*30000/1001000)
            for block, line in zip(srt.read_text('utf8').strip().split('\n\n'), rows[1:], strict=True):
                index, timing, _ = block.split('\n',2)
                start, end = map(frame, timing.split(' --> '))
                schedule[start] = int(index)
                schedule[end] = 0
                check(block.split('\n',2)[2], line, stem)
                cues += 1
            assert sorted(schedule.items()) == [(int(r[0]),int(r[1])) for r in table], stem
            dest = OUT/'Subtitles'/game
            dest.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(srt, dest/srt.name)
            tracks += 1
        assert tracks == {'undercover':18,'prostreet':13}.get(game,0)
        for k, (_,lba,size) in before.items():
            if k in changed:
                continue
            f.seek(lba*2048)
            original.seek(lba*2048)
            while size:
                n = min(size, 4<<20)
                assert len(buf := f.read(n)) == n and buf == original.read(n), k
                size -= n
    if game == 'shift':
        from shift_intro import CUES
        assert (OUT/'Subtitles/shift/intro.srt').read_text('utf8').count(' --> ') == len(CUES)
        tracks, cues = 1, len(CUES)
    metrics = json.loads((STAGE/game/'layout.json').read_text())
    print(game, count, tracks, cues, len(changed), flush=True)
    return dict(sha256=digest(out), bytes=out.stat().st_size, changed=changed, unchanged=len(fm)-len(changed),
                rows=count, tracks=tracks, cues=cues,
                subtitle_format='burned-in' if game=='shift' else 'STF/LOC' if tracks else None,
                measured=len(metrics), added_breaks=sum(r[-1] for r in metrics))


if __name__ == '__main__':
    results = {game: verify(game) for game in (*POOLS, 'shift')}
    (OUT/'report.json').write_text(json.dumps(results, indent=2), encoding='utf8')
    (OUT/'SHA256SUMS.txt').write_text(''.join(f"{r['sha256']}  {g}_CHS.iso\n" for g,r in results.items()), encoding='ascii')
