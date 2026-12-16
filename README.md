# Muv-Luv Voice Tools / rUGP Format Research

> **Unofficial independent technical research project. Not affiliated with, authorized by, or endorsed by âge, aNCHOR, MAGES., or any Muv-Luv rights holder.**

[中文说明](README_CN.md)

## Important Notice: Technical Analysis Only

This repository is for personal study, interoperability research, format analysis, and local indexing experiments. It does not provide game content.

- **This repository and its releases do not provide, host, bundle, or link to game executables, game archives, decrypted scripts, dialogue dumps, voice clips, music, sound effects, WAV/MP3 files, generated mapping databases, finished TSV exports, or any other copyrighted game material.**
- Every read, index, playback, or export operation must be performed locally by a user on a game copy they lawfully own. Outputs remain on the user's own device and must not be redistributed.
- The repository contains source code, tests, format notes, validation methods, interface code, and non-content technical metadata only. It must not be used to bypass license checks, distribute game material, create a replacement release, or support commercial redistribution.
- Do not upload game archives, audio, script text, decompression caches, finished mapping tables, or long screenshots containing substantial game content to Issues, Discussions, or Pull Requests.
- Muv-Luv and all related names, stories, dialogue, audio, artwork, executables, and other game content belong to their respective authors, developers, publishers, and rights holders. If a rights holder raises a concern about a technical note or code path, maintainers will review and adjust or remove the relevant material.

Nothing in this repository is legal advice, and no rights holder has endorsed or licensed reverse engineering, extraction, or derivative tools through this project.

## Scope

This project studies how âge's rUGP archives, CRsa VM scripts, and voice resources relate to one another, and provides a local-only index and browser interface.

Completed and audited so far (ten Steam releases):

**rUGP / CRSA packaging (four titles)**

- Muv-Luv (`muvluv16` volumes plus `.rio.ruo1` overlay)
- Muv-Luv Alternative (`alternative16` volumes plus `.rio.ruo1` overlay)
- Muv-Luv photonflowers (`photonflowers11` volumes plus a `unit_size=4` `.rio.ruo1` overlay)
- Muv-Luv photonmelodies (four `photonmelodies11` volumes without an overlay; includes 352 two-byte `CRio` dialogue placeholders with no audio)

**FPD packaging (six titles)**

- Muv-Luv Alternative Total Eclipse (`obb/pack.bin`, `te-win64vc14-release.exe`, `fzmedia-win64vc14-release-dynamic.dll`)
- Muv-Luv Alternative: The Imperial Capital Burns (`obb/pack.bin`, `tm-win64vc14-release.exe`, `fzmedia-win64vc14-release-dynamic.dll`)
- Muv-Luv UNLIMITED TDA00-TDA03 (each title's `obb/pack.bin` and its `tda00`-`tda03` `*-win64vc14-release.exe`)

All ten titles are integrated into local audio decoding, structural mapping, the SQLite index, and the GUI. VM schemas, key bases, volume layouts, and overlays are verified per rUGP title; FPD v1/v2 keys, FCD containers, and scene XML are verified per FPD title. The two packaging families use separate parsing paths rather than shared heuristic guesses.

## Investigation Timeline

Major milestones are summarized below.

- **2026-08-23: tool search, early RioX attempts, and local audio extraction.** The project first tried muzhi's RioX (age Game Graphic/Text Extractor, v1.2.143.810) for text extraction. It could export some dialogue, but it could not extract the target voice data, had encoding limitations on later releases, and did not provide voice references or speaker attribution. Combining bnnm's `oor-extractor` with vgmstream's OOR / VORBIS_OOR decoder then established a local way to find and verify audio streams, while early ICI/TOC and stream-cipher work began.
- **2026-08-24: format research, failed heuristics, and community collaboration.** TOC/character-registry work and the first public toolkit were assembled. Physical-order, acoustic-clustering, seeded-expansion, and duration-alignment attempts proved unreliable. The project published a help request and later received a key community lead.
- **2026-11-12: Okusama-daze's community method.** Okusama-daze supplied the community method archived locally as `okusama_daze_method.md`, pointing toward `CVmMsg3`, `COptimizedObs` references, and decodable archive offsets. The project reconstructed ML and MLA VM schemas and implemented `counter -> rank` mapping, which greatly improved results, though mixed-speaker errors and incomplete overlay handling remained.
- **2026-12-15: structural audit, rUGP and initial FPD expansion, and finalization.** The project corrected `.rio.ruo1` overlay handling, preserved every clip occurrence in multi-clip dialogue, resolved volume and key-base differences, added `CVmSound` coverage, and completed the local GUI and audit. The same structural method was extended to photonflowers and photonmelodies: PF uses an overlay with `unit_size=4`; PM preserves offsets beyond 32 bits across four volumes; and 352 two-byte `CRio` references in two special PM scripts were proven to be audio-less placeholders rather than OOR voices. Initial FPD support was then added for Total Eclipse and UNLIMITED TDA00-TDA03: each PE supplies a 64 KiB key table used to derive a periodic XOR stream for `obb/pack.bin`; TE FCD bodies have an additional block-cipher layer whose tables come from the bundled DLL; and scene XML `voice` and event `id` attributes directly join dialogue, speakers, and FCD assets. Length and duration correlation never participate in mapping decisions.
- **2026-12-16: FPD v2 support for The Imperial Capital Burns.** FPD v2 pack parsing added compressed name tables and optional per-entry zlib payloads, along with v2 PE key-table references and per-title DLL RVAs for the block-encrypted FCD layer. Its active story scene filter, four-slot message parsing, merged group-voice handling, and shared-speaker conflict downgrade brought the audited scope to ten Steam releases.

The decisive result is structural rather than statistical: every audited script and FPD scene across all ten titles satisfies its structural invariant, with zero parse, resource-resolution, or structural failures.

## Technical Findings

### rUGP / CRSA (four titles)

For the audited ML, MLA, PF, and PM releases, dialogue-to-audio mapping is closed by the following structure:

1. When `.rio.ruo1` exists, treat it as the authoritative overlay and map each overridden CRSA record back to its base archive location. ML/MLA use `unit_size=2`; PF uses `unit_size=4`; PM has no overlay.
2. Parse `CVmMsg3`: `first_records` indexes the localized dialogue text; `second_records` lists voice clip records for that dialogue.
3. Collect every nonzero voice `counter` in a script's `second_records`, deduplicate, and sort ascending to build `counter -> rank`.
4. Collect every trailing `COptimizedObs` reference in the same script. For every regular voiced script, **the number of distinct voice counters must exactly equal the number of trailing `COptimizedObs` references**. Two special PM scripts also contain 352 `CRio` references under `CCharVoiceOcean`; a `CRio` counts as an audio-less placeholder only when its decoded size is 2 and the target bytes are `00 01`. Valid `COptimizedObs` and placeholder slots together must equal the counter count.
5. Resolve each clip through `rank` to its resource, then decode the archive offset and locate the locally decoded audio file. Real clips enter `voice_clips`; two-byte `CRio` placeholders are stored separately as `voice_placeholder` records and never presented as audio or included in playback/audio export.
6. Preserve every clip occurrence. One line may reference multiple clips, and one audio file may be reused by multiple lines.
7. Speaker names come only from speaker tags in the script text, normalized through an alias table. Ambiguous multi-speaker lines are quarantined as group or unresolved entries and never marked as safe single-speaker clips.
8. Index `CVmSound` references to `CPmBgm`, `CPmEffect`, and other resources separately to cover BGM, effects, and unreferenced audio assets.

PF stores two `first_records` slots: the first is Japanese and the second is English or Chinese depending on the script. The project classifies that second slot per script from character statistics instead of writing the same slot into both language columns.

### FPD (six titles)

The FPD titles (Total Eclipse, The Imperial Capital Burns, and UNLIMITED TDA00-TDA03) use separate FPD structures; they do not use `.rio` overlays or OOR scanning:

1. `obb/pack.bin` starts with `FPD\0` and contains a directory and data area. FPD v1 embeds UTF-8 paths in the decrypted index; FPD v2 uses 32-byte entries with relative name offsets and a shared zlib-compressed name table, and a nonzero `uncompressed_size` marks entries whose payload is also zlib-compressed. The tool reads a 64 KiB static table from the matching Windows executable through its PE RVA, accepting both legacy and v2 key-table reference encodings, and XORs it with a deterministic MD5 stream to derive a periodic XOR key. Both the index and every file are XORed independently from stream offset 0; one file never carries a stream position into the next.
2. Each pack `.fcd` is an audio container. TDA00-TDA03 FCD bodies are plaintext Ogg. Total Eclipse and The Imperial Capital Burns `version=2,count=1,kind=2` FCD bodies have an additional custom Blowfish-like 16-round block cipher: initial P/S tables and a 16 KiB salt are read from per-title RVAs of `fzmedia-win64vc14-release-dynamic.dll` (`0x29A090` / `0x2B4F10` for TE and `0x29A150` / `0x2AFF10` for TM), and the key is MD5 of the FCD's 12-byte salt field plus that DLL salt. After decryption, allowed whitespace after complete Ogg pages is normalized and `vgmstream-cli.exe` produces the WAV file.
3. Scene XML under `scr/` (excluding `localized/`) supplies `voice` and event mappings directly. For FPD v2, only the 71 active story scenes are indexed: `__system__.xml`, `*_dim.xml`, `*_dim_dummy.xml`, and `*（原作退避）.xml` are skipped. A `<message>` or `<message_sync>` can contain up to four `speaker` / `text` / `voice` slots (the base names plus suffixes `1`-`3`). Ordinary slots become separate dialogues; a multi-speaker message whose sole `voice` is on slot 0 is merged into one group clip retaining all texts and speakers. Voice references without any text slot are retained and annotated as having no independent script text instead of inventing dialogue. No length, duration, ordering, or similarity pairing is used.
4. Each line's explicit XML `speaker` is authoritative after NFKC and whitespace normalization. Multi-character labels separated by `・` are split and marked as group clips; group labels such as `一同`, `全員`, `たち`, `メンバー`, `中隊`, `分隊`, and TM's `合成` / `声援` never enter the safe-single set. Only when `speaker` is missing or a placeholder such as `――` (or `声` in TM multi-slot messages) does attribution fall back to a character segment embedded in the `voice` ID (`<number>_<character>_...` or `<character>_...`). When one `voice` file is reused by multiple lines, each occurrence keeps its own explicit speaker. If a clip marked safe-single is reused across distinct explicit speakers, all such occurrences are downgraded to `voice_group` with `shared_conflict` attribution.
5. `<bgm_play id="...">` and `<se_play id="...">` directly match `bgm/<id>.fcd` and `se/<id>.fcd`. `*_stop` and `stop_all_*` commands are recorded as control events without being reported as missing play assets. All `voice`, `bgm`, and `se` FCD assets, including those not referenced by a scene, are added to the local catalog.

### Local Audit Results

The numbers below come from audits performed by the maintainer on **locally owned copies**. They document the validation result only; the corresponding game assets, text, caches, and databases are not included in this repository.

| Title | Packaging | Scripts/scenes | Voiced | Real voice clips | Audio-less slots | BGM play refs | SFX play refs |
|---|---|---:|---:|---:|---:|---:|---:|
| Muv-Luv | rUGP/CRSA | 253 | 101 | 26,937 | 0 | 1,271 | 7,023 |
| Muv-Luv Alternative | rUGP/CRSA | 255 | 76 | 25,161 | 0 | 743 | 11,634 |
| photonflowers | rUGP/CRSA | 201 | 47 | 7,707 | 0 | 287 | 3,396 |
| photonmelodies | rUGP/CRSA | 265 | 98 | 20,940 | 352 | 758 | 6,324 |
| Total Eclipse | FPD | 159 | 155 | 18,127 | 0 | 642 | 9,362 |
| The Imperial Capital Burns | FPD v2 | 71 | 68 | 3,838 | 0 | 168 | 2,438 |
| UNLIMITED TDA00 | FPD | 13 | 12 | 2,502 | 0 | 70 | 1,275 |
| UNLIMITED TDA01 | FPD | 17 | 16 | 5,930 | 0 | 121 | 2,318 |
| UNLIMITED TDA02 | FPD | 122 | 120 | 5,056 | 0 | 146 | 2,214 |
| UNLIMITED TDA03 | FPD | 106 | 100 | 5,451 | 0 | 191 | 2,183 |

Across all ten titles: script/scene parse errors 0, structural invariant failures 0, unresolved command resources 0, missing voice assets 0, and catalog assets left uncovered 0. The 80,978 OOR audio assets in four rUGP titles and 43,828 FCD audio assets in six FPD titles (124,806 local audio assets total) all decode to readable WAV files under Windows, with zero missing WAVs. The OOR first-run path includes a small compatibility adapter for valid OOR pages that exceed vgmstream's 159-packet page limit or whose final page is shorter than its 512-byte read window. PM's 352 `voice_placeholder` rows are audio-less placeholders, tracked separately from decode failures or missing audio.

## Repository Content and Local Use

The repository provides source code, tests, format notes, and public build rules, but no pre-generated game-derived data. The active GUI declares ten `PROFILES`: `ml`, `mla`, `pf`, `pm`, `te`, `tm`, `tda00`, `tda01`, `tda02`, and `tda03`. The first four use the rUGP/CRSA path; the last six use FPD. `muv_voice/fpd.py` is an original standard-library implementation.

The GUI browses a locally generated index across all ten titles by category, speaker, safe-single status, search term, and page, and supports local WAV playback, shared-audio inspection, and filtered export. Export output goes only to `local/exports/` inside the tool directory. The tool never modifies original `.rio`, `.ruo1`, `.ici`, `obb/pack.bin`, executables, or decoded WAV files.

### Current Runtime Is Windows

- The verified and supported deployment path is **Windows 10/11**. `start_voice_gui.cmd` is the canonical Windows batch launcher; `启动语音检索.cmd` is kept as a Chinese-name compatibility wrapper that forwards to it. The launcher searches for `python.exe` / `pythonw.exe`, the `py` launcher, `%LOCALAPPDATA%`, and `%ProgramFiles%`. The GUI is bilingual: it selects Chinese on Chinese Windows and English otherwise, and accepts explicit overrides through `MUV_VOICE_LANG=zh|en`, `python -m muv_voice.gui --lang en`, or `start_voice_gui_en.cmd`.
- The CRSA decryption, FPD parsing, VM/XML mapping core, and GUI use only the Python standard library and tkinter. The core may be portable, but this project currently has no Linux/macOS launcher and has not validated GUI deployment on those systems. Linux must not be described as the current supported GUI environment.
- The public repository includes the minimal `tools/AgeReVerse_rUGP/` subset and its MIT license for rUGP/CRSA. FPD parsing lives in the project-owned `muv_voice/fpd.py` and does not depend on AgeReVerse. All ten titles require Windows `vgmstream-cli.exe` prepared as described in step 4; the four rUGP titles additionally require a user-supplied `oor-extractor.exe`, while the six FPD titles need no `oor-extractor.exe` and use their own `obb/pack.bin`, executable, and DLL where the title's FCD layer requires one.
- Early research used Linux ELF builds of `oor-extractor` and `vgmstream-cli`; those legacy binaries have been removed from the current repository and remain only in Git history (the local research directory `tools/bin/` is also not committed). First-run preparation on Windows uses `vgmstream-cli.exe` from `tools/decoders/win64/` for all titles, plus `oor-extractor.exe` only for rUGP/CRSA. Paths may be set through `MUV_VOICE_VGMSTREAM` and `MUV_VOICE_OOR_EXTRACTOR`. `oor-extractor.exe` is **not redistributed by this project**; users obtain or build it themselves from upstream as described in "Obtain or build `oor-extractor.exe` yourself" below. "The historical extraction used Linux/WSL" does not mean "the current tool requires Linux".

### Directory and Data Boundaries

| Path | Contents | Included in public Git |
|---|---|---|
| `muv_voice/`, `tests/`, `docs/` | first-run preparation, CRSA/FPD parsing and index core, GUI, tests, public notes | Yes |
| `start_voice_gui.cmd` | Canonical Windows GUI launcher | Yes |
| `start_voice_gui_en.cmd` | Windows GUI launcher with the English interface forced | Yes |
| `启动语音检索.cmd` | Chinese-name compatibility wrapper that calls `start_voice_gui.cmd` | Yes |
| `tools/AgeReVerse_rUGP/` | minimal AgeReVerse MIT parser subset, local schema/parser extensions, and license | Yes |
| `tools/decoders/` | local decoder directory: `vgmstream-cli.exe` (all ten titles) may ship with `COPYING`; `oor-extractor.exe` (rUGP four titles only) is obtained or built by the user and is not redistributed by this project | No; currently ignored |
| `tools/cache/` | generated CRSA scans, OOR manifests, offset maps, and per-title decode-failure records | No |
| `tools/bin/` | local historical Linux research binaries (not part of the current repository) | No; unused by current GUI |
| `local/games/` | read-only local game inputs (rUGP `.rio` sets or FPD `obb/pack.bin`, executable, and DLL) | No |
| `local/extracted/wav/` | decoded local audio and character tables | No |
| `local/exports/` | GUI exports | No |
| `muv_voice/data/` | `voice_atlas.sqlite`, mapping TSVs, audit report | No |

The public repository already contains the minimal `tools/AgeReVerse_rUGP/` subset required by rUGP/CRSA; FPD parsing is public source in `muv_voice/fpd.py` and uses only the standard library. The decoder directory `tools/decoders/`, first-run cache `tools/cache/`, and generated `muv_voice/data/` remain excluded by `.gitignore`, so **a fresh public clone must still prepare decoders as described in step 4**: obtain `vgmstream` from the official release (keeping `COPYING` and the DLLs beside the executable) for all titles, and obtain or build `oor-extractor.exe` from upstream only when processing rUGP/CRSA. `oor-extractor.exe` **is not redistributed in the repository, releases, or portable bundles**. No distribution package needs or should contain caches, WAV files, or databases.

Earlier exploratory scripts, community run-label data, legacy TOC character tables, and old format notes have been removed from the current tree; they remain available in Git history. Current implementation, conclusions, and usage are defined by this README, `muv_voice/`, and `docs/PUBLICATION_CHECKLIST.md`.

### Agent Deployment Procedure

An agent should first determine which kind of directory it has:

- **Public Git clone or portable Windows tool bundle**: both include `tools/AgeReVerse_rUGP/` for rUGP/CRSA and `muv_voice/fpd.py` for FPD; a portable bundle may also supply `vgmstream` (with `COPYING`). Prepare `vgmstream-cli.exe` as described in step 4 for all titles. Only when processing the four rUGP titles must the user obtain or build `oor-extractor.exe` from upstream; `oor-extractor.exe` **is not included in the repository, releases, or portable bundles**. With the user's own game folders linked under `local/games/`, `python -m muv_voice.prepare` generates everything locally.
- Never fabricate databases, caches, or game content. If only the decoders are missing, complete step 4 before continuing. If `tools/AgeReVerse_rUGP/` is missing, the download is not a complete public clone; fetch the current `main` again.

#### 1. Enter the tool root

Run every command from the tool root; do not hardcode a maintainer-specific drive or user name:

```powershell
Set-Location -LiteralPath '<tool-root>'
```

The tool directory can be anywhere. It does not need to be copied into a game installation directory.

#### 2. Locate Python 3.10+ with tkinter

`start_voice_gui.cmd` searches in this order (`启动语音检索.cmd` forwards to the same launcher):

1. `MUV_VOICE_PYTHON`;
2. `<tool-root>\runtime\python\python.exe`;
3. `py -3.12`, then `py -3`;
4. `python` / `pythonw` on PATH;
5. `%LOCALAPPDATA%\Programs\Python\Python3*` and `%ProgramFiles%\Python3*`.

After selecting `$python`, validate it:

```powershell
& $python -c "import sys, tkinter; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)"
```

An agent may also set an explicit interpreter for the current session:

```powershell
$env:MUV_VOICE_PYTHON = (Resolve-Path '<path-to-python.exe>').Path
```

`muv_voice` needs no additional `pip install` packages. A bundled `runtime\python\` must include Tk/Tcl; the official Python embeddable ZIP omits tkinter by default and is not sufficient as-is.

#### 3. Connect Steam roots as read-only inputs

The current `PROFILES` in `muv_voice/core.py` read ten directories: `local\games\muvluv`, `local\games\muvluv-alternative`, `local\games\Muv-Luv photonflowers`, `local\games\Muv-Luv photonmelodies`, `local\games\Muv-Luv Alternative Total Eclipse`, `local\games\The Imperial Capital Burns`, and `local\games\Muv-Luv UNLIMITED TDA00` through `local\games\Muv-Luv UNLIMITED TDA03`. If the user already has Steam installations under a standard `steamapps\common` directory, the preparation command can create the junctions and start the full first-run flow:

```powershell
& $python -m muv_voice.prepare --games-root '<Steam library>\steamapps\common' --workers 8
```

For nonstandard folder names, create junctions manually inside the tool directory; never overwrite existing target folders:

```powershell
New-Item -ItemType Directory -Force -Path 'local\games' | Out-Null
cmd /c mklink /J "local\games\muvluv" "<Steam path>\Muv-Luv"
cmd /c mklink /J "local\games\muvluv-alternative" "<Steam path>\Muv-Luv Alternative"
cmd /c mklink /J "local\games\Muv-Luv photonflowers" "<Steam path>\Muv-Luv photonflowers"
cmd /c mklink /J "local\games\Muv-Luv photonmelodies" "<Steam path>\Muv-Luv photonmelodies"
cmd /c mklink /J "local\games\Muv-Luv Alternative Total Eclipse" "<Steam path>\Muv-Luv Alternative Total Eclipse"
cmd /c mklink /J "local\games\The Imperial Capital Burns" "<Steam path>\The Imperial Capital Burns"
cmd /c mklink /J "local\games\Muv-Luv UNLIMITED TDA00" "<Steam path>\Muv-Luv UNLIMITED TDA00"
cmd /c mklink /J "local\games\Muv-Luv UNLIMITED TDA01" "<Steam path>\Muv-Luv UNLIMITED TDA01"
cmd /c mklink /J "local\games\Muv-Luv UNLIMITED TDA02" "<Steam path>\Muv-Luv UNLIMITED TDA02"
cmd /c mklink /J "local\games\Muv-Luv UNLIMITED TDA03" "<Steam path>\Muv-Luv UNLIMITED TDA03"
```

Junctions are created only under the tool's `local\games\`; the game installation is never modified. Each rUGP directory must contain that title's `.rio` volumes, `.rio.ici` index, and `.rio.ruo1` overlay where present (photonmelodies has none). Each FPD directory must contain `obb\pack.bin` and its matching `*-win64vc14-release.exe`; Total Eclipse and The Imperial Capital Burns also need `fzmedia-win64vc14-release-dynamic.dll`.

#### 4. Prepare the Windows decoders yourself

**rUGP/CRSA four titles only: obtain or build `oor-extractor.exe`**

None of the six FPD titles needs `oor-extractor.exe`. For rUGP/CRSA, `oor-extractor.exe` is **not redistributed by this project** in its public repository, releases, or portable bundles. Upstream [`bnnm/vgm-tools`](https://github.com/bnnm/vgm-tools) publishes the source and a Windows build under `misc/oor-extractor/` at commit `d61e96fb64f0ac0644c117bc510557210b649e53`, but declares no license for them. Obtain the executable directly from upstream or compile it yourself from the upstream sources. Place it at `tools\decoders\win64\oor-extractor.exe`, or keep it elsewhere and point `MUV_VOICE_OOR_EXTRACTOR` to it.

**Option A: Download the upstream build from the pinned commit**

- Upstream file page: [`misc/oor-extractor/oor-extractor.exe`](https://github.com/bnnm/vgm-tools/blob/d61e96fb64f0ac0644c117bc510557210b649e53/misc/oor-extractor/oor-extractor.exe)
- Raw download: [raw.githubusercontent.com/.../oor-extractor.exe](https://raw.githubusercontent.com/bnnm/vgm-tools/d61e96fb64f0ac0644c117bc510557210b649e53/misc/oor-extractor/oor-extractor.exe)
- The prebuilt upstream file at that commit is 72,608 bytes with SHA-256 `b6b7acf7cf7ff518131df104516d0d7b4e2e24c16452b5b5e5c7400b6f5ded9c`. You can verify it with:

```powershell
(Get-FileHash 'tools\decoders\win64\oor-extractor.exe' -Algorithm SHA256).Hash
# expected: B6B7ACF7CF7FF518131DF104516D0D7B4E2E24C16452B5B5E5C7400B6F5DED9C
```

**Option B: Build from upstream sources (Windows + MinGW-w64 GCC)**

Run these commands from the tool root after adding the MinGW-w64 `bin` directory containing `gcc.exe` to `PATH`. The compile command matches the upstream `oor_extractor.c` header and was verified with MinGW-w64 GCC 8.1.0 to produce a working executable. A local build hash differs from the upstream prebuilt binary because of compiler and timestamp differences.

```powershell
$srcDir = Join-Path $env:TEMP 'bnnm-vgm-tools-oor'
git clone https://github.com/bnnm/vgm-tools.git $srcDir
git -C $srcDir checkout d61e96fb64f0ac0644c117bc510557210b649e53
Push-Location (Join-Path $srcDir 'misc\oor-extractor\src')
gcc -m64 -Wall -O2 memmapping.c oor_reader.c oor_extractor.c -o oor-extractor.exe
Pop-Location
New-Item -ItemType Directory -Force -Path 'tools\decoders\win64' | Out-Null
Copy-Item -LiteralPath (Join-Path $srcDir 'misc\oor-extractor\src\oor-extractor.exe') -Destination 'tools\decoders\win64\oor-extractor.exe' -Force
```

If `$srcDir` already exists, choose another temporary directory name or clean it up yourself. If you build the executable elsewhere, set:

```powershell
$env:MUV_VOICE_OOR_EXTRACTOR = (Resolve-Path '<path-to-oor-extractor.exe>').Path
```

**All ten titles also require `vgmstream-cli.exe`**

`vgmstream` is available from the official Windows 64-bit r2168 release: [release page](https://github.com/vgmstream/vgmstream/releases/tag/r2168), archive [vgmstream-win64.zip](https://github.com/vgmstream/vgmstream/releases/download/r2168/vgmstream-win64.zip). Extract the top-level `vgmstream-cli.exe`, all DLLs, `COPYING`, `README.md`, and `USAGE.md` together into `tools\decoders\win64\vgmstream\`; the DLLs must remain beside `vgmstream-cli.exe`. If stored elsewhere, point `MUV_VOICE_VGMSTREAM` to the executable and keep the DLLs in the same directory.

#### 5. Validate the toolchain and schema

The following full ten-title check covers the public parsers, Windows decoder entry points, and the user's own game files. DLLs must remain beside `vgmstream-cli.exe`. For a six-title FPD-only deployment, remove `$crsaToolchain` and `$crsaGameFiles` from `$required`; to prepare only some profiles, also pass `--games <comma-separated profile IDs> --skip-build` to `muv_voice.prepare`.

```powershell
$publicToolchain = @(
  'tools\AgeReVerse_rUGP\formats\rio\crypto.py',
  'tools\AgeReVerse_rUGP\formats\rio\crsa.py',
  'tools\AgeReVerse_rUGP\formats\rio\ruo.py',
  'tools\AgeReVerse_rUGP\formats\rio\crsa_vm_pool.py',
  'tools\AgeReVerse_rUGP\formats\rio\crsa_vm_stream.py',
  'tools\AgeReVerse_rUGP\formats\rio\crsa_vm_schema.json',
  'tools\AgeReVerse_rUGP\tools\catalog\rio_inventory.py',
  'muv_voice\fpd.py',
  'tools\decoders\win64\vgmstream\vgmstream-cli.exe'
)
$crsaToolchain = @(
  'tools\decoders\win64\oor-extractor.exe'
)
$crsaGameFiles = @(
  'local\games\muvluv\muvluv16.rio',
  'local\games\muvluv\muvluv16.rio.002',
  'local\games\muvluv\muvluv16.rio.ici',
  'local\games\muvluv\muvluv16.rio.ruo1',
  'local\games\muvluv-alternative\alternative16.rio',
  'local\games\muvluv-alternative\alternative16.rio.002',
  'local\games\muvluv-alternative\alternative16.rio.003',
  'local\games\muvluv-alternative\alternative16.rio.ici',
  'local\games\muvluv-alternative\alternative16.rio.ruo1',
  'local\games\Muv-Luv photonflowers\photonflowers11.rio',
  'local\games\Muv-Luv photonflowers\photonflowers11.rio.002',
  'local\games\Muv-Luv photonflowers\photonflowers11.rio.ici',
  'local\games\Muv-Luv photonflowers\photonflowers11.rio.ruo1',
  'local\games\Muv-Luv photonmelodies\photonmelodies11.rio',
  'local\games\Muv-Luv photonmelodies\photonmelodies11.rio.002',
  'local\games\Muv-Luv photonmelodies\photonmelodies11.rio.003',
  'local\games\Muv-Luv photonmelodies\photonmelodies11.rio.004',
  'local\games\Muv-Luv photonmelodies\photonmelodies11.rio.ici'
)
$fpdGameFiles = @(
  'local\games\Muv-Luv Alternative Total Eclipse\obb\pack.bin',
  'local\games\Muv-Luv Alternative Total Eclipse\te-win64vc14-release.exe',
  'local\games\Muv-Luv Alternative Total Eclipse\fzmedia-win64vc14-release-dynamic.dll',
  'local\games\The Imperial Capital Burns\obb\pack.bin',
  'local\games\The Imperial Capital Burns\tm-win64vc14-release.exe',
  'local\games\The Imperial Capital Burns\fzmedia-win64vc14-release-dynamic.dll',
  'local\games\Muv-Luv UNLIMITED TDA00\obb\pack.bin',
  'local\games\Muv-Luv UNLIMITED TDA00\tda00-win64vc14-release.exe',
  'local\games\Muv-Luv UNLIMITED TDA01\obb\pack.bin',
  'local\games\Muv-Luv UNLIMITED TDA01\tda01-win64vc14-release.exe',
  'local\games\Muv-Luv UNLIMITED TDA02\obb\pack.bin',
  'local\games\Muv-Luv UNLIMITED TDA02\tda02-win64vc14-release.exe',
  'local\games\Muv-Luv UNLIMITED TDA03\obb\pack.bin',
  'local\games\Muv-Luv UNLIMITED TDA03\tda03-win64vc14-release.exe'
)
$required = @(
  $publicToolchain + $crsaToolchain + $crsaGameFiles + $fpdGameFiles
)
$missing = @(
  $required |
    Where-Object { -not (Test-Path -LiteralPath $_ -PathType Leaf) }
)
if ($missing.Count) { $missing; throw 'Incomplete toolchain or game input' }
'Toolchain and game inputs OK'
```

If the decoders live elsewhere, set `MUV_VOICE_VGMSTREAM` to `vgmstream-cli.exe` (all titles) and `MUV_VOICE_OOR_EXTRACTOR` to `oor-extractor.exe` (rUGP/CRSA only) instead of copying them into `tools\decoders\`.

Then confirm that the bundled public CRSA schema contains all four rUGP titles. The unmodified upstream AgeReVerse schema contains PF/PM but lacks the local ML/MLA extensions and is not a complete substitute:

```powershell
& $python -c "import json; d=json.load(open(r'tools/AgeReVerse_rUGP/formats/rio/crsa_vm_schema.json', encoding='utf-8')); assert {'ml','mla','pf','pm'} <= set(d['games']); print(sorted(d['games']))"
```

#### 6. Run first-run preparation, tests, and database audit

From the tool root on a copy of the game archives the user owns:

```powershell
& $python -m muv_voice.prepare --workers 8
```

For the four rUGP titles, this command scans CRSA scripts, runs `oor-extractor` for OOR offsets, writes per-title offset indexes, decodes missing streams to `local/extracted/wav/`, and applies the OOR compatibility adapter when vgmstream rejects an oversized or short page. For the six FPD titles, it reads `obb\pack.bin` and the matching executable/DLL, applies the FPD v1/v2 periodic XOR and FCD container rules, and decodes the Ogg streams. It then builds the ten-title SQLite atlas and ten TSVs. Existing outputs are reused. `--refresh` re-scans CRSA metadata, `--retry-failed` retries entries recorded in `tools/cache/decode_<game>_failures.json`, and `--games tm --skip-build` prepares one profile. Building the complete combined database requires all ten titles. For the ten audited Steam releases, a clean run decodes 80,978 OOR streams and 43,828 FPD audio assets (124,806 files total) with zero missing WAVs.

```powershell
& $python -m unittest discover -s tests -v
& $python -c "from muv_voice import core; a=core.audit_database(); assert a['ok']; assert {'ml','mla','pf','pm','te','tm','tda00','tda01','tda02','tda03'} <= set(a['games']); assert a['total_invariant_failures'] == 0; assert a['total_missing_voice_assets'] == 0; assert a['total_voice_placeholders'] == 352; print('audit ok', sorted(a['games']))"
```

Integration tests skip automatically when real game files, parser dependencies, or the database are absent; skipped integration tests do not count as a complete deployment. PM's 352 `voice_placeholder` rows are audio-less placeholders, not missing WAVs. Structural invariant failures, unresolved command resources, or missing voice assets must be investigated.

#### 7. Launch the GUI or refresh derived files

On a desktop session, the user can double-click `start_voice_gui.cmd` (or the Chinese-name wrapper `启动语音检索.cmd`), or run from the tool root. If `voice_atlas.sqlite` is absent, the GUI runs the same first-run preparation in the background and displays progress:

```powershell
.\start_voice_gui.cmd
```

Use `.\start_voice_gui_en.cmd` or `python -m muv_voice.gui --lang en` to force the English interface on a Chinese-language system.

For visible console errors, use:

```powershell
& $python -m muv_voice.gui
```

The GUI blocks its process, so do not launch it blindly in a headless or CI environment. To repair missing local artifacts and rebuild, run:

```powershell
& $python -m muv_voice.prepare --workers 8
```

To rebuild only `muv_voice/data/` from already prepared caches and WAVs:

```powershell
& $python -m muv_voice.core
```

`muv_voice.core` does not scan game volumes or decode audio. Use `muv_voice.prepare` for first-run or resume work.

### Troubleshooting

- Python not found: set `MUV_VOICE_PYTHON` or provide a complete Python with Tk/Tcl under `runtime\python\`.
- `ModuleNotFoundError: rUGP`: confirm that this is a complete public clone and do not delete `tools/AgeReVerse_rUGP/`; if an old download or incomplete archive lacks the directory, fetch the current `main` again.
- `oor-extractor.exe` not found: required only for the four rUGP/CRSA titles; obtain or build it as described in step 4, place it under `tools\decoders\win64\`, or set `MUV_VOICE_OOR_EXTRACTOR`. This project does not redistribute it in the repository, releases, or portable bundles, and the six FPD titles do not use it.
- `vgmstream-cli.exe` not found: place it with its DLLs and `COPYING` under `tools\decoders\win64\vgmstream\`, or set `MUV_VOICE_VGMSTREAM`.
- Missing game files: verify the links in `local\games\` or pass `--games-root`. rUGP titles need their `.rio` volumes, `.ici`, and overlay where present; FPD titles need `obb\pack.bin` and the matching title executable, with `fzmedia-win64vc14-release-dynamic.dll` also required for Total Eclipse and The Imperial Capital Burns. Never invent or substitute another title's archives.
- `FPD key-generator signature not found`, `unsupported TE FCD header`, or FPD decryption errors: confirm that the directory points to the audited Steam release and that `obb\pack.bin`, the matching executable, and any required DLL come from the same installation; do not mix releases or DLLs.
- `unsupported CRsa schema: ml`: an upstream-only PF/PM schema is being used; restore the locally extended `crsa_vm_schema.json`.
- Decode failures: inspect `tools/cache/decode_<game>_failures.json`; rerun `python -m muv_voice.prepare --retry-failed`. Missing WAV files should not be substituted from another title.
- Missing `voice_atlas.sqlite`: run `python -m muv_voice.prepare`. The complete combined database needs all ten game inputs, all decoded WAVs, the public parsers, and `vgmstream`; processing rUGP/CRSA additionally needs a user-supplied `oor-extractor.exe`.

A one-file executable or a drop-in unpacker that runs inside the game installation is not implemented. The supported delivery boundary is an independent Windows tool directory used with the user's own local game copies; `muv_voice.prepare` (or the GUI's first-run progress flow) creates caches, WAVs, SQLite, and TSVs locally. Public repositories and releases must continue to exclude game archives, extracted audio, caches, databases, and mapping exports.

## Contribution Boundaries

Contributions are welcome for:

- source, tests, refactoring, and UI changes that contain no game data;
- abstract format descriptions, algorithm invariants, and failure analysis;
- synthetic or minimal test cases that do not include real game data;
- wording, compatibility, and safety-boundary corrections.

Do not submit:

- game executables, `.rio` / `.ruo1` / `.ici` / `.pak` / `.fcd` / `obb/pack.bin` / `.dll` files, or installation folders;
- extracted `.oor`, `.wav`, `.mp3`, `.ogg`, or other audio clips;
- full or bulk script text, dialogue dumps, translations, or voice-to-line tables;
- `voice_atlas.sqlite`, generated mapping TSV/JSON files, scan caches, or logs containing game text;
- third-party binaries or data packages whose source or redistribution license is unclear.

See [CONTRIBUTING.md](CONTRIBUTING.md) and [docs/PUBLICATION_CHECKLIST.md](docs/PUBLICATION_CHECKLIST.md) for the full policy and pre-publication checks.

## Acknowledgments

This project would not have been possible without years of public reverse-engineering notes, open format readers, community discussion, and patient local testing. The credits below separate concrete technical contributions from general thanks. None of these individuals or projects has endorsed this repository or is responsible for its conclusions or outputs.

### Format research, parsers, and decoders

- **muzhi / RioX (age Game Graphic/Text Extractor RioX, v1.2.143.810)**: the first text-extraction tool used by this project. Although it could not extract the target rUGP voice data, had encoding limitations on later releases, and did not expose voice references or speaker attribution, it was the starting point for the project's RIO text-extraction attempts. We thank its author for the long-running work on rUGP text and graphics extraction.
- **RepressedAlliance / AgeReVerse contributors** ([repository](https://github.com/RepressedAlliance/AgeReVerse)): their open rUGP/RIO work supplied the reference architecture for RIO/RUO overlays, CRSA record decoding, crypto helpers, VM stream parsing, and schema-bound command/object descriptors. The upstream `main` reviewed for this project was `a792512b75a22207aa064da2f8e965427c608d45`, and its own code is MIT-licensed (Copyright (c) 2026 Yi Shen and contributors). This project directly reuses its `crypto.py`, `crsa.py`, `ruo.py`, `references.py`, `crsa_vm_pool.py`, and `rio_inventory.py`; `crsa_vm_stream.py` extends the upstream parser with local handling for `CMN_Time_Bezier` and `CNormalCamera`, while `crsa_vm_schema.json` adds field descriptors for ML and MLA. On top of that base, this project implemented `.rio.ruo1` overlay mapping, multi-volume resolution, `counter -> rank` mapping, and complete dialogue/clip/speaker/asset auditing. The minimal parser subset required by `muv_voice` is now included under `tools/AgeReVerse_rUGP/` with the upstream MIT license and the existing GARbro notice in `rio_inventory.py`. The FPD implementation in `muv_voice/fpd.py` is original project code using only the standard library and does not reuse or embed AgeReVerse code.
- **morkt / GARbro** ([repository](https://github.com/morkt/GARbro)): `ArcRIO.cs` and the TOC/ICI decryption and directory parsing references were used in the early RIO/TOC investigation. The `rio_inventory.py` used here is AgeReVerse's maintained Python port of that MIT-licensed GARbro code, and it retains the original copyright and permission notice. Both AgeReVerse and this project build further schema and overlay handling on top of that public work. GARbro's historical limitation on schema-4 archives was one of the reasons this project had to reconstruct newer VM schemas and overlay handling.
- **bnnm / vgm-tools and `oor-extractor` contributors** ([repository](https://github.com/bnnm/vgm-tools)): their `oor-extractor` research and example gave the project its first practical route to locate `.oor` audio streams outside the encrypted TOC. Local builds applied small portability patches (`fstat` descriptor handling and a missing `<stddef.h>` include). The skill and patience behind that tool saved a large amount of duplicated reverse engineering.
- **vgmstream contributors** ([repository](https://github.com/vgmstream/vgmstream)): vgmstream's OOR / VORBIS_OOR decoder provided the authoritative local decode step for verifying audio streams and checking whether a mapped reference actually existed. The local historical build linked libogg and libvorbis; the full vgmstream notice is retained in [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).
- **Xiph.Org Foundation and the libogg / libvorbis contributors**: their BSD-licensed codec libraries made the historical local vgmstream build possible. Their work is acknowledged as infrastructure rather than as an endorsement of this project.
- **tsdko / deoptimizeobs and early OOR format researchers** ([repository](https://github.com/tsdko/deoptimizeobs)): public `.oor` container notes gave the project an initial vocabulary and structural leads. Some early notes were not byte-perfect against the Steam streams, so observed data and vgmstream's decoder were treated as the final authority. Their documentation nevertheless shortened the discovery path considerably.

### Community research and the Okusama-daze method

- **Fuwanovel community and the FTGE blog author**: existing public discussion, format observations, and years of prior exploration supplied context for the RIO/TOC and sound-stream questions that this project started from. Some of the earliest working notes in this repository explicitly credit them as the starting point for the Muv-Luv voice investigation.
- **Okusama-daze**: the community member who replied to the public help request with the community method and provided the document archived locally as `okusama_daze_method.md`. That contribution pointed the investigation toward CRsa `CVmMsg3` dialogue records, `COptimizedObs` references, and decodable archive offsets, and was the turning point toward a structural rather than heuristic mapping. Thank you for sharing the method and format leads.
- **Everyone who commented on the early extraction and labeling posts**: questions and corrections helped distinguish what the archives actually contained from what physical file order suggested. The project specifically thanks those who warned that speaker identification by ear or duration alone could be misleading.

### Testing, listening checks, and maintenance

- **KaramachiA217 (project maintainer and original researcher)**: initiated the investigation, carried out the early tool search, TOC/OOR experiments, public help request, iterative mapping attempts, and final local structural-mapping and workbench consolidation. The public repository exists because of that sustained work.
- **Early listening-check and validation participants**: local listening tests exposed wrong alignments, branch-order mistakes, mixed-speaker clips, and false confidence from statistical correlation. Those failures directly motivated the per-script structural invariant and the separation of safe-single, group, and untagged voice categories.
- **Maintainers and contributors to the local Muv-Luv Voice Tools work**: the parser extension, overlay mapping, multi-clip handling, asset-to-volume ownership fix, `CVmSound` indexing, FPD v1/v2 index, PE key, FCD, TE/TM DLL, and XML mapping support, audit scripts, SQLite catalog, search/export GUI, regression tests, and documentation cleanup were developed and checked in this workspace. The project-owned code is released under MIT; historical third-party notices are preserved separately.
- **Users and testers of the local GUI**: feedback on filtering, missing-audio reporting, export packaging, and bilingual display wording helped keep the workbench usable without turning it into a distributor of game material.

### Game creators and rights holders

- **âge, aNCHOR, MAGES., and the Muv-Luv series developers, writers, artists, voice actors, localization staff, publishers, and rights holders**: this research exists because of their work. Muv-Luv and all related content remain their property. The project is unofficial, receives no endorsement from them, and does not claim ownership of any game text, audio, artwork, executable, or trademark.

If any contributor believes their name, handle, or project attribution is missing or inaccurate, please open an Issue or contact the maintainer privately so it can be corrected before publication.

## License

Project-owned source code is released under the MIT License; see [LICENSE](LICENSE). Third-party components remain under their own licenses. Nothing in the MIT License grants rights to any game content, audio, dialogue, artwork, executable, or trademark.

See [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md) for third-party sources, notices, and items that still require verification before redistribution.
