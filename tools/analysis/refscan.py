"""Control-flow aware lui reference scanner for the pop'n 14 disassembly (dis.txt).

For every `lui r, hi` the value of r is followed along all paths (fall-through, branch targets, delay
slots, branch-likely semantics, across jal only for callee-saved registers) until r is overwritten.
Users = addiu/daddiu with rs == r, and loads/stores with base r.  Any other read of r is reported as 'other'.
"""
import re, sys

MEM = re.compile(r'(-?0x[0-9a-f]+|-?\d+|)\((\$\w+)\)$')
BRANCH = {'beq', 'bne', 'blez', 'bgtz', 'bltz', 'bgez', 'bc1t', 'bc1f', 'bltzal', 'bgezal'}
BRANCH_L = {'beql', 'bnel', 'blezl', 'bgtzl', 'bltzl', 'bgezl', 'bc1tl', 'bc1fl'}
STORES = {'sb', 'sh', 'sw', 'sd', 'sq', 'swc1', 'sdc1', 'swl', 'swr', 'sdl', 'sdr', 'sqc2'}
SAVED = {'$s0', '$s1', '$s2', '$s3', '$s4', '$s5', '$s6', '$s7', '$fp', '$gp', '$sp'}


def imm(s):
    return 0 if s == '' else int(s, 16) if 'x' in s else int(s)


def load(path):
    L = []
    for l in open(path, encoding='utf-8', errors='replace'):
        p = l.rstrip('\n').split('\t')
        if len(p) >= 2 and p[0] < '24f000':
            while len(p) < 3:
                p.append('')
            L.append(p)
    return L


def target_of(ops):
    t = ops[-1]
    return int(t, 16) if t.startswith('0x') else None


def scan_all(L, limit=600):
    idx = {int(l[0], 16): i for i, l in enumerate(L)}
    out = {}
    for i, l in enumerate(L):
        if l[1] != 'lui':
            continue
        reg = l[2].split(',')[0]; up = int(l[2].split(', ')[1], 16) << 16
        uses, other = {}, set()
        seen = set(); work = [i + 1]; steps = 0
        prev = L[i - 1] if i else ['', '', '']
        if prev[1] in BRANCH | BRANCH_L | {'b', 'j', 'jal', 'jalr', 'jr'}:   # lui sits in a delay slot
            t = target_of(prev[2].split(', ')) if prev[1] not in ('jr', 'jalr') else None
            ti = idx.get(t) if t is not None else None
            work = []
            if prev[1] in BRANCH:
                work = [i + 1] + ([ti] if ti is not None else [])
            elif prev[1] in BRANCH_L | {'b', 'j'}:
                work = [ti] if ti is not None else []
            elif prev[1] in ('jal', 'jalr') and reg in SAVED:
                work = [i + 1]

        def step(k):
            """Examine instruction k. Returns False if the register is dead after it."""
            p = L[k]; op = p[1]; ops = p[2].split(', ') if p[2] else []
            m = MEM.search(p[2])
            if op in ('addiu', 'daddiu') and len(ops) == 3 and ops[1] == reg:
                uses[int(p[0], 16)] = (op, up + imm(ops[2]))
                return ops[0] != reg
            if m and m.group(2) == reg:
                uses[int(p[0], 16)] = (op, up + imm(m.group(1)))
                return not (op not in STORES and ops and ops[0] == reg)
            if reg in ops[1:] or (op in STORES and ops and ops[0] == reg) or (op in BRANCH | BRANCH_L and reg in ops):
                other.add(int(p[0], 16))
            if op in STORES or op in BRANCH or op in BRANCH_L or op in ('j', 'jr', 'b', 'nop', 'syscall', 'sync'):
                return True
            if op in ('jal', 'jalr'):
                return True                              # caller-saved handling done by the caller
            return not (ops and ops[0] == reg)

        while work and steps < limit:
            k = work.pop()
            while k < len(L) and steps < limit:
                if k in seen:
                    break
                seen.add(k); steps += 1
                p = L[k]; op = p[1]; ops = p[2].split(', ') if p[2] else []
                if op in BRANCH or op in BRANCH_L or op in ('b', 'j', 'jr', 'jal', 'jalr'):
                    if not step(k):
                        break
                    t = target_of(ops) if op not in ('jr', 'jalr') else None
                    ti = idx.get(t) if t is not None else None
                    ds = k + 1
                    if op in BRANCH_L:                    # delay slot only when taken
                        if ds not in seen:
                            seen.add(ds); steps += 1
                            alive = step(ds)
                        else:
                            alive = True
                        if alive and ti is not None:
                            work.append(ti)
                        k = k + 2; continue
                    alive = step(ds) if ds < len(L) else False
                    seen.add(ds)
                    if not alive:
                        break
                    if op in ('b', 'j'):
                        if ti is not None:
                            work.append(ti)
                        break
                    if op == 'jr':
                        break
                    if op in ('jal', 'jalr'):
                        if reg not in SAVED:
                            break
                        k = k + 2; continue
                    if ti is not None:
                        work.append(ti)
                    k = k + 2; continue
                if not step(k):
                    break
                k += 1
        if uses or other:
            out[i] = (int(l[0], 16), up, uses, other)
    return out


if __name__ == '__main__':
    L = load(sys.argv[1]); lo, hi = int(sys.argv[2], 16), int(sys.argv[3], 16)
    for i, (lui, up, uses, other) in scan_all(L).items():
        hits = {u: v for u, v in uses.items() if lo <= v[1] < hi}
        if hits:
            print('%x' % lui, ' '.join('%x:%s:%x' % (u, v[0], v[1]) for u, v in sorted(uses.items())),
                  ('OTHER ' + ' '.join('%x' % o for o in sorted(other))) if other else '')
