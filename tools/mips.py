"""Tiny MIPS (R5900) assembler for the patches written into the ext segment.

    a = Asm(base_va)
    a.label('loop'); a.op('addiu', 'v0', 'v0', 1); a.op('bne', 'v0', 'v1', 'loop'); a.nop()
    code = a.assemble()          # bytes; labels resolved, a.addr('loop') gives the VA

Operands: register names ('v0', 'sp', ...), integers, label names (branches / j / jal / la / li).
Branches and jumps get no automatic delay slot: write it.
"""
import struct

REGS = {n: i for i, n in enumerate(
    'zero at v0 v1 a0 a1 a2 a3 t0 t1 t2 t3 t4 t5 t6 t7 s0 s1 s2 s3 s4 s5 s6 s7 t8 t9 k0 k1 gp sp fp ra'.split())}

I_OPS = {'addiu': 0x09, 'slti': 0x0a, 'sltiu': 0x0b, 'andi': 0x0c, 'ori': 0x0d, 'xori': 0x0e,
         'daddiu': 0x19}
MEM_OPS = {'lb': 0x20, 'lh': 0x21, 'lw': 0x23, 'lbu': 0x24, 'lhu': 0x25, 'lwu': 0x27, 'ld': 0x37,
           'sb': 0x28, 'sh': 0x29, 'sw': 0x2b, 'sd': 0x3f, 'lq': 0x1e, 'sq': 0x1f}
R3_OPS = {'addu': 0x21, 'subu': 0x23, 'and': 0x24, 'or': 0x25, 'xor': 0x26, 'nor': 0x27,
          'slt': 0x2a, 'sltu': 0x2b, 'daddu': 0x2d, 'dsubu': 0x2f, 'movz': 0x0a, 'movn': 0x0b}
SHIFT_OPS = {'sll': 0x00, 'srl': 0x02, 'sra': 0x03, 'dsll': 0x38, 'dsrl': 0x3a, 'dsra': 0x3b,
             'dsll32': 0x3c, 'dsrl32': 0x3e, 'dsra32': 0x3f}
BR2 = {'beq': 0x04, 'bne': 0x05}
BR1 = {'blez': 0x06, 'bgtz': 0x07}
REGIMM = {'bltz': 0x00, 'bgez': 0x01}


def r(x):
    return REGS[x]


class Asm:
    def __init__(self, base):
        self.base = base
        self.items = []                # (kind, args) ; every item is one word
        self.labels = {}

    def here(self):
        return self.base + 4 * len(self.items)

    def label(self, name):
        assert name not in self.labels, name
        self.labels[name] = self.here()

    def addr(self, name):
        return self.labels[name]

    def op(self, name, *args):
        self.items.append((name, args))

    def nop(self):
        self.items.append(('word', (0,)))

    def word(self, v):
        self.items.append(('word', (v,)))

    def li(self, rt, v):
        """Load a 32-bit constant (always 2 words)."""
        self.items.append(('lui_hi', (rt, v)))
        self.items.append(('ori_lo', (rt, v)))

    def la(self, rt, label):
        self.li(rt, label)

    def move(self, rd, rs):
        self.op('daddu', rd, rs, 'zero')

    def _val(self, v):
        return self.labels[v] if isinstance(v, str) and v not in REGS else v

    def assemble(self):
        out = bytearray()
        for k, (name, a) in enumerate(self.items):
            pc = self.base + 4 * k
            out += struct.pack('<I', self._enc(pc, name, a) & 0xffffffff)
        return bytes(out)

    def _enc(self, pc, n, a):
        v = self._val
        if n == 'word':
            return v(a[0])
        if n == 'lui_hi':
            return (0x0f << 26) | (r(a[0]) << 16) | ((v(a[1]) >> 16) & 0xffff)
        if n == 'ori_lo':
            return (0x0d << 26) | (r(a[0]) << 21) | (r(a[0]) << 16) | (v(a[1]) & 0xffff)
        if n in I_OPS:
            imm = v(a[2])
            assert -0x8000 <= imm < 0x10000, (n, a)
            return (I_OPS[n] << 26) | (r(a[1]) << 21) | (r(a[0]) << 16) | (imm & 0xffff)
        if n == 'lui':
            return (0x0f << 26) | (r(a[0]) << 16) | (v(a[1]) & 0xffff)
        if n in MEM_OPS:                       # op rt, off, base
            off = v(a[1])
            assert -0x8000 <= off < 0x8000, (n, a)
            return (MEM_OPS[n] << 26) | (r(a[2]) << 21) | (r(a[0]) << 16) | (off & 0xffff)
        if n in R3_OPS:
            return (r(a[1]) << 21) | (r(a[2]) << 16) | (r(a[0]) << 11) | R3_OPS[n]
        if n in SHIFT_OPS:
            return (r(a[1]) << 16) | (r(a[0]) << 11) | ((a[2] & 31) << 6) | SHIFT_OPS[n]
        if n == 'sllv':
            return (r(a[2]) << 21) | (r(a[1]) << 16) | (r(a[0]) << 11) | 0x04
        if n == 'jr':
            return (r(a[0]) << 21) | 0x08
        if n == 'jalr':
            return (r(a[0]) << 21) | (31 << 11) | 0x09
        if n in ('mfhi', 'mflo'):
            return (r(a[0]) << 11) | (0x10 if n == 'mfhi' else 0x12)
        if n in ('mthi', 'mtlo'):
            return (r(a[0]) << 21) | (0x11 if n == 'mthi' else 0x13)
        if n in ('mult', 'multu', 'div', 'divu'):
            return (r(a[0]) << 21) | (r(a[1]) << 16) | {'mult': 0x18, 'multu': 0x19, 'div': 0x1a, 'divu': 0x1b}[n]
        if n == 'syscall':
            return 0x0c
        if n == 'sync':
            return 0x0f
        if n in ('j', 'jal'):
            t = v(a[0])
            assert t >> 28 == pc >> 28 and t & 3 == 0
            return ((2 if n == 'j' else 3) << 26) | ((t >> 2) & 0x3ffffff)
        if n in BR2 or n in BR1 or n in REGIMM:
            t = v(a[-1])
            d = (t - pc - 4) >> 2
            assert -0x8000 <= d < 0x8000
            if n in BR2:
                return (BR2[n] << 26) | (r(a[0]) << 21) | (r(a[1]) << 16) | (d & 0xffff)
            if n in BR1:
                return (BR1[n] << 26) | (r(a[0]) << 21) | (d & 0xffff)
            return (1 << 26) | (r(a[0]) << 21) | (REGIMM[n] << 16) | (d & 0xffff)
        raise ValueError(n)


def j_word(target):
    return (2 << 26) | ((target >> 2) & 0x3ffffff)


def jal_word(target):
    return (3 << 26) | ((target >> 2) & 0x3ffffff)
