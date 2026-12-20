from nfs6_trace import *
import apt_boxes,shift_codec as sc
from nfs6_memory import entries,digest
from atlas_compact import crop
import sys
display='--display' in sys.argv
if display:
    from nfs6_display import out
result={}
def chars(t):return set(re.findall('[\u3400-\u9fff\u3001-\u303f\uff01-\uff60]',t))
def compare(x,y,key):
    x,a=ext.unwrap_ea(x);y,b=ext.unwrap_ea(y)
    assert a==b,key
    if x==y:return
    if x[:4]==b'BIGF':
        for (n,u),(m,v) in zip(entries(x)[0],entries(y)[0],strict=True):
            assert n==m
            if u!=v:compare(u,v,key+'::'+n)
        return
    assert x[:4]==y[:4]==b'FntM',key
    g,h=map(fc.parse_fntm_full,(x,y))
    for k in ('pal','kerning','line_h','stride','sub0','tex_w'):assert g[k]==h[k]
    for r,t in zip(g['recs'],h['recs'],strict=True):
        assert dict(r,x=t['x'],y=t['y'])==t and crop(g,r).tobytes()==crop(h,t).tobytes()
    stats['repacked'][key]=len(g['recs'])
for p in sorted(out.glob('*_CHS.iso')):
    game=p.stem[:-4]
    stats=result[game]=dict(repacked={},slots={},bad=[],missing=[],bound=0,unbound=[])
    meta=json.loads((out/('display.json' if display else 'memory.json')).read_text())[p.name]
    assert digest(p)==meta['sha256']
    with p.open('rb') as f:
        _,fm=collect_iso_files(f)
        def get(k):return read(f,fm[k])
        def raw(k):return ext.unwrap_ea(get(k))[0]
        if display:pass
        elif game in ('carbon','mw'):
            pre=Path('work/glyph_pre2')/p.name
            assert digest(pre)==json.loads((root/'CHS-Offline-NFS2-R2/r2_report.json').read_text())['mw510' if game=='mw' else game]['sha256']
            with pre.open('rb') as old:
                _,of=collect_iso_files(old)
                for k in fm:
                    if k.endswith(('.viv','.loc','.mfn','.bin')):compare(read(old,of[k]),get(k),k)
        elif game=='shift':
            assert meta['sha256']==json.loads((root/'CHS-Offline-R4/report.json').read_text())[game]['sha256']
        else:
            for k in meta['savings']:
                pre=Path('work/offline_r4')/game/k[9:]
                compare(pre.read_bytes(),get(k),k)
        prefix='psp_game/usrdir/'
        tables={}
        fonts={};bind={};allcodes=set()
        if game=='shift':
            x,y=[fm[prefix+s][0]['lba']*2048 for s in ('data.fxp','data1.fxp')]
            idx=sc.parse_fxp_index(f,x)['by_lower']
            def fx(k):return sc.read_fxp_member(f,x,y,idx[k])
            font=sc.parse_neko_font(fx('frontend/japanfont.arena'))
            allcodes=set(map(chr,dict(font['cmap'])))
            stats['slots']['JapanFont']=len(allcodes)
            for r in ['us','uk']:tables[r]=[v['text'] for v in sc.parse_shift_strings(fx('language/strings/main'+r+'.bin'))['records']]
        else:
            for k in fm:
                if k.endswith(('english.loc','eng_us.loc')):tables[k]=ext.parse_ea_loc(raw(k))['rows']
                if not k.endswith(('realfonts.viv','hudenglish.viv','hudeng_us.viv','fontbootup.viv','loadingbootup.viv','backendscreenfonts.viv','netcoreadhocboot.viv','netcoreinetboot.viv')):continue
                for name,v in entries(raw(k))[0]:
                    n=name.lower()
                    b=ext.unwrap_ea(v)[0]
                    if n=='fonttable.txt' and k.endswith('realfonts.viv'):
                        for s in b.decode('latin1').splitlines():
                            c=[a.strip().lower() for a in s.split(',')]
                            if len(c)>=11 and c[1].isdigit():bind[c[0],int(c[1])]=c[2]+'.mfn'
                    if b[:4]!=b'FntM' or b[int.from_bytes(b[48:52],'little')] not in (92,93):continue
                    g=fc.parse_fntm_full(b)
                    alpha=np.array(g['pal'])[:,3][g['atlas']]
                    codes=set()
                    for r in g['recs']:
                        ch=chr(r['ch'])
                        if not chars(ch):continue
                        a,z=r['x'],r['y']
                        if not alpha[z:z+r['h'],a:a+r['w']].any():stats['bad'].append([k,n,ch])
                        else:codes.add(ch)
                    if codes:stats['slots'][k+'::'+n]=len(codes)
                    allcodes.update(codes)
                    if k.endswith('realfonts.viv') and '/be2fe/' not in k:fonts[n]=codes
            rows=tables[prefix+('locale/eng_us.loc' if game=='prostreet' else 'locale/english.loc')]
            ids={f'{h:08X}':i for h,i in ext.parse_ea_idx(raw(prefix+'locale/string.idx'))['pairs']}
            for box in apt_boxes.inventory(f,{k:(None,v[0]['lba'],v[0]['size']) for k,v in fm.items()}):
                i=ids.get(box['hash'])
                if i is None or not chars(rows[i]):continue
                face=bind.get((box['font'].lower(),round(box['size'])))
                if face not in fonts:stats['unbound'].append([box['asset'],i,box['font'],box['size'],face]);continue
                stats['bound']+=1
                missing=chars(rows[i])-fonts[face]
                if missing:stats['missing'].append([box['asset'],i,face,''.join(sorted(missing))])
        stats['rows']=sum(map(len,tables.values()))
        for k,rows in tables.items():
            for i,t in enumerate(rows):
                if '\ufffd' in t or chars(t)-allcodes:stats['bad'].append([k,i,''.join(sorted(chars(t)-allcodes))])
        print(game,stats['rows'],len(stats['slots']),stats['bound'],len(stats['unbound']),len(stats['bad']),stats['bad'][:2],len(stats['missing']),stats['missing'][:2],len(stats['repacked']),flush=True)
(out/'glyph-result.json' if display else Path('work/glyph-result.json')).write_text(json.dumps(result,indent=2,ensure_ascii=False),'utf8')


