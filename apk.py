#!/usr/bin/env python3
"""Builds a signed APK with no Android SDK: writes the binary manifest, resource table,
Dalvik bytecode (WebView activity and LAN server, from src/android), aligned zip and APK Signature Scheme v2 block."""
import datetime, hashlib, io, pathlib, struct, zlib
from logo import icon_png
from dexbuild import dex      # the app's Java, compiled and converted (see tools/j2d.py)
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.x509.oid import NameOID

ROOT = pathlib.Path(__file__).resolve().parent.parent
PKG = "com.godsownroads.bussim"
LABEL = "Kerala Bus Sim"
VERSION_CODE, VERSION_NAME = 12, "4.5"
MIN_SDK, TARGET_SDK = 24, 34
# only for LAN play on the same Wi-Fi or hotspot; none of these asks the player anything
PERMISSIONS = ("INTERNET", "ACCESS_NETWORK_STATE", "ACCESS_WIFI_STATE", "CHANGE_WIFI_MULTICAST_STATE")
u16 = lambda v: struct.pack("<H", v & 0xFFFF)
u32 = lambda v: struct.pack("<I", v & 0xFFFFFFFF)
u64 = lambda v: struct.pack("<Q", v)
pad4 = lambda b: b + b"\0" * (-len(b) % 4)
chunk = lambda t, hsize, rest: u16(t) + u16(hsize) + u32(8 + len(rest)) + rest

# ---------- launcher icon (original low-poly art, drawn by tools/logo.py) ----------
def icon():
    return icon_png(192)

# ---------- binary XML ----------
def string_pool(strings):
    offs, data = [], b""
    for s in strings:
        offs.append(len(data)); data += u16(len(s)) + s.encode("utf-16-le") + u16(0)
    data = pad4(data)
    body = u32(len(strings)) + u32(0) + u32(0) + u32(28 + 4 * len(strings)) + u32(0) + b"".join(map(u32, offs)) + data
    return chunk(0x0001, 28, body)

ATTR = {"theme": 0x01010000, "label": 0x01010001, "icon": 0x01010002, "name": 0x01010003, "exported": 0x01010010,
        "screenOrientation": 0x0101001e, "configChanges": 0x0101001f, "minSdkVersion": 0x0101020c, "versionCode": 0x0101021b,
        "versionName": 0x0101021c, "targetSdkVersion": 0x01010270, "allowBackup": 0x01010280, "hardwareAccelerated": 0x010102d3}
NS = "http://schemas.android.com/apk/res/android"
REF = lambda v: (0x01, v); INT = lambda v: (0x10, v); HEX = lambda v: (0x11, v); BOOL = lambda v: (0x12, 0xFFFFFFFF if v else 0)

def manifest():
    tree = ("manifest", [(None, "package", PKG), (NS, "versionCode", INT(VERSION_CODE)), (NS, "versionName", VERSION_NAME)], [
        ("uses-sdk", [(NS, "minSdkVersion", INT(MIN_SDK)), (NS, "targetSdkVersion", INT(TARGET_SDK))], []),
        *[("uses-permission", [(NS, "name", "android.permission." + p)], []) for p in PERMISSIONS],
        ("application", [(NS, "theme", REF(0x0103000a)), (NS, "label", LABEL), (NS, "icon", REF(0x7f010000)), (NS, "allowBackup", BOOL(True)), (NS, "hardwareAccelerated", BOOL(True))], [
            ("activity", [(NS, "name", PKG + ".MainActivity"), (NS, "exported", BOOL(True)), (NS, "screenOrientation", INT(6)), (NS, "configChanges", HEX(0x1fb0))], [
                ("intent-filter", [], [("action", [(NS, "name", "android.intent.action.MAIN")], []),
                                       ("category", [(NS, "name", "android.intent.category.LAUNCHER")], [])])])])])
    strings = sorted(ATTR, key=ATTR.get)
    def add(s):
        if s not in strings: strings.append(s)
        return strings.index(s)
    add("android"); add(NS)
    def node(t, body): return u16(t) + u16(16) + u32(16 + len(body)) + u32(1) + u32(0xFFFFFFFF) + body
    def element(e):
        name, attrs, kids = e
        attrs = sorted(attrs, key=lambda a: ATTR[a[1]] if a[0] else 0xFFFFFFFF)
        body = u32(0xFFFFFFFF) + u32(add(name)) + u16(20) + u16(20) + u16(len(attrs)) + u16(0) * 3
        for ns, an, val in attrs:
            raw, (typ, data) = (0xFFFFFFFF, val) if isinstance(val, tuple) else (add(val), (0x03, add(val)))
            body += u32(add(ns) if ns else 0xFFFFFFFF) + u32(add(an)) + u32(raw) + u16(8) + bytes([0, typ]) + u32(data)
        out = node(0x0102, body)
        for k in kids: out += element(k)
        return out + node(0x0103, u32(0xFFFFFFFF) + u32(add(name)))
    nodes = element(tree)
    ns = u32(add("android")) + u32(add(NS))
    resmap = chunk(0x0180, 8, b"".join(u32(ATTR[s]) for s in sorted(ATTR, key=ATTR.get)))
    return chunk(0x0003, 8, string_pool(strings) + resmap + node(0x0100, ns) + nodes + node(0x0101, ns))

# ---------- resources.arsc (one drawable: the icon) ----------
def resources():
    tstr, kstr = string_pool(["drawable"]), string_pool(["icon"])
    spec = u16(0x0202) + u16(16) + u32(20) + bytes([1, 0]) + u16(0) + u32(1) + u32(0)
    config = bytearray(64); config[0:4] = u32(64); config[14:16] = u16(640)
    entry = u16(8) + u16(0) + u32(0) + u16(8) + bytes([0, 3]) + u32(0)
    typ = u16(0x0201) + u16(84) + u32(88 + len(entry)) + bytes([1, 0]) + u16(0) + u32(1) + u32(88) + bytes(config) + u32(0) + entry
    name = PKG.encode("utf-16-le").ljust(256, b"\0")
    head = u32(0x7f) + name + u32(288) + u32(1) + u32(288 + len(tstr)) + u32(1) + u32(0)
    body = tstr + kstr + spec + typ
    package = u16(0x0200) + u16(288) + u32(288 + len(body)) + head + body
    return chunk(0x0002, 12, u32(1) + string_pool(["res/icon.png"]) + package)

# ---------- zip (stored files 4-byte aligned) ----------
def make_zip(files):
    body, central = bytearray(), bytearray()
    for name, data, store in files:
        nm = name.encode(); crc = zlib.crc32(data)
        if store: comp, method = data, 0
        else:
            c = zlib.compressobj(9, zlib.DEFLATED, -15); comp, method = c.compress(data) + c.flush(), 8
        off = len(body); extra = b"\0" * ((-(off + 30 + len(nm))) % 4) if store else b""
        common = u16(20) + u16(0) + u16(method) + u16(0) + u16(0x5d7c) + u32(crc) + u32(len(comp)) + u32(len(data)) + u16(len(nm))
        body += b"PK\x03\x04" + common + u16(len(extra)) + nm + extra + comp
        central += b"PK\x01\x02" + u16(20) + common + u16(0) + u16(0) + u16(0) + u16(0) + u32(0) + u32(off) + nm
    eocd = lambda cd_off: b"PK\x05\x06" + u16(0) + u16(0) + u16(len(files)) * 2 + u32(len(central)) + u32(cd_off) + u16(0)
    return bytes(body), bytes(central), eocd

# ---------- APK Signature Scheme v2 ----------
lp = lambda b: u32(len(b)) + b
def load_key():
    kf = ROOT / "signing" / "release-key.pem"; cf = ROOT / "signing" / "release-cert.pem"
    if not kf.exists():
        kf.parent.mkdir(exist_ok=True)
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        nm = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Kerala Bus Simulator")])
        start = datetime.datetime(2026, 1, 1)
        cert = (x509.CertificateBuilder().subject_name(nm).issuer_name(nm).public_key(key.public_key()).serial_number(x509.random_serial_number())
                .not_valid_before(start).not_valid_after(start + datetime.timedelta(days=365 * 30)).sign(key, hashes.SHA256()))
        kf.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        cf.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    return serialization.load_pem_private_key(kf.read_bytes(), None), x509.load_pem_x509_certificate(cf.read_bytes())

def digest(sections):
    parts = []
    for s in sections:
        for i in range(0, len(s), 1 << 20):
            c = s[i:i + (1 << 20)]; parts.append(hashlib.sha256(b"\xa5" + u32(len(c)) + c).digest())
    return hashlib.sha256(b"\x5a" + u32(len(parts)) + b"".join(parts)).digest()

def sign(body, central, eocd):
    key, cert = load_key(); ALG = 0x0103
    dg = digest([body, central, eocd(len(body))])
    signed = lp(lp(u32(ALG) + lp(dg))) + lp(lp(cert.public_bytes(serialization.Encoding.DER))) + lp(b"")
    sig = key.sign(signed, padding.PKCS1v15(), hashes.SHA256())
    pub = key.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    signer = lp(signed) + lp(lp(u32(ALG) + lp(sig))) + lp(pub)
    value = lp(lp(signer))
    pair = u64(4 + len(value)) + u32(0x7109871a) + value
    size = len(pair) + 24
    block = u64(size) + pair + u64(size) + b"APK Sig Block 42"
    return body + block + central + eocd(len(body) + len(block))

def main():
    game = (ROOT / "dist/index.html").read_bytes()
    files = [("AndroidManifest.xml", manifest(), False), ("classes.dex", dex(), False), ("resources.arsc", resources(), True),
             ("res/icon.png", icon(), True), ("assets/index.html", game, False)]
    apk = sign(*make_zip(files))
    out = ROOT / "dist/KeralaBusSimulator.apk"; out.write_bytes(apk)
    print(out, len(apk), "bytes")

if __name__ == "__main__": main()
