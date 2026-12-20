"""Build six offline display-check images from the verified Memory release."""
from pathlib import Path
import json,shutil,struct,zlib
from nfs6_trace import out as source,ext,read,collect_iso_files
from nfs6_memory import digest,entries
from nfs2_r2_repair import build_loc_bytes,add_glyphs_from_donor,repack_big_members,patch_iso_in_place
from carbon_display import patch

out=source.parent/'CHS-Offline-Display'
P='psp_game/usrdir/'
RF=P+'frontend/fonts/realfonts.viv'
LOC=P+'locale/english.loc'
ELF='psp_game/sysdir/eboot.bin'
aliases={
 'carbon':{'NFSBody10':(10,'BD11'),'NFSBody12':(12,'BD12'),'NFSPixel8':(8,'PX8')},
 'prostreet':{'BD11':(11,'Nfs4_body_11'),'BD12':(12,'Nfs4_body_11'),'HD14':(14,'Nfs4_selection_13'),'PX8':(8,'Nfs4_info_9')}
}

def fonttable(raw,game):
    lines=[s for s in raw.decode('ascii').splitlines() if s.strip() and not s.startswith('//')]
    table={s.split(',')[0].lower():s for s in lines}
    for key,(size,target) in aliases[game].items():
        assert key.lower() not in table
        values=table[target.lower()].split(',')
        lines.append(','.join([key,str(size)]+[x.strip() for x in values[2:]]))
    return ('\r\n'.join(lines)+'\r\n').encode('ascii')

def changes_for(game,f,fm):
    def get(k):return read(f,fm[k])
    changes={}
    z={k.lower():v for k,v in entries(get(RF))[0]}
    edits={'fonttable.txt':fonttable(z['fonttable.txt'],game)}
    if game=='carbon':
        changes[ELF]=patch(get(ELF))
        loc=ext.parse_ea_loc(get(LOC))
        rows=loc['rows'][:]
        assert rows[1998]=='准备就绪！\r\n可向 %s\r\n发起地盘战。'
        rows[1998]='向%s\r\n发起地盘战！'
        rows[1495]='媒体中心常见问题'
        rows[2415]=('欢迎来到 EA™ 媒体中心。\r\n'
                    '你可以添加自己的歌曲，\r\n'
                    '制作自定义播放列表。\r\n'
                    '将 MP3 文件放入 Memory\u00a0Stick™ 的\r\n'
                    'MUSIC 文件夹。插入 Memory\u00a0Stick™ 后，\r\n'
                    '歌曲会显示在 EA™ TRAX 栏目中。')
        changes[LOC]=build_loc_bytes(rows,loc['prefix'])
        assert ext.parse_ea_loc(changes[LOC])['rows']==rows
        missing=json.loads(Path('work/glyph-result.json').read_text('utf8'))['carbon']['missing']
        for face in ('online_body.mfn','online_bodydark.mfn'):
            needed=sorted(set(''.join(r[-1] for r in missing if r[2]==face)))
            edits[face]=add_glyphs_from_donor(z[face],z['bd12.mfn'],needed)
        key=P+'netcore/fonts/online_body.mfn'
        changes[key]=add_glyphs_from_donor(get(key),z['bd12.mfn'],list('速控'))
        for name in ('netcoreadhocboot','netcoreinetboot'):
            k=P+'netcore/'+name+'.viv'
            changes[k]=repack_big_members(get(k),{'online_body.mfn':changes[key]})
    changes[RF]=repack_big_members(get(RF),edits)
    for name in ('bootbundle','be_to_febundle'):
        k=P+'bundle/'+name+'.viv'
        repl={RF[len(P):]:changes[RF]}
        if name=='bootbundle' and game=='carbon': repl[LOC[len(P):]]=changes[LOC]
        b=repack_big_members(get(k),repl)
        raw=ext.unwrap_ea(b)[0]
        for mem in (7,6,5,9):
            if len(b)<=len(get(k)): break
            c=zlib.compressobj(9,zlib.DEFLATED,15,mem)
            b=min(b,b[:4]+c.compress(raw)+c.flush(),key=len)
        assert ext.unwrap_ea(b)==(raw,['zlib'])
        changes[k]=b
    for k,v in changes.items():
        old=get(k)
        print(game,k.split('/')[-1],len(v)-len(old),len(ext.unwrap_ea(v)[0])-len(ext.unwrap_ea(old)[0]),(-len(old))%32768,flush=True)
    return changes

def build():
    assert __debug__
    out.mkdir(exist_ok=True)
    results={}
    inputs=json.loads((source/'memory.json').read_text())
    for name,r in inputs.items():
        p=source/name
        dst=out/name
        tmp=dst.with_suffix('.partial')
        game=name[:-8]
        if game in aliases:
            with p.open('rb') as f:
                _,fm=collect_iso_files(f)
                changes=changes_for(game,f,fm)
            results[name]=patch_iso_in_place(p,tmp,changes,r['sha256'])
        else:
            shutil.copyfile(p,tmp)
            assert digest(tmp)==r['sha256']
            results[name]=dict(sha256=r['sha256'],files=r['files'],size_deltas={})
        tmp.replace(dst)
    assert len(results)==6
    (out/'display.json').write_text(json.dumps(results,indent=2))
    (out/'SHA256SUMS.txt').write_text(''.join(r['sha256']+'  '+k+'\n' for k,r in results.items()))
    shutil.copytree(source/'Subtitles',out/'Subtitles',dirs_exist_ok=True)

if __name__=='__main__':build()



