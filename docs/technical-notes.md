# rUGP / .rio Technical Notes

> **Historical notes (2026-08-24; partly superseded):** Early statements here such as "CRsa = stubs only", the unexplained speaker-tag/voice-file ratio, and the unknown audio filename index reflect the pre-structural stage. Later CRsa VM and `COptimizedObs` analysis resolved the dialogue/voice mapping for ML, MLA, photonflowers, and photonmelodies. Use [README.md](../README.md), [README_CN.md](../README_CN.md), and `muv_voice/` as the current specification; keep this page as early format research history.

> Field-level format specification derived from reverse engineering.
> All offsets verified against Muv-Luv Steam 2016 (muvluv16.rio, md5 `6e7f59b0…`).

## Signatures & Keys

| Name | Value |
|---|---|
| RioSignature | `0x596E32CD` |
| EncryptedSignature | `0x1EDB927C` |
| ObjectSignature | `0x29F6CBA4` |
| IciSignature | `0x673CE92A` |
| IciKey | `0xB29D5A0C` |
| RioKey | `0x7E6B8CE2` |

## Volume Layout

Multiple `.rio` files concatenate into a continuous address space.
An `.ici` sidecar contains `CObjectArcMan` serialization with TocOffset/TocSize.
TOC lives at `TocOffset` or `TocOffset×2` (shift=1), headed by EncryptedSignature.

String encoding: CP932 length-prefixed, or Unicode marker `FF FE FF` + count byte + UTF-16LE.

## Stream Cipher (ReadEncrypted)

```
header: size1 = u32 ^ 0xC92E568B
        size2 = (u32 ^ 0xC92E568F) >> 3
        size1 = ~size1; assert size1 == size2

body:   per 0x20-byte chunk:
        b = data[i] ^ key & 0xFF
        checksum += b * (portion - idx)       # weight decreasing
        bit = (key >> 15) & 1
        key = ~(bit + key*2 + 0xA3B376C9) & 0xFFFFFFFF
        followed by u16 checksum verification
```

Reference implementation: `scripts/rio_decrypt.py::read_encrypted`

## DecryptIci Transposition

Three rounds applied to ReadEncrypted output:

1. Column-interleave by 6 → forward accumulator (`v=(x-acc)&FF; acc+=v`) → XOR 0xA5
2. Column-interleave by 5 (write back) → backward accumulator
3. Column-interleave by 3, lanes XORed with 0x18 / 0x3F / 0xE2

Exact implementation: `scripts/rio_decrypt.py::decrypt_ici`

## TOC Node Grammar (empirical, schema=4)

```
node := flags:u16           # bits[2:0] = branch (0=normal, 1=CType)
                          # bit[3] = has data (id1,id2 follow)
                          # bit[15] = skip u8 after flags
        [skip: u8]
        class := wtag:u16   # FFFF → inline def (schema:u16, len:u8, scrambled bytes)
                            # else → back-reference into load_array
        [id1:i32 id2:i32]   # if flags & 8
        nchild:u16          # ⚠ if ∈ {0xC108, 0xC308} → pushback; it is next node's flags
```

**load_array initialization**: `[null, arc]`, then root-object placeholder,
then root class name — order matters or every back-ref is off by one.

## Scrambled Class Names

LSB-first bit stream decoded via three lookup tables (see GARbro ArcRIO.cs).
First bit 0 → prefix "C". Known table mismatch vs schema=4: letter **c** decodes
as **u** systematically. Affected names: `CreliuUnitedGameProjeut` =
CrelicUnitedGameProject etc. Root cause of GARbro's inability to open new titles.

## Offset/Size Decoding

```python
offset = ((id1 - 0xA2FB6AD1) & 0xFFFFFFFF) << shift    # shift from TOC location rule
a = (id2 - 0xE7B5D9F8) & 0xFFFFFFFF
b = a >> 13
size = (((a - (b & 0xFFF)) << 19) | b) & 0xFFFFFFFF   # unreliable for containers
```

Container sizes: use next-node-offset difference instead.

## Character Voice Registry Record

```
00 01 | ff fe ff | cnt:u8 | UTF-16LE[cnt] | field:u32    # chainable per object
```

ML roster: 22 slots. MLA: 30 slots. Only 鑑純夏 has `field=0`.

## Engine Decrypt Function (muvluv16.exe, x86 32-bit)

- RVA `0x1b5850` (file offset `0x1b4c50`)
- Calling convention: thiscall(`this`=ecx, stream=[ebp+8], key=[ebp+0xC])
- LCG step inlined at file offsets 0x1b4dc1 / 0x1b4f5d / 0x1b512d
- Hardcoded key pushes: IciKey @ RVA 0x1bd786, 0x1be8c7; RioKey @ 0x30810, 0x3089f, 0x3b81a, 0x3b8b7
- Four call sites to decrypt function: RVA 0x37a52, 0x380c2, 0x395f4, 0x3c191

## Unresolved

- 160 wrapper instances use unknown key (not IciKey/RioKey)
- Audio filename index location (if any)
- Speaker tag count (2081) vs voice file count (22502) ratio unexplained
- Main game logic carrier not identified (CRsa = stubs only)
