import hashlib, json, shutil, struct, sys, zlib
from pathlib import Path
import font_codec as fc, big_parse, refpack
from build_psp_iso import collect_iso_files
sys.path.append(str(Path(__file__).resolve().parents[1]/'examples/carbon-otc'))
from inventory import unwrap, entries

out = Path('D:/极品飞车系列/CHS-Offline-NFS2')
out.mkdir(exist_ok=True)
def crop(f,r):
    x,y=r['x'],r['y']
    return f['atlas'][y:y+r['h'],x:x+r['w']]

def compact(raw):
    f=fc.parse_fntm_full(raw)
    w=f['tex_w']
    if not any(0x4e00<=r['ch']<=0x9fff for r in f['recs']):
        return raw
    shelves=[]
    bottom=1
    tiles={}
    glyphs=[]
    for r in sorted(f['recs'],key=lambda r:(-r['h'],-r['w'],r['ch'])):
        a,b=r['w'],r['h']
        bits=crop(f,r)
        key=a,b,bits.tobytes()
        if not a*b:
            x=y=0
        elif key in tiles:
            x,y=tiles[key]
        else:
            s=max((s for s in shelves if s[0]+a<w),default=None)
            if s is None:
                s=[1,bottom]
                shelves.append(s)
                bottom+=b+1
            x,y=tiles[key]=tuple(s)
            s[0]+=a+1
        glyphs.append(dict(r,x=x,y=y,bits=bits))
    h=bottom+bottom%2
    if h>=f['tex_h']: return raw
    bg=int(f['atlas'][0,0])
    if f['pal'][bg][-1]: return raw
    data=fc.build_fntm_full(dict(f,kerning=f['kerning'].rsplit(b'Buy ERTS',1)[0]),glyphs,w,h,f['pal'],bg)
    g=fc.parse_fntm_full(data)
    for k in ('count','pal','kerning','line_h','stride','sub0','tex_w'):
        assert f[k]==g[k],k
    for r,t in zip(f['recs'],g['recs']):
        assert dict(r,x=t['x'],y=t['y'])==t
        assert crop(f,r).tobytes()==crop(g,t).tobytes()
    return data if len(data)<len(raw) else raw

def process(data,path):
    if path not in paths: return data
    raw,mode=unwrap(data)
    if path.replace(chr(92),'/').lower().endswith('locale/english.loc') and 'netcore' not in path:
        from extract_all_texts import parse_ea_loc
        loc=parse_ea_loc(raw)
        rows=loc['rows']
        edits={1858:'击败对手解锁：'} if tag=='carbon' else {1341:'购入价：',1259:'置换价：',1219:'返还额：',845:'接收EA产品、新闻及活动通知',855:'与EA精选伙伴共享我的信息',854:'请选择要使用的个人档案。\r\n下次登录仍可用其他档案。',1681:'街头追缉最高分：'}
        buf=bytearray(raw)
        for i,t in edits.items():
            start=len(loc['prefix'])
            p=start+struct.unpack_from('<I',raw,start+16+4*i)[0]
            n=len(rows[i].encode('utf-16le'))
            v=t.encode('utf-16le')
            assert len(v)<=n
            buf[p:p+n]=v.ljust(n,bytes(1))
            rows[i]=t
        new=bytes(buf)
        assert parse_ea_loc(new)['rows']==rows
    elif raw.startswith(b'FntM'):
        new=compact(raw)
    elif raw.startswith(b'BIGF'):
        items,align=entries(raw)
        parts=[(k,process(raw[p:p+n],path+'::'+k)) for k,p,n in items]
        if all(v==raw[p:p+n] for (_,v),(_,p,n) in zip(parts,items)): return data
        new=big_parse.build_big(parts,big_parse.parse_big_bytes(raw)[2],align)
        check,al=entries(new)
        assert al>=align and [(k,new[p:p+n]) for k,p,n in check]==parts
    else: return data
    if new==raw: return data
    assert len(new)<=len(raw)
    encoded=new
    if mode=='zlib': encoded=struct.pack('<I',len(new))+zlib.compress(new,9)
    if mode=='refpack': encoded=refpack.recompress(new)
    assert unwrap(encoded)==(new,mode)
    savings[path]=len(raw)-len(new)
    return encoded

def read(f,records):
    r=records[0]
    f.seek(r['lba']*2048)
    return f.read(r['size'])

for tag,pattern in [('carbon','*OTC.iso'),('mw','*5-1-0.iso')]:
    src,=Path('D:/').glob(pattern)
    audit=json.loads(Path('D:/offline-audit',tag+'.json').read_text('utf8'))
    paths={x['path'] for x in audit['changes']}
    savings={}
    dest=out/(tag+'_CHS.iso')
    with src.open('rb') as f:
        assert hashlib.file_digest(f,'sha256').hexdigest()==audit['sha']
        f.seek(0)
        _,files=collect_iso_files(f)
        changes={}
        for k in sorted(paths & files.keys()):
            if not k.endswith(('.viv','.mfn','.loc')): continue
            data=read(f,files[k])
            new=process(data,k)
            if data!=new:
                print(tag,k,len(data)-len(new),savings[k],flush=True)
                assert len(new)<=((len(data)+32767)//32768)*32768
                changes[k]=new
        for key in paths & files.keys():
            if not key.endswith('.viv'): continue
            raw=unwrap(changes.get(key,read(f,files[key])))[0]
            for name,p,n in entries(raw)[0]:
                loose='psp_game/usrdir/'+name.lower().replace(chr(92),'/')
                if loose in changes:
                    assert raw[p:p+n]==changes[loose],loose
        assert changes
        shutil.copyfile(src,dest)
        with dest.open('r+b') as d:
            for k,v in changes.items():
                for r in files[k]:
                    pos=r['lba']*2048
                    assert pos%32768==0
                    assert all(q[0]['lba']*2048>=pos+len(v) for q in files.values() if q[0]['lba']>r['lba'])
                    d.seek(pos)
                    d.write(v+bytes(max(0,r['size']-len(v))))
                    d.seek(r['rec_fields_off']+8)
                    d.write(struct.pack('<I',len(v))+struct.pack('>I',len(v)))
        with dest.open('rb') as d:
            _,after=collect_iso_files(d)
            assert files.keys()==after.keys()
            for k,r in after.items():
                assert all(t['lba']==files[k][0]['lba'] for t in r)
                assert read(d,r)==(changes[k] if k in changes else read(f,files[k]))
            d.seek(0)
            sha=hashlib.file_digest(d,'sha256').hexdigest()
            print(tag,len(after),sha)
            (out/(tag+'.json')).write_text(json.dumps(dict(files=len(after),sha=sha,savings=savings),indent=2))




