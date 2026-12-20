import hashlib,json,re,struct
from pathlib import Path
from build_psp_iso import collect_iso_files
import extract_all_texts as ext, font_codec as fc
import numpy as np
root=Path('D:/极品飞车系列')
out=root/'CHS-Offline-Memory'
out.mkdir(exist_ok=True)
sources=sorted(p for tag in ['R4','NFS2-R2'] for p in (root/('CHS-Offline-'+tag)).glob('*.iso'))
def read(f,r):
    f.seek(r[0]['lba']*2048)
    return f.read(r[0]['size'])
def trace(d):
    off=struct.unpack_from('<I',d,28)[0]
    _,base,va,_,size,mem=struct.unpack_from('<6I',d,off)
    log=[f'LOAD offset={base:x} va={va:x} file={size} mem={mem}']
    names={m.start()-base+va:m.group().decode() for m in re.finditer(rb'(?i)LOADSCRN|LoadingScreenHeap|AipMemPool|Render: Cage Pool|Online.{0,8}?Pool|Fonts\x00|hud\\(?:loadingbootup|fontbootup)\.viv',d)}
    words=np.frombuffer(d[base:base+size//4*4],dtype='<u4')
    for i in np.flatnonzero(words>>26==15):
        w=int(words[i])
        reg=w>>16&31
        if not reg: continue
        for j in range(i+1,min(i+64,len(words))):
            a=int(words[j])
            op=a>>26
            if op==9 and (a>>21&31)==reg:
                addr=((w&65535)<<16)+(a&65535)-((a&32768)<<1)
                if addr in names:
                    log.append(f'{names[addr].strip(chr(0))} VA {addr:x} ref {j*4+va:x} '+' '.join(f'{x:08x}' for x in words[j-6:j+9]))
            if (op in (9,15,35,13) and (a>>16&31)==reg) or (not op and (a>>11&31)==reg): break
    return log
if __name__=='__main__':
    for p in sources:
        with p.open('rb') as f:
            _,fm=collect_iso_files(f)
            log=trace(read(f,fm['psp_game/sysdir/eboot.bin']))
            (out/(p.stem+'.txt')).write_text('\n'.join(log))
            print(p.stem,log[0],len(log))
            for k in fm:
                if not k.endswith(('/fontbootup.viv','/loadingbootup.viv')):continue
                for name,b in ext.parse_big_mem(ext.unwrap_ea(read(f,fm[k]))[0]).items():
                    d=ext.unwrap_ea(b)[0]
                    if d[:4]!=b'FntM' or len(d)<75000:continue
                    g=fc.parse_fntm_full(d)
                    print(name,g['sub0'],g['tex_h'],len(np.unique(g['atlas'])),round(sum((r['w']+1)*(r['h']+1) for r in g['recs'])/g['atlas'].size,2))


def loading_table(p):
    with p.open('rb') as f:
        _,fm=collect_iso_files(f)
        d=read(f,fm['psp_game/sysdir/eboot.bin'])
        prefix='psp_game/usrdir/hud/'
        ptr=d.lower().find(b'hud\\loadingbootup.viv')-256
        if ptr<0: return
        off=d.index(struct.pack('<I',ptr))-256
        def label(x):
            b=d[x+256:x+300].split(bytes(1))[0]
            return b.decode() if b and all(32<=i<127 for i in b) else ''
        table=[label(x) for x in struct.unpack_from('<14I',d,off+256-36)]
        key=prefix+('fontbootup.viv' if prefix+'fontbootup.viv' in fm else 'loadingbootup.viv')
        members=ext.parse_big_mem(ext.unwrap_ea(read(f,fm[key]))[0])
        fonts={n[:-4].lower():len(ext.unwrap_ea(b)[0]) for n,b in members.items() if n.endswith('.mfn')}
        matched={n:fonts[n.lower()] for n in table[:9] if n.lower() in fonts}
        variants=[(r[0]['size'],k) for k,r in fm.items() if re.fullmatch(prefix+r'loading(?:quick|game|tutorial|fe)\d*\.viv',k)]
        line=f'VA {off:x} {table} {matched} total={sum(matched.values())} largest={max(variants,default=None)}'
        print(p.stem,line)
        with (out/(p.stem+'.txt')).open('a') as log: log.write('\n'+line+'\n')

if __name__=='__main__':
    for p in sources: loading_table(out/p.name)
