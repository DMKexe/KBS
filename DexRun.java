import java.lang.reflect.*;
import java.nio.*;
import java.util.*;

/** A small Dalvik interpreter so the shipped classes.dex can be run and tested on a desktop Java runtime.
 *  App classes are interpreted instruction by instruction; java.* calls go to the real runtime. */
public class DexRun {
  record Prim(int i) {}
  record Wide(long j) {}
  static final class Uninit { final String type; Uninit(String t) { type = t; } }
  final class Obj implements Runnable {
    final String cls; final Map<String, Object> f = Collections.synchronizedMap(new HashMap<>());
    Obj(String c) { cls = c; }
    public void run() { try { call(find(cls, "run", "()V"), new Object[]{this}); } catch (Throwable t) { t.printStackTrace(); } }
  }
  static final class Body { int regs, ins; int[] code; int[][] tries; List<List<int[]>> handlers = new ArrayList<>(); String name; }

  final ByteBuffer b; final String[] strings; final String[] types;
  final String[][] protos; final String[][] fields; final String[][] methods; final int[] methodProto;
  final Map<String, Body> bodies = new HashMap<>();
  final Set<String> own = new HashSet<>();
  public static final Set<Integer> executed = Collections.synchronizedSet(new HashSet<>());

  int u4(int o) { return b.getInt(o); }
  int u2(int o) { return b.getShort(o) & 0xFFFF; }
  int[] cursor = {0};
  int uleb() { int r = 0, s = 0, x; do { x = b.get(cursor[0]++) & 0xFF; r |= (x & 127) << s; s += 7; } while (x >= 128); return r; }
  int sleb() { int r = 0, s = 0, x; do { x = b.get(cursor[0]++) & 0xFF; r |= (x & 127) << s; s += 7; } while (x >= 128); if (s < 32 && (x & 64) != 0) r |= -1 << s; return r; }

  public DexRun(byte[] data) {
    b = ByteBuffer.wrap(data).order(ByteOrder.LITTLE_ENDIAN);
    strings = new String[u4(0x38)];
    for (int i = 0; i < strings.length; i++) {
      cursor[0] = u4(u4(0x3c) + 4 * i); uleb(); int s = cursor[0], e = s; while (b.get(e) != 0) e++;
      strings[i] = new String(data, s, e - s);
    }
    types = new String[u4(0x40)];
    for (int i = 0; i < types.length; i++) types[i] = strings[u4(u4(0x44) + 4 * i)];
    protos = new String[u4(0x48)][];
    for (int i = 0; i < protos.length; i++) {
      int o = u4(0x4c) + 12 * i, l = u4(o + 8), n = l == 0 ? 0 : u4(l);
      protos[i] = new String[n + 1]; protos[i][0] = types[u4(o + 4)];
      for (int k = 0; k < n; k++) protos[i][k + 1] = types[u2(l + 4 + 2 * k)];
    }
    fields = new String[u4(0x50)][];
    for (int i = 0; i < fields.length; i++) { int o = u4(0x54) + 8 * i; fields[i] = new String[]{types[u2(o)], strings[u4(o + 4)], types[u2(o + 2)]}; }
    methods = new String[u4(0x58)][]; methodProto = new int[methods.length];
    for (int i = 0; i < methods.length; i++) {
      int o = u4(0x5c) + 8 * i; methodProto[i] = u2(o + 2);
      methods[i] = new String[]{types[u2(o)], strings[u4(o + 4)], sig(protos[methodProto[i]])};
    }
    for (int i = 0; i < u4(0x60); i++) {
      int o = u4(0x64) + 32 * i; own.add(types[u4(o)]);
      cursor[0] = u4(o + 24); int sf = uleb(), nf = uleb(), dm = uleb(), vm = uleb();
      for (int k = 0; k < sf + nf; k++) { uleb(); uleb(); }
      for (int group : new int[]{dm, vm}) {
        int idx = 0;
        for (int k = 0; k < group; k++) {
          idx += uleb(); uleb(); int code = uleb(); int back = cursor[0];
          if (code != 0) bodies.put(String.join(" ", methods[idx]), body(code, String.join(" ", methods[idx])));
          cursor[0] = back;
        }
      }
    }
  }
  static String sig(String[] p) { StringBuilder s = new StringBuilder("("); for (int i = 1; i < p.length; i++) s.append(p[i]); return s.append(')').append(p[0]).toString(); }
  Body body(int o, String name) {
    Body m = new Body(); m.name = name; m.regs = u2(o); m.ins = u2(o + 2); int nt = u2(o + 6), n = u4(o + 12);
    m.code = new int[n]; for (int i = 0; i < n; i++) m.code[i] = u2(o + 16 + 2 * i);
    int t = o + 16 + 2 * n + (nt > 0 && n % 2 == 1 ? 2 : 0), list = t + 8 * nt;
    m.tries = new int[nt][];
    for (int i = 0; i < nt; i++) {
      m.tries[i] = new int[]{u4(t + 8 * i), u2(t + 8 * i + 4)};
      cursor[0] = list + u2(t + 8 * i + 6); int size = sleb(); List<int[]> hs = new ArrayList<>();
      for (int k = 0; k < Math.abs(size); k++) hs.add(new int[]{uleb(), uleb()});
      if (size <= 0) hs.add(new int[]{-1, uleb()});
      m.handlers.add(hs);
    }
    return m;
  }

  static Class<?> type(String d) {
    try {
      return switch (d) { case "I" -> int.class; case "Z" -> boolean.class; case "B" -> byte.class; case "C" -> char.class; case "J" -> long.class; case "V" -> void.class;
        default -> d.startsWith("[") ? Array.newInstance(type(d.substring(1)), 0).getClass() : Class.forName(d.substring(1, d.length() - 1).replace('/', '.')); };
    } catch (ClassNotFoundException e) { throw new RuntimeException(e); }
  }
  static Object ref(Object v) { if (v instanceof Prim p) { if (p.i() != 0) throw new IllegalStateException("VERIFY: int used as object"); return null; } return v; }
  static int num(Object v) { if (v instanceof Prim p) return p.i(); throw new IllegalStateException("VERIFY: object used as int: " + v); }
  static Object toJava(String t, Object v) {
    return switch (t) { case "I" -> num(v); case "Z" -> num(v) != 0; case "B" -> (byte) num(v); case "C" -> (char) num(v); case "J" -> ((Wide) v).j(); default -> ref(v); };
  }
  static Object fromJava(String t, Object v) {
    return switch (t) { case "I" -> new Prim((Integer) v); case "Z" -> new Prim((Boolean) v ? 1 : 0); case "B" -> new Prim((Byte) v); case "C" -> new Prim((Character) v); case "J" -> new Wide((Long) v); default -> v; };
  }

  public Body find(String cls, String name, String s) {
    Body m = bodies.get(cls + " " + name + " " + s);
    if (m == null) throw new IllegalStateException("no method " + cls + name + s);
    return m;
  }
  public Object construct(String cls, String s, Object... args) throws Throwable {
    Obj o = new Obj(cls); Object[] all = new Object[args.length + 1]; all[0] = o; System.arraycopy(args, 0, all, 1, args.length);
    call(find(cls, "<init>", s), all); return o;
  }

  @SuppressWarnings("unchecked") static <T extends Throwable> void raise(Throwable t) throws T { throw (T) t; }

  public Object call(Body m, Object[] args) throws Throwable {
    Object[] r = new Object[m.regs]; System.arraycopy(args, 0, r, m.regs - args.length, args.length);
    if (args.length != m.ins) throw new IllegalStateException("VERIFY: " + m.name + " expects " + m.ins + " words, got " + args.length);
    int[] c = m.code; int pc = 0; Object result = null; Throwable caught = null;
    while (true) {
      int w = c[pc], op = w & 0xFF, AA = w >> 8, A = (w >> 8) & 15, B = w >> 12;
      try {
        switch (op) {
          case 0x00 -> pc += 1;
          case 0x01 -> { num(r[B]); r[A] = r[B]; pc += 1; }
          case 0x04 -> { r[A] = r[B]; if (!(r[A] instanceof Wide)) throw new IllegalStateException("VERIFY: wide"); pc += 1; }
          case 0x07 -> { if (r[B] instanceof Prim p && p.i() != 0) throw new IllegalStateException("VERIFY: move-object of int in " + m.name); r[A] = r[B]; pc += 1; }
          case 0x0a, 0x0b, 0x0c -> { r[AA] = result; pc += 1; }
          case 0x0d -> { r[AA] = caught; pc += 1; }
          case 0x0e -> { return null; }
          case 0x0f, 0x10, 0x11 -> { return r[AA]; }
          case 0x12 -> { r[A] = new Prim((short) w >> 12); pc += 1; }
          case 0x13 -> { r[AA] = new Prim((short) c[pc + 1]); pc += 2; }
          case 0x14 -> { r[AA] = new Prim(c[pc + 1] | c[pc + 2] << 16); pc += 3; }
          case 0x16 -> { r[AA] = new Wide((short) c[pc + 1]); pc += 2; }
          case 0x18 -> { long v = 0; for (int i = 0; i < 4; i++) v |= (long) c[pc + 1 + i] << (16 * i); r[AA] = new Wide(v); pc += 5; }
          case 0x1a -> { r[AA] = strings[c[pc + 1]]; pc += 2; }
          case 0x1c -> { r[AA] = type(types[c[pc + 1]]); pc += 2; }
          case 0x1f -> { String t = types[c[pc + 1]]; Object v = ref(r[AA]);
            if (v != null && !(own.contains(t) ? v instanceof Obj o && o.cls.equals(t) : type(t).isInstance(v))) throw new ClassCastException(t); pc += 2; }
          case 0x20 -> { String t = types[c[pc + 1]]; Object v = ref(r[B]); r[A] = new Prim(v != null && (own.contains(t) ? v instanceof Obj o && o.cls.equals(t) : type(t).isInstance(v)) ? 1 : 0); pc += 2; }
          case 0x21 -> { r[A] = new Prim(Array.getLength(ref(r[B]))); pc += 1; }
          case 0x22 -> { String t = types[c[pc + 1]]; r[AA] = own.contains(t) ? new Obj(t) : new Uninit(t); pc += 2; }
          case 0x23 -> { String t = types[c[pc + 1]].substring(1); r[A] = Array.newInstance(own.contains(t) ? Object.class : type(t), num(r[B])); pc += 2; }
          case 0x27 -> raise((Throwable) ref(r[AA]));
          case 0x29 -> pc += (short) c[pc + 1];
          case 0x32, 0x33, 0x34, 0x35, 0x36, 0x37 -> {
            boolean yes;
            if (op <= 0x33) { Object x = r[A], y = r[B]; boolean same = x instanceof Prim && y instanceof Prim ? x.equals(y) : ref(x) == ref(y); yes = (op == 0x32) == same; }
            else { int x = num(r[A]), y = num(r[B]); yes = op == 0x34 ? x < y : op == 0x35 ? x >= y : op == 0x36 ? x > y : x <= y; }
            pc += yes ? (short) c[pc + 1] : 2; }
          case 0x38, 0x39, 0x3a, 0x3b, 0x3c, 0x3d -> {
            Object v = r[AA]; boolean yes;
            if (op <= 0x39) { boolean zero = v instanceof Prim p ? p.i() == 0 : v == null; yes = (op == 0x38) == zero; }
            else { int x = num(v); yes = op == 0x3a ? x < 0 : op == 0x3b ? x >= 0 : op == 0x3c ? x > 0 : x <= 0; }
            pc += yes ? (short) c[pc + 1] : 2; }
          case 0x44, 0x46, 0x48, 0x49 -> { Object arr = ref(r[c[pc + 1] & 255]); int i = num(r[c[pc + 1] >> 8]);
            Object v = Array.get(arr, i); r[AA] = op == 0x46 ? v : new Prim(v instanceof Character ch ? ch : ((Number) v).intValue()); pc += 2; }
          case 0x4b, 0x4d, 0x4f, 0x50 -> { Object arr = ref(r[c[pc + 1] & 255]); int i = num(r[c[pc + 1] >> 8]);
            Array.set(arr, i, op == 0x4d ? ref(r[AA]) : op == 0x4f ? (Object) (byte) num(r[AA]) : op == 0x50 ? (Object) (char) num(r[AA]) : (Object) num(r[AA])); pc += 2; }
          case 0x52, 0x53, 0x54, 0x55, 0x56, 0x57, 0x58 -> { String[] f = fields[c[pc + 1]]; Obj o = (Obj) ref(r[B]);
            if (o == null) throw new NullPointerException(); Object v = o.f.get(f[1]); if (v == null && !f[2].startsWith("L") && !f[2].startsWith("[")) v = new Prim(0); r[A] = v; pc += 2; }
          case 0x59, 0x5a, 0x5b, 0x5c, 0x5d, 0x5e, 0x5f -> { String[] f = fields[c[pc + 1]]; Obj o = (Obj) ref(r[B]);
            if (o == null) throw new NullPointerException(); if (op == 0x5b) { o.f.put(f[1], ref(r[A])); } else { num(r[A]); o.f.put(f[1], r[A]); } pc += 2; }
          case 0x6e, 0x6f, 0x70, 0x71, 0x72 -> {
            int n = w >> 12, g = (w >> 8) & 15, idx = c[pc + 1], regs = c[pc + 2];
            int[] a = {regs & 15, (regs >> 4) & 15, (regs >> 8) & 15, (regs >> 12) & 15, g};
            Object[] words = new Object[n]; for (int i = 0; i < n; i++) words[i] = r[a[i]];
            String[] me = methods[idx], p = protos[methodProto[idx]]; boolean isStatic = op == 0x71;
            if (own.contains(me[0]) && bodies.containsKey(String.join(" ", me))) {
              if (!isStatic && ref(words[0]) == null) throw new NullPointerException(me[1]);
              result = call(bodies.get(String.join(" ", me)), words);
            } else if (me[1].equals("<init>")) {
              if (!(words[0] instanceof Obj)) {
                Uninit u = (Uninit) words[0]; Class<?>[] pt = new Class<?>[p.length - 1]; Object[] av = new Object[p.length - 1];
                for (int i = 1, k = 1; i < p.length; i++) { pt[i - 1] = type(p[i]); Object v = words[k]; if (v instanceof Obj && !pt[i - 1].isInstance(v)) throw new IllegalStateException("VERIFY: arg"); av[i - 1] = toJava(p[i], v); k += p[i].equals("J") ? 2 : 1; }
                Object made = type(u.type).getConstructor(pt).newInstance(av);
                for (int i = 0; i < r.length; i++) if (r[i] == u) r[i] = made;
              }
            } else {
              Class<?>[] pt = new Class<?>[p.length - 1]; Object[] av = new Object[p.length - 1];
              for (int i = 1, k = isStatic ? 0 : 1; i < p.length; i++) { pt[i - 1] = type(p[i]); av[i - 1] = toJava(p[i], words[k]); k += p[i].equals("J") ? 2 : 1; }
              Method jm = type(me[0]).getMethod(me[1], pt); Object self = isStatic ? null : ref(words[0]);
              if (!isStatic && self == null) throw new NullPointerException(me[1]);
              Object v = jm.invoke(self, av); result = p[0].equals("V") ? null : fromJava(p[0], v);
            }
            pc += 3; }
          case 0x7b -> { r[A] = new Prim(-num(r[B])); pc += 1; }
          case 0x81 -> { r[A] = new Wide(num(r[B])); pc += 1; }
          case 0x8d -> { r[A] = new Prim((byte) num(r[B])); pc += 1; }
          case 0x8e -> { r[A] = new Prim((char) num(r[B])); pc += 1; }
          case 0x8f -> { r[A] = new Prim((short) num(r[B])); pc += 1; }
          case 0x90, 0x91, 0x92, 0x93, 0x94, 0x95, 0x96, 0x97, 0x98, 0x99, 0x9a -> { int x = num(r[c[pc + 1] & 255]), y = num(r[c[pc + 1] >> 8]);
            r[AA] = new Prim(switch (op) { case 0x90 -> x + y; case 0x91 -> x - y; case 0x92 -> x * y; case 0x93 -> x / y; case 0x94 -> x % y; case 0x95 -> x & y; case 0x96 -> x | y; case 0x97 -> x ^ y; case 0x98 -> x << y; case 0x99 -> x >> y; default -> x >>> y; }); pc += 2; }
          case 0xd8 -> { r[AA] = new Prim(num(r[c[pc + 1] & 255]) + (byte) (c[pc + 1] >> 8)); pc += 2; }
          default -> throw new IllegalStateException("opcode " + Integer.toHexString(op));
        }
      } catch (Throwable t) {
        if (t instanceof InvocationTargetException it) t = it.getCause();
        if (t instanceof IllegalStateException s && String.valueOf(s.getMessage()).startsWith("VERIFY")) { System.err.println(s.getMessage() + " in " + m.name + " at " + pc); System.exit(3); }
        int to = -1;
        for (int i = 0; i < m.tries.length && to < 0; i++)
          if (pc >= m.tries[i][0] && pc < m.tries[i][0] + m.tries[i][1])
            for (int[] h : m.handlers.get(i)) if (h[0] < 0 || type(types[h[0]]).isInstance(t)) { to = h[1]; break; }
        if (to < 0) raise(t);
        caught = t; pc = to;
      }
    }
  }
}
