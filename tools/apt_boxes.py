"""Read APT EditText rectangles and resolve $ labels using EA's case-sensitive hash."""
import re
import struct
from pathlib import Path
import extract_all_texts as ext


def fields(data):
    def word(pos):
        return struct.unpack_from('<I',data,pos)[0]
    def string(p):
        return data[p:p+128].split(b'\0',1)[0].decode('ascii','replace') if 0<p<len(data) else ''
    movie=data.find(b'\x09\0\0\0\x43\x65\x87\x09')
    if movie<0:
        return
    slots=word(movie+24)
    for match in re.finditer(b'\x02\0\0\0\x43\x65\x87\x09',data):
        i=match.start()
        left,top,right,bottom,fi,_,_,size=struct.unpack_from('<4f3If',data,i+8)
        label=string(word(i+52))
        face=''
        if slots+4*fi+4<=len(data):
            at=word(slots+4*fi)
            if at+12<=len(data) and word(at)==3:
                face=string(word(at+8))
        code=-1
        if label.startswith('$'):
            for c in label[1:]:
                code=(code*33+ord(c))&0xffffffff
        if 0<right-left<1500 and 0<bottom-top<1000:
            yield dict(offset=i,rect=[round(v,2) for v in (left,top,right,bottom)],
                       width=int(right-left-4),height=int(bottom-top-4),font=face,size=size,
                       label=label,hash=f'{code:08X}' if code>=0 else '')


def inventory(f,fm):
    boxes=[]
    for k in fm:
        if not k.endswith('.big') or 'be2fe/' in k:
            continue
        big=ext.unwrap_ea(ext.read_iso_file(f,fm,k))[0]
        if big[:4]!=b'BIGF':
            continue
        for name,raw in ext.parse_big_mem(big).items():
            if name.lower().endswith('.apt'):
                boxes.extend(dict(asset=k,**r) for r in fields(ext.unwrap_ea(raw)[0]))
    return boxes


def resolve(game, tables, boxes, fonttable):
    bindings={}
    for line in fonttable.decode('latin1').splitlines():
        cols=[s.strip().lower() for s in line.split(',')]
        if len(cols)>=11 and cols[1].isdigit():
            bindings[cols[0],int(cols[1])]=cols[2]+'.mfn'
    selected={}
    def large(name):
        return max((b for b in boxes if Path(b['asset']).stem==name),key=lambda b:b['height'],default=None)
    ur=game=='underground_rivals'
    popup=large('pspstdpopup' if ur else 'popup')
    net=large('netpopup')
    for table in tables.values():
        for row in table['strings']:
            i=row['index']
            label=table['name']
            text=row['zh']
            match=None
            via='category'
            if label=='main':
                fixed=[r for r in boxes if r['hash']==row['hash'] and r['width']>0]
                if fixed:
                    match=min(fixed,key=lambda r:r['width'])
                    via='label'
                elif ur and 2344<=i<=2361:
                    match=large('howtoplay')
                    if i in (2345,2349,2351,2353,2355,2357,2359,2361):
                        match=dict(match,width=174,asset='loading: screenshot left column')
                elif game=='prostreet' and i in (1017,1018,1019):
                    match=dict(large('eventselection'),width=202,asset='assist: screenshot safe area')
                elif game=='prostreet' and 1021<=i<=1070:
                    match=large('qpcarselect')
                elif game=='prostreet' and (1641<=i<=1653 or 705<=i<=746):
                    match=large('trackselect')
                elif re.search('确定|是否|无法|失败|请勿|错误|已断开|要继续|%s',text):
                    match=popup
            elif label.startswith('trc'):
                match=large('psptrcpopup') if ur else popup
            elif label=='netcore' and re.search('确定|是否|无法|失败|请勿|错误|断开|%s',text):
                match=net
            if match:
                key=(match['font'].lower(),round(match['size']))
                selected[row['stable_id']]=dict(match,via=via,face=bindings.get(key,''))
    return selected
