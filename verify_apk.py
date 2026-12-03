#!/usr/bin/env python3
"""Re-reads the finished APK from its bytes: zip integrity, v2 signature, resource alignment,
binary manifest, and a decode + register check of every Dalvik instruction."""
import hashlib, struct, sys, zipfile, zlib
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
path = sys.argv[1]; b = open(path, "rb").read()
U16 = lambda d, o: struct.unpack_from("<H", d, o)[0]; U32 = lambda d, o: struct.unpack_from("<I", d, o)[0]; U64 = lambda d, o: struct.unpack_from("<Q", d, o)[0]
def check(name, cond):
    print("PASS" if cond else "FAIL", name)
    if not cond: sys.exit(1)
z = zipfile.ZipFile(path); check("zip CRCs", z.testzip() is None)
for i in z.infolist():
    if i.compress_type == 0:
        off = i.header_offset + 30 + U16(b, i.header_offset + 26) + U16(b, i.header_offset + 28); check("aligned " + i.filename, off % 4 == 0)
eo = b.rfind(b"PK\x05\x06"); cd = U32(b, eo + 16); check("signing block magic", b[cd - 16:cd] == b"APK Sig Block 42")
size = U64(b, cd - 24); start = cd - size - 8; check("signing block size", U64(b, start) == size and U32(b, start + 16) == 0x7109871a)
val = b[start + 20:start + 16 + U64(b, start + 8)]
def seq(d):
    o, out = 0, []
    while o < len(d):
        n = U32(d, o); out.append(d[o + 4:o + 4 + n]); o += 4 + n
    return out
signer = seq(seq(val)[0])[0]; signed, sigs, pub = seq(signer); digs, certs, _ = seq(signed)[:3]
sig = seq(sigs)[0]; key = serialization.load_der_public_key(pub)
key.verify(seq(sig[4:])[0], signed, padding.PKCS1v15(), hashes.SHA256()); check("RSA signature", True)
cert = x509.load_der_x509_certificate(seq(certs)[0])
check("certificate matches key", cert.public_key().public_numbers() == key.public_numbers())
eocd = bytearray(b[eo:]); eocd[16:20] = struct.pack("<I", start); parts = []
for s in (b[:start], b[cd:eo], bytes(eocd)):
    for i in range(0, len(s), 1 << 20):
        c = s[i:i + (1 << 20)]; parts.append(hashlib.sha256(b"\xa5" + struct.pack("<I", len(c)) + c).digest())
top = hashlib.sha256(b"\x5a" + struct.pack("<I", len(parts)) + b"".join(parts)).digest()
check("content digest", seq(seq(digs)[0][4:])[0] == top)
# manifest
m = z.read("AndroidManifest.xml"); check("manifest chunk size", U32(m, 4) == len(m)); o, strs, depth = 8, [], 0
while o < len(m):
    t, hs, n = U16(m, o), U16(m, o + 2), U32(m, o + 4); assert n >= 8 and n % 4 == 0
    if t == 1:
        base = o + U32(m, o + 20)
        for i in range(U32(m, o + 8)):
            p = base + U32(m, o + 28 + 4 * i); strs.append(m[p + 2:p + 2 + 2 * U16(m, p)].decode("utf-16-le"))
    if t == 0x102:
        attrs = []
        for i in range(U16(m, o + 28)):
            a = o + 36 + 20 * i; ty, dv = m[a + 15], U32(m, a + 16); attrs.append(f"{strs[U32(m, a + 4)]}={strs[dv] if ty == 3 else hex(dv)}")
        print("   " + "  " * depth + "<" + strs[U32(m, o + 20)] + " " + " ".join(attrs) + ">"); depth += 1
    if t == 0x103: depth -= 1
    o += n
check("manifest tree balanced", depth == 0)
r = z.read("resources.arsc"); check("resource table size", U32(r, 4) == len(r))
# dex: structure, checksum and a register type check of every path in every method
from dexcheck import verify
d = z.read("classes.dex"); check("dex size", U32(d, 32) == len(d))
try: methods, checked = verify(d); check(f"bytecode: {methods} methods, {checked} instructions type-checked", True)
except AssertionError as e: print(e); check("bytecode type check", False)
print("ALL APK CHECKS PASSED")
