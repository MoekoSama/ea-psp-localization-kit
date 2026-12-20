import json,re
from pathlib import Path
import apt_boxes, font_codec
import extract_all_texts as ext
from build_psp_iso import collect_iso_files
out=Path('D:/极品飞车系列/CHS-Offline-NFS2')
for iso in out.glob('*_CHS.iso'):
    with iso.open('rb') as f:
        fm={k:(None,v[0]['lba'],v[0]['size']) for k,v in collect_iso_files(f)[1].items()}
        boxes=apt_boxes.inventory(f,fm)
        def raw(k): return ext.unwrap_ea(ext.read_iso_file(f,fm,k))[0]
        root='psp_game/usrdir/locale/'
        rows=ext.parse_ea_loc(raw(root+'english.loc'))['rows']
        ids={f'{h:08X}':i for h,i in ext.parse_ea_idx(raw(root+'string.idx'))['pairs']}
        fonts={}
        bindings={}
        for k in fm:
            if not k.endswith('/realfonts.viv') or '/be2fe/' in k: continue
            for name,b in ext.parse_big_mem(raw(k)).items():
                b=ext.unwrap_ea(b)[0]
                if name.lower()=='fonttable.txt':
                    for line in b.decode('latin1').splitlines():
                        c=[x.strip().lower() for x in line.split(',')]
                        if len(c)>=11 and c[1].isdigit(): bindings[c[0],int(c[1])]=c[2]+'.mfn'
                if b.startswith(b'FntM') and b[int.from_bytes(b[48:52],'little')] in (92,93):
                    fonts[name.lower()]={chr(r['ch']):r for r in font_codec.parse_fntm_full(b)['recs']}
        for box in boxes:
            if box['hash'] not in ids: continue
            i=ids[box['hash']]
            t=rows[i]
            face=bindings.get((box['font'].lower(),round(box['size'])))
            box.update(index=i,text=t,face=face)
            g=fonts.get(face,{})
            if not re.search('[一-鿿]',t) or not all(c in g or c in '\r\n' for c in t): continue
            widths=[]
            for line in t.splitlines():
                x=right=0
                for c in line:
                    r=g[c]
                    right=max(right,x+r['xoff']+r['w'])
                    x+=r['adv']
                widths.append(max(x,right))
            box.update(pixels=widths,excess=max(widths)-box['width'])
        print(iso.name,len(boxes),sum('index' in b for b in boxes),sum('pixels' in b for b in boxes),[(b['index'],b['text'],b['excess']) for b in boxes if b.get('excess',0)>0][:12])
        iso.with_suffix('.boxes.json').write_text(json.dumps(boxes,ensure_ascii=False,indent=2),'utf8')

