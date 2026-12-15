# Research Log

> **Historical research log (2026-08-24):** This document records the early ML/MLA extraction work and failed heuristic approaches. The mapping was later rebuilt from CRsa/VM structure and extended to photonflowers and photonmelodies; see [README.md](../README.md), [README_CN.md](../README_CN.md), and [PUBLICATION_CHECKLIST.md](PUBLICATION_CHECKLIST.md) for current results and deployment. Retained as investigation history only.

> Chronological record of the full reverse-engineering effort, including
> failed approaches. Failures are documented to prevent wasted effort.

## Phase 1: Tool Search (all existing tools fail)

| Tool | Why it fails on Steam Muv-Luv |
|---|---|
| RioX (2012) | Images/text only; no audio support; text mojibake on new archives |
| GARbro | Only parses 1999-era rio; author confirms schema-4 "won't open anything" |
| axrio.spi Susie plugin | Ineffective (2005 forum post) |
| ExtractData / CRG family | No rUGP modern support |
| Muv Dub Mod (2024) | Author resorted to in-game recording |

Turning point: discovery of bnnm's oor-extractor (README example = our exact file)
and vgmstream's native `.oor` codec support (Feb 2025).

## Phase 2: Toolchain Build

- Compiled oor-extractor for Linux: fixed `fstat(fd)` → `fstat(map->fd)` and missing `<stddef.h>`
- Bootstrapped numpy via manual wheel extraction from Aliyun PyPI mirror (no pip/sudo available)
- Built vgmstream-cli from source: static cmake + self-compiled libogg/libvorbis

## Phase 3: Audio Extraction ✅

ML: 22,504 oor (87s) → 22,502 wav (2 vgmstream rejects).
After removing the 8KB size filter: **25,569 wav** (+3,067 short clips recovered).
MLA: 22,426 wav, zero failures.

## Phase 4: TOC Decryption ✅

Ported GARbro ArcRIO.cs ReadEncrypted + DecryptIci to Python.
All checksums validated; IciSignature confirmed.
TocOffset×2 rule confirmed (shift=1). Full node tree walked.

## Phase 5: Object Tree & Content Classification ✅

1080 nodes (ML) / 1938 (MLA) parsed with empirical grammar.
Content identified: bilingual scripts, character voice registries,
scene triggers, image refs, font tables.

## Phase 6: Speaker Clustering (partial failure)

- Feature v1 (64-dim spectrum mean): anchor separation only +0.027
- Feature v2 (logmel+MFCC stats): separation +0.070 but Sumika block purity 41–53%
- Global clustering purity <10% across all variants — acoustic drift ≥ speaker variance
- Cross-game centroid matching: 94 pairs >0.90 (max 0.997) — same VA confirmed
- Seeded expansion: unreliable in both directions (under-recall / over-expansion)

**Conclusion**: spectral clip-statistics cannot separate speakers across scenes.
Neural embeddings would likely succeed but require torch (disk-constrained environment).

## Phase 7: Script Text Recovery (partial)

RioX text export diagnosed: UTF-16BE with ASCII high-bytes stripped.
DP repair decoder built; partial recovery achieved but route abandoned:
speaker names and voice references are stored separately from dialogue text.

## Phase 8: Engine RE ✅

Decrypt function located at RVA 0x1b5850 by searching for LCG constant
`0xA3B376C9` as immediate operand in muvluv16.exe.
Full algorithm matches GARbro ArcRIO.cs port.
Key passed as parameter by four callers (RVA list in technical-notes).

## Dead Ends Documented

- Order-alignment mapping: killed by dedup analysis (22503 unique in 22504 files)
- RioX text route: no speaker info, no voice refs, <8% coverage
- Single-seed expansion: unreliable both directions
- axrio.spi Susie plugin: ineffective
- Pure Python oor→ogg converter: format spec from deoptimizeobs was slightly inaccurate;
  vgmstream is authoritative and already compiled
