#!/usr/bin/env python3
"""TOC walker v3 - empirical grammar for rUGP schema-4 TOC (Muv-Luv Steam):

    node := flags:u16 (0xC1xx/0xC3xx, &8=set)
            [skip:u8 if flags&0x8000]
            class := u16 (0xFFFF -> schema:u16 len:u8 raw[len]; else backref idx)
            id1:i32 id2:i32   (flags&8)
            nchild:u16        (0xC108/0xC308 means 0 + pushback: it is next flags)

Class names decoded with GARbro tables have known corruption ('c'<->u);
we keep raw bytes + guess, fuzzy-match against expected engine classes.
"""
import struct
import sys
import os


from rio_decrypt import read_encrypted, decrypt_ici, ICI_KEY, ENC_SIG
from toc_parse import Reader, decode_offset, decode_size, CHARMAP1, CHARMAP2, CHARMAP3

MASK32 = 0xFFFFFFFF
FLAGS_PUSHBACK = {0xC108, 0xC308}


def decode_class_name(enc):
    out = bytearray()
    bitpos = 0
    def getbit():
        nonlocal bitpos
        if bitpos >= len(enc) * 8:
            return -1
        b = (enc[bitpos >> 3] >> (bitpos & 7)) & 1
        bitpos += 1
        return b
    def getbits(n):
        v = 0
        for k in range(n):
            b = getbit()
            if b < 0:
                return -1
            v |= b << k
        return v
    if getbit() == 0:
        out.append(ord('C'))
    while True:
        b = getbit()
        if b < 0:
            break
        if b == 0:
            idx = getbits(4)
            if idx < 0: break
            out.append(ord(CHARMAP1[idx]))
        elif getbit() != 0:
            idx = getbits(5)
            if idx < 0: break
            out.append(ord(CHARMAP3[idx]))
        else:
            idx = getbits(4)
            if idx < 0: break
            if idx != 0:
                out.append(ord(CHARMAP2[idx]))
            else:
                c = getbits(8)
                if c < 0: break
                out.append(c)
    return bytes(out).decode("cp932", "replace")


class Walker:
    def __init__(self, blob, shift=0):
        self.b = blob
        self.p = 0
        self.shift = shift
        self.classes = ["<null>", "<arc>"]
        self.nodes = []
        self.name_samples = {}
        self.root_placeholder_done = False

    def u8(self):
        v = self.b[self.p]; self.p += 1; return v

    def u16(self):
        v = struct.unpack_from("<H", self.b, self.p)[0]; self.p += 2; return v

    def i32(self):
        v = struct.unpack_from("<i", self.b, self.p)[0]; self.p += 4; return v

    def peek_u16(self):
        return struct.unpack_from("<H", self.b, self.p)[0]

    def read_class(self):
        wtag = self.u16()
        if wtag == 0x7FFF:
            raise ValueError("extended tag")
        obt = (((wtag & 0x8000) << 16) | (wtag & ~0x8000)) & MASK32
        if not (obt & 0x80000000):
            return None
        if wtag == 0xFFFF:
            schema = self.u16()
            length = self.u8()
            if length == 0xFF:
                length = self.u16()
            raw = self.b[self.p:self.p+length]; self.p += length
            name = decode_class_name(raw)
            self.classes.append(name)
            self.name_samples.setdefault(name, raw.hex())
            return name
        idx = obt & 0x7FFFFFFF
        if idx >= len(self.classes):
            raise ValueError(f"class idx {idx} oob")
        return self.classes[idx]

    def read_ctype(self):
        c = self.u16()
        if c == 0x1E57:
            return self.read_class()
        if c in (0x2D6B, 0x2F1A):
            self.u16()
            n = self.u16()
            if n >= 0x40:
                raise ValueError("basic type too long")
            self.p += n
            return "<basic>"
        raise ValueError(f"unsupported ctype {c:#06x}")

    def walk_node(self, depth=0):
        flags = self.u16()
        br = flags & 7
        if br == 0:
            if flags & 0x8000:
                self.u8()
            cls = self.read_class()
        elif br == 1:
            self.i32()
            cls = self.read_ctype()
        else:
            raise ValueError(f"unexpected branch {flags:#06x}")
        id1 = id2 = None
        if flags & 8:
            id1 = self.i32() & MASK32
            id2 = self.i32() & MASK32
        nchild = self.u16()
        if nchild in FLAGS_PUSHBACK:
            self.p -= 2
            nchild = 0
        if nchild > 65535:
            raise ValueError(f"implausible child count {nchild}")
        off = (decode_offset(id1) << self.shift) if id1 is not None else None
        size = decode_size(id2) if id2 is not None else None
        rec = {"class": cls, "off": off, "size": size,
               "raw1": id1, "raw2": id2, "nchild": nchild, "depth": depth}
        self.nodes.append(rec)
        for _ in range(nchild):
            self.walk_node(depth + 1)


def main():
    rio_path = sys.argv[1] if len(sys.argv) > 1 else \
        "muvluv16.rio"
    ici_path = rio_path + ".ici"

    raw = open(ici_path, "rb").read()
    plain, _ = read_encrypted(raw, 0, ICI_KEY)
    dec = decrypt_ici(plain)
    r = Reader(dec)
    assert r.i32() & MASK32 == 0x673CE92A
    r.u16(); r.u16()
    assert r.u16() == 0xFFFF
    r.u16()
    cls_len = r.u16()
    r.raw(cls_len)
    r.count()
    aver = r.i32()
    r.i32(); r.u8(); r.u8()
    if aver >= 10:
        r.i32(); r.i32()
    r.i32(); r.i32(); r.i32()
    toc_off = r.i32() & MASK32
    toc_size = r.i32() & MASK32

    f = open(rio_path, "rb")
    shift = 0
    to = toc_off
    f.seek(to)
    if struct.unpack("<I", f.read(4))[0] != ENC_SIG:
        to = toc_off * 2
        shift = 1
        f.seek(to)
        assert struct.unpack("<I", f.read(4))[0] == ENC_SIG
    f.seek(to)
    blob = f.read(toc_size)
    print(f"[toc] @{to:#x} size={toc_size:#x} shift={shift}")

    w = Walker(blob, shift=shift)
    sig = w.i32() & MASK32
    assert sig == ENC_SIG
    ver = w.u16()
    hi = w.u16()
    w.u16()                       # wtag FFFF
    w.u16()                       # schema
    nlen = w.u8()
    root_raw = w.b[w.p:w.p+nlen]; w.p += nlen
    root_name = decode_class_name(root_raw)
    # GARbro load_array: [null, arc] + MapObjectEntry(root obj) BEFORE class name;
    # without the placeholder every back-reference index is off by one
    w.classes.append("<root_obj>")
    w.classes.append(root_name)
    w.name_samples.setdefault(root_name, root_raw.hex())
    print(f"[toc] root={root_name!r}")
    top = w.u16()
    print(f"[toc] top-level count={top}")
    for i in range(top):
        try:
            w.walk_node()
        except (ValueError, IndexError, struct.error) as e:
            print(f"[toc] stop at child {i}: {e} pos={w.p:#x}")
            break

    from collections import Counter
    cc = Counter(n["class"] for n in w.nodes)
    print(f"\n[nodes] {len(w.nodes)}")
    for k, v in cc.most_common():
        print(f"    {k!r}: {v}")

    named = [n for n in w.nodes if n["off"] is not None]
    print(f"\n[entries with data] {len(named)}")
    for n in named[:15]:
        print(f"    {n['class']!r:30s} off={n['off']:#011x} size={n['size']:#x}")

    import json
    json.dump(w.nodes, open("toc_nodes.json", "w"), indent=1)
    print("saved toc_nodes.json")


if __name__ == "__main__":
    main()
