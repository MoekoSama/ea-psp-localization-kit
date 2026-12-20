"""Build offline candidates from validated D:/text input and original media."""
import hashlib
import json
import re
import struct
import apt_boxes
import sys
from pathlib import Path

from PIL import ImageFont
import build_loc
import build_psp_iso as iso
import build_smoke_isos as smoke
import extract_all_texts as ext
import font_codec as fc
import shift_codec as sc
from screen_fixes import screen_rows, subtitle_gate

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / 'work'
OUT = Path('D:/极品飞车系列/CHS-Offline-R4')
STAGE = WORK/'offline_r4'
PUHUI = Path('E:/Codex/AC1-X360-Localization/AC1_X360_运行审计/subtitle-repair/work/AlibabaPuHuiTi-3-65-Medium.otf')
OUT.mkdir(exist_ok=True)
PREFIX = 'psp_game/usrdir/'


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        while data := f.read(4 << 20):
            h.update(data)
    return h.hexdigest()


def members(blob):
    raw = ext.unwrap_ea(blob)[0]
    return {k.lower().replace('\\', '/'): ext.unwrap_ea(v)[0]
            for k, v in ext.parse_big_mem(raw).items()}


def layout(rows, glyphs, budget, linebreak, boxes=None, faces=None):
    """Measure both pen advance and ink overhang. Keep all authored paragraph breaks."""
    primary = glyphs
    def width(line):
        pen = right = 0
        for ch in line:
            g = glyphs.get(ord(ch), {})
            right = max(right, pen + g.get('xoff', g.get('xb', 0)) + g.get('w', 0))
            pen += g.get('adv', 12)
        return max(pen, right)
    result, audit = [], []
    for r in rows:
        text = r['zh'] or r.get('en', r.get('en_us'))
        parts = re.split(r'(\r\n|\n|\r)', text)
        box = (boxes or {}).get(r['stable_id'],{})
        glyphs = (faces or {}).get(box.get('face'),primary)
        width_cap = box.get('width',budget)
        if r['stable_id'].startswith('shift/main/') and r['index'] == 1777:
            width_cap = 285
        for i in range(0, len(parts), 2):
            line = parts[i]
            if not re.search('[一-鿿]', line) or line.startswith(('#B', '#C', '#A')):
                continue
            adv = {cp:g['adv'] for cp,g in glyphs.items()}
            tokens = {}
            def reserve(m):
                token = chr(0xe600+len(tokens))
                value = m.group()
                tokens[token]=value
                sample='W'*12 if value=='%s' else '888'
                if r['stable_id'].startswith('prostreet/main/1655_') and i==0:
                    sample='88'
                if r['stable_id'].startswith('prostreet/main/1443_'):
                    sample='周末战士'
                adv[ord(token)] = min(width_cap-16,width(sample))
                return token
            source = re.sub(r'%[sDd]',reserve,line)
            limit = width_cap
            while limit >= width_cap - 24:
                candidate = build_loc.wrap_cjk_line(source, adv, limit, fill_width=True)
                if '\r\n' in candidate and len(candidate.split('\r\n')[-1])<=2:
                    candidate=build_loc.wrap_cjk_line(source,adv,limit,fill_width=False)
                for code,value in tokens.items():
                    candidate=candidate.replace(code,value)
                longest = max(map(width, candidate.split('\r\n')))
                if longest <= width_cap:
                    break
                limit -= 4
            assert re.sub(r'\s+', '', candidate) == re.sub(r'\s+', '', line), r['stable_id']
            assert longest <= width_cap, (r['stable_id'], longest, line)
            if box and box['height']<24:
                assert '\n' not in candidate,(r['stable_id'],candidate)
            parts[i] = candidate.replace('\r\n', linebreak)
            audit.append([r['stable_id'], width(line), longest, width_cap, candidate.count('\n')])
        result.append(''.join(parts))
    return result, audit


def chars(texts):
    return sorted({c for s in texts for c in s if c.isprintable() and not c.isspace()})


def make_font(name, raw, texts, size, bold=False, min_y=0, max_lh=None, rise=0):
    needed = chars(texts)
    for px in range(size, 9, -1):
        font = ImageFont.truetype(str(PUHUI if bold else smoke.SIMSUN), px)
        overrides = {}
        fallback = ImageFont.truetype(str(smoke.SIMSUN if bold else PUHUI), px)
        symbols = ImageFont.truetype('C:/Windows/Fonts/seguisym.ttf', px)
        missing = bytes(font.getmask(chr(65535)))
        for c in needed:
            mask = font.getmask(c)
            if c in '►☺♪♭':
                overrides[c] = symbols
            elif not mask.getbbox() or bytes(mask) == missing:
                overrides[c] = fallback
        line_height = fc.parse_fntm_full(raw)['line_h']
        lh_ovr = max_lh if max_lh is not None else max(line_height, px+2)
        blob, stats = fc.rebuild_with_charset(raw, needed, font, pad=1, center_to_caps=True, font_overrides=overrides,
                                              line_h_override=lh_ovr,
                                              min_new_ink_y=min_y,
                                              heading_rise=rise,
                                              fallback_font=fallback)
        if stats['tex_h'] <= 512:
            smoke.verify_font_coverage(name, texts, {name: blob})
            print(name, len(raw), len(blob), px, stats['tex_h'], f'min_y={min_y}')
            return blob
    raise ValueError(name)


def shift(src, stream, fm, rows, out):
    x, y = [fm[PREFIX + k][1] * 2048 for k in ('data.fxp', 'data1.fxp')]
    stream.seek(x + fm[PREFIX+'data.fxp'][2])
    assert not any(stream.read(y-stream.tell()))
    idx = sc.parse_fxp_index(stream, x)
    tpl = sc.read_fxp_member(stream, x, y, idx['by_lower']['frontend/japanfont.arena'])
    corpus = [r['zh'] or r['en_us'] for r in rows]
    for px in (13, 12, 11):
        try:
            font, stats = sc.rebuild_neko_font_with_charset(
                tpl, chars(corpus), ImageFont.truetype(str(PUHUI), px),
                fallback_font=ImageFont.truetype(str(smoke.SIMSUN), 12), pad=2, drop_orig_cjk=True)
            break
        except AssertionError as exc:
            if 'overflow' not in str(exc) or px == 11:
                raise
    rep = sc.parse_neko_font(font)
    assert len(font) < 0x38000
    print('JapanFont', len(font), px, stats)
    glyphs = {cp: rep['glyphs'][gi] for cp, gi in rep['cmap']}
    fields=[]
    for k,entry in idx['by_lower'].items():
        if not k.startswith('frontend/') or not k.endswith('.arena'):
            continue
        raw=sc.read_fxp_member(stream,x,y,entry)
        if b'Apt Data' not in raw:
            continue
        for m in re.finditer(bytes.fromhex('0200000043658709'),raw):
            left,top,right,bottom,px=struct.unpack_from('<4f12xf',raw,m.end())
            if 4<right-left<1500 and 4<bottom-top<1000:
                fields.append(dict(asset=k,offset=m.start(),rect=[left,top,right,bottom],size=px,
                                   width=int(right-left-4),height=int(bottom-top-4)))
    dialog=max((r for r in fields if r['asset']=='frontend/c_dialog.arena'),key=lambda r:r['height'])
    chosen={r['stable_id']:dict(dialog,via='category',face='JapanFont') for r in rows
            if re.search('确认|确定|是否|请勿|失败|无法|自动保存|已损坏|断开连接|记忆棒|光盘|休眠|涂装|被移除|已打开',r['zh'])}
    (STAGE/'shift/boxes.json').write_text(json.dumps(dict(fields=fields,selected=chosen)),encoding='utf8')
    texts, audit = layout(rows, glyphs, 284, '\r\n', boxes=chosen)
    movie = (WORK/'bug_review/tour.pmf').read_bytes()
    smoke.build_shift(translated=texts, font=font, output=out, intro=movie)
    from shift_intro import CUES, stamp
    dest=OUT/'Subtitles/shift'
    dest.mkdir(parents=True,exist_ok=True)
    (dest/'intro.srt').write_text('\n'.join(f'{i}\n{stamp(a)} --> {stamp(b)}\n{s}\n'
        for i,(a,b,s) in enumerate(CUES,1)),encoding='utf8')
    return audit


POOLS = {
    'underground_rivals': ('22aaf00bb27372aa73ed3de9733c80a13cc7a563fdffdf949024afdb50129690',
                           [(0xb12f4, 2, 6, 0x24c65400)]),
    'prostreet': ('87678b365dd22ac219ba56fc4c199ca24574eb113678049c5321dc9136c39ea0',
                  [(0x16a2b4, 3, 15, 0x24c6bc00)]),
    'undercover': ('4226efedd1f6421e6b869bdd8c1c37f5deed3e8c2655dd0bf08476b64a2ba8ce',
                   [(0x145b94, 3, 12, 0x24c6bc00), (0xa01dc, 56, 62, None)]),
}


def patch_pools(slug, stage, f, fm):
    sha, sites = POOLS[slug]
    base = WORK/'eboots'
    data = bytearray((base/f'{slug}_boot.bin').read_bytes())
    assert hashlib.sha256(data).hexdigest() == sha
    assert ext.read_iso_file(f, fm, 'psp_game/sysdir/eboot.bin') == (base/f'{slug}_eboot_enc.bin').read_bytes()
    assert struct.unpack_from('<III', data, struct.unpack_from('<I', data, 28)[0]) == (1, 256, 0)
    sysdir = stage/'SYSDIR'
    sysdir.mkdir(exist_ok=True)
    if slug == 'underground_rivals':
        assert ext.read_iso_file(f, fm, 'psp_game/sysdir/boot.bin') == data
    for va, old, new, low in sites:
        offset = va + 256
        assert struct.unpack_from('<I', data, offset)[0] == 0x3c060000 + old
        if low:
            assert struct.unpack_from('<I', data, offset+24)[0] == low
        struct.pack_into('<I', data, offset, 0x3c060000 + new)
    if slug == 'undercover':
        subtitle_gate(data)
    (sysdir/'EBOOT.BIN').write_bytes(data)
    if slug == 'underground_rivals':
        (sysdir/'BOOT.BIN').write_bytes(data)


def ea(slug, src, f, fm, tables, out, stage):
    patch_pools(slug, stage, f, fm)
    ur = slug == 'underground_rivals'
    pro = slug == 'prostreet'
    patch, audit = {}, []
    def read(k):
        return ext.read_iso_file(f, fm, PREFIX+k)
    def pack(path, changes):
        patch[path], info = smoke.repack_ea_container(read(path), changes)
        print(path, info['orig'], info['built'], info['new_align'])
    def values(table):
        return [r['zh'] or r['en'] for r in table['strings']]
    main = values(tables['main'])
    trc = [s for name,t in tables.items() if name.startswith('trc') for s in values(t)]
    video = WORK/'listening'/'native'/slug/'video'
    subs = [s for path in video.glob('*.loc') for s in ext.parse_ea_loc(path.read_bytes())['rows']]
    if not ur:
        assert len(list(video.glob('*.loc'))) == (13 if pro else 18)
    core = main + trc
    subtitle_faces = {'hd13'} if pro else {'myriadpro-regular12', 'myriadpro-bold15'}
    front = 'frontend/fe2be/fonts/realfonts.viv' if ur else 'frontend/fonts/realfonts.viv'
    rf = members(read(front))
    if ur:
        names = ['fsblack14','fsblack18','transmission18','franklingothicdemi11']
    elif pro:
        names = ['nfs4_body_11','nfs4_selection_13','nfs4_title_15','nfs4_info_9','hd13','bd11']
    else:
        names = ['myriadpro-regular12','myriadpro-bold15','myriadpro-regular20']
    repl = {}
    for i, stem in enumerate(names):
        name = stem + '.mfn'
        if pro and stem == 'nfs4_info_9':
            # Dedicated compact 10px PuHui for ProStreet Nfs4_info_9 (HUD M_Gate '检查点' above '/9' + TrackSelect header)
            repl[name] = make_font(name, rf[name], core, 10, bold=True, min_y=-2, max_lh=10, rise=1)
            continue
        bold = i > 0 and stem not in ('bd11','franklingothicdemi11','nfs4_info_9')
        min_y = (-2 if pro and stem == 'nfs4_body_11' else
                 -1 if pro and stem in ('nfs4_selection_13','nfs4_title_15') else 0)
        if stem in subtitle_faces:
            repl[name] = make_font(name, rf[name], core + subs, 12, stem == 'myriadpro-bold15', min_y=min_y)
        else:
            repl[name] = make_font(name, rf[name], core, 13 if bold else 12, bold, min_y=min_y)
    if not ur:
        sample = WORK/'smoke_assets'/slug/'USRDIR'/front
        ft_txt = members(sample.read_bytes())['fonttable.txt'].decode('latin1')
        if pro:
            # Route Nfs4_info_9 to our dedicated 10px Nfs4_info_9.mfn so TrackSelect header centers cleanly!
            lines = []
            for ln in ft_txt.splitlines(True):
                if ln.lstrip().lower().startswith('nfs4_info_9,'):
                    ln = 'Nfs4_info_9,\t\t9,\tNfs4_info_9,\t\t9,\t1.0, 4.0,\t1.0, 1.0,\t0.0, 0.0,\t0\r\n'
                lines.append(ln)
            ft_txt = ''.join(lines)
        repl['fonttable.txt'] = ft_txt.encode('latin1')
    pack(front, repl)
    if ur:
        pack(front.replace('fe2be','be2fe'), repl)
    body = fc.parse_fntm_full(repl[names[0]+'.mfn'])
    body_map = {r['ch']:r for r in body['recs']}
    boxes=apt_boxes.inventory(f,fm)
    chosen=apt_boxes.resolve(slug,tables,boxes,repl.get('fonttable.txt',rf['fonttable.txt']))
    (stage/'boxes.json').write_text(json.dumps(dict(fields=boxes,selected=chosen),ensure_ascii=False),encoding='utf8')
    faces={k:{r['ch']:r for r in fc.parse_fntm_full(v)['recs']} for k,v in repl.items() if k.endswith('.mfn')}
    path = 'hud/loadingbootup.viv' if ur else 'hud/fontbootup.viv'
    fb = members(read(path))
    bn = (names[:2] if ur else names+['nfs4_oblique_11'] if pro
          else names+['myriadpro-regular14','myriadpro-regular15'])
    changes = {}
    for stem in bn:
        key = stem+'.mfn'
        if pro and stem == 'nfs4_info_9':
            # HUD RaceStatus font_id=3 (M_Gate '检查点'): keep ink bottom <= 8 so it clears yellow '/9' at y=9!
            changes[key] = make_font('boot/'+key, fb[key], core, 10, bold=True, min_y=-2, max_lh=10, rise=1)
            continue
        corpus = core + (subs if stem in subtitle_faces else [])
        min_y = (-2 if pro and stem in ('nfs4_body_11','nfs4_oblique_11') else
                 -1 if pro and stem in ('nfs4_selection_13','nfs4_title_15') else 0)
        changes[key] = make_font('boot/'+key, fb[key], corpus, 12, stem in ('myriadpro-bold15','nfs4_title_15'), min_y=min_y)
    pack(path, changes)
    hud = 'hud/hudenglish.viv' if ur else 'hud/copy1/'+('hudeng_us.viv' if pro else 'hudenglish.viv')
    hud_fonts = members(read(hud))
    changes = {}
    for key, raw in hud_fonts.items():
        if key.endswith('.mfn') and key not in ('scoreboard.mfn','kroeger8.mfn'):
            changes[key] = make_font('hud/'+key, raw, core, 13 if ur or pro else 12, ur or pro)
    pack(hud, changes)
    if not ur:
        pack(hud.replace('copy1','copy2'), changes)
    for name, table in tables.items():
        k = table['sources']['en'].lower().removeprefix(PREFIX)
        parsed = ext.parse_ea_loc(read(k))
        assert parsed['rows'] == [r['en'] for r in table['strings']]
        if name == 'netcore':
            netpaths = ['netcore/netcore'+s+'boot.viv' for s in ('adhoc','inet')]
            net = members(read(netpaths[0]))
            key = 'online_body.mfn'
            font = make_font('net/'+key, net[key], values(table), 12)
            mapping = {r['ch']:r for r in fc.parse_fntm_full(font)['recs']}
        else:
            mapping = body_map
        default_cap = (212 if pro else 202) if name == 'main' else 252
        texts, metrics = layout(table['strings'], mapping, default_cap, '\n',boxes=chosen,faces=faces if name!='netcore' else None)
        audit.extend(metrics)
        patch[k] = ext.build_ea_loc(parsed, texts)
        assert ext.parse_ea_loc(patch[k])['rows'] == texts
        if name == 'netcore':
            for path in netpaths:
                original = members(read(path))
                table_lines = original['fonttable.txt'].decode('latin1').splitlines(True)
                for i, line in enumerate(table_lines):
                    cols = line.split(',')
                    if len(cols) >= 11 and cols[0].strip().lower().startswith(('online_body','online_header')):
                        cols[2:4] = ['online_body','11']
                        cols[6:8] = ['1.0','1.0']
                        table_lines[i] = ','.join(cols)
                pack(path, {Path(k).name:patch[k], key:font, 'fonttable.txt':''.join(table_lines).encode('latin1')})
    if not ur:
        for bundle in ('bundle/bootbundle.viv','bundle/be_to_febundle.viv'):
            keys = members(read(bundle))
            changes = {k:v for k,v in patch.items() if k in keys}
            assert len(changes) == (4 if 'bootbundle' in bundle else 2)
            pack(bundle, changes)
    for path, blob in patch.items():
        smoke.save_asset(stage, path, blob)
    iso.patch_psp_iso(src, stage, out, label=slug)
    if not ur:
        from offline_video import add_video
        target = stage/'listening_video'
        target.mkdir(exist_ok=True)
        subtitle_font = 'hd13.mfn' if pro else 'myriadpro-regular12.mfn'
        glyphs = {r['ch']:r for r in fc.parse_fntm_full(members(patch['hud/fontbootup.viv'])[subtitle_font])['recs']}
        for p in video.iterdir():
            data = p.read_bytes()
            if p.suffix == '.loc':
                parsed = ext.parse_ea_loc(data)
                rows = [dict(zh=s, en=s, stable_id=p.stem+str(i)) for i,s in enumerate(parsed['rows'])]
                texts, metrics = layout(rows, glyphs, 400, '\r\n')
                audit.extend(metrics)
                data = ext.build_ea_loc(parsed, texts)
                assert ext.parse_ea_loc(data)['rows'] == texts
            (target/p.name).write_bytes(data)
        add_video(out, target)
    return audit

def build(slug):
    doc = json.loads((WORK/'translated'/f'{slug}_text.json').read_text('utf8'))
    src = next(ROOT.glob('*'+slug.replace('_',' ')+'*.iso'))
    assert digest(src) == doc['source_iso_sha256'].lower()
    sfo, fm = ext.read_iso_index(src)
    assert sfo['DISC_ID'] == doc['disc_id']
    tables = {t['name']:t for t in doc['tables']}
    for table in tables.values():
        table['strings'] = screen_rows(slug, table)
    stage = STAGE/slug
    stage.mkdir(parents=True, exist_ok=True)
    out = OUT/(slug+'_CHS.iso')
    with src.open('rb') as f:
        if slug == 'shift':
            audit = shift(src, f, fm, tables['main']['strings'], out)
        else:
            audit = ea(slug, src, f, fm, tables, out, stage)
    (stage/'layout.json').write_text(json.dumps(audit), encoding='utf8')
    print('DONE', out, digest(out))


if __name__ == '__main__':
    for game in sys.argv[1:]:
        build(game)
