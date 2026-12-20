"""Run isolated MIPS instructions on synthetic memory. No PSP or game boot."""
import struct
from unicorn import Uc,UC_ARCH_MIPS,UC_MODE_MIPS32
from unicorn.mips_const import *
from carbon_display import RIVALS,PLAYER,DRAW,CAVE
def check(elf):
    for base in (0x08804000,0x08904000):
        m=Uc(UC_ARCH_MIPS,UC_MODE_MIPS32)
        m.mem_map(base,0x600000)
        buf=bytearray(elf[256:256+0x380000])
        for pc,kind in struct.iter_unpack('<II',elf[0x416ff0:0x530688]):
            if kind==4 and pc<len(buf):
                w=struct.unpack_from('<I',buf,pc)[0]
                struct.pack_into('<I',buf,pc,w+base//4)
        m.mem_write(base,bytes(buf))
        sp=base+0x500000
        src=sp+0x1000
        dst=sp+0x2000
        for pc in (*RIVALS,PLAYER):
            target=(struct.unpack_from('<I',buf,pc)[0]&0x3ffffff)*4
            for s in ['LAYLA','LAYLA 0','LAYLA7','LAYLA12','LAYLA 1X','X1','艾迪','', 'ALEX','车手01']+['LAYLA'+sep+str(i) for i in range(1,7) for sep in ('',' ')]:
                b=s.encode()+bytes(1)
                m.mem_write(src,b)
                m.mem_write(sp-512,b'Z'*768)
                m.mem_write(dst,b'Z'*128)
                m.reg_write(UC_MIPS_REG_SP,sp)
                m.reg_write(UC_MIPS_REG_RA,base+pc+8)
                m.reg_write(UC_MIPS_REG_A0,src-0x5f0 if pc==PLAYER else dst)
                m.reg_write(UC_MIPS_REG_A1,src)
                m.emu_start(target,base+pc+8,count=5000)
                assert m.reg_read(UC_MIPS_REG_PC)==base+pc+8 and m.reg_read(UC_MIPS_REG_SP)==sp
                out=sp+0x28 if pc==PLAYER else dst
                assert m.reg_read(UC_MIPS_REG_V0)==out and m.mem_read(src,len(b))==b
                text='LAYLA' if pc!=PLAYER and s.startswith('LAYLA') and s[5:] in [sep+str(i) for sep in ('',' ') for i in range(1,7)] else s
                want=text.encode('utf-16le')+bytes(2)
                assert m.mem_read(out,len(want))==want,(hex(pc),s,m.mem_read(out,len(want)))
                assert m.mem_read(sp+0x80,16)==b'Z'*16
        assert struct.unpack_from('<I',buf,DRAW)[0]==0xc000000+(base+0x168de4)//4
    print('484 display cases passed')
