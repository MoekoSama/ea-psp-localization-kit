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


def ea_hash(label: str) -> str:
    code = -1
    for c in label:
        code = (code * 33 + ord(c)) & 0xffffffff
    return f'{code:08X}'


# EBOOT-verified Undercover LoadingScreen HudWrappedText keys (VA 0x41b630..0x41b7f8, float width @0x44da48 = 220.0 px)
UC_LOADING_HASHES = {
    ea_hash(k) for k in (
        'M_Circuit_Tut', 'M_Sprint_Tut', 'M_Getaway_Tut', 'M_Escape_Tut', 'M_CopTakeOut_Tut',
        'M_Costtostate_Tut', 'M_CheckPoint_Tut', 'M_HighwayB_Tut', 'M_LapKO_Tut', 'M_Outrun_Tut',
        'M_BeTheCop_Tut', 'M_Tut_HC_Stunt', 'M_Tut_HC_ChopShop', 'M_Tut_HC_Drawbridge',
        'M_Tut_HC_Decoy', 'M_Tut_HC_Versus', 'M_Tut_HC_RedLine', 'M_Tut_HC_HornetsNest',
        'M_Tut_HC_Betrayed', 'HUD_Welcome_Hotcar', 'CIS_ChaseDown_Tut', 'M_Tut_CD_Zac',
        'M_Tut_CD_Hector', 'M_Tut_CD_Rose', 'M_Tut_CD_Nickel', 'M_Tut_CD_GMac', 'M_Tut_CD_Chase',
    )
}

# EBOOT-verified Undercover MapCity01/02/03 M_Event_Info_0..14 (APT rect w=200 px, MapCity03.msh divider=219 px)
UC_MAP_EVENT_HASHES = {ea_hash(f'M_Event_Info_{n}') for n in range(20)} | {'E976B192', '107CE7AB'}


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
    pro_welcome=large('welcome') if game=='prostreet' else None
    uc_map=large('mapcity03') if game=='undercover' else None
    ur_circuit=large('circuitraceeventinfo') if ur else None
    for table in tables.values():
        for row in table['strings']:
            i=row['index']
            label=table['name']
            text=row['zh']
            hval=row.get('hash','')
            match=None
            via='category'
            if label=='main':
                fixed=[r for r in boxes if r['hash']==hval and r['width']>0]
                if fixed:
                    match=min(fixed,key=lambda r:r['width'])
                    via='label'
                elif ur and 2344<=i<=2361:
                    match=large('howtoplay')
                    if i in (2345,2349,2351,2353,2355,2357,2359,2361):
                        match=dict(match,width=174,asset='loading: screenshot left column')
                elif ur and 300<=i<=400 and ur_circuit:
                    match=dict(ur_circuit,width=186,asset='circuitraceeventinfo: APT 194px')
                elif game=='prostreet' and i in (1017,1018,1019):
                    match=dict(large('eventselection'),width=202,asset='assist: screenshot safe area')
                elif game=='prostreet' and (957<=i<=967 or 1096<=i<=1115 or 1266<=i<=1268 or 1350<=i<=1355 or 1657<=i<=1661) and pro_welcome:
                    # welcome.big EditText rect=[-2,-2,241,95] (w=239px, Nfs4_body_11); reserve 9px right margin
                    match=dict(pro_welcome,width=230,asset='welcome.big: APT 239px (safe 230px)')
                elif game=='prostreet' and 1021<=i<=1070:
                    match=large('qpcarselect')
                elif game=='prostreet' and (1641<=i<=1653 or 705<=i<=746):
                    match=large('trackselect')
                elif game=='undercover' and hval in UC_MAP_EVENT_HASHES and uc_map:
                    # mapcity01/02/03.big EditText w=200px, MapCity03.msh panel divider=219px -> safe 192px
                    match=dict(uc_map,width=192,asset='mapcity03.big: APT 200px / MSH 219px (safe 192px)')
                elif game=='undercover' and hval in UC_LOADING_HASHES:
                    # EBOOT 0x146320/0x44da48: LoadingScreen black box 240x130, HudWrappedText width=220.0px (MyriadPro-Regular12)
                    match=dict(asset='EBOOT@0x44da48: LoadingScreen HudWrappedText 220px (safe 210px)',
                               offset=0x44da48,rect=[130.0,90.0,350.0,210.0],width=210,height=110,
                               font='Myriad Pro',size=12.0,label='',hash=hval)
                elif game=='undercover' and i==12 and uc_map:
                    match=dict(uc_map,width=196,asset='mapcity03.big: career map intro (safe 196px)')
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
