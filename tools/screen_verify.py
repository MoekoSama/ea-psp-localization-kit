"""Read the candidate atlas pixels back from each independently packaged slot."""
import json
import struct
from PIL import Image
import numpy as np
from offline_build import OUT, POOLS, PREFIX, ROOT, WORK, chars, ext, members, fc, sc


def check_languages(elf):
    # Execute the patched comparison chain for every valid language index.
    def word(pc):
        return struct.unpack_from('<I',elf,pc+256)[0]
    assert word(0x413748)==0xa2854 and word(0x413748+44)==0xa2854
    for language in range(12):
        pc = 0x1bad90
        regs = {0:0,19:8}
        while pc < 0x1baddc:
            w = word(pc)
            rs,rt,imm = (w>>21)&31, (w>>16)&31, w&65535
            pc += 4
            if w == 0x0c0289ea:
                regs[2] = language if language != 11 else 0
                pc += 4
            elif w>>26 == 13:
                regs[rt] = regs[rs] | imm
            elif w>>26 == 9:
                regs[rt] = regs[rs] + (imm-65536 if imm>=32768 else imm)
            else:
                assert word(pc)==0
                taken = (regs[rs]>=0 if w>>26==1 and rt==1 else
                         regs[rs]==regs[rt] if w>>26==4 else regs[rs]!=regs[rt])
                pc += 4*imm if taken else 4
        assert (pc==0x1baddc) == (language in (0,7,8,9,10,11))


def check_shift():
    iso = OUT/'shift_CHS.iso'
    _,fm = ext.read_iso_index(iso)
    x,y = [fm[PREFIX+k][1]*2048 for k in ('data.fxp','data1.fxp')]
    with iso.open('rb') as f, next(ROOT.glob('*Shift*.iso')).open('rb') as original:
        idx = sc.parse_fxp_index(f,x)['by_lower']
        old = sc.parse_fxp_index(original,x)['by_lower']
        assert idx.keys()==old.keys()
        for k in idx:
            if not k.endswith('.pmf'):
                continue
            assert idx[k]['sector']==old[k]['sector'] and idx[k]['vol']==old[k]['vol']
            movie = sc.read_fxp_member(f,x,y,idx[k])
            if k=='ovid/intro.pmf':
                assert movie==(WORK/'bug_review/tour.pmf').read_bytes()
            else:
                assert movie==sc.read_fxp_member(original,x,y,old[k])
        face=sc.parse_neko_font(sc.read_fxp_member(f,x,y,idx['frontend/japanfont.arena']))
        texts=[r['text'] for r in sc.parse_shift_strings(sc.read_fxp_member(f,x,y,idx['language/strings/mainus.bin']))['records']]
        assert len(texts[747].splitlines())==len(texts[1777].splitlines())==2
        cmap=dict(face['cmap'])
        alpha=np.array(face['clut'])[:,3][face['atlas']]
        for c in chars(texts):
            r=face['glyphs'][cmap[ord(c)]]
            left,top=int(round(r['x']+r['xb'])),int(round(r['y']-r['yb']))
            gw,gh=int(round(r['w'])),int(round(r['h']))
            tile=alpha[top:top+gh,left:left+gw]
            assert tile.shape==(gh,gw) and tile.any(),(c,r)
            # Verify clean 1px transparent gutters around [x+xb .. x+xb+w]: if bearing offset were wrong,
            # the glyph's own left/right stroke would spill into the gutter at left-1 or left+gw!
            if ord(c) >= 0x2E80:
                assert (left == 0 or not alpha[top:top+gh, left-1].any()) and (left+gw >= face['tex_w'] or not alpha[top:top+gh, left+gw].any()), ('gutter/bearing clip', c, r)
            if c in '《〈「『【（':
                assert r['xb']==0
        return [len(chars(texts)),face['tex_h'],face['line_h']]


def verify():
    result = {}
    samples = []
    for g in POOLS:
        p = OUT/(g+'_CHS.iso')
        _,fm = ext.read_iso_index(p)
        doc = json.loads((WORK/'translated'/f'{g}_text.json').read_text('utf8'))
        with p.open('rb') as f:
            def read(k):
                return ext.read_iso_file(f,fm,k)
            if g=='undercover':
                check_languages(read('psp_game/sysdir/eboot.bin'))
            tables = {t['name']:ext.parse_ea_loc(read(t['sources']['en'].lower()))['rows'] for t in doc['tables']}
            corpus = [s for k,t in tables.items() if k!='netcore' for s in t]
            subs = [s for k in fm if '/video/' in k and k.endswith('english.loc') for s in ext.parse_ea_loc(read(k))['rows']]
            for k in fm:
                if not k.endswith(('realfonts.viv','hudenglish.viv','hudeng_us.viv','fontbootup.viv','loadingbootup.viv','netcoreadhocboot.viv','netcoreinetboot.viv')):
                    continue
                for name,data in members(read(k)).items():
                    if not name.endswith('.mfn'):
                        continue
                    if name == 'auxgraph.mfn' or (name != 'online_body.mfn' and '/netcore/' in k):
                        continue
                    t = fc.parse_fntm_full(data)
                    records = {chr(r['ch']):r for r in t['recs']}
                    if not any('\u4e00'<=c<='\u9fff' for c in records):
                        continue
                    needed = chars(tables['netcore'] if '/netcore/' in k else corpus + (subs if name in ('hd13.mfn','myriadpro-regular12.mfn','myriadpro-bold15.mfn') and 'hudenglish' not in k else []))
                    assert t['tex_h']<=512 and t['tex_w']<=512
                    alpha = np.array(t['pal'])[:,3][t['atlas']]
                    for c in needed:
                        r = records[c]
                        x,y,w,h = (r[a] for a in ('x','y','w','h'))
                        assert alpha[y:y+h,x:x+w].any(), (g,k,name,c)
                        if '\u4e00'<=c<='\u9fff':
                            min_yo = -2 if (g=='prostreet' and name in ('nfs4_body_11.mfn','nfs4_oblique_11.mfn','nfs4_info_9.mfn','nfs4_selection_13.mfn','nfs4_title_15.mfn')) else 0
                            assert min_yo<=r['yoff'] and r['yoff']+h<=t['line_h'], (g,k,name,c,r)
                            if g=='prostreet' and name=='nfs4_info_9.mfn':
                                assert r['yoff']+h<=9, ('HUD Nfs4_info_9 too low, would hit /9 at y=9',c,r)
                    result[g+'/'+k+'/'+name] = [len(needed),t['tex_h'],t['line_h']]
                    if 'bootup' in k:
                        if name=='fsblack14.mfn':
                            lines = tables['main'][2348].splitlines()+['氮气 刹车 / 倒车 手刹 暂停 圈数']
                        elif name=='nfs4_body_11.mfn':
                            lines = tables['main'][1017].splitlines()+tables['main'][1657].splitlines()
                        elif name=='myriadpro-bold15.mfn':
                            lines = ['暂停菜单  选项  音乐音量  警用无线电语音','热门车奖励  赛事总悬赏  生涯总价值']
                        else:
                            continue
                        for line in lines:
                            samples.append(fc.render_text_sample(data,line).crop((0,4,330,4+t['line_h'])))
                        samples.append(Image.new('RGBA',(330,10),'black'))
    result['shift/JapanFont.arena'] = check_shift()
    preview = Image.new('RGBA',(330,sum(s.height for s in samples)),'black')
    y = 0
    for sample in samples:
        preview.paste(sample,(0,y))
        y += sample.height
    preview.resize((660,y*2),Image.Resampling.NEAREST).save(OUT/'font-preview.png')
    (OUT/'font-audit.json').write_text(json.dumps(result,indent=2),encoding='utf8')
    print(len(result),'packed font slots passed')


if __name__=='__main__':
    verify()
