"""Disassemble the pop'n 14 ELF (first PT_LOAD) into the text form the analysis scripts read:
one line per instruction, `VA<TAB>mnemonic<TAB>operands` (capstone, MIPS64 little endian).

usage: python disasm.py <popn14.iso> <out dis.txt>        (needs `pip install capstone`)
"""
import os, sys, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import capstone
from iso import Iso


def elf_from_iso(path, name='SLPM_667.42'):
    i = Iso(path)
    r = i.find('/' + name)
    return i.read(r['lba'], r['size'])


def disasm(e, out):
    ph = struct.unpack_from('<I', e, 0x1c)[0]
    off, va = struct.unpack_from('<II', e, ph + 4)
    size = struct.unpack_from('<I', e, ph + 16)[0]
    md = capstone.Cs(capstone.CS_ARCH_MIPS, capstone.CS_MODE_MIPS64 | capstone.CS_MODE_LITTLE_ENDIAN)
    md.skipdata = True
    with open(out, 'w', encoding='utf-8') as f:
        for i in md.disasm(e[off:off + size], va):
            f.write('%x\t%s\t%s\n' % (i.address, i.mnemonic, i.op_str))


if __name__ == '__main__':
    disasm(elf_from_iso(sys.argv[1]), sys.argv[2])
