"""Forward pointer taint tracer over dis.txt.
Seeds: (instruction index, register, offset) meaning 'after executing instruction index-1, reg = BASE + offset'.
Follows control flow (like refscan3), across jal into callees for tainted a0..a3 (context-insensitive) and
for callee-saved registers after returning; also through stack spills (sw/sd reg, x(sp) -> lw/ld).
Records every memory access / addiu that uses a tainted base: pc -> set of (base offset or None, hint, imm).
"""
import re, sys, pickle
from collections import defaultdict

MEM = re.compile(r'(-?0x[0-9a-f]+|-?\d+|)\((\$\w+)\)$')
BR = {'beq', 'bne', 'blez', 'bgtz', 'bltz', 'bgez', 'bc1t', 'bc1f', 'bltzal', 'bgezal'}
BRL = {'beql', 'bnel', 'blezl', 'bgtzl', 'bltzl', 'bgezl', 'bc1tl', 'bc1fl'}
STORES = {'sb', 'sh', 'sw', 'sd', 'sq', 'swc1', 'sdc1', 'swl', 'swr', 'sdl', 'sdr', 'sqc2'}
LOADS = {'lb', 'lbu', 'lh', 'lhu', 'lw', 'lwu', 'ld', 'lq', 'lwc1', 'ldc1', 'lwl', 'lwr', 'ldl', 'ldr', 'lqc2'}
SAVED = {'$s0', '$s1', '$s2', '$s3', '$s4', '$s5', '$s6', '$s7', '$fp', '$sp', '$gp'}
ARGS = ('$a0', '$a1', '$a2', '$a3', '$t0', '$t1', '$t2', '$t3')
NOWRITE = STORES | BR | BRL | {'j', 'jr', 'b', 'nop', 'syscall', 'sync', 'mult', 'multu', 'div', 'divu', 'mtlo', 'mthi',
                               'cache', 'mtc1', 'ctc1', 'mtc0', 'teq', 'tne', 'tge', 'eret', 'ei', 'di', 'pref'}


def imm(s):
    return 0 if s == '' else int(s, 16) if 'x' in s else int(s)


class Tracer:
    def __init__(self, path, limit=4000):
        self.L = []
        for l in open(path, encoding='utf-8', errors='replace'):
            p = l.rstrip('\n').split('\t')
            if len(p) >= 2 and p[0] < '24f000':
                while len(p) < 3:
                    p.append('')
                self.L.append((int(p[0], 16), p[1], p[2].split(', ') if p[2] else [], p[2]))
        self.idx = {a: i for i, (a, _, _, _) in enumerate(self.L)}
        self.limit = limit
        self.acc = defaultdict(set)      # pc -> {(kind, base_exact, hint, imm)}
        self.calls = defaultdict(set)    # callee -> {(arg reg, exact, hint)}
        self.other = defaultdict(set)    # pc -> tainted reg used in an untracked way

    def run(self, seeds):
        done = set()
        work = list(seeds)
        while work:
            s = work.pop()
            if s in done:
                continue
            done.add(s)
            for c in self.trace(*s):
                if c not in done:
                    work.append(c)

    def trace(self, i0, regs0, stack0=()):
        """regs0: tuple of (reg, exact, hint).  Returns new seeds (callee entries)."""
        out = []
        L = self.L
        start = (i0, regs0, stack0)
        work = [start]; seen = set(); steps = 0; vis = {}
        while work and steps < self.limit:
            k, regs, stack = work.pop()
            regs = dict((r, (e, h)) for r, e, h in regs); stack = dict((o, (e, h)) for o, e, h in stack)
            while k < len(L) and steps < self.limit:
                key = (k, tuple(sorted(regs.items())), tuple(sorted(stack.items())))
                if key in seen or not regs and not stack:
                    break
                seen.add(key); steps += 1
                vis[k] = vis.get(k, 0) + 1
                if vis[k] > 2:
                    regs = {r: (None, h if e is None else e) for r, (e, h) in regs.items()}
                    stack = {o: (None, h if e is None else e) for o, (e, h) in stack.items()}
                a, op, ops, raw = L[k]
                if op in BR | BRL | {'b', 'j', 'jr', 'jal', 'jalr'}:
                    self.step(k, regs, stack)
                    t = int(ops[-1], 16) if ops and ops[-1].startswith('0x') else None
                    ti = self.idx.get(t) if t is not None else None
                    pack = lambda: (tuple((r, e, h) for r, (e, h) in regs.items()), tuple((o, e, h) for o, (e, h) in stack.items()))
                    if op in BRL:
                        r2, s2 = dict(regs), dict(stack)
                        self.step(k + 1, r2, s2)
                        if ti is not None:
                            work.append((ti, tuple((r, e, h) for r, (e, h) in r2.items()), tuple((o, e, h) for o, (e, h) in s2.items())))
                        k += 2; continue
                    self.step(k + 1, regs, stack)
                    if op in ('b', 'j'):
                        if ti is not None:
                            work.append((ti,) + pack())
                        break
                    if op == 'jr':
                        break
                    if op in ('jal', 'jalr'):
                        if op == 'jal' and ti is not None:
                            args = tuple((r, e, h) for r, (e, h) in regs.items() if r in ARGS)
                            if args:
                                self.calls[t].add(args)
                                out.append((ti, args, ()))
                        regs = {r: v for r, v in regs.items() if r in SAVED}
                        k += 2; continue
                    if ti is not None:
                        work.append((ti,) + pack())
                    k += 2; continue
                self.step(k, regs, stack)
                k += 1
        return out

    def step(self, k, regs, stack):
        a, op, ops, raw = self.L[k]
        m = MEM.search(raw)
        dst = ops[0] if ops else None
        if m:
            base = m.group(2); off = imm(m.group(1))
            if base in regs:
                e, h = regs[base]
                self.acc[a].add((op, e, h, off))
            if base == '$sp' and op in STORES and dst in regs:
                stack[off] = regs[dst]
            elif base == '$sp' and op in STORES:
                stack.pop(off, None)
            if op in STORES and dst in regs and base != '$sp':
                self.other[a].add(op + ' stored ' + dst)
            if op in LOADS:
                if base == '$sp' and off in stack and op in ('lw', 'ld', 'lq', 'lwu'):
                    regs[dst] = stack[off]
                else:
                    regs.pop(dst, None)
            return
        if op in NOWRITE or op in ('jal', 'jalr'):
            for r in ops:
                if r in regs and op not in BR | BRL:
                    pass
            return
        srcs = ops[1:]
        tainted = [r for r in srcs if r in regs]
        if op in ('addiu', 'daddiu') and len(ops) == 3 and ops[1] in regs:
            e, h = regs[ops[1]]; v = imm(ops[2])
            self.acc[a].add((op, e, h, v))
            regs[dst] = (e + v if e is not None else None, (e + v) if e is not None else h)
            return
        if op in ('move', 'or', 'daddu', 'addu') and tainted:
            if op == 'move' or len(tainted) == 1 and (op != 'or' or '$zero' in srcs):
                e, h = regs[tainted[0]]
                if op == 'move' or '$zero' in srcs:
                    regs[dst] = (e, h)
                else:
                    regs[dst] = (None, e if e is not None else h)
                return
        if tainted:
            self.other[a].add(op + ' ' + ','.join(tainted))
        if dst is not None:
            regs.pop(dst, None)


if __name__ == '__main__':
    pass
