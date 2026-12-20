"""Reduce packed font I/O without changing pool instructions or filesystem locations."""
from nfs6_trace import sources, out, read, ext, collect_iso_files
from atlas_compact import compact
import big_parse, refpack, struct, hashlib, shutil, zlib, json

def entries(data):
    _,items,tail=big_parse.parse_big_bytes(data)
    assert len(items)==struct.unpack_from('>I',data,8)[0]
    return [(k,data[p:p+n]) for k,p,n in items],tail,min(p&-p for k,p,n in items)

def pack(data,parts):
    old,tail,align=entries(data)
    assert [k for k,_ in parts]==[k for k,_ in old]
    result=big_parse.build_big(parts,tail,align)
    check,_,unit=entries(result)
    assert check==parts and unit>=align
    return result

def optimize(data):
    parts=[]
    saved=0
    for name,blob in entries(data)[0]:
        if name.lower().endswith('.mfn') and len(blob)>10000:
            raw,layers=ext.unwrap_ea(blob)
            if layers==['refpack'] and raw.startswith(b'FntM'):
                slim=compact(raw)
                encoded=refpack.compress(slim,depth=96)
                assert ext.unwrap_ea(encoded)==(slim,layers)
                if len(encoded)<=len(blob):
                    saved+=len(raw)-len(slim)
                    blob=encoded
        parts.append((name,blob))
    candidate=pack(data,parts)
    return (candidate,saved) if len(candidate)<len(data) else (data,0)

def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def build(src):
    dst=out/src.name
    changes={}
    stats={}
    with src.open('rb') as f:
        _,fm=collect_iso_files(f)
        for k,rr in fm.items():
            if not k.endswith(('/fontbootup.viv','/loadingbootup.viv','/hudenglish.viv','/hudeng_us.viv')): continue
            old=read(f,rr)
            if old[:4]!=b'BIGF': continue
            new,saved=optimize(old)
            if old!=new:
                changes[k]=new
                stats[k]=dict(packed=len(old)-len(new),expanded=saved)
        for k,rr in fm.items():
            if not k.endswith('bundle.viv'): continue
            old=read(f,rr)
            data,layers=ext.unwrap_ea(old)
            if data[:4]!=b'BIGF': continue
            parts=[]
            for name,blob in entries(data)[0]:
                key='psp_game/usrdir/'+name.lower().replace(chr(92),'/')
                if key in changes:
                    assert blob==read(f,fm[key]),key
                    blob=changes[key]
                parts.append((name,blob))
            if parts==entries(data)[0]: continue
            raw=pack(data,parts)
            assert layers==['zlib']
            new=struct.pack('<I',len(raw))+zlib.compress(raw,9)
            for level in (9,7,6,5):
                if len(new)<=len(old): break
                z=zlib.compressobj(9,zlib.DEFLATED,15,level)
                new=min(new,new[:4]+z.compress(raw)+z.flush(),key=len)
            if len(new)>len(old):
                for name,_ in parts:
                    key='psp_game/usrdir/'+name.lower().replace(chr(92),'/')
                    changes.pop(key,None)
                    stats.pop(key,None)
                continue
            assert ext.unwrap_ea(new)==(raw,layers) and len(new)<=len(old) and len(raw)<=len(data)
            changes[k]=new
            stats[k]=dict(packed=len(old)-len(new),expanded=len(data)-len(raw))
        print(src.name,stats,flush=True)
        tmp=dst.with_suffix('.partial')
        shutil.copyfile(src,tmp)
        with tmp.open('r+b') as d:
            for k,v in changes.items():
                for r in fm[k]:
                    assert r['lba']%16==0 and len(v)<=r['size']
                    d.seek(r['lba']*2048)
                    d.write(v+bytes(r['size']-len(v)))
                    d.seek(r['rec_fields_off']+8)
                    d.write(struct.pack('<I',len(v))+struct.pack('>I',len(v)))
        with tmp.open('rb') as d:
            _,after=collect_iso_files(d)
            assert fm.keys()==after.keys()
            for k,rr in after.items():
                n=len(changes[k]) if k in changes else fm[k][0]['size']
                for r in rr:
                    assert (r['lba'],r['size'])==(fm[k][0]['lba'],n)
                    d.seek(r['rec_fields_off']+8)
                    assert d.read(8)==struct.pack('<I',n)+struct.pack('>I',n)
                if k in changes:
                    assert read(d,rr)==changes[k]
                else:
                    for stream in (f,d): stream.seek(rr[0]['lba']*2048)
                    while n:
                        size=min(n,4194304)
                        b=f.read(size)
                        assert len(b)==size and b==d.read(size)
                        n-=size
        tmp.replace(dst)
        return dict(files=len(fm),savings=stats,sha256=digest(dst))

if __name__=='__main__':
    assert len(sources)==6 and __debug__
    results={p.name:build(p) for p in sources}
    (out/'memory.json').write_text(json.dumps(results,indent=2))
    (out/'SHA256SUMS.txt').write_text(''.join(r['sha256']+'  '+k+'\n' for k,r in results.items()))


