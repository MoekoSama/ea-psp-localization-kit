import ctypes as c,sys,re,struct
from pathlib import Path
from nfs6_trace import *
b=Path('C:/Users/Dell/Desktop/state.ppst').read_bytes()
dll=c.CDLL(str(Path(sys.executable).parent.parent/'native/poppler/Library/bin/libzstd.dll'))
n=struct.unpack_from('<I',b,12)[0]
assert b[176:180]==bytes.fromhex('28 b5 2f fd') and 0<n<=128*1024*1024
buf=c.create_string_buffer(n)
assert dll.ZSTD_decompress(buf,n,b[176:],len(b)-176)==n
d=buf.raw
def wide(t):return t.encode('utf-16le')

if __name__=='__main__':
    print('UTF8 player name records',d.count('艾迪'.encode()))
    print('LOC template copies',d.count(wide('准备就绪！\r\n可向 %s\r\n发起地盘战。')))
    for i in range(1,7):
        a=d.find(f'LAYLA {i}'.encode()+bytes(1),0x11a7000)
        z=d.find(f'LAYLA{i}'.encode()+bytes(1))
        assert min(a,z)>=0 and d[a+13:a+17]==d[z+16:z+20]
        print(i,hex(a),hex(z),d[z+16:z+20].hex())

def verify_display_state():
    from carbon_display import RIVALS,PLAYER,DRAW
    from nfs6_display import out,ELF
    from carbon_display_test import check
    base=0x08804000
    def offset(p):
        assert 0x08000000<=p<0x0a000000
        return p-0x08000000+0x48
    def ptr(p):
        return struct.unpack_from('<I',d,offset(p))[0]
    for pc in (*RIVALS,PLAYER,DRAW):
        target=0x1f6e3c if pc==PLAYER else 0x168f7c if pc==DRAW else 0x417e8
        assert ptr(base+pc)==0xc000000+(base+target)//4
    address=((ptr(base+0x157ae8)&65535)<<16)+struct.unpack_from('<h',d,offset(base+0x157aec))[0]
    player=ptr(ptr(ptr(address)+0xd8)+0x1c)
    name=d[offset(player+0x5f0):offset(player+0x5f0)+16].split(bytes(1))[0]
    assert name=='艾迪'.encode()
    with (out/'carbon_CHS.iso').open('rb') as f:
        elf=read(f,collect_iso_files(f)[1][ELF])
    check(elf)
    print('Original display calls confirmed. Replaying player object from snapshot.')
    import unicorn as u
    from unicorn import mips_const as reg
    m=u.Uc(u.UC_ARCH_MIPS,u.UC_MODE_MIPS32)
    m.mem_map(0x08000000,0x2000000)
    m.mem_write(0x08000000,d[0x48:0x2000048])
    m.mem_write(base+0x7cd08,elf[0x7ce08:0x7cf00])
    for pc in (PLAYER,DRAW):
        m.mem_write(base+pc,struct.pack('<I',struct.unpack_from('<I',elf,pc+256)[0]+base//4))
    sp=0x09ff0000
    m.reg_write(reg.UC_MIPS_REG_SP,sp)
    m.reg_write(reg.UC_MIPS_REG_S0,(ptr(base+0x157a64)&65535)<<16)
    m.emu_start(base+0x157ae8,base+0x168de4,count=3000)
    print(hex(m.reg_read(reg.UC_MIPS_REG_PC)),hex(ptr(base+0x3676a4)),hex(ptr(base+0x95b00)))
    assert m.reg_read(reg.UC_MIPS_REG_PC)==base+0x168de4
    addr=m.reg_read(reg.UC_MIPS_REG_A2)
    assert m.mem_read(addr,6)==wide('艾迪')+bytes(2)
    assert m.mem_read(player+0x5f0,len(name))==name
    print('State replay passed')

if __name__=='__main__' and '--verify-display' in sys.argv:verify_display_state()



