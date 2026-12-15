# Third-Party Notices

This project is an unofficial technical research project. It is not affiliated with, endorsed by, or authorized by the rights holders of the Muv-Luv series.

The repository does not provide game files, scripts, dialogue dumps, or audio. Third-party projects remain under their own licenses and copyrights. This draft consolidates existing public notices with local research dependencies; review it before any commit that changes vendored code or binaries.

## vgmstream

Source: https://github.com/vgmstream/vgmstream

```text
Copyright (c) 2008-2025 Adam Gashlin, Fastelbja, Ronny Elfert, bnnm,
                        Christopher Snowhill, NicknineTheEagle, bxaimc,
                        Thealexbarney, CyberBotX, EdnessP, et al

Portions Copyright (c) 2004-2008, Marko Kreen
Portions Copyright 2001-2007  jagarl / Kazunori Ueno <jagarl@creator.club.ne.jp>
Portions Copyright (c) 1998, Justin Frankel/Nullsoft Inc.
Portions Copyright (C) 2006 Nullsoft, Inc.
Portions Copyright (c) 2005-2007 Paul Hsieh
Portions Copyright (c) 2000-2004 Leshade Entis, Entis-soft.
Portions Public Domain originating with Sun Microsystems

Permission to use, copy, modify, and distribute this software for any
purpose with or without fee is hereby granted, provided that the above
copyright notice and this permission notice appear in all copies.

THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES
WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF
MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR
ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES
WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN
ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF
OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.
```

The historical Linux `bin/vgmstream-cli` binary used during early research was removed from the current tree and remains only in Git history; it was a compiled build linked against libogg and libvorbis (BSD-style license, Copyright (c) 1994-2020 Xiph.Org Foundation). The current first-run pipeline uses Windows `vgmstream-cli.exe` r2168 from the official release (`https://github.com/vgmstream/vgmstream/releases/tag/r2168`, asset `vgmstream-win64.zip`) when present under the ignored local `tools/decoders/win64/vgmstream/` directory; its `COPYING`, `README.md`, and `USAGE.md` are kept alongside it. The same executable decodes both rUGP `.oor` streams and decrypted FPD `.fcd` / Ogg payloads. This local staging tree is not part of the current public repository.

## oor-extractor / bnnm vgm-tools

Source: https://github.com/bnnm/vgm-tools (`misc/oor-extractor/`)

The historical Linux `bin/oor-extractor` binary used during early research was a compiled build of bnnm's `oor_extractor` tool with minor portability patches; it was removed from the current tree and remains only in Git history. For local development and clean-room verification only, this workspace keeps a staged copy of the upstream `2025.02.25` `oor-extractor.exe` under the ignored `tools/decoders/win64/` path together with its README; it is not part of any distributed bundle.

As reviewed on 2026-12-15 at commit `d61e96fb64f0ac0644c117bc510557210b649e53` (2026-12-09), the upstream `bnnm/vgm-tools` repository directly tracks `misc/oor-extractor/oor-extractor.exe` alongside its C sources and README; it has no GitHub Releases and no tags. That upstream binary is 72,608 bytes with SHA-256 `b6b7acf7cf7ff518131df104516d0d7b4e2e24c16452b5b5e5c7400b6f5ded9c`, byte-for-byte identical to the locally staged Windows file. However, the current tree, all 96 commits in its history, the root README, and the `oor-extractor` sources contain no `LICENSE`, `COPYING`, or `NOTICE` file and no license statement; the source headers only identify the tool as `.oor dumper by bnnm` with version `2025.02.25`, and GitHub's community page shows no detected license. Public visibility of the upstream binary therefore does not by itself confirm a redistribution grant for this project's repository or releases.

Project decision: do not redistribute `oor-extractor.exe` in this repository, releases, or portable bundles. The README instructs users to obtain the file from the pinned upstream commit or build it from upstream sources themselves, then place it under `tools/decoders/win64/` or point `MUV_VOICE_OOR_EXTRACTOR` to it. Keep the local copy ignored; revisit this policy only if bnnm grants explicit redistribution permission.

## AgeReVerse

Source: https://github.com/RepressedAlliance/AgeReVerse
Reviewed upstream revision: `a792512b75a22207aa064da2f8e965427c608d45` (`main`)
License: MIT License, Copyright (c) 2026 Yi Shen and contributors

Use in this project: the rUGP parser directly reuses AgeReVerse's `crypto.py`, `crsa.py`, `ruo.py`, `crsa_vm_pool.py`, and `rio_inventory.py`. The local `crsa_vm_stream.py` is based on the upstream parser and adds `CMN_Time_Bezier` and `CNormalCamera` handling. The local `crsa_vm_schema.json` extends the upstream PF/PM metadata with ML/MLA field descriptors.

The public repository redistributes the minimal runtime subset under `tools/AgeReVerse_rUGP/` together with AgeReVerse's `LICENSE` and a subset README. `rio_inventory.py` is AgeReVerse's maintained Python port of MIT-licensed GARbro code and retains the original GARbro notice. Preserve both the AgeReVerse MIT notice below and the GARbro notice contained in that file in redistributed copies. Decoders, caches, and game-derived data remain outside this subset. The FPD implementation in `muv_voice/fpd.py` is original project code using only the Python standard library; it does not incorporate AgeReVerse, GARbro, or other third-party source and does not depend on `oor-extractor.exe`.

```text
MIT License

Copyright (c) 2026 Yi Shen and contributors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## RioX / muzhi

Tool: age Game Graphic/Text Extractor RioX, version 1.2.143.810 (bundled README date 2013-10-08), by muzhi.

Use in this project: RioX was the first RIO text-extraction tool tried at the start of the investigation. It could export some dialogue, but it did not support the target rUGP voice streams, later-release text had encoding issues, and its output did not contain voice references or speaker attribution. It is credited as the starting point for the project's text-extraction work. No RioX binary, code, or data is bundled or redistributed by this project; its original download channel and redistribution terms have not been confirmed here.

## GARbro

Source: https://github.com/morkt/GARbro

Use in this project: `ArcRIO.cs` and TOC decryption/directory-layout references. The `rio_inventory.py` included through AgeReVerse is a maintained Python port of GARbro's MIT-licensed `ArcRIO.cs`.

`tools/AgeReVerse_rUGP/tools/catalog/rio_inventory.py` is redistributed in the public repository and contains an upstream MIT copyright and permission notice for GARbro-derived code. Preserve that notice in redistributed copies.

## deoptimizeobs and early OOR research

- Project: tsdko / deoptimizeobs and other early OOR format researchers
- Use in this project: public `.oor` format notes and validation leads recorded in early research notes.

## Community acknowledgments

- Fuwanovel community and the FTGE blog author: earlier public discussion, format observations, and years of prior exploration.
- Okusama-daze: the community member who provided the community method and the document archived locally as `okusama_daze_method.md`, pointing the project toward CRsa `CVmMsg3`, `COptimizedObs`, and decodable archive offsets.
- Early listening-check, testing and discussion participants: feedback that identified errors in heuristics and mixed-speaker attribution.

## Game rights

Muv-Luv and all related names, scripts, audio, artwork, executables and other game content belong to their respective authors, developers, publishers and rights holders, including âge, aNCHOR, MAGES. and their respective affiliates. No ownership of game content is claimed by this project.

## No endorsement

Mention of any third-party project, tool or person does not imply endorsement of this repository, its maintainers or any derived output.
