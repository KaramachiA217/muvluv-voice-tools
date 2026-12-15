# Muv-Luv Voice Tools / rUGP 语音映射研究

> **非官方独立技术研究项目，与 âge、aNCHOR、MAGES. 及《Muv-Luv》系列开发、发行和权利方无隶属、授权或背书关系。**

[English documentation](README.md)

## 重要声明：仅分享技术分析

本项目仅用于个人学习、互操作性研究、格式分析和本地检索工作流实验，不提供任何游戏内容。

- **本仓库及 Release 不提供、不托管、不附带任何游戏本体、游戏可执行文件、封包、解包缓存、脚本原文、语音、音乐、音效、WAV/MP3、数据库、TSV 映射成品或其他受版权保护的游戏素材。**
- 所有读取、索引、试听和导出操作都必须由使用者在**自己合法持有的游戏副本**上于本地执行，结果只保存在使用者自己的设备中。
- 仓库内容仅限源码、测试、格式研究说明、审计方法、界面代码和不含游戏原文或音频的技术元数据，不用于规避正版校验、传播游戏素材、制作替代发行物或任何商业用途。
- 请勿在 Issue、Discussion 或 Pull Request 中上传游戏封包、音频、剧本文本、解压缓存、成品映射表及包含大量游戏内容的长截图。
- 《Muv-Luv》系列的名称、文本、音频、程序及其他游戏内容的相关权利归其原开发、发行及权利方所有。如权利方对仓库中的任何技术说明或代码有异议，维护者将配合审查、调整或移除相关内容。

本项目不是法律意见，也不代表任何权利方对解包、逆向研究或衍生工具作出许可。

## 项目范围

本项目研究 âge 的 rUGP 封包、CRsa VM 脚本与语音资源之间的结构关系，并提供一套**只在本地运行**的索引与检索界面。

当前已完成并审计的范围：

- Muv-Luv（Steam 版，`muvluv16` 两卷及 `.rio.ruo1` 覆盖层）
- Muv-Luv Alternative（Steam 版，`alternative16` 三卷及 `.rio.ruo1` 覆盖层）
- Muv-Luv photonflowers（Steam 版，`photonflowers11` 两卷及 `unit_size=4` 的 `.rio.ruo1` 覆盖层）
- Muv-Luv photonmelodies（Steam 版，`photonmelodies11` 四卷、无覆盖层；含 352 条 2 字节 `CRio` 无音频占位台词）

四部作品均已接入本地音频解码、结构化映射、SQLite 索引和 GUI。不同作品的 VM schema、键基址、卷布局与覆盖层仍逐作核验，不直接套用单一常量。

工作区中另有系列其他作品，目前只做过只读结构探测：

- **Muv-Luv Alternative Total Eclipse、Muv-Luv UNLIMITED TDA00-03**：使用 `.pak`、`obb/`、`webview/` 等另一套结构，没有 `.rio`/`.ici`/`.ruo`；本轮只记录差异，不深入。

## 调查时间线

主要调查节点概括如下。

- **2026-08-23：工具检索、RioX 初试与音频提取。** 项目最初尝试 muzhi 的 RioX（age Game Graphic/Text Extractor，v1.2.143.810）提取文本；它能导出部分台词，但不支持目标语音，新版文本还存在编码问题，结果也不含语音引用或说话人。随后结合 bnnm 的 `oor-extractor` 与 vgmstream 的 OOR / VORBIS_OOR 解码支持，建立了在本地发现并验证音频流的路线，同时开始 ICI/TOC 与流密码研究。
- **2026-08-24：格式研究、失败路线与社区协作。** 完成早期 TOC 解密、角色语音注册表与工具仓库整理。物理顺序、声学聚类、种子扩张和 DTW 时长对齐均被证明不可靠；项目发布公开求助，随后获得社区的关键线索。
- **2026-11-12：Okusama-daze 的社区方法。** 网友 **Okusama-daze** 提供了社区方法及本地归档为 `okusama_daze_method.md` 的资料，指出应从 `CVmMsg3`、`COptimizedObs` 引用和可解码的归档偏移研究映射。项目据此重建 ML 与 MLA 的 VM schema，并实现 `counter -> rank` 映射，效果显著提高，但覆盖层、多片段和部分偏移问题仍未解决，部分角色语音依旧混入。
- **2026-12-15：结构审计、系列扩展与完成。** 项目重新按脚本结构核验 `.rio.ruo1` 覆盖层、每条 `second_records`、尾部资源引用、卷和键基址差异以及 `CVmSound` 事件，完成本地 GUI 与全量审计，并将同一结构方法扩展至 photonflowers 与 photonmelodies。PF 覆盖层使用 `unit_size=4`；PM 四卷偏移保留超过 32 位；PM 两个特殊脚本中的 352 个 2 字节 `CRio` 引用被证实为无音频占位而非 OOR 语音。台词长度和音频时长相关性始终不参与映射决策。

结论是结构性的，而非统计性的：全部已审计的四作生效脚本都满足各自的结构不变量，脚本解析、资源解析与结构核验失败数均为 0。

## 技术结论

当前 ML、MLA、PF 与 PM 的映射由以下结构闭合关系确定：

1. 存在 `.rio.ruo1` 时，以实际生效的覆盖脚本为准，按重定向区段定位到基础封包中的对应脚本位置。ML/MLA 使用 `unit_size=2`，PF 使用 `unit_size=4`；PM 没有覆盖层。
2. 解析 `CVmMsg3`：`first_records` 给出日、英、中等文本索引；`second_records` 给出每条台词的语音片段记录。
3. 收集脚本内所有 `second_records` 的非零语音 `counter`，升序去重后建立 `counter -> rank`。
4. 读取脚本尾部全部 `COptimizedObs` 资源引用。对常规配音脚本，**去重后的语音 `counter` 数必须与尾部 `COptimizedObs` 数完全相等**。PM 两个特殊脚本的 `CCharVoiceOcean` 还含 352 个 `CRio` 引用；只有 `size` 解码为 2 且目标字节为 `00 01` 时才接受为无音频占位，并与 `COptimizedObs` 一起构成严格相等的语音槽位列表。
5. 通过 `rank` 将每个语音片段映射到对应资源，再解码到卷内偏移和本地音频文件。实际音频片段才进入 `voice_clips`；2 字节 `CRio` 占位单独保存为 `voice_placeholder`，不伪装成音频，也不参与试听和音频导出。
6. 同一句台词可以映射多个语音片段；同一段音频也可以被多条台词复用。记录逐片段保留，不截断、不合并猜测。
7. 角色名只取脚本台词中的说话人标签并做别名归一；多人标签无法无歧义拆分时归入群体/未解决类别，不进入“安全单人”集合。
8. `CVmSound` 中的 `CPmBgm`、`CPmEffect` 与其他资源引用单独建表，用于覆盖 BGM、音效及未引用音频。

PF 的 `first_records` 固定有两个槽位：第一个为日文，第二个在不同脚本中可能是英文或中文；项目按整个脚本的字符统计判定第二槽语言，不把同一槽混写到两个语言字段。

### 本地审计结果

以下数字来自维护者在**自己合法持有的副本**上运行的本地审计，仅用于说明方法验证结果；对应素材、文本与数据库不随仓库提供。

| 项目 | Muv-Luv | Muv-Luv Alternative | photonflowers | photonmelodies |
|---|---:|---:|---:|---:|
| 实际解析的生效脚本 | 253 | 255 | 201 | 265 |
| 含语音脚本 | 101 | 76 | 47 | 98 |
| 实际音频片段 | 26,937 | 25,161 | 7,707 | 20,940 |
| 无音频占位 | 0 | 0 | 0 | 352 |
| BGM 播放引用 | 1,271 | 743 | 287 | 758 |
| 音效播放引用 | 7,023 | 11,634 | 3,396 | 6,324 |
| 脚本解析错误 | 0 | 0 | 0 | 0 |
| 结构不变量失败 | 0 | 0 | 0 | 0 |
| 未解析命令资源 | 0 | 0 | 0 | 0 |
| 缺失语音资源 | 0 | 0 | 0 | 0 |
| 目录未覆盖音频资产 | 0 | 0 | 0 | 0 |

四部已审计作品的 80,978 条 OOR 均可在 Windows 下通过本地解码链生成 WAV。首次运行流程包含一个很小的兼容适配器，用于处理合法 OOR 中超过 vgmstream 159 包页上限或末页不足 512 字节读取窗口的情况。PM 的 352 条 `voice_placeholder` 是无音频占位，与“解码失败/缺失音频”分开统计。

## 仓库内容与本地运行

仓库只提供源码、测试、格式说明和公开构建规则，不提供预生成的游戏衍生数据。当前正式接入 GUI 的 `PROFILES` 为 `ml`、`mla`、`pf`（photonflowers）和 `pm`（photonmelodies）。Total Eclipse 与 UNLIMITED TDA00-03 使用不同封装，尚未接入。

图形界面用于在本地浏览已生成的索引，支持按作品、类别、角色、安全单人、搜索、分页、试听、同音频引用查看和按需导出。导出结果只写入工具目录的 `local/exports/`，不会修改原始 `.rio`、`.ruo1`、`.ici` 或已解码 WAV。

### 当前运行环境是 Windows

- 当前验证和支持的部署方式是 **Windows 10/11**。`start_voice_gui.cmd` 是标准 Windows 批处理启动器；`启动语音检索.cmd` 保留为中文名兼容入口，只负责转调标准启动器。启动脚本会查找 `python.exe` / `pythonw.exe`、`py` 启动器、`%LOCALAPPDATA%` 和 `%ProgramFiles%`。
- `muv_voice` 的解密、VM 解析和映射核心是 Python 标准库代码，GUI 使用 tkinter。核心代码理论上可移植，但本项目目前没有 Linux/macOS 启动脚本，也没有在那些系统上做过 GUI 部署验证，不应把 Linux 写成当前支持环境。
- 早期研究曾使用 Linux ELF 版本的 `oor-extractor` 与 `vgmstream-cli`，这些旧二进制已从当前仓库移除，仅保留在 Git 历史中（本地研究目录 `tools/bin/` 也不提交）。当前 Windows 首次运行使用 `tools/decoders/win64/` 中的 `oor-extractor.exe` 与 `vgmstream-cli.exe`，也可用环境变量 `MUV_VOICE_OOR_EXTRACTOR`、`MUV_VOICE_VGMSTREAM` 指定位置。其中 `oor-extractor.exe` **不随本项目分发**，由使用者按下文“自行获取或编译 `oor-extractor.exe`”从上游获取或编译。因此“历史提取用过 Linux/WSL”不等于“当前工具必须在 Linux 运行”。

### 目录与数据边界

| 路径 | 内容 | 是否进入公开提交 |
|---|---|---|
| `muv_voice/`、`tests/`、`docs/` | 首次准备流程、索引核心、GUI、测试、公开说明 | 是 |
| `start_voice_gui.cmd` | 标准 Windows GUI 启动器 | 是 |
| `启动语音检索.cmd` | 中文名兼容入口，转调 `start_voice_gui.cmd` | 是 |
| `tools/AgeReVerse_rUGP/` | AgeReVerse MIT 解析代码与本地 schema/解析扩展 | 否；当前被 `.gitignore` 排除 |
| `tools/decoders/` | 本地解码器目录：`vgmstream-cli.exe` 可随便携包附带并保留 `COPYING`；`oor-extractor.exe` 由使用者自行从上游获取或编译，不随本项目分发 | 否；当前被 `.gitignore` 排除 |
| `tools/cache/` | 首次运行生成的 CRSA 扫描、OOR 清单、偏移表与解码失败记录 | 否 |
| `tools/bin/` | 本地历史 Linux 研究二进制（不进入当前仓库） | 否；当前 GUI 不依赖 |
| `local/games/` | 本地游戏只读输入 | 否 |
| `local/extracted/wav/` | 本地已解码音频及角色表 | 否 |
| `local/exports/` | GUI 导出结果 | 否 |
| `muv_voice/data/` | `voice_atlas.sqlite`、映射 TSV、审计报告 | 否 |

私有数据并不都在 `local/` 一个目录里：解析与解码依赖在 `tools/`，首次运行缓存在 `tools/cache/`，生成的数据库在 `muv_voice/data/`。这些路径都被 `.gitignore` 排除，因此**只克隆公开仓库不能直接得到可运行的完整工具**。便携工具包可附带 `tools/AgeReVerse_rUGP/` 与 `vgmstream`（保留 `COPYING`），但**不包含 `oor-extractor.exe`**；后者由使用者按第 4 步自行准备。任何分发包都不需要也不应该附带缓存、WAV 或数据库。

早期的实验脚本、社区连续段标注、旧 TOC 角色表和旧版格式笔记已从当前仓库清理，完整内容仍保留在 Git 历史中。当前实现、结论和使用方式以本文件、`muv_voice/` 与 `docs/PUBLICATION_CHECKLIST.md` 为准。

### 面向 Agent 的部署流程

Agent 首先判断用户给的是哪一种目录：

- **便携 Windows 工具包**：公开源码之外提供 `tools/AgeReVerse_rUGP/` 与 `vgmstream`（保留 `COPYING`），也接受显式设置的 `MUV_VOICE_VGMSTREAM`；**不包含 `oor-extractor.exe`**，需由使用者按第 4 步从上游获取或自行编译，再放入 `tools/decoders/win64/` 或通过 `MUV_VOICE_OOR_EXTRACTOR` 指定。它不需要预置缓存、WAV 或数据库；把用户自己的游戏目录接进 `local/games/` 后，运行 `python -m muv_voice.prepare` 即可在本地生成。
- **只有公开 Git 克隆**：被忽略的解析器和解码器目录缺失，不能直接完成部署。不要伪造数据库/缓存或游戏素材；应先补齐获准分发的解析器与 `vgmstream`，并由使用者自行从上游获取或编译 `oor-extractor.exe`，再继续。

#### 1. 进入工具根目录

所有命令都在工具根目录执行，不要写死维护者的盘符或用户名：

```powershell
Set-Location -LiteralPath '<tool-root>'
```

工具可放在任意独立目录，不需要复制进游戏安装目录。

#### 2. 找到带 tkinter 的 Python 3.10+

`start_voice_gui.cmd` 的查找顺序是（`启动语音检索.cmd` 会转调到同一启动器）：

1. 环境变量 `MUV_VOICE_PYTHON`；
2. `<tool-root>\runtime\python\python.exe`；
3. `py -3.12`，然后 `py -3`；
4. PATH 中的 `python` / `pythonw`；
5. `%LOCALAPPDATA%\Programs\Python\Python3*` 与 `%ProgramFiles%\Python3*`。

Agent 选定 `$python` 后先验证：

```powershell
& $python -c "import sys, tkinter; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)"
```

也可以显式指定本次会话的解释器：

```powershell
$env:MUV_VOICE_PYTHON = (Resolve-Path '<path-to-python.exe>').Path
```

`muv_voice` 不需要 `pip install` 额外依赖。若使用工具内置运行时，`runtime\python\` 必须是包含 Tk/Tcl 的完整运行时；Python 官方 embeddable 压缩包默认不含 tkinter，不能直接替代。

#### 3. 把 Steam 游戏目录接成只读输入

当前代码在 `muv_voice/core.py` 的 `PROFILES` 中固定读取以下四个目录：`local\games\muvluv`、`local\games\muvluv-alternative`、`local\games\Muv-Luv photonflowers`、`local\games\Muv-Luv photonmelodies`。如果游戏位于标准 `steamapps\common` 下，可以直接让准备命令创建目录联接并开始首次运行：

```powershell
& $python -m muv_voice.prepare --games-root '<Steam 库路径>\steamapps\common' --workers 8
```

目录名不是常见名称时，可在工具目录内手动建立目录联接；目标文件夹已存在时不要覆盖：

```powershell
New-Item -ItemType Directory -Force -Path 'local\games' | Out-Null
cmd /c mklink /J "local\games\muvluv" "<Steam路径>\Muv-Luv"
cmd /c mklink /J "local\games\muvluv-alternative" "<Steam路径>\Muv-Luv Alternative"
cmd /c mklink /J "local\games\Muv-Luv photonflowers" "<Steam路径>\Muv-Luv photonflowers"
cmd /c mklink /J "local\games\Muv-Luv photonmelodies" "<Steam路径>\Muv-Luv photonmelodies"
```

联接只创建在工具自己的 `local\games\` 中，不修改游戏安装目录。对应目录下应直接出现该作品所需的 `.rio` 分卷、`.rio.ici` 与 `.rio.ruo1`；photonmelodies 没有 `.ruo1` 覆盖层。

#### 4. 自行获取或编译 `oor-extractor.exe`

`oor-extractor.exe` **不随本项目的公开仓库、Release 或便携工具包分发**。上游 [`bnnm/vgm-tools`](https://github.com/bnnm/vgm-tools) 在提交 `d61e96fb64f0ac0644c117bc510557210b649e53` 的 `misc/oor-extractor/` 中公开了源码与 Windows 构建，但没有声明明确许可证；请直接从上游获取，或使用上游源码自行编译。准备好后放到 `tools\decoders\win64\oor-extractor.exe`，或保留在任意位置并用 `MUV_VOICE_OOR_EXTRACTOR` 指向它。

**方式 A：从上游固定提交获取现成 exe**

- 上游文件页：[`misc/oor-extractor/oor-extractor.exe`](https://github.com/bnnm/vgm-tools/blob/d61e96fb64f0ac0644c117bc510557210b649e53/misc/oor-extractor/oor-extractor.exe)
- 原始文件下载：[raw.githubusercontent.com/.../oor-extractor.exe](https://raw.githubusercontent.com/bnnm/vgm-tools/d61e96fb64f0ac0644c117bc510557210b649e53/misc/oor-extractor/oor-extractor.exe)
- 该提交的上游预编译文件为 72,608 字节，SHA-256 为 `b6b7acf7cf7ff518131df104516d0d7b4e2e24c16452b5b5e5c7400b6f5ded9c`。可自行校验：

```powershell
(Get-FileHash 'tools\decoders\win64\oor-extractor.exe' -Algorithm SHA256).Hash
# 期望：B6B7ACF7CF7FF518131DF104516D0D7B4E2E24C16452B5B5E5C7400B6F5DED9C
```

**方式 B：从上游源码自行编译（Windows + MinGW-w64 GCC）**

在工具根目录执行以下命令。需要先把含 `gcc.exe` 的 MinGW-w64 `bin` 目录加入 `PATH`；编译命令取自上游 `oor_extractor.c` 文件头，并已用 MinGW-w64 GCC 8.1.0 验证可生成可运行程序。自行编译产物的哈希会因编译器和时间戳不同而与上游预编译文件不同。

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

如果 `$srcDir` 已存在，请换一个临时目录名或自行清理后重试。若编译产物放在其他位置，可设置环境变量：

```powershell
$env:MUV_VOICE_OOR_EXTRACTOR = (Resolve-Path '<path-to-oor-extractor.exe>').Path
```

**同时准备 `vgmstream-cli.exe`**

`vgmstream` 可直接使用官方 Windows 64 位 Release r2168：[发布页](https://github.com/vgmstream/vgmstream/releases/tag/r2168)，压缩包 [vgmstream-win64.zip](https://github.com/vgmstream/vgmstream/releases/download/r2168/vgmstream-win64.zip)。解压后把包内顶层的 `vgmstream-cli.exe`、全部 DLL、`COPYING`、`README.md` 与 `USAGE.md` 一起放到 `tools\decoders\win64\vgmstream\`；DLL 必须与 `vgmstream-cli.exe` 位于同一目录。若放在其他位置，用 `MUV_VOICE_VGMSTREAM` 指向 exe，并保证同目录具有这些 DLL。

#### 5. 检查便携工具链与 schema

完成上一步后，下面检查解析器、两个 Windows 解码入口以及用户的四部游戏文件；`vgmstream-cli.exe` 的 DLL 必须与其位于同一目录。

```powershell
$requiredToolchain = @(
  'tools\AgeReVerse_rUGP\formats\rio\crypto.py',
  'tools\AgeReVerse_rUGP\formats\rio\crsa.py',
  'tools\AgeReVerse_rUGP\formats\rio\ruo.py',
  'tools\AgeReVerse_rUGP\formats\rio\crsa_vm_pool.py',
  'tools\AgeReVerse_rUGP\formats\rio\crsa_vm_stream.py',
  'tools\AgeReVerse_rUGP\formats\rio\crsa_vm_schema.json',
  'tools\AgeReVerse_rUGP\tools\catalog\rio_inventory.py',
  'tools\decoders\win64\oor-extractor.exe',
  'tools\decoders\win64\vgmstream\vgmstream-cli.exe'
)
$requiredGameFiles = @(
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
$missing = @(
  @($requiredToolchain + $requiredGameFiles) |
    Where-Object { -not (Test-Path -LiteralPath $_ -PathType Leaf) }
)
if ($missing.Count) { $missing; throw '工具链或游戏输入不完整' }
'工具链与游戏输入检查通过'
```

如果解码器放在其他位置，可设置 `MUV_VOICE_OOR_EXTRACTOR` 与 `MUV_VOICE_VGMSTREAM` 指向可执行文件，而不必放进 `tools\decoders\`。

再确认本地 schema 同时包含四作条目；上游 AgeReVerse 原始 schema 只有 PF/PM，缺少本项目对 ML/MLA 的本地扩展，不能直接替代：

```powershell
& $python -c "import json; d=json.load(open(r'tools/AgeReVerse_rUGP/formats/rio/crsa_vm_schema.json', encoding='utf-8')); assert {'ml','mla','pf','pm'} <= set(d['games']); print(sorted(d['games']))"
```

#### 6. 首次准备、测试与数据库审计

在工具根目录，对用户自己合法持有的游戏副本运行：

```powershell
& $python -m muv_voice.prepare --workers 8
```

该命令会扫描 CRSA、调用 `oor-extractor` 生成 OOR 偏移与清单、写出各作品偏移表、将缺失流解码到 `local/extracted/wav/`；当 vgmstream 因超长页或过短末页拒绝合法 OOR 时，会自动做无损兼容适配；最后构建 SQLite 与 TSV。已有结果会复用。`--refresh` 重新扫描元数据，`--retry-failed` 重试 `tools/cache/decode_<game>_failures.json` 中记录，`--games pf --skip-build` 可只准备单个作品而不生成不完整数据库。对当前审计的四个 Steam 版本，干净环境可解码全部 80,978 条流，缺失 WAV 为 0。

```powershell
& $python -m unittest discover -s tests -v
& $python -c "from muv_voice import core; a=core.audit_database(); assert a['ok']; assert {'ml','mla','pf','pm'} <= set(a['games']); assert a['total_invariant_failures'] == 0; assert a['total_missing_voice_assets'] == 0; assert a['total_voice_placeholders'] == 352; print('audit ok', sorted(a['games']))"
```

缺少真实游戏、解析依赖或数据库时，集成测试会自动跳过，这不代表完整部署成功。PM 的 352 条 `voice_placeholder` 是无音频占位，不是缺失 WAV。结构不变量失败或缺失语音必须排查。

#### 7. 启动 GUI 或按需刷新派生文件

桌面环境由用户双击 `start_voice_gui.cmd`（或中文名兼容入口 `启动语音检索.cmd`），或在工具根目录运行。若 `voice_atlas.sqlite` 不存在，GUI 会在后台自动执行同一套首次准备流程并显示进度：

```powershell
.\start_voice_gui.cmd
```

需要看控制台错误时可改用：

```powershell
& $python -m muv_voice.gui
```

GUI 是阻塞进程，不要在无桌面会话或 CI 中盲目启动。需要补齐本地派生文件并重建时运行：

```powershell
& $python -m muv_voice.prepare --workers 8
```

只根据已经准备好的缓存与 WAV 重建 `muv_voice/data/` 时运行：

```powershell
& $python -m muv_voice.core
```

`muv_voice.core` 不会扫描游戏卷或解码音频；首次运行与断点续跑使用 `muv_voice.prepare`。

### 常见问题

- 找不到 Python：设置 `MUV_VOICE_PYTHON`，或把含 Tk/Tcl 的完整 Python 放到 `runtime\python\`。
- `ModuleNotFoundError: rUGP`：`tools/AgeReVerse_rUGP/` 缺少必要解析文件，需补齐便携工具包中的解析器组件。
- 找不到 `oor-extractor.exe`：按第 4 步从上游固定提交获取或自行编译，放到 `tools\decoders\win64\`，或设置 `MUV_VOICE_OOR_EXTRACTOR`。本项目不随仓库、Release 或便携工具包分发该文件。
- 找不到 `vgmstream-cli.exe`：放入 `tools\decoders\win64\vgmstream\` 并保留同目录 DLL 与 `COPYING`，或设置 `MUV_VOICE_VGMSTREAM`。
- 缺少游戏文件：检查 `local\games\` 联接或使用 `--games-root`，不要填入其他作品或猜测的封包。
- `unsupported CRsa schema: ml`：使用的是只有 PF/PM 的上游 schema，需恢复本地扩展的 `crsa_vm_schema.json`。
- 解码失败：查看 `tools/cache/decode_<game>_failures.json`，再运行 `python -m muv_voice.prepare --retry-failed`；不能用其他作品音频替代缺失 WAV。
- 缺少 `voice_atlas.sqlite`：运行 `python -m muv_voice.prepare`；只有公开源码克隆时仍需补齐解析器、`vgmstream`，并由使用者自行准备 `oor-extractor.exe`。

面向普通用户的单文件 exe 或“放进游戏根目录直接运行”的解包方式尚未实现。当前支持的交付方式是独立 Windows 工具目录配合使用者自己的本地游戏副本；`muv_voice.prepare`（或 GUI 首次运行进度）会在本地生成缓存、WAV、SQLite 与 TSV。公开仓库和 Release 仍必须排除游戏封包、已解出音频、缓存、数据库和映射导出。

## 贡献边界

欢迎提交以下内容：

- 不包含游戏内容的源码、测试、重构和界面改进；
- 对格式结构、算法假设和失败原因的抽象说明；
- 不附带真实游戏数据的合成测试、最小复现和方法审计；
- 对文档措辞、兼容性与安全边界的修正。

不接受以下内容：

- 游戏本体、`.rio` / `.ruo1` / `.ici` / `.exe` / `.dll` 等文件；
- 提取出的 `.oor`、`.wav`、`.mp3`、`.ogg` 或其他音频片段；
- 完整或批量的脚本原文、台词翻译、角色语音对照表；
- `voice_atlas.sqlite`、映射 TSV/JSON、扫描缓存和包含大量游戏文本的日志；
- 来源或再分发许可不明确的第三方二进制、数据包或素材。

详见 [CONTRIBUTING.md](CONTRIBUTING.md) 与 [docs/PUBLICATION_CHECKLIST.md](docs/PUBLICATION_CHECKLIST.md)。

## 致谢

本项目能够推进到今天，依赖多年公开积累的逆向记录、开源格式实现、社区讨论和反复的本地核对。以下致谢尽量区分具体技术贡献与一般性感谢；任何个人或项目被列在这里，都不代表其认可本仓库、维护者或本项目的结论，也不代表其对本项目的衍生结果负责。

### 格式研究、解析器与解码器

- **muzhi / RioX（age Game Graphic/Text Extractor RioX，v1.2.143.810）**：项目最初使用的文本提取工具。它虽然无法提供新版 rUGP 的语音数据，在新作文本上也有编码限制，且结果不含语音引用和说话人信息，但它是本项目从 RIO 文本提取起步的入口；感谢 RioX 在 rUGP 文本与图形对象提取上的长期研究与工具贡献。
- **RepressedAlliance / AgeReVerse 贡献者**（[仓库](https://github.com/RepressedAlliance/AgeReVerse)）：其公开的 rUGP/RIO、CRSA、RUO 与 VM 流解析实现和格式说明，为本项目提供了最重要的参考架构。本项目核对的上游 `main` 为 `a792512b75a22207aa064da2f8e965427c608d45`，上游 License 为 MIT（Copyright (c) 2026 Yi Shen and contributors）。本地容器解密与解析直接复用了其 `crypto.py`、`crsa.py`、`ruo.py`、`references.py`、`crsa_vm_pool.py` 与 `rio_inventory.py`；`crsa_vm_stream.py` 基于上游版本补充了 `CMN_Time_Bezier`、`CNormalCamera` 等本地解析分支，`crsa_vm_schema.json` 则扩展了 ML / MLA 的字段描述。本项目在其上完成 `.rio.ruo1` 覆盖层、多卷、`counter -> rank`、台词、片段、角色与资产的完整映射和审计。若后续随便携工具分发相关文件，将保留上游 MIT 许可证、版权声明及文件内既有的 GARbro 声明。
- **morkt / GARbro 项目**（[仓库](https://github.com/morkt/GARbro)）：`ArcRIO.cs` 的读加密、ICI 转置、TOC 目录结构和类名解码资料，是早期 RIO/TOC 研究的重要基础。本项目使用的 `rio_inventory.py` 是 AgeReVerse 对 GARbro MIT 代码的维护型 Python 移植，文件内保留了原始版权与许可声明；AgeReVerse 与本项目都在这一公开成果之上继续处理新版封包。GARbro 对 schema-4 新封包的历史限制，也促使本项目继续重建新版 VM schema、覆盖层与多卷逻辑。
- **bnnm / vgm-tools 与 `oor-extractor` 贡献者**（[仓库](https://github.com/bnnm/vgm-tools)）：其 `oor-extractor` 源码、示例和 `.oor` 扫描思路，让项目第一次有可操作的路线从加密 TOC 之外定位 OOR 音频流。早期本地 Linux 构建对 `memmapping.c` 的 `fstat` 描述符和 `memmapping.h` 的头文件包含做过移植修补。没有这些公开研究和示例，项目会重复消耗大量时间在音频入口定位上。
- **vgmstream 项目及贡献者**（[仓库](https://github.com/vgmstream/vgmstream)）：vgmstream 的 OOR / VORBIS_OOR 解码支持是本地音频流验证的权威依据。早期研究曾用源码在本地编译 `vgmstream-cli` 并链接 libogg / libvorbis；它帮助确认某个偏移处究竟是否存在可解码音频，也帮助发现了早期扫描阈值漏掉短语音的问题。完整的 vgmstream 版权与许可声明保留在 [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md)。
- **Xiph.Org Foundation 与 libogg / libvorbis 贡献者**：其 BSD 风格许可证下的编解码库为早期本地 vgmstream 构建提供了基础设施。这里感谢的是基础开源软件工作，不代表其参与或认可本项目。
- **tsdko / deoptimizeobs 及早期 OOR 格式研究者**（[仓库](https://github.com/tsdko/deoptimizeobs)）：其公开的 `.oor` 容器格式记录提供了最初的字段词汇与验证方向。早期记录中部分细节与 Steam 实际流不完全一致，因此项目最终以本地实测和 vgmstream 解码结果为准；但这些早期公开笔记仍然显著缩短了探索路径。

### 社区研究、公开求助与 Okusama-daze 方法

- **Fuwanovel 社区与 FTGE 博客作者**：多年的公开探索记录、格式观察和讨论，为早期 rUGP / 声音流研究提供了背景和起点。项目最早的本地说明与公开帖草稿中明确记录了这一来源。
- **Okusama-daze**：公开求助帖下提供社区方法与资料的网友，即本地归档文件 `okusama_daze_method.md` 的提供者。其贡献指出了从 CRsa `CVmMsg3`、`COptimizedObs` 引用和归档偏移切入的新思路，是把项目从“靠人耳和统计猜测角色”推向“检查脚本序列化结构”的关键转折。感谢分享这套方法与格式线索。
- **参与早期提取与标注讨论的社区成员**：相关讨论帮助确认了哪些目录、文件编号或试听结论只能作为线索，不能直接当作角色归属；也提醒了物理顺序、连续段和相关性可能在分支处失效。

### 测试、核对与工程实现

- **KaramachiA217（项目发起者与维护者）**：发起并持续推进了本项调查，完成了早期工具检索、TOC/OOR 实验、公开求助、多轮映射试错，以及最终本地结构映射工作台与公开说明的整理。公开仓库建立在这一长期工作的基础上。
- **参与早期试听核对、问题反馈和独立讨论的测试者**：本地试听暴露了错误对齐、分支顺序错位、多人片段混入单一角色，以及相关性验证造成的虚假信心。这些失败直接促成了后来把“安全单人”“群体/多人”“未标注旁白”分开，并改用脚本级结构不变量作为验收依据。
- **本地 Muv-Luv Voice Tools 工作的维护者与代码审查参与者**：本项目在本地完成了 VM schema 解析补丁、`.rio.ruo1` 覆盖层映射、ML 多卷与 MLA 第三卷键基址处理、多片段保留、同音频多处引用、`CVmSound` BGM/音效索引、SQLite 统一目录、查询与导出 GUI、回归测试及文档边界整理。自有源码采用 MIT 许可证，第三方历史声明单独保留。
- **使用并反馈本地 GUI 的测试者**：关于筛选、缺失音频标记、导出目录和中文界面措辞的反馈，使工具更适合本地检索，同时也确保它不会把游戏素材打包进仓库或 Release。

### 作品与权利持有人

- **âge、aNCHOR、MAGES. 以及《Muv-Luv》系列的开发者、编剧、美术、声优、本地化人员、发行方和其他权利持有人**：本项目研究的对象来自他们的创作。游戏文本、音频、美术、程序、角色与商标权利均归各自权利方所有；本项目是非官方独立研究，不主张对游戏内容拥有任何权利，也不代表获得其授权或背书。

如果任何贡献者发现自己的姓名、ID、项目署名或贡献描述缺失或不准确，请通过 Issue 联系维护者，在公开发布前修正。

## 许可证

项目自有源码采用 MIT 许可证，详见 [LICENSE](LICENSE)。第三方组件分别遵循其各自许可证。MIT 许可证不授予任何游戏内容、音频、台词、美术、可执行文件或商标的权利。

第三方来源、已有声明与待核验事项见 [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md)。
