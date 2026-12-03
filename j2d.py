#!/usr/bin/env python3
"""A small Java-class -> Dalvik (classes.dex) converter, because no Android SDK is available.

It handles exactly the subset the app's Java uses (objects, int arithmetic, arrays, calls, try/catch,
long constants as arguments, runtime method annotations) and stops loudly on anything else.
Register layout per method: [ other locals | operand stack | parameters ]."""
import hashlib, struct, zlib

u16 = lambda v: struct.pack("<H", v & 0xFFFF)
u32 = lambda v: struct.pack("<I", v & 0xFFFFFFFF)

# ---------------------------------------------------------------- class file reader
class Reader:
    def __init__(s, b): s.b, s.o = b, 0
    def n(s, k):
        v = s.b[s.o:s.o + k]; s.o += k; return v
    def u1(s): return s.n(1)[0]
    def u2(s): return struct.unpack(">H", s.n(2))[0]
    def u4(s): return struct.unpack(">I", s.n(4))[0]

def read_class(data):
    r = Reader(data)
    assert r.u4() == 0xCAFEBABE
    r.u4()
    count = r.u2(); pool = [None] * count; i = 1
    while i < count:
        tag = r.u1()
        if tag == 1: pool[i] = ("utf", r.n(r.u2()).decode("utf-8"))
        elif tag == 3: pool[i] = ("int", struct.unpack(">i", r.n(4))[0])
        elif tag == 5: pool[i] = ("long", struct.unpack(">q", r.n(8))[0])
        elif tag == 7: pool[i] = ("class", r.u2())
        elif tag == 8: pool[i] = ("string", r.u2())
        elif tag in (9, 10, 11): pool[i] = ("ref", r.u2(), r.u2())
        elif tag == 12: pool[i] = ("nat", r.u2(), r.u2())
        else: raise SystemExit(f"unsupported constant tag {tag}")
        i += 2 if tag in (5, 6) else 1
    utf = lambda k: pool[k][1]
    def desc(name):  # internal class name -> descriptor
        return name if name.startswith("[") else f"L{name};"
    cls = lambda k: desc(utf(pool[k][1]))
    def ref(k):
        _, c, nt = pool[k]; _, n, d = pool[nt]
        return cls(c), utf(n), utf(d)
    def attributes():
        out = {}
        for _ in range(r.u2()):
            name = utf(r.u2()); out[name] = r.n(r.u4())
        return out
    flags = r.u2(); this = cls(r.u2()); sup = cls(r.u2())
    interfaces = [cls(r.u2()) for _ in range(r.u2())]
    fields = []
    for _ in range(r.u2()):
        f, n, d = r.u2(), utf(r.u2()), utf(r.u2()); attributes()
        fields.append(dict(flags=f, name=n, type=d))
    methods = []
    for _ in range(r.u2()):
        f, n, d = r.u2(), utf(r.u2()), utf(r.u2()); a = attributes()
        notes = []
        if "RuntimeVisibleAnnotations" in a:
            q = Reader(a["RuntimeVisibleAnnotations"])
            for _ in range(q.u2()):
                notes.append(utf(q.u2())); assert q.u2() == 0, "annotation values are not supported"
        code = None
        if "Code" in a:
            q = Reader(a["Code"]); stack, locs = q.u2(), q.u2(); body = q.n(q.u4())
            table = [(q.u2(), q.u2(), q.u2(), q.u2()) for _ in range(q.u2())]
            table = [(s, e, h, cls(t) if t else None) for s, e, h, t in table]
            code = dict(stack=stack, locals=locs, body=body, table=table)
        methods.append(dict(flags=f, name=n, desc=d, code=code, notes=notes))
    return dict(flags=flags, name=this, super=sup, interfaces=interfaces, fields=fields, methods=methods,
                pool=pool, utf=utf, cls=cls, ref=ref)

def split_proto(d):
    """'(ILjava/lang/String;)V' -> ('V', ('I', 'Ljava/lang/String;'))"""
    i, params = 1, []
    while d[i] != ")":
        j = i
        while d[j] == "[": j += 1
        j = d.index(";", j) + 1 if d[j] == "L" else j + 1
        params.append(d[i:j]); i = j
    return d[i + 1:], tuple(params)

width = lambda t: 2 if t in "JD" else 1
kind = lambda t: "L" if t[0] in "L[" else "J" if t == "J" else "I"

# ---------------------------------------------------------------- bytecode translation
VAR_OPS = {21: "I", 22: "J", 25: "L", 54: "I", 55: "J", 58: "L"}
def decode(body):
    """-> {pc: (opcode, operand)}, in order."""
    out, pc = {}, 0
    while pc < len(body):
        op = body[pc]; n, a = 1, None
        s2 = lambda o: struct.unpack_from(">h", body, o)[0]
        U2 = lambda o: struct.unpack_from(">H", body, o)[0]
        if op in VAR_OPS: n, a = 2, body[pc + 1]
        elif 26 <= op <= 45:                      # xload_<n>
            g, a = divmod(op - 26, 4); op = (21, 22, 23, 24, 25)[g]
        elif 59 <= op <= 78:
            g, a = divmod(op - 59, 4); op = (54, 55, 56, 57, 58)[g]
        elif op == 16: n, a = 2, struct.unpack_from(">b", body, pc + 1)[0]
        elif op == 17: n, a = 3, s2(pc + 1)
        elif op == 18: n, a = 2, body[pc + 1]
        elif op in (19, 20): n, a = 3, U2(pc + 1)
        elif op == 132: n, a = 3, (body[pc + 1], struct.unpack_from(">b", body, pc + 2)[0])
        elif 153 <= op <= 167 or op in (198, 199): n, a = 3, pc + s2(pc + 1)
        elif op == 200: n, a, op = 5, pc + struct.unpack_from(">i", body, pc + 1)[0], 167
        elif op in (178, 179, 180, 181, 182, 183, 184, 187, 189, 192, 193): n, a = 3, U2(pc + 1)
        elif op == 185: n, a = 5, U2(pc + 1)
        elif op == 188: n, a = 2, body[pc + 1]
        out[pc] = (op, a); pc += n
    return out

TYPED = {"Z": 3, "B": 4, "C": 5, "S": 6, "J": 1}   # offset from the plain iget/sget/iput/sput opcode
BIN = {96: 0x90, 100: 0x91, 104: 0x92, 108: 0x93, 112: 0x94, 126: 0x95, 128: 0x96, 130: 0x97, 120: 0x98, 122: 0x99, 124: 0x9a}
CONV = {133: (0x81, "J"), 145: (0x8d, "I"), 146: (0x8e, "I"), 147: (0x8f, "I")}

def translate(c, m):
    code = m["code"]; ret, params = split_proto(m["desc"]); static = m["flags"] & 8
    ins = (0 if static else 1) + sum(map(width, params))
    locs, maxstack = code["locals"], code["stack"]
    regs = locs + maxstack
    assert regs <= 16, f"{c['name']}{m['name']}: {regs} registers, split the method"
    loc = lambda i: regs - ins + i if i < ins else i - ins
    S = lambda d: locs - ins + d
    prog = decode(code["body"]); order = list(prog); nxt = dict(zip(order, order[1:]))
    handlers = {h for _, _, h, _ in code["table"]}
    state, work, emitted = {0: ()}, [0], {}
    for s, e, h, t in code["table"]: state[h] = ("L",); work.append(h)
    pool, utf = c["pool"], c["utf"]
    outs = 0
    while work:
        pc = work.pop(); op, a = prog[pc]; st = list(state[pc]); out = []
        depth = lambda: len(st)
        def push(k):
            st.append(k)
            if k == "J": st.append("j")
        def pop():
            k = st.pop()
            if k == "j": k = st.pop()
            return k
        def top_reg(): return S(len(st) - (2 if st[-1] == "j" else 1))
        def mv(kind_, dst, src):
            out.append(("w", [src << 12 | dst << 8 | {"J": 0x04, "L": 0x07, "I": 0x01}[kind_]]))
        def w(*words): out.append(("w", list(words)))
        def const(v):
            r = S(depth()); push("I")
            if -32768 <= v <= 32767: w(r << 8 | 0x13, v)
            else: w(r << 8 | 0x14, v, v >> 16)
        flow, targets = True, []
        if op == 0: pass
        elif op == 1: r = S(depth()); push("L"); w(r << 8 | 0x12)
        elif 2 <= op <= 8: const(op - 3)
        elif op in (9, 10): r = S(depth()); push("J"); w(r << 8 | 0x16, op - 9)
        elif op in (16, 17): const(a)
        elif op in (18, 19, 20):
            e = pool[a]
            if e[0] == "int": const(e[1])
            elif e[0] == "long":
                r = S(depth()); push("J"); v = e[1] & 0xFFFFFFFFFFFFFFFF
                w(r << 8 | 0x18, v, v >> 16, v >> 32, v >> 48)
            elif e[0] == "string": r = S(depth()); push("L"); out.append(("str", r, utf(e[1])))
            elif e[0] == "class": r = S(depth()); push("L"); out.append(("type", r << 8 | 0x1c, c["cls"](a)))
            else: raise SystemExit("unsupported ldc")
        elif op in (21, 22, 25):
            k = VAR_OPS[op]; r = S(depth()); push(k); mv(k, r, loc(a))
        elif op in (54, 55, 58):
            k = VAR_OPS[op]; r = top_reg(); pop(); mv(k, loc(a), r)
        elif op in (46, 50, 51, 52):
            pop(); pop(); arr, idx = S(depth()), S(depth() + 1)
            push("L" if op == 50 else "I")
            w(arr << 8 | {46: 0x44, 50: 0x46, 51: 0x48, 52: 0x49}[op], idx << 8 | arr)
        elif op in (79, 83, 84, 85):
            pop(); pop(); pop(); arr, idx, val = (S(depth() + i) for i in range(3))
            w(val << 8 | {79: 0x4b, 83: 0x4d, 84: 0x4f, 85: 0x50}[op], idx << 8 | arr)
        elif op == 87: pop()
        elif op == 88:
            if st[-1] == "j": pop()
            else: pop(); pop()
        elif op == 89:
            k = st[-1]; assert k != "j"; src = S(depth() - 1); r = S(depth()); push(k); mv(k, r, src)
        elif op == 90:                         # dup_x1: a b -> b a b
            b, a_ = st[-1], st[-2]; assert "j" not in (a_, b)
            base = S(depth() - 2); push(b)
            mv(b, base + 2, base + 1); mv(a_, base + 1, base); mv(b, base, base + 2)
            st[-3:] = [b, a_, b]
        elif op in BIN:
            pop(); pop(); x = S(depth()); push("I"); w(x << 8 | BIN[op], (x + 1) << 8 | x)
        elif op == 116: x = S(depth() - 1); w(x << 12 | x << 8 | 0x7b)
        elif op in CONV:
            code_, k = CONV[op]; pop(); x = S(depth()); push(k); w(x << 12 | x << 8 | code_)
        elif op == 132: r = loc(a[0]); w(r << 8 | 0xd8, (a[1] & 0xFF) << 8 | r)
        elif 153 <= op <= 158:
            pop(); out.append(("br", S(depth()) << 8 | (0x38 + op - 153), a)); targets.append(a)
        elif 159 <= op <= 166:
            pop(); pop(); x, y = S(depth()), S(depth() + 1)
            code_ = 0x32 + (op - 159 if op <= 164 else op - 165)
            out.append(("br", y << 12 | x << 8 | code_, a)); targets.append(a)
        elif op in (198, 199):
            pop(); out.append(("br", S(depth()) << 8 | (0x38 if op == 198 else 0x39), a)); targets.append(a)
        elif op == 167: out.append(("br", 0x29, a)); targets.append(a); flow = False
        elif op == 177: w(0x000e); flow = False
        elif op in (172, 173, 176):
            r = top_reg(); pop(); w(r << 8 | {172: 0x0f, 173: 0x10, 176: 0x11}[op]); flow = False
        elif op in (178, 179, 180, 181):
            owner, name, t = c["ref"](a); k = kind(t); f = (owner, name, t); plus = 2 if k == "L" else TYPED.get(t, 0)
            if op == 178: r = S(depth()); push(k); out.append(("field", r << 8 | (0x60 + plus), f))
            elif op == 179: r = top_reg(); pop(); out.append(("field", r << 8 | (0x67 + plus), f))
            elif op == 180:
                pop(); obj = S(depth()); push(k); out.append(("field", obj << 12 | obj << 8 | (0x52 + plus), f))
            else:
                r = top_reg(); pop(); pop(); obj = S(depth()); out.append(("field", obj << 12 | r << 8 | (0x59 + plus), f))
        elif op in (182, 183, 184, 185):
            owner, name, d = c["ref"](a); rt, pt = split_proto(d)
            words = sum(map(width, pt)) + (0 if op == 184 else 1)
            for _ in range(len(pt)): pop()
            if op != 184: pop()
            first = S(depth()); args = [first + i for i in range(words)]
            assert words <= 5, f"call to {name} needs {words} registers"
            outs = max(outs, words)
            if op == 182: how = 0x6e
            elif op == 184: how = 0x71
            elif op == 185: how = 0x72
            elif name == "<init>" or owner == c["name"]: how = 0x70
            else: how = 0x6f
            out.append(("call", how, (owner, name, (rt, pt)), args))
            if rt != "V":
                k = kind(rt); r = S(depth()); push(k)
                w(r << 8 | {"I": 0x0a, "J": 0x0b, "L": 0x0c}[k])
        elif op == 187: r = S(depth()); push("L"); out.append(("type", r << 8 | 0x22, c["cls"](a)))
        elif op in (188, 189):
            t = "[" + c["cls"](a) if op == 189 else {5: "[C", 8: "[B", 10: "[I"}[a]
            pop(); r = S(depth()); push("L"); out.append(("type", r << 12 | r << 8 | 0x23, t))
        elif op == 190: pop(); r = S(depth()); push("I"); w(r << 12 | r << 8 | 0x21)
        elif op == 191: r = top_reg(); pop(); w(r << 8 | 0x27); flow = False
        elif op == 192: r = S(depth() - 1); out.append(("type", r << 8 | 0x1f, c["cls"](a)))
        elif op == 193: pop(); r = S(depth()); push("I"); out.append(("type", r << 12 | r << 8 | 0x20, c["cls"](a)))
        else: raise SystemExit(f"{c['name']}{m['name']}: unsupported JVM opcode {op} at {pc}")
        if pc in handlers: out.insert(0, ("w", [S(0) << 8 | 0x0d]))
        emitted[pc] = out
        follow = targets + ([nxt[pc]] if flow else [])
        for t in follow:
            assert t not in handlers, "normal flow into an exception handler"
            if t not in state: state[t] = tuple(st); work.append(t)
            else: assert len(state[t]) == len(st), f"stack depth differs at {t}"
    return dict(regs=regs, ins=ins, outs=outs, emitted=emitted, order=[p for p in order if p in emitted], table=code["table"], end=len(code["body"]))

# ---------------------------------------------------------------- dex writer
def uleb(v):
    out = bytearray()
    while True:
        b = v & 0x7F; v >>= 7; out.append(b | (0x80 if v else 0))
        if not v: return bytes(out)
def sleb(v):
    out = bytearray()
    while True:
        b = v & 0x7F; v >>= 7
        done = (v == 0 and not b & 0x40) or (v == -1 and b & 0x40)
        out.append(b if done else b | 0x80)
        if done: return bytes(out)

def size_of(i):
    k = i[0]
    return len(i[1]) if k == "w" else 3 if k == "call" else 2

def build_dex(blobs):
    classes = [read_class(b) for b in blobs]
    types, strings, protos, fields, methods = set(), set(), set(), set(), set()
    def T(t): types.add(t); strings.add(t)
    def shorty(p): return "".join("L" if t[0] in "L[" else t for t in (p[0],) + p[1])
    def P(p):
        protos.add(p); strings.add(shorty(p)); T(p[0]); [T(x) for x in p[1]]
    def F(f): fields.add(f); T(f[0]); T(f[2]); strings.add(f[1])
    def M(m): methods.add(m); T(m[0]); strings.add(m[1]); P(m[2])
    for c in classes:
        T(c["name"]); T(c["super"]); [T(i) for i in c["interfaces"]]
        for f in c["fields"]: F((c["name"], f["name"], f["type"]))
        for m in c["methods"]:
            m["ref"] = (c["name"], m["name"], split_proto(m["desc"])); M(m["ref"])
            for n in m["notes"]: T(n)
            m["dalvik"] = translate(c, m) if m["code"] else None
            if not m["dalvik"]: continue
            for out in m["dalvik"]["emitted"].values():
                for i in out:
                    if i[0] == "str": strings.add(i[2])
                    elif i[0] == "type": T(i[2])
                    elif i[0] == "field": F(i[2])
                    elif i[0] == "call": M(i[2])
            for *_, t in m["dalvik"]["table"]:
                if t: T(t)
    assert all(s.isascii() for s in strings), "keep Java strings ASCII"
    strings = sorted(strings); Si = {s: i for i, s in enumerate(strings)}
    types = sorted(types, key=Si.get); Ti = {t: i for i, t in enumerate(types)}
    protos = sorted(protos, key=lambda p: (Ti[p[0]], [Ti[x] for x in p[1]])); Pi = {p: i for i, p in enumerate(protos)}
    fields = sorted(fields, key=lambda f: (Ti[f[0]], Si[f[1]], Ti[f[2]])); Fi = {f: i for i, f in enumerate(fields)}
    methods = sorted(methods, key=lambda m: (Ti[m[0]], Si[m[1]], Pi[m[2]])); Mi = {m: i for i, m in enumerate(methods)}

    off, at = [], 0x70
    for n, each in ((len(strings), 4), (len(types), 4), (len(protos), 12), (len(fields), 8), (len(methods), 8), (len(classes), 32)):
        off.append(at if n else 0); at += n * each
    data_off = at
    data = bytearray(); sections = []          # (map type, count, offset)
    here = lambda: data_off + len(data)
    def align():
        while here() % 4: data.append(0)
    def section(code, items, aligned=False):
        """items: list of callables returning bytes; returns their offsets."""
        if not items: return []
        offs = []
        for make in items:
            if aligned: align()
            offs.append(here()); data.extend(make())
        sections.append((code, len(items), offs[0])); return offs

    lists = sorted({p[1] for p in protos if p[1]} | {tuple(c["interfaces"]) for c in classes if c["interfaces"]},
                   key=lambda l: [Ti[x] for x in l])
    lo = section(0x1001, [lambda l=l: u32(len(l)) + b"".join(u16(Ti[x]) for x in l) for l in lists], True)
    list_off = dict(zip(lists, lo))

    def assemble(m):
        d = m["dalvik"]; addr, pos = {}, 0
        for pc in d["order"]:
            addr[pc] = pos; pos += sum(map(size_of, d["emitted"][pc]))
        total = pos; words = []
        for pc in d["order"]:
            for i in d["emitted"][pc]:
                k, h = i[0], len(words)
                if k == "w": words += i[1]
                elif k == "str": words += [i[1] << 8 | 0x1a, Si[i[2]]]
                elif k == "type": words += [i[1], Ti[i[2]]]
                elif k == "field": words += [i[1], Fi[i[2]]]
                elif k == "br":
                    delta = addr[i[2]] - h; assert delta != 0 and -32768 <= delta <= 32767
                    words += [i[1], delta]
                else:
                    _, how, ref, args = i; g = args + [0] * (5 - len(args))
                    words += [len(args) << 12 | g[4] << 8 | how, Mi[ref], g[0] | g[1] << 4 | g[2] << 8 | g[3] << 12]
        assert len(words) == total
        # exception table: cut the (possibly overlapping) JVM ranges into ordered, separate blocks
        rows = []
        starts = d["order"] + [d["end"]]
        at_ = lambda pc: next((addr[p] for p in d["order"] if p >= pc), total)
        cuts = sorted({at_(x) for s, e, h, t in d["table"] for x in (s, e)})
        for a, b in zip(cuts, cuts[1:]):
            hs = [(t, addr[h]) for s, e, h, t in d["table"] if at_(s) <= a and b <= at_(e)]
            if hs: rows.append((a, b - a, hs))
        out = u16(d["regs"]) + u16(d["ins"]) + u16(d["outs"]) + u16(len(rows)) + u32(0) + u32(total)
        out += b"".join(u16(w) for w in words)
        if rows:
            if total % 2: out += u16(0)
            blobs_, table = [], b""
            head = uleb(len(rows)); cur = len(head)
            for a, n, hs in rows:
                typed, rest = [], None
                for t, h in hs:
                    if t is None: rest = h; break
                    typed.append((t, h))
                enc = sleb(-len(typed) if rest is not None else len(typed)) + b"".join(uleb(Ti[t]) + uleb(h) for t, h in typed)
                if rest is not None: enc += uleb(rest)
                table += u32(a) + u16(n) + u16(cur); cur += len(enc); blobs_.append(enc)
            out += table + head + b"".join(blobs_)
        return out

    coded = [m for c in classes for m in c["methods"] if m["dalvik"]]
    code_off = dict(zip((m["ref"] for m in coded), section(0x2001, [lambda m=m: assemble(m) for m in coded], True)))
    str_off = section(0x2002, [lambda s=s: uleb(len(s)) + s.encode() + b"\0" for s in strings])

    noted = [m for c in classes for m in c["methods"] if m["notes"]]
    items = section(0x2004, [lambda n=n: b"\x01" + uleb(Ti[n]) + uleb(0) for m in noted for n in sorted(m["notes"], key=Ti.get)])
    sets_in, k = [], 0
    for m in noted:
        n = len(m["notes"]); sets_in.append(items[k:k + n]); k += n
    set_off = dict(zip((m["ref"] for m in noted), section(0x1003, [lambda s=s: u32(len(s)) + b"".join(map(u32, s)) for s in sets_in], True)))
    dirs_for = [c for c in classes if any(m["notes"] for m in c["methods"])]
    def directory(c):
        ms = sorted((m for m in c["methods"] if m["notes"]), key=lambda m: Mi[m["ref"]])
        return u32(0) + u32(0) + u32(len(ms)) + u32(0) + b"".join(u32(Mi[m["ref"]]) + u32(set_off[m["ref"]]) for m in ms)
    dir_off = dict(zip((c["name"] for c in dirs_for), section(0x2006, [lambda c=c: directory(c) for c in dirs_for], True)))

    def class_data(c):
        fs = sorted(c["fields"], key=lambda f: Fi[(c["name"], f["name"], f["type"])])
        statics = [f for f in fs if f["flags"] & 8]; inst = [f for f in fs if not f["flags"] & 8]
        ms = sorted(c["methods"], key=lambda m: Mi[m["ref"]])
        is_direct = lambda m: m["flags"] & 0x000A or m["name"].startswith("<")
        direct = [m for m in ms if is_direct(m)]; virtual = [m for m in ms if not is_direct(m)]
        out = b"".join(uleb(len(x)) for x in (statics, inst, direct, virtual))
        for group in (statics, inst):
            prev = 0
            for f in group:
                i = Fi[(c["name"], f["name"], f["type"])]; out += uleb(i - prev) + uleb(f["flags"] & 0x50DF); prev = i
        for group in (direct, virtual):
            prev = 0
            for m in group:
                i = Mi[m["ref"]]; fl = m["flags"] & 0x1DDF
                if m["name"].startswith("<"): fl |= 0x10000
                out += uleb(i - prev) + uleb(fl) + uleb(code_off.get(m["ref"], 0)); prev = i
        return out
    cd_off = dict(zip((c["name"] for c in classes), section(0x2000, [lambda c=c: class_data(c) for c in classes])))
    align(); map_off = here()
    head_sections = [(0x0000, 1, 0)] + [(code, n, o) for code, n, o in
        ((1, len(strings), off[0]), (2, len(types), off[1]), (3, len(protos), off[2]), (4, len(fields), off[3]),
         (5, len(methods), off[4]), (6, len(classes), off[5])) if n]
    entries = sorted(head_sections + sections + [(0x1000, 1, map_off)], key=lambda e: e[2])
    data.extend(u32(len(entries)) + b"".join(u16(t) + u16(0) + u32(n) + u32(o) for t, n, o in entries))
    align()

    ids = b"".join(map(u32, str_off)) + b"".join(u32(Si[t]) for t in types)
    ids += b"".join(u32(Si[shorty(p)]) + u32(Ti[p[0]]) + u32(list_off.get(p[1], 0)) for p in protos)
    ids += b"".join(u16(Ti[f[0]]) + u16(Ti[f[2]]) + u32(Si[f[1]]) for f in fields)
    ids += b"".join(u16(Ti[m[0]]) + u16(Pi[m[2]]) + u32(Si[m[1]]) for m in methods)
    for c in classes:
        ids += u32(Ti[c["name"]]) + u32(c["flags"] & 0x761F) + u32(Ti[c["super"]]) + u32(list_off.get(tuple(c["interfaces"]), 0))
        ids += u32(0xFFFFFFFF) + u32(dir_off.get(c["name"], 0)) + u32(cd_off[c["name"]]) + u32(0)
    size = data_off + len(data)
    head = u32(size) + u32(0x70) + u32(0x12345678) + u32(0) + u32(0) + u32(map_off)
    for n, o in zip((len(strings), len(types), len(protos), len(fields), len(methods), len(classes)), off):
        head += u32(n) + u32(o)
    head += u32(len(data)) + u32(data_off)
    rest = head + ids + bytes(data)
    signed = hashlib.sha1(rest).digest() + rest
    return b"dex\n035\0" + u32(zlib.adler32(signed)) + signed
