#!/usr/bin/env python3
"""Port of GARbro ArcRIO.cs decryption: ReadEncrypted + DecryptIci."""
import struct
import sys

MASK32 = 0xFFFFFFFF

RIO_SIG = 0x596E32CD
ENC_SIG = 0x1EDB927C
OBJ_SIG = 0x29F6CBA4
ICI_SIG = 0x673CE92A
CORE_SIGS = {ICI_SIG, ENC_SIG, RIO_SIG, OBJ_SIG}

ICI_KEY = 0xB29D5A0C
RIO_KEY = 0x7E6B8CE2


def read_encrypted(data: bytes, pos: int, key: int):
    """Port of CRioArchive.ReadEncrypted. Returns (plain bytes, new_pos)."""
    size1 = struct.unpack_from("<I", data, pos)[0] ^ 0xC92E568B
    size2 = struct.unpack_from("<I", data, pos + 4)[0] ^ 0xC92E568F
    pos += 8
    size2 >>= 3
    size1 = (~size1) & MASK32
    if size1 != size2:
        raise ValueError(f"Invalid encrypted chunk: size1={size1:#x} size2={size2:#x}")
    out = bytearray(size1)
    dst = 0
    while dst < len(out):
        checksum = 0
        portion = min(0x20, len(out) - dst)
        chunk = data[pos:pos + portion]
        pos += portion
        # NOTE: GARbro reads 'portion' bytes; checksum uses i counting down
        for idx in range(portion):
            b = chunk[idx] ^ (key & 0xFF)
            i = portion - idx
            out[dst] = b
            dst += 1
            checksum = (checksum + (b * i)) & 0xFFFF
            bit = (key >> 15) & 1
            key = (~(bit + key * 2 + 0xA3B376C9)) & MASK32
        if portion < 0x20:
            break
        chunk_sum = struct.unpack_from("<H", data, pos)[0]
        pos += 2
        if chunk_sum != checksum:
            raise ValueError(
                f"Checksum mismatch at dst={dst:#x}: got {chunk_sum:#06x} want {checksum:#06x}")
    return bytes(out), pos


def _divrem(a, b):
    return a // b, a % b


def decrypt_ici(inp: bytes) -> bytes:
    """Port of RioReader.DecryptIci."""
    n = len(inp)
    output = bytearray(n)
    inp = bytearray(inp)

    # round 1: transpose by 6
    src = dst = 0
    chunk_count, tail_size = _divrem(n, 6)
    for _ in range(chunk_count):
        output[dst + 0] = inp[src]
        output[dst + 1] = inp[src + chunk_count]
        output[dst + 2] = inp[src + chunk_count * 2]
        output[dst + 3] = inp[src + chunk_count * 3]
        output[dst + 4] = inp[src + chunk_count * 4]
        output[dst + 5] = inp[src + chunk_count * 5]
        dst += 6
        src += 1
    if tail_size > 0:
        output[dst:] = inp[n - tail_size:]

    # forward accumulator + xor
    acc = 0
    for i in range(len(output)):
        v = (output[i] - acc) & 0xFF
        acc = (acc + v) & 0xFF
        output[i] = v ^ 0xA5

    # round 2: transpose by 5 (into inp)
    src = dst = 0
    chunk_count, tail_size = _divrem(n, 5)
    for _ in range(chunk_count):
        inp[dst + 0] = output[src]
        inp[dst + 1] = output[src + chunk_count]
        inp[dst + 2] = output[src + chunk_count * 2]
        inp[dst + 3] = output[src + chunk_count * 3]
        inp[dst + 4] = output[src + chunk_count * 4]
        dst += 5
        src += 1
    if tail_size > 0:
        inp[dst:] = output[n - tail_size:]

    # backward accumulator
    acc = 0
    for i in range(n - 1, -1, -1):
        v = (inp[i] - acc) & 0xFF
        acc = (acc + v) & 0xFF
        inp[i] = v

    # round 3: transpose by 3 with xor masks (into output)
    src = dst = 0
    chunk_count, tail_size = _divrem(n, 3)
    for _ in range(chunk_count):
        output[dst + 0] = inp[src] ^ 0x18
        output[dst + 1] = inp[src + chunk_count] ^ 0x3F
        output[dst + 2] = inp[src + chunk_count * 2] ^ 0xE2
        dst += 3
        src += 1
    if tail_size > 0:
        output[dst:] = inp[n - tail_size:]

    return bytes(output)


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else \
        sys.argv[1] if len(sys.argv) > 1 else "muvluv16.rio.ici"
    key = int(sys.argv[2], 0) if len(sys.argv) > 2 else ICI_KEY
    data = open(path, "rb").read()
    print(f"file: {path} ({len(data)} bytes), key={key:#010x}")
    plain, pos = read_encrypted(data, 0, key)
    print(f"ReadEncrypted OK: {len(plain)} bytes, consumed {pos}/{len(data)}")
    dec = decrypt_ici(plain)
    sig = struct.unpack_from("<I", dec, 0)[0]
    print(f"decrypted head: {dec[:32].hex()}")
    print(f"signature: {sig:#010x} -> {'VALID ✓' if sig in CORE_SIGS else 'INVALID ✗'}")
    # dump cp932 strings
    import re
    strs = re.findall(b"[\x20-\x7e\x81-\xef][\x40-\xfc\x20-\x7e]{2,}", dec)
    seen = []
    for s in strs[:40]:
        try:
            t = s.decode("cp932")
            if len(t) >= 3 and t not in seen:
                seen.append(t)
        except Exception:
            pass
    print("cp932 strings:", seen[:25])
    open("ici_dec.bin", "wb").write(dec)


if __name__ == "__main__":
    main()
