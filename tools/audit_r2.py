"""Compare original discs against the frozen R2 output. No writes to either input."""
import csv
import sys
import json
import re
import struct
import hashlib
from collections import Counter
from pathlib import Path

from offline_build import ROOT, OUT, WORK, POOLS, PREFIX, members, digest, ext, fc, sc, smoke
from offline_text import CONTROL
from screen_fixes import screen_rows

REVISION = 3 if '--r3' in sys.argv else 2
DEST = WORK/f'r{REVISION}_audit'
DEST.mkdir(exist_ok=True)
line_rows, errors, packages, mirrors, suggestions, summaries = [], [], [], [], [], {}
languages, events, checksums, multi, assets = [], [], [], [], []
FMT = re.compile(r'%(?!%)(?:[-+0 #]*\d*(?:\.\d+)?[hlL]*[diuoxXfFeEgGcspDUO])')
CJK = re.compile('[一-鿿]')
CLOSE = '，。？！、：；”）》】」』'


def save(name, headers, rows):
    with (DEST/name).open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(headers.split())
        w.writerows(rows)


def big(data):
    data, layers = ext.unwrap_ea(data)
    count, end = struct.unpack_from('>II',data,8)
    assert data[:4]==b'BIGF'
    pos, entries = 16, []
    for _ in range(count):
        x,size=struct.unpack_from('>II',data,pos)
        nul=data.index(0,pos+8)
        k=data[pos+8:nul].decode('ascii').lower().replace('\\','/')
        assert x+size<=len(data) and (not size or x>=end),k
        entries.append((k,x,size))
        pos=nul+1
    assert pos<=end
    spans=sorted((x,x+s) for k,x,s in entries if s)
    assert all(y<=x for (_,y),(x,_) in zip(spans,spans[1:]))
    m={(i,k):data[x:x+size] for i,(k,x,size) in enumerate(entries)}
    assert len(m)==count
    return m, layers, smoke.detect_big_align(data)


def package(g,k,a,z,read):
    am,al,aa=big(a)
    zm,zl,za=big(z)
    assert list(am)==list(zm) and al==zl and za>=aa,(g,k)
    ca=cz=0
    diff=[]
    for entry in am:
        _,n=entry
        av,la=ext.unwrap_ea(am[entry])
        zv,lz=ext.unwrap_ea(zm[entry])
        ca+=len(av)
        cz+=len(zv)
        if am[entry]==zm[entry]:
            continue
        assert la==lz,(k,n)
        diff.append(n)
        if 'bundle/' in k or ('netcore/' in k and n.endswith('.loc')):
            ref=PREFIX+(n if 'bundle/' in k else 'netcore/locale/'+n)
            assert zv==read(ref), (k,n)
            mirrors.append([g,k,n,ref,len(zv)])
        elif not n.endswith(('.mfn','fonttable.txt')):
            errors.append([g,k,'unexpected member',n,''])
    packages.append([g,k,len(am),len(diff),len(a),len(z),ca,cz,cz-ca,aa,za,'|'.join(diff)])


def face(data):
    return {chr(r['ch']):r for r in fc.parse_fntm_full(data)['recs']}


def width(line,font):
    pen=right=0
    for c in line:
        r=font.get(c)
        if r is None:
            pen += 12
        else:
            right=max(right,pen+r.get('xoff',r.get('xb',0))+r['w'])
            pen+=r['adv']
    return int(max(pen,right))


def check_text(g,t,original,actual,fonts,budget):
    rows=screen_rows(g,t,revision=REVISION)
    measured=json.loads((WORK/'offline_r3'/g/'boxes.json').read_text('utf8'))['selected'] if REVISION==3 else {}
    assert len(rows)==len(actual)==len(original)
    for i,(r,a,z) in enumerate(zip(rows,original,actual)):
        key=r['stable_id']
        assert a==r.get('en',r.get('en_us')),key
        planned=r['zh'] or a
        assert re.sub(r'\s','',planned)==re.sub(r'\s','',z),key
        assert '\ufffd' not in z and '\x00' not in z
        before=[x for x in CONTROL.findall(a) if x.strip('\r\n')]
        after=[x for x in CONTROL.findall(z) if x.strip('\r\n')]
        if a.count('%s')>1:
            multi.append([key,a,z])
        if before!=after:
            kind='printf-order' if FMT.findall(a)!=FMT.findall(z) else 'numbered-order'
            errors.append([g,key,kind,a,z])
        if g=='shift' and '简体中文' in z and r['en_uk']!=r['en_us']:
            suggestion={43:'前车 %1',1945:'不适用',1796:'EA 媒体中心'}.get(i,r['en_uk'])
            suggestions.append([key,z,r['en_uk'],r['fr'],r['ja'],suggestion])
        if len(z)>=256 and len(a)<256:
            errors.append([g,key,'cross-256',a,z])
        if len(z)>=128 and len(a)<128:
            errors.append([g,key,'cross-128',a,z])
        if z and not a.strip() and z.strip():
            errors.append([g,key,'blank-source',a,z])
        if re.sub(r'[\r\n]','',planned)!=re.sub(r'[\r\n]','',z):
            norm=lambda s:re.sub(r'[\r\n]','',s)
            if re.sub(r' *\n *','',planned.replace('\r',''))!=norm(z):
                errors.append([g,key,'whitespace-change',planned,z])
        cap=budget
        if g=='underground_rivals' and 2344<=i<=2361:
            cap=174 if i in (2345,2349,2351,2353,2355,2357,2359,2361) else 248
        if g=='prostreet' and i in (1017,1018,1019):
            cap=202
        if g=='shift' and i==1777:
            cap=285
        if key in measured and not (g=='shift' and i==1777):
            cap=measured[key]['width']
        lines=z.replace('\r\n','\n').split('\n')
        for j,line in enumerate(lines,1):
            clean=re.sub(r'#[ABCJ]', '',line)
            ws=[width(clean,font) for font in fonts]
            flags=[]
            if ws[0]>cap:
                flags.append('body-over')
            elif max(ws)>cap:
                flags.append('alt-over')
            if ws[0]>480:
                flags.append('wide')
            if line[:1] and line[0] in CLOSE or line and line[-1] in '“（《【「『':
                flags.append('punct')
            if j==len(lines)>1 and 0<len(clean.strip())<=2 and CJK.search(clean):
                flags.append('short-last')
            if (len(lines)>1 and 1<j and lines[j-2] and line and
                re.search(r'[a-zA-Z0-9]$',lines[j-2]) and re.match('[a-zA-Z0-9]',line)
                and lines[j-2][-1]+line[0] in planned):
                flags.append('word-break')
            if any(v.startswith(('%','<','{')) for v in CONTROL.findall(line)):
                flags.append('dynamic')
            if '%s' in line and width(line.replace('%s','W'*12),fonts[0])>cap:
                flags.append('12W-stress')
            if line.startswith('#'):
                flags.append('markup')
            if not CJK.search(line):
                flags.append('no-Han')
            line_rows.append([key,j,len(lines),cap,ws[0],max(ws),len(a),len(z),'|'.join(flags),line])


def payload(f,entry):
    _,lba,left=entry
    f.seek(lba*2048)
    h=hashlib.sha256()
    while left:
        block=f.read(min(4<<20,left))
        assert block
        h.update(block)
        left-=len(block)
    return h.hexdigest()


def subtitle(g,now,read):
    for k in sorted(now):
        if not k.endswith('.stf'):
            continue
        stem=k[:-4]
        pmf=read(stem+'.pmf')
        duration=(int.from_bytes(pmf[92:96],'big')-int.from_bytes(pmf[86:90],'big'))/90000
        rows=ext.parse_ea_loc(read(stem+'english.loc'))['rows']
        table=[s.split('\t') for s in read(k).decode('ascii').splitlines()[1:]]
        assert all(len(r)==13 for r in table)
        assert int(table[-1][0])<=round(duration*30000/1001) and int(table[-1][1])==0
        assert all(int(a[0])<int(b[0]) for a,b in zip(table,table[1:]))
        assert [int(r[1]) for r in table if int(r[1])]==list(range(1,len(rows)))
        names=['hd13.mfn'] if g=='prostreet' else ['myriadpro-regular12.mfn','myriadpro-bold15.mfn']
        fonts=[face(members(read(PREFIX+'hud/fontbootup.viv'))[n]) for n in names]
        longest=max(width(line,font) for s in rows for line in s.splitlines() for font in fonts)
        assert longest<=int(table[0][4])
        events.append([g,stem,len(rows)-1,round(duration,3),table[-1][0],longest,table[0][4]])


def run(g):
    src=next(ROOT.glob('*'+g.replace('_',' ')+'*.iso'))
    dst=OUT/(g+'_CHS.iso')
    doc=json.loads((WORK/'translated'/f'{g}_text.json').read_text('utf8'))
    report=json.loads((OUT/'report.json').read_text('utf8'))[g]
    s0,base=ext.read_iso_index(src)
    s1,now=ext.read_iso_index(dst)
    assert s0==s1 and base.keys()<=now.keys()
    src_hash,dst_hash=digest(src),digest(dst)
    assert src_hash==doc['source_iso_sha256'].lower() and dst_hash==report['sha256']
    checksums.append([g,src.name,src_hash,dst.name,dst_hash])
    with src.open('rb') as f, dst.open('rb') as z:
        def old(k):
            return ext.read_iso_file(f,base,k)
        def read(k):
            return ext.read_iso_file(z,now,k)
        for k in sorted(now,key=lambda n:now[n][1]):
            oldhash=payload(f,base[k]) if k in base else ''
            newhash=payload(z,now[k])
            if k not in report['changed']:
                assert oldhash==newhash and base[k][1:]==now[k][1:],k
            status='new' if not oldhash else 'changed' if newhash!=oldhash else 'identical'
            assets.append([g,k,status,*base.get(k,('',None,None))[1:],*now[k][1:],oldhash,newhash])
        subtitle(g,now,read)
        z.seek(16*2048+80)
        volume=z.read(8)
        assert int.from_bytes(volume[:4],'little')==int.from_bytes(volume[4:],'big')==dst.stat().st_size//2048
        spans=sorted((x*2048,x*2048+s,k) for k,(_,x,s) in now.items() if s)
        for x,y,k in spans:
            assert y<=dst.stat().st_size
        for (_,end,k),(x,_,other) in zip(spans,spans[1:]):
            if end>x and (k in report['changed'] or other in report['changed']):
                raise ValueError((k,other))
        for k in report['changed']:
            if k.endswith('.viv'):
                package(g,k,old(k),read(k),read)
        if g=='shift':
            def fx(stream,fm):
                a,b=[fm[PREFIX+k][1]*2048 for k in ('data.fxp','data1.fxp')]
                index=sc.parse_fxp_index(stream,a)['by_lower']
                return lambda n: sc.read_fxp_member(stream,a,b,index[n])
            u,v=fx(f,base),fx(z,now)
            font=sc.parse_neko_font(v('frontend/japanfont.arena'))
            faces=[{chr(c):font['glyphs'][j] for c,j in font['cmap']}]
            for n in sc.parse_fxp_index(z,now[PREFIX+'data.fxp'][1]*2048)['by_lower']:
                if not n.startswith('language/strings/main') or not n.endswith('.bin'):
                    continue
                records=sc.parse_shift_strings(v(n))['records']
                absent=[set(chars)-faces[0].keys() for chars in
                        ([c for c in r['text'] if c.isprintable() and not c.isspace()] for r in records)]
                languages.append([n,len(records),sum(map(bool,absent)),len(set().union(*absent))])
            loc='language/strings/mainus.bin'
            aa,zz=[sc.parse_shift_strings(fn(loc))['records'] for fn in (u,v)]
            assert [r['hash'] for r in aa]==[r['hash'] for r in zz]==[r['hash'] for r in doc['tables'][0]['strings']]
            check_text(g,doc['tables'][0],[r['text'] for r in aa],[r['text'] for r in zz],faces,340)
        else:
            path=next(k for k in now if k.endswith('realfonts.viv') and 'be2fe' not in k)
            m=members(read(path))
            stems={'underground_rivals':['fsblack14','fsblack18','transmission18','franklingothicdemi11'],
                   'prostreet':['nfs4_body_11','nfs4_selection_13','nfs4_title_15'],
                   'undercover':['myriadpro-regular12','myriadpro-bold15','myriadpro-regular20']}[g]
            front=[face(m[s+'.mfn']) for s in stems]
            for t in doc['tables']:
                k=t['sources']['en'].lower()
                aa,zz=[ext.parse_ea_loc(fn(k)) for fn in (old,read)]
                assert aa['prefix']==zz['prefix'] and aa['lang_id']==zz['lang_id']
                assert ext.build_ea_loc(zz)==read(k)
                idx=ext.parse_ea_idx(read(k.rsplit('/',1)[0]+'/string.idx'))
                pairs=sorted(idx['pairs'],key=lambda v:v[1])
                assert pairs==[(int(r['hash'],16),i) for i,r in enumerate(t['strings'])],k
                faces=front
                if t['name']=='netcore':
                    faces=[face(members(read(PREFIX+'netcore/netcoreadhocboot.viv'))['online_body.mfn'])]
                check_text(g,t,aa['rows'],zz['rows'],faces,276 if t['name']=='main' else 252)
        lines=[r for r in line_rows if r[0].startswith(g+'/')]
        summaries[g]=dict(files=len(now),original_files=len(base),lines=len(lines),
                          flags=Counter(v for r in lines for v in r[-2].split('|') if v),
                          issues=Counter(r[2] for r in errors if r[0]==g))
        print(g,summaries[g],flush=True)


if __name__=='__main__':
    OUT = OUT.with_name(f'CHS-Offline-R{REVISION}')
    for game in (*POOLS,'shift'):
        run(game)
    save('lines.csv','key line lines budget body_px max_px source_chars target_chars flags text',line_rows)
    save('issues.csv','game key type source target',errors)
    save('shift.csv','key target UK FR JA suggestion',suggestions)
    save('languages.csv','file records missing_rows missing_chars',languages)
    save('movies.csv','game movie cues seconds last_frame max_px budget',events)
    save('sha256.csv','game source source_sha256 R2 R2_sha256',checksums)
    save('files.csv','game path status old_lba old_size new_lba new_size old_sha256 new_sha256',assets)
    save('multi.csv','key source target',multi)
    save('archives.csv','game path members changed packed_before packed_after expanded_before expanded_after delta align_before align_after changed_names',packages)
    save('mirrors.csv','game archive member loose bytes',mirrors)
    (DEST/'summary.json').write_text(json.dumps(summaries,indent=2),encoding='utf8')
