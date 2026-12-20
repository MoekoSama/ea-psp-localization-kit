from nfs6_display import *
import apt_boxes,font_codec as fc
import re
import screen_verify,offline_verify

def check():
    old=json.loads(Path('work/glyph-result.json').read_text('utf8'))
    new=json.loads((out/'glyph-result.json').read_text('utf8'))
    assert len(new)==6
    audits=[]
    for tag,r in new.items():
        assert not (r['bad'] or r['missing'] or r['unbound']),tag
        assert r['bound']==old[tag]['bound']+len(old[tag]['unbound'])
    for game in aliases:
        with (out/(game+'_CHS.iso')).open('rb') as f:
            _,fm=collect_iso_files(f)
            def get(k):return read(f,fm[k])
            fonts={n.lower():b for n,b in entries(get(RF))[0]}
            mapping={}
            for line in fonts['fonttable.txt'].decode('ascii').splitlines():
                c=[s.strip().lower() for s in line.split(',')]
                if c and len(c)>=11 and c[1].isdigit():
                    mapping[c[0],int(c[1])]=c[2]+'.mfn'
            for name in ('bootbundle','be_to_febundle'):
                b=ext.unwrap_ea(get(P+'bundle/'+name+'.viv'))[0]
                members={P+k.lower().replace(chr(92),'/'):v for k,v in entries(b)[0]}
                assert members[RF]==get(RF)
                if name=='bootbundle' and game=='carbon':assert members[LOC]==get(LOC)
            rows=ext.parse_ea_loc(get(LOC if game=='carbon' else P+'locale/eng_us.loc'))['rows']
            def glyphs(n):
                return {chr(r['ch']):r for r in fc.parse_fntm_full(fonts[n])['recs']}
            def width(s,table):
                right=x=0
                for c in s:
                    r=table[c]
                    right=max(right,x+r['xoff']+r['w'])
                    x+=r['adv']
                return max(right,x)
            if game=='carbon':
                import carbon_display_test
                carbon_display_test.check(get(ELF))
                for name in ('netcoreadhocboot','netcoreinetboot'):
                    members={k.lower():v for k,v in entries(get(P+'netcore/'+name+'.viv'))[0]}
                    assert members['online_body.mfn']==get(P+'netcore/fonts/online_body.mfn')
                    assert set('速控')<={chr(r['ch']) for r in fc.parse_fntm_full(members['online_body.mfn'])['recs']}
                for n in ('bd11','bd12','hd13','hd14'):
                    table=glyphs(n+'.mfn')
                    assert set('艾迪')<=table.keys()
                    for driver in ('LAYLA','BUCKSTER','CRIPPLER','CARTER','SARA'):
                        lines=(rows[1998]%driver).splitlines()
                        assert len(lines)==2 and max(width(s,table) for s in lines)<=85
            ids={f'{h:08X}':i for h,i in ext.parse_ea_idx(get(P+'locale/string.idx'))['pairs']}
            targets={(x[0],x[1]) for x in old[game]['unbound']+old[game]['missing']}
            for b in apt_boxes.inventory(f,{k:(None,r[0]['lba'],r[0]['size']) for k,r in fm.items()}):
                i=ids.get(b['hash'])
                if (b['asset'],i) not in targets:continue
                n=mapping[b['font'].lower(),round(b['size'])]
                table=glyphs(n)
                w=max(width(s,table) for s in rows[i].splitlines())
                assert w<=b['width'],(i,w,b)
                audits.append([game,b['asset'],i,n,w,b['width']])
    assert len(audits)==122,len(audits)
    (out/'display-widths.json').write_text(json.dumps(audits,indent=2))
    screen_verify.OUT=offline_verify.OUT=out
    for game in (*offline_verify.POOLS,'shift'):offline_verify.verify(game)
    screen_verify.verify()

if __name__=='__main__':check()
