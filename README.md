# Muv-Luv Voice Tools

> Extraction and decryption toolchain for all 44,928 voice clips from the
> Steam release of **Muv-Luv** and **Muv-Luv Alternative**,
> plus TOC decryption, bilingual script recovery, and speaker clustering.

**Status**: ✅ Audio extraction ｜ ✅ TOC decryption ｜ ✅ Script recovery ｜ 🔶 Voice attribution (community labeling)

## Why this exists

No publicly available tool can extract voice audio from the Steam release.
RioX handles images/text only. GARbro cannot open schema-4 `.rio` archives.
ExtractData and CRG-family tools don't support modern rUGP at all.

This project reverse-engineered the encryption layers and built a complete,
reproducible pipeline from scratch.

## What was accomplished

| Milestone | Result |
|---|---|
| Voice extraction | 25,569 (ML) + 22,426+ (MLA) wav clips from encrypted `.rio` volumes |
| TOC decryption | Full object tree traversal (1080 / 1938 nodes) |
| Character roster | 22 + 30 named voice registry slots decoded |
| Bilingual scripts | 34 decrypted bodies with readable JP/EN dialogue |
| Engine RE | Decrypt function located at RVA `0x1b5850` in `muvluv16.exe` |

## Quick Start (audio extraction)

Linux/macOS with `gcc` and `ffmpeg`:

```bash
git clone https://github.com/<you>/muvluv-voice-tools.git
cd muvluv-voice-tools

# Extract all audio from game directory (~8 seconds for 26k clips)
./bin/oor-extractor -s 0x100 -b out/ \
    "/path/to/game/muvluv16.rio" \
    "/path/to/game/muvluv16.rio.002"

# Decode COptimizedObs → PCM wav (~90 seconds for 25k clips)
for f in out/*.oor; do ./bin/vgmstream-cli -o "${f%.oor}.wav" "$f"; done

# Compressed distribution copies (optional)
for f in out/*.wav; do ffmpeg -y -i "$f" -codec:a libmp3lame -b:a 192k "${f%.wav}.mp3"; done
```

Windows: see `run_extract.bat` and download the Windows binaries from
[vgm-tools](https://github.com/bnnm/vgm-tools) and
[vgmstream releases](https://github.com/vgmstream/vgmstream/releases).

Output numbering = physical order = **story order**
(packaged as Unlimited→Extra→Unlimited, not linear narrative).
Same-character lines tend to be contiguous; BGM/SFX blocks mark scene boundaries.

## Advanced: TOC Decryption

```bash
# Verify ici decryption (checksums validate automatically)
python3 scripts/rio_decrypt.py "/path/to/game/muvluv16.rio.ici"

# Walk full object tree (1080 nodes ML / 1938 MLA)
python3 scripts/toc_parse3.py "/path/to/game/muvluv16.rio"
```

Produces character rosters (22 / 30 named slots), bilingual script bodies,
and complete node metadata. See `docs/technical-notes.md` for field-level format specs.

## Help Label the Voices

We need human ears to attribute each clip to its character.
If you know the game's voice cast:

1. Run the extraction above to get numbered MP3/WAV files
2. Listen to samples and identify speakers
3. Edit `data/muvluv_runs.csv` (contiguous ranges: `start,end,character`)
4. Submit a PR — see [CONTRIBUTING.md](CONTRIBUTING.md)

Current known anchors from manual audition:

| File # | Speaker |
|---|---|
| 8,10 | 香月夕呼 |
| 9 | 御剣冥夜 |
| 11 | 珠瀬壬姫 |
| 12 | 榊千鶴 |
| 13 | 彩峰慧 |
| 82–227 | 鑑純夏 (solo scene block) |

Full rosters: [characters/](characters/) · Cross-game matches: `data/crossgame_matches.json`

## Directory Structure

```
├── bin/                     # Prebuilt Linux x86_64 binaries
├── scripts/                 # Python tools (decryption, parsing, clustering)
├── characters/              # Voice registries + volume fingerprints
├── data/                    # Labeling CSVs (PR target)
├── docs/
│   ├── technical-notes.md   # Field-level format specification
│   └── research-log.md      # Full journey including failed approaches
├── run_extract.sh           # Linux/Mac one-shot extraction
├── run_extract.bat          # Windows equivalent
└── README.md                # This file
```

## Format Notes Summary

`.rio` volumes concatenate into a continuous address space. A small encrypted
TOC catalogs ~50MB of UI/script/image objects; ~2GB of `.oor` audio streams
(custom Vorbis) sit outside any catalog and require header-pattern scanning.

Three encryption layers were identified and broken:

1. **Stream cipher** on object payloads (LCG: `key=~(bit+key*2+0xA3B376C9)`,
   keys `0xB29D5A0C` / `0x7E6B8CE2`, per-32-byte checksums)
2. **DecryptIci transposition** (three rounds of column-interleave + accumulator + XOR masks)
3. **Scrambled class names** (bit-packed lookup tables; table mismatch with
   schema-4 causes systematic decoding errors — likely why GARbro fails on new titles)

Full details: [`docs/technical-notes.md`](docs/technical-notes.md)

## Known Limitations

- 160 wrapper instances use an unknown key (not IciKey/RioKey)
- Audio name index (if any) not yet located; voices stored without per-file catalog entries
- Scrambled class name tables have systematic `c→u` corruption vs schema-4
- Speaker clustering within-scene works (anchor separation +0.07), cross-scene fails
  (acoustic drift ≥ speaker variance with spectral features)

## Acknowledgments

- [bnnm/vgm-tools](https://github.com/bnnm/vgm-tools) — oor-extractor source
- [vgmstream](https://github.com/vgmstream/vgmstream) — .oor decoder (VORBIS_OOR codec)
- [tsdko/deoptimizeobs](https://github.com/tsdko/deoptimizeobs) — .oor format documentation
- [morkt/GARbro](https://github.com/morkt/GARbro) — ArcRIO.cs decryption algorithm
- Fuwanovel community & FTGE blog author — years of prior exploration

## Disclaimer

This toolchain parses locally-owned game data files for research and
personal archival purposes. It does not run the game, interact with
Steam DRM, or distribute copyrighted content.

The authors are **not affiliated** with âge, aNCHOR, MAGES., or any
Muv-Luv rights holder. "Muv-Luv" and related trademarks belong to
their respective owners.

Third-party software licenses: see [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).
Users are responsible for complying with applicable laws in their jurisdiction.

## License

MIT — see individual source files for headers.
