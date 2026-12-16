# Muv-Luv 语音地图

> 本目录提供首次准备流程、本地索引与 GUI 代码，不包含游戏本体、脚本原文、语音、音频或预生成的映射数据库。所有运行数据必须由使用者在自己合法持有的游戏副本上于本地生成。完整的调查时间线、版权声明与致谢见项目根目录的 [README_CN.md](../README_CN.md) 与 [README.md](../README.md)。

当前验证的运行环境是 Windows 10/11。双击项目根目录的 `start_voice_gui.cmd` 打开 GUI；`启动语音检索.cmd` 保留为中文名兼容入口，只负责转调标准启动器。GUI 支持中文与英文界面，默认按系统语言选择，也可用 `start_voice_gui_en.cmd`、`MUV_VOICE_LANG=en` 或 `python -m muv_voice.gui --lang en` 强制英文。启动脚本不写死 Python 安装目录，会依次尝试 `MUV_VOICE_PYTHON`、工具内置的 `runtime\python\python.exe`、Windows `py` 启动器、PATH 和常见安装目录，并检查 Python 3.10+ 与 tkinter。自带运行时必须包含 Tk/Tcl；Python 官方 embeddable 压缩包默认不含 tkinter。

公开仓库已包含 rUGP/CRSA 所需的 `tools/AgeReVerse_rUGP/` 最小解析器子集及其 MIT 许可证；FPD 六作由自有 `muv_voice/fpd.py` 纯标准库实现，不需要 AgeReVerse。早期研究使用过的 Linux 版 `oor-extractor` / `vgmstream-cli` 已从当前仓库移除，仅保留在 Git 历史中（本地历史目录 `tools/bin/` 不提交）。当前首次运行对十部作品都需要 Windows `vgmstream-cli.exe`（DLL 与 `COPYING` 同目录），可放入 `tools/decoders/win64/vgmstream/`；仅 rUGP 四作额外需要 `oor-extractor.exe`，它**不随本项目的公开仓库、Release 或便携工具包分发**，请按根目录 [README_CN.md](../README_CN.md) 或 [README.md](../README.md) 的“自行获取或编译 `oor-extractor.exe`”说明从上游固定提交获取或自行编译，再放入 `tools/decoders/win64/` 或通过 `MUV_VOICE_OOR_EXTRACTOR` 指定。`MUV_VOICE_VGMSTREAM` 同样可指定自定义解码器路径；FPD 路径不调用 `oor-extractor.exe`。

## 首次运行与断点续跑

把合法持有的游戏目录联接或放入 `local/games/` 后，在工具根目录运行：

```powershell
python -m muv_voice.prepare --workers 8
```

`muv_voice/prepare.py` 按封装类型分别处理并依次完成：

1. 对 rUGP/CRSA 四作扫描各卷内的 CRSA 脚本，合并写入 `tools/cache/crsa_scan*.json`，调用 `oor-extractor` 列出 OOR 流并写入偏移表；
2. 对 FPD 六作解析 `obb/pack.bin`，从同作 PE 提取 FPD 密钥表，TE 与 TM 还按同作 RVA 从 `fzmedia-win64vc14-release-dynamic.dll` 读取 FCD 解密表；缺失 FPD 音频直接写入 `decode_<game>_failures.json`；
3. 切取缺失 OOR/FCD 并调用 `vgmstream-cli.exe` 解码到 `local/extracted/wav/`；FPD 的 WAV 临时文件直接写在最终目录内再同目录原子替换，以继承目标目录的 Windows ACL；已有可读 WAV 会跳过；
4. 对 vgmstream 因 159 包页上限或 512 字节末页读取窗口拒绝的合法 OOR，进行无损分页或尾部补零后重试；
5. 调用 `muv_voice.core` 生成十作 `data/voice_atlas.sqlite`、十份 TSV 与审计报告。

失败流记录在 `tools/cache/decode_<game>_failures.json`；可用 `--retry-failed` 重试，`--refresh` 重新扫描 CRSA 元数据，`--games tm --skip-build` 单独准备指定作品。完整合并数据库要求十部作品均已准备；GUI 在缺少数据库时也会自动运行同一套完整流程并显示进度。标准 Steam 游戏目录可用 `--games-root <...\steamapps\common>` 自动建立只读目录联接。

## 映射依据

映射完全不从台词长度、音频时长或相关性反推。

### rUGP / CRSA 四作

ML、MLA、PF、PM 按游戏 VM 的序列化结构建立映射：

1. `.rio.ruo1` 是实际生效的重定向覆盖层。先把覆盖层中的 CRSA 按重定向区段解析，再映射回基础 `.rio` 中的原脚本位置。ML/MLA 使用 `unit_size=2`，photonflowers 使用 `unit_size=4`，photonmelodies 没有覆盖层。
2. 解析 `CVmMsg3` 的 `first_records` 得到多语台词，解析 `second_records` 得到每条台词的语音片段记录。
3. 收集脚本内所有 `second_records` 第 1 个 `u16` 的非零值，升序去重后建立 `counter -> rank`。
4. 读取脚本尾部全部 `COptimizedObs` 引用；结构不变量要求“去重后的语音 counter 数”与有效语音槽位数完全相等。PM 两个特殊脚本还含 352 个 `CCharVoiceOcean` 下的 `CRio` 占位，只有解码大小为 2 且目标字节为 `00 01` 时才接受为无音频槽位，并与 `COptimizedObs` 一起计数。
5. 通过 `rank` 定位音频引用，再解码引用 key 到归档偏移。ML 使用 `0xA2FB6AD1` 与 `<< 1`，MLA 第三卷额外使用 `0x22FACF27` 键基址；PF/PM 左移 2 位且不截断 PM 超过 4GB 的偏移结果。
6. 同一段台词可对应多个语音片段；同一音频也可被多条台词复用。记录逐片段保留，不按台词只取第一条。

`muv_voice/core.py` 还会解析 `CVmSound` 中的 `CPmBgm`、`CPmEffect` 与其他资源引用，并把偏移表中没有脚本引用的音频纳入目录。

photonflowers 的 `first_records` 固定有两个槽位：第一个为日文，第二个按脚本可能是英文或中文；程序按整脚本字符统计判定第二槽语言。photonmelodies 的 352 条 `CRio` 占位保存在独立表与 `voice_placeholder` 类别中，保留台词和人物但不伪装成可播放音频，也不计入缺失 WAV。

### FPD 六作

Total Eclipse、The Imperial Capital Burns 与 UNLIMITED TDA00–TDA03 使用独立的 FPD 结构：

1. 从 `obb/pack.bin` 的 `FPD\0` 头解析 FPD v1/v2 目录。v1 在索引中内嵌 UTF-8 路径；v2 使用 32 字节目录项、共享的 zlib 压缩名称表，并以非零 `uncompressed_size` 标记逐项 zlib 载荷。从同作 PE 的固定 RVA 读取 64 KiB 静态表，兼容旧版和 v2 密钥表引用编码，与确定性 MD5 流异或得到周期 XOR 密钥。索引和每个文件都从密钥流偏移 0 独立异或。
2. 对 `.fcd` 音频容器读取 `FCD\0` 头。TDA00–TDA03 的主体为明文 Ogg；TE 与 TM 的 `version=2,count=1,kind=2` 主体用自定义 Blowfish 类 16 轮块加密，初始 P/S 表（1042 个 `u32`）和 16 KiB 盐按作品取自带 `fzmedia-win64vc14-release-dynamic.dll` 的 RVA（TE 为 `0x29A090` / `0x2B4F10`，TM 为 `0x29A150` / `0x2AFF10`），密钥由 FCD 内 12 字节盐与该 DLL 盐的 MD5 派生。解密并规范化 Ogg 尾部合法空白后交给 `vgmstream-cli.exe`。
3. `scr/` 下（排除 `localized/`）的场景 XML 直接给出 `voice` 和事件映射。FPD v2 只索引 71 个活跃剧情场景，跳过 `__system__.xml`、`*_dim.xml`、`*_dim_dummy.xml` 与 `*（原作退避）.xml`。单个 `<message>` / `<message_sync>` 最多带四组 `speaker` / `text` / `voice` 槽位；普通槽位各建一条台词，多组说话人与文本共用第 0 槽唯一 `voice` 时合并成一条群组语音。没有文本槽位的语音引用仍保留音频，并在 `context_label` 与界面中备注“脚本未提供独立台词”，不伪造对话。`voice` 直接匹配 `voice/<voice>.fcd` 的文件名主干；`<bgm_play id="...">` 与 `<se_play id="...">` 直接匹配 `bgm/<id>.fcd` 与 `se/<id>.fcd`；`*_stop`、`stop_all_*` 只记录为控制事件。
4. 每条台词的说话人直接以 XML 显式 `speaker` 为准，并做 NFKC 与空白归一；`・` 分隔的多角色标签拆分并归入群组，`一同`、`全員`、`たち`、`メンバー`、`中隊`、`分隊` 以及 TM 的 `合成` / `声援` 等群体标签不进入安全单人类别。只有 `speaker` 缺失或为 `――`（以及 TM 多槽消息中的 `声`）这类占位时，才回退到 `voice` ID 中的角色段；同一语音文件被多条台词引用时，按每条台词自己的显式说话人保存。若安全单人音频被不同显式说话人复用，相关记录统一降级为 `voice_group` 与 `shared_conflict`。全部 `voice`、`bgm`、`se` FCD 都进入资产表，包括未被场景引用的文件。

## 当前覆盖

以下为维护者在自己合法持有的十作 Steam 副本上运行本地审计得到的统计，对应素材与数据库不随仓库分发。

| 作品 | 封装 | 生效脚本/场景 | 配音 | 实际语音片段 | 无音频占位 | BGM 引用 | 音效引用 |
|---|---|---:|---:|---:|---:|---:|---:|
| Muv-Luv | rUGP/CRSA | 253 | 101 | 26,937 | 0 | 1,271 | 7,023 |
| Muv-Luv Alternative | rUGP/CRSA | 255 | 76 | 25,161 | 0 | 743 | 11,634 |
| Muv-Luv photonflowers | rUGP/CRSA | 201 | 47 | 7,707 | 0 | 287 | 3,396 |
| Muv-Luv photonmelodies | rUGP/CRSA | 265 | 98 | 20,940 | 352 | 758 | 6,324 |
| Total Eclipse | FPD | 159 | 155 | 18,127 | 0 | 642 | 9,362 |
| The Imperial Capital Burns | FPD v2 | 71 | 68 | 3,838 | 0 | 168 | 2,438 |
| UNLIMITED TDA00 | FPD | 13 | 12 | 2,502 | 0 | 70 | 1,275 |
| UNLIMITED TDA01 | FPD | 17 | 16 | 5,930 | 0 | 121 | 2,318 |
| UNLIMITED TDA02 | FPD | 122 | 120 | 5,056 | 0 | 146 | 2,214 |
| UNLIMITED TDA03 | FPD | 106 | 100 | 5,451 | 0 | 191 | 2,183 |

全量审计：脚本/场景解析错误 0、结构不变量失败 0、命令资源未解析 0、缺失语音资源 0、目录未覆盖资产 0。rUGP 四作共 80,978 条 OOR 与 FPD 六作共 43,828 个 FCD 音频资产（合计 124,806 个本地音频文件）均已在本地解码，缺失 WAV 为 0；PM 另有 352 条 `voice_placeholder`，属于无音频占位而非缺失音频。

## 数据文件

下列文件只存在于使用者本机的 `data/` 目录，已被 `.gitignore` 排除，不属于公开源码内容：

- `data/voice_atlas.sqlite`：主数据库，保存脚本、台词、语音片段、音频事件、资产与统一检索表。
- `data/*_voice_atlas.tsv`：为十部作品各生成一份带 UTF-8 BOM 的统一映射表，可直接用 Excel 打开。
- `data/audit_report.json`：每次构建后的完整审计结果。
- `local/exports/`：GUI 导出的目录。默认按角色或类别建子目录，并生成 `index.tsv` 与 `manifest.json`。

## 命令行

```powershell
python -m muv_voice.prepare --workers 8
python -m muv_voice.core
python -m muv_voice.gui
python -m unittest discover -s tests -v
```

`muv_voice.prepare` 负责 rUGP CRSA/OOR 扫描、FPD 解析、音频解码与建库，可断点续跑；`muv_voice.core` 只根据已有缓存和 WAV 重建 `muv_voice/data`。两者都不会修改原始 `.rio`、`.ruo1`、`.ici`、`obb/pack.bin`、可执行文件、DLL 或已有导出。请勿将 `data/`、`local/`、`tools/` 中的本地派生数据或第三方二进制纳入公开 Git 提交。
