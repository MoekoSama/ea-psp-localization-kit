import hashlib,json,struct
from pathlib import Path
from offline_verify import verify,OUT,POOLS,ext
from build_psp_iso import collect_iso_files
base=OUT.parent
for folder,report in [(OUT,'report.json'),(base/'CHS-Offline-NFS2-R2','r2_report.json')]:
    for game,row in json.loads((folder/report).read_text('utf8')).items():
        iso=folder/({'mw510':'mw'}.get(game,game)+'_CHS.iso')
        if folder==OUT:
            assert verify(game)['sha256']==row['sha256']
        else:
            with iso.open('rb') as f: assert hashlib.file_digest(f,'sha256').hexdigest()==row['sha256']
        with iso.open('rb') as f:
            vd,fm=collect_iso_files(f)
            end=0
            for k,rr in sorted(fm.items(),key=lambda x:x[1][0]['lba']):
                r=rr[0]
                p,n=r['lba']*2048,r['size']
                if n and p<end: print('overlap',k,end-p)
                if n: end=max(end,p+n)
                assert end<=iso.stat().st_size
                for t in rr:
                    f.seek(t['rec_fields_off'])
                    assert struct.unpack('<I',f.read(4))[0]==struct.unpack('>I',f.read(4))[0]==r['lba']
                    assert struct.unpack('<I',f.read(4))[0]==struct.unpack('>I',f.read(4))[0]==n
            print(game,len(fm),flush=True)
            def read(k):
                r=fm[k][0]
                f.seek(r['lba']*2048)
                return f.read(r['size'])
            if game=='shift':
                import ast,shift_codec as sc
                tree=ast.parse(Path(__file__).with_name('build_smoke_isos.py').read_text('utf-8-sig'))
                patches=next(ast.literal_eval(t.value) for t in ast.walk(tree) if isinstance(t,ast.Assign) and getattr(t.targets[0],'id','')=='eboot_patches')
                elf=bytearray(Path('work/eboots/shift_boot.bin').read_bytes())
                for off,a,b,_ in patches:
                    assert struct.unpack_from('<I',elf,off)[0]==a
                    struct.pack_into('<I',elf,off,b)
                assert elf==read('psp_game/sysdir/eboot.bin')
                print('shift patches',len(patches))
                x,y=[fm['psp_game/usrdir/'+s][0]['lba']*2048 for s in ('data.fxp','data1.fxp')]
                idx=sc.parse_fxp_index(f,x)['by_lower']
                print('JapanFont',len(sc.read_fxp_member(f,x,y,idx['frontend/japanfont.arena'])))
            if folder!=OUT:
                src=next(Path('D:/').glob('*OTC.iso' if game=='carbon' else '*5-1-0.iso'))
                with src.open('rb') as a:
                    _,orig=collect_iso_files(a)
                    for key in ('psp_game/sysdir/boot.bin','psp_game/sysdir/eboot.bin'):
                        item=orig[key][0]
                        a.seek(item['lba']*2048)
                        assert read(key)==a.read(item['size'])
            import big_parse
            source=src if folder!=OUT else next(Path('.').glob('*'+game.replace('_',' ')+'*.iso'))
            def audit(a,b,path):
                old,new=[ext.unwrap_ea(v)[0] for v in (a,b)]
                if new[:4]!=b'BIGF': return
                def parts(data):
                    _,ls,_=big_parse.parse_big_bytes(data)
                    assert len(ls)==struct.unpack_from('>I',data,8)[0]
                    assert all(0<=p<=p+n<=len(data) for _,p,n in ls)
                    return ls
                u,v=parts(old),parts(new)
                if [x[0] for x in u]!=[x[0] for x in v]:
                    print('member change',path,len(u),len(v));return
                seen={}
                for (name,p,n),(_,q,m) in zip(u,v):
                    x,y=old[p:p+n],new[q:q+m]
                    if name in seen and seen[name][0]!=x and seen[name][1]==y: print('collapsed',path,name)
                    seen[name]=(x,y)
                    if x!=y and name.lower().endswith(('.viv','.big')): audit(x,y,path+'::'+name)
            with source.open('rb') as a:
                _,orig=collect_iso_files(a)
                for k in fm:
                    if k.endswith(('.viv','.big')) and k in orig:
                        r=orig[k][0]
                        a.seek(r['lba']*2048)
                        old,new=a.read(r['size']),read(k)
                        if old!=new: audit(old,new,k)
            for k in fm:
                if not k.endswith(('/fontbootup.viv','/loadingbootup.viv','/bootbundle.viv','/be_to_febundle.viv','/febundle.viv')): continue
                raw=ext.unwrap_ea(read(k))[0]
                members=ext.parse_big_mem(raw)
                fonts={name:len(ext.unwrap_ea(b)[0]) for name,b in members.items() if name.lower().endswith('.mfn')}
                if fonts: print(k,len(raw),sum(fonts.values()),sum(len(ext.unwrap_ea(b)[0]) for b in members.values()))
                for name,b in members.items():
                    sub='psp_game/usrdir/'+name.lower().replace(chr(92),'/')
                    if sub in fm and b!=read(sub) and sub.endswith(('.viv','.loc','.mfn')): print('different',sub)


