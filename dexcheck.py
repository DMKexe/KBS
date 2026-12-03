#!/usr/bin/env python3
"""Independent reader + register type checker for classes.dex: follows every path of every method (error paths
too) the way Android's verifier does, so a bad register type or call shape is caught before it reaches a phone."""
import hashlib, struct, sys, zlib

def parse(d):
    assert d[:4] == b"dex\n" and struct.unpack_from("<I", d, 8)[0] == zlib.adler32(d[12:]) and d[12:32] == hashlib.sha1(d[32:]).digest(), "dex checksum"
    U2 = lambda o: struct.unpack_from("<H", d, o)[0]; U4 = lambda o: struct.unpack_from("<I", d, o)[0]
    cur = [0]
    def leb(signed=False):
        r = s = 0
        while True:
            x = d[cur[0]]; cur[0] += 1; r |= (x & 127) << s; s += 7
            if x < 128: break
        return r - (1 << s) if signed and x & 64 else r
    def string(i):
        cur[0] = U4(U4(0x3c) + 4 * i); leb(); return d[cur[0]:d.index(b"\0", cur[0])].decode()
    S = [string(i) for i in range(U4(0x38))]; assert S == sorted(S), "string order"
    T = [S[U4(U4(0x44) + 4 * i)] for i in range(U4(0x40))]
    def tlist(o): return [T[U2(o + 4 + 2 * k)] for k in range(U4(o))] if o else []
    P = [(T[U4(U4(0x4c) + 12 * i + 4)], tlist(U4(U4(0x4c) + 12 * i + 8))) for i in range(U4(0x48))]
    F = [(T[U2(o)], S[U4(o + 4)], T[U2(o + 2)]) for o in (U4(0x54) + 8 * i for i in range(U4(0x50)))]
    M = [(T[U2(o)], S[U4(o + 4)], P[U2(o + 2)]) for o in (U4(0x5c) + 8 * i for i in range(U4(0x58)))]
    methods = []
    for i in range(U4(0x60)):
        o = U4(0x64) + 32 * i; cur[0] = U4(o + 24); counts = [leb() for _ in range(4)]
        for _ in range(counts[0] + counts[1]): leb(); leb()
        for n in counts[2:]:
            idx = 0
            for _ in range(n):
                idx += leb(); flags = leb(); code = leb(); back = cur[0]
                if code:
                    regs, ins, outs, nt = (U2(code + 2 * k) for k in range(4)); size = U4(code + 12)
                    words = [U2(code + 16 + 2 * k) for k in range(size)]
                    t = code + 16 + 2 * size + (2 if nt and size % 2 else 0); tries = []
                    for k in range(nt):
                        start, count, hoff = U4(t + 8 * k), U2(t + 8 * k + 4), U2(t + 8 * k + 6)
                        cur[0] = t + 8 * nt + hoff; n_ = leb(True); hs = []
                        for _ in range(abs(n_)): leb(); hs.append(leb())
                        if n_ <= 0: hs.append(leb())
                        tries.append((start, count, hs))
                    methods.append(dict(ref=M[idx], flags=flags, regs=regs, ins=ins, outs=outs, code=words, tries=tries))
                cur[0] = back
    return S, T, F, M, methods

LEN = {}
for ops, n in (((0, 1, 4, 7, 10, 11, 12, 13, 14, 15, 16, 17, 18, 33, 39, 40, 123, 129, 141, 142, 143), 1),
               ((19, 22, 26, 28, 31, 32, 34, 35, 41, 216) + tuple(range(50, 62)) + tuple(range(68, 110)) + tuple(range(144, 155)), 2),
               ((20, 110, 111, 112, 113, 114), 3), ((24,), 5)):
    for op in ops: LEN.setdefault(op, n)

def check(m, S, T, F, M):
    code, regs = m["code"], m["regs"]; cls, name, (ret, params) = m["ref"]
    where = f"{cls}->{name}"
    def fail(pc, why): raise AssertionError(f"{where} @{pc}: {why}")
    at, pc = [], 0
    while pc < len(code):
        op = code[pc] & 255
        if op not in LEN: fail(pc, f"opcode {op:#x}")
        at.append(pc); pc += LEN[op]
    assert pc == len(code), where + ": truncated code"
    starts = set(at)
    kind = lambda t: "L" if t[0] in "L[" else "J" if t == "J" else "I"
    first = ["U"] * regs; r = regs - m["ins"]
    if not m["flags"] & 8: first[r] = "N-this" if name == "<init>" else "L"; r += 1
    for p in params:
        first[r] = kind(p); r += 1
        if p in "JD": first[r] = "j"; r += 1
    assert r == regs, where + ": parameter registers"
    states, work = {0: first}, [0]
    def merge(a, b):
        if a == b: return a
        for x, y in ((a, b), (b, a)):
            if x == "Z" and y in "IL": return y
        return "X"
    def flow(to, st):
        if to not in starts: fail(to, "branch into the middle of an instruction")
        if code[to] & 255 in (10, 11, 12) : fail(to, "branch to move-result")
        new = st if to not in states else [merge(a, b) for a, b in zip(states[to], st)]
        if states.get(to) != new: states[to] = list(new); work.append(to)
    pending = {}
    while work:
        pc = work.pop(); st = list(states[pc]); op = code[pc] & 255; AA = code[pc] >> 8; A = AA & 15; B = AA >> 4
        c1 = code[pc + 1] if pc + 1 < len(code) else 0
        s16 = c1 - 65536 if c1 > 32767 else c1
        def get(r, allow):
            if r >= regs or st[r][0] not in allow: fail(pc, f"v{r} is {st[r] if r < regs else 'out of range'}, wanted {allow}")
            return st[r]
        def put(r, v):
            if r >= regs: fail(pc, "register out of range")
            if v == "J":
                if r + 1 >= regs: fail(pc, "wide pair out of range")
                st[r + 1] = "j"
            st[r] = v
        INT, REF = "IZ", "LZ"
        if op in (14, 15, 16, 17, 25, 26, 27, 28, 31, 32, 34, 35, 39) or 68 <= op <= 114 or op in (147, 148):
            for s, n, hs in m["tries"]:
                if s <= pc < s + n:
                    for h in hs: flow(h, states[pc])
        done = False
        if op == 0: pass
        elif op == 1: put(A, get(B, INT))
        elif op == 4: get(B, "J"); put(A, "J")
        elif op == 7: put(A, get(B, "LZN"))
        elif op in (10, 11, 12):
            prev = at[at.index(pc) - 1]
            if not 110 <= code[prev] & 255 <= 114: fail(pc, "move-result without a call")
            rt = M[code[prev + 1]][2][0]
            want = {10: "I", 11: "J", 12: "L"}[op]
            if rt == "V" or kind(rt) != want: fail(pc, "move-result kind")
            put(AA, want)
        elif op == 13:
            if not any(pc in hs for _, _, hs in m["tries"]): fail(pc, "move-exception outside a handler")
            put(AA, "L")
        elif op == 14:
            if ret != "V": fail(pc, "return-void in a value method")
            if name == "<init>" and "N-this" in st: fail(pc, "constructor never called super")
            done = True
        elif op in (15, 16, 17):
            want = {15: "I", 16: "J", 17: "L"}[op]
            if ret == "V" or kind(ret) != want: fail(pc, "return kind")
            get(AA, INT if want == "I" else REF if want == "L" else "J"); done = True
        elif op == 18: v = (AA >> 4); put(A, "Z" if v == 0 else "I")
        elif op in (19, 20): put(AA, "Z" if c1 == 0 and (op == 19 or code[pc + 2] == 0) else "I")
        elif op in (22, 24): put(AA, "J")
        elif op in (26, 28): put(AA, "L")
        elif op == 31: get(AA, REF); put(AA, "L")
        elif op == 32: get(B, REF); put(A, "I")
        elif op == 33: get(B, "L"); put(A, "I")
        elif op == 34: put(AA, f"N{pc}")
        elif op == 35: get(B, INT); put(A, "L")
        elif op == 39: get(AA, "L"); done = True
        elif op == 41: flow(pc + s16, st); done = True
        elif 50 <= op <= 55:
            if op <= 51:
                a, b = get(A, "ILZ"), get(B, "ILZ")
                if {a, b} == {"I", "L"}: fail(pc, "comparing int with object")
            else: get(A, INT); get(B, INT)
            flow(pc + s16, st)
        elif 56 <= op <= 61: get(AA, "ILZ" if op <= 57 else INT); flow(pc + s16, st)
        elif 68 <= op <= 81:
            arr, idx = c1 & 255, c1 >> 8; get(arr, REF); get(idx, INT)
            if op >= 75: get(AA, REF if op == 77 else INT)
            else: put(AA, "L" if op == 70 else "J" if op == 69 else "I")
        elif 82 <= op <= 109:
            owner, fname, ft = F[c1]; k = kind(ft); static = op >= 96
            base = 96 if static and op < 103 else 103 if static else 82 if op < 89 else 89
            plus = {"I": 0, "J": 1, "L": 2, "Z": 3, "B": 4, "C": 5, "S": 6}["L" if k == "L" else ft]
            if op - base != plus: fail(pc, "field opcode does not match its type " + ft)
            if not static: get(B, "LZ" if not (base == 89 and st[B] == "N-this") else "N")
            reg = AA if static else A
            if base in (89, 103): get(reg, REF if k == "L" else INT if k == "I" else "J")
            else: put(reg, k)
        elif 110 <= op <= 114:
            n, g, regs_ = AA >> 4, AA & 15, code[pc + 2]
            args = [regs_ & 15, regs_ >> 4 & 15, regs_ >> 8 & 15, regs_ >> 12, g][:n]
            owner, mname, (rt, pt) = M[c1]
            need = ([] if op == 113 else ["this"]) + [x for p in pt for x in ([p] if p not in "JD" else [p, "hi"])]
            if len(need) != n or n > m["outs"]: fail(pc, f"{mname}: {n} registers for {len(need)}")
            for reg, p in zip(args, need):
                if p == "this":
                    if mname == "<init>":
                        tag = get(reg, "N")
                        st = ["L" if x == tag else x for x in st]
                    else: get(reg, REF)
                elif p == "hi": get(reg, "j")
                else: get(reg, REF if kind(p) == "L" else INT if kind(p) == "I" else "J")
        elif op in (123, 129, 141, 142, 143): get(B, INT); put(A, "J" if op == 129 else "I")
        elif 144 <= op <= 154: get(c1 & 255, INT); get(c1 >> 8, INT); put(AA, "I")
        elif op == 216: get(c1 & 255, INT); put(AA, "I")
        else: fail(pc, f"unhandled opcode {op:#x}")
        if not done:
            nxt = pc + LEN[op]
            if nxt >= len(code): fail(pc, "falls off the end")
            if code[nxt] & 255 in (10, 11, 12):
                if states.get(nxt) != st: states[nxt] = st; work.append(nxt)
            else: flow(nxt, st)
    return len(states)

def verify(d):
    S, T, F, M, methods = parse(d)
    covered = sum(check(m, S, T, F, M) for m in methods)
    return len(methods), covered

if __name__ == "__main__":
    print("methods %d, instructions checked %d" % verify(open(sys.argv[1], "rb").read()))
