"""Carbon ULAS42080 display-only PRX patch. All addresses below are ELF VAs."""
import hashlib,struct

CAVE=0x7cd08
RIVALS=(0xa569c,0xa65b8,0xa6608,0xa663c,0xaa090,0xaa0c4,0xaa5f0,0xaa620,0x11d520,0x11d564)
PLAYER=0x157af4
DRAW=0x157b08

def relocate_delta(delta):
    # t9 = ra + signed displacement, independent of the PRX load base
    return [0x3c190000|((delta>>16)&65535),0x37390000|(delta&65535),0x03f9c821]

def patch(data):
    assert hashlib.sha256(data).hexdigest()=='1ee5ae5d917c66c57b6685e6d0f08528b05baa7925213c79b4d2419790444b88'
    buf=bytearray(data)
    rel=dict(struct.iter_unpack('<II',data[0x416ff0:0x530688]))
    def redirect(site,old,new):
        assert rel[site]==4 and struct.unpack_from('<I',data,site+256)[0]==0x0c000000+old//4
        struct.pack_into('<I',buf,site+256,0x0c000000+new//4)
    # Use the caller's existing scratch area [sp+28,sp+80) before car name rendering.
    # a1 = original driver name. a0 = temporary wide text. a2 is capacity in bytes.
    code=[0x248505f0,0x27a40028,0x34060058,
          0x27bdffe0,0xafbf001c,*relocate_delta(0x95b00-PLAYER-8),
          0x0320f809,0x2407ffff,0x8fbf001c,0x27bd0020,0x03e00008,0x27a20028]
    redirect(PLAYER,0x1f6e3c,CAVE)
    redirect(DRAW,0x168f7c,0x168de4)
    # Only the ten display copies sourced from rival records pass here.
    # Call original narrow-to-wide conversion and check its destination, never the save.
    hook=CAVE+len(code)*4
    for site in RIVALS:
        redirect(site,0x417e8,hook)
    code += [0x27bdffe0,0xafbf001c,0x04110001,0,
             *relocate_delta(0x417e8-hook-16),0x0320f809,0,
             0x8fbf001c,0x27bd0020]
    exits=[]
    for i,ch in enumerate('LAYLA'):
        code += [0x94480000+2*i,0x39080000+ord(ch)]
        exits.append(len(code))
        code += [0x15000000,0]
    # Accept exactly LAYLA[1-6] or LAYLA [1-6], including the terminator.
    code += [0x2449000a,0x95280000,0x340a0020,0x150a0003,0,
             0x25290002,0x95280000,0x2508ffcf,0x2d080006,
             0x11000005,0,0x95280002,0x15000002,0,0xa440000a]
    for j in exits:code[j]|=len(code)-j-1
    code += [0x03e00008,0]
    end=CAVE+len(code)*4
    assert end<=0x7ce00 and not any(data[CAVE+256:end+256])
    assert not any(CAVE<=i<0x7ce00 for i in rel)
    struct.pack_into('<%dI'%len(code),buf,CAVE+256,*code)
    return bytes(buf)

