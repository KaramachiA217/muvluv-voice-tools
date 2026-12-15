# Muv-Luv 语音地图

> 本目录提供首次准备流程、本地索引与 GUI 代码，不包含游戏本体、脚本原文、语音、音频或预生成的映射数据库。所有运行数据必须由使用者在自己合法持有的游戏副本上于本地生成。完整的调查时间线、版权声明与致谢见项目根目录的 [README_CN.md](../README_CN.md) 与 [README.md](../README.md)。

当前验证的运行环境是 Windows 10/11。双击项目根目录的 `start_voice_gui.cmd` 打开 GUI；`启动语音检索.cmd` 保留为中文名兼容入口，只负责转调标准启动器。启动脚本不写死 Python 安装目录，会依次尝试 `MUV_VOICE_PYTHON`、工具内置的 `runtime\python\python.exe`、Windows `py` 启动器、PATH 和常见安装目录，并检查 Python 3.10+ 与 tkinter。自带运行时必须包含 Tk/Tcl；Python 官方 embeddable 压缩包默认不含 tkinter。

早期研究使用过的 Linux 版 `oor-extractor` / `vgmstream-cli` 已从当前仓库移除，仅保留在 Git 历史中（本地历史目录 `tools/bin/` 不提交）。当前首次运行需要 Windows `vgmstream-cli.exe`（DLL 与 `COPYING` 同目录）和 `oor-extractor.exe`：前者可放入 `tools/decoders/win64/vgmstream/`；后者**不随本项目的公开仓库、Release 或便携工具包分发**，请按根目录 [README_CN.md](../README_CN.md) 或 [README.md](../README.md) 的“自行获取或编译 `oor-extractor.exe`”说明从上游固定提交获取或自行编译，再放入 `tools/decoders/win64/` 或通过 `MUV_VOICE_OOR_EXTRACTOR` 指定。`MUV_VOICE_VGMSTREAM` 同样可指定自定义解码器路径。

## 首次运行与断点续跑

把合法持有的游戏目录联接或放入 `local/games/` 后，在工具根目录运行：

```powershell
python -m muv_voice.prepare --workers 8
```

`muv_voice/prepare.py` 会依次完成：

1. 扫描各卷内的 CRSA 脚本，合并写入 `tools/cache/crsa_scan*.json`；
2. 调用 `oor-extractor` 列出 OOR 流，写入 `tools/cache/oor_meta_<game>.json` 与各作品偏移表；
3. 切取缺失流并调用 `vgmstream-cli.exe` 解码到 `local/extracted/wav/`；已有 WAV 会跳过；
4. 对 vgmstream 因 159 包页上限或 512 字节末页读取窗口拒绝的合法 OOR，进行无损分页或尾部补零后重试；
5. 调用 `muv_voice.core` 生成 `data/voice_atlas.sqlite`、四份 TSV 与审计报告。

失败流记录在 `tools/cache/decode_<game>_failures.json`；可用 `--retry-failed` 重试，`--refresh` 重新扫描元数据，`--games pf --skip-build` 单独准备一个作品。GUI 在缺少数据库时也会自动运行同一套流程并显示进度。标准 Steam 游戏目录可用 `--games-root <...\steamapps\common>` 自动建立只读目录联接。

## 映射依据

映射完全不从台词长度、音频时长或相关性反推，而是按游戏 VM 的序列化结构建立：

1. `.rio.ruo1` 是实际生效的重定向覆盖层。先把覆盖层中的 CRSA 按重定向区段解析，再映射回基础 `.rio` 中的原脚本位置。ML/MLA 使用 `unit_size=2`，photonflowers 使用 `unit_size=4`，photonmelodies 没有覆盖层。
2. 解析 `CVmMsg3` 的 `first_records` 得到多语台词，解析 `second_records` 得到每条台词的语音片段记录。
3. 收集脚本内所有 `second_records` 第 1 个 `u16` 的非零值，升序去重后建立 `counter -> rank`。
4. 读取脚本尾部全部 `COptimizedObs` 引用；结构不变量要求“去重后的语音 counter 数”与有效语音槽位数完全相等。PM 两个特殊脚本还含 352 个 `CCharVoiceOcean` 下的 `CRio` 占位，只有解码大小为 2 且目标字节为 `00 01` 时才接受为无音频槽位，并与 `COptimizedObs` 一起计数。
5. 通过 `rank` 定位音频引用，再解码引用 key 到归档偏移。ML 使用 `0xA2FB6AD1` 与 `<< 1`，MLA 第三卷额外使用 `0x22FACF27` 键基址；PF/PM 左移 2 位且不截断 PM 超过 4GB 的偏移结果。
6. 同一段台词可对应多个语音片段；同一音频也可被多条台词复用。记录逐片段保留，不按台词只取第一条。

`muv_voice/core.py` 还会解析 `CVmSound` 中的 `CPmBgm`、`CPmEffect` 与其他资源引用，并把偏移表中没有脚本引用的音频纳入目录。

photonflowers 的 `first_records` 固定有两个槽位：第一个为日文，第二个按脚本可能是英文或中文；程序按整脚本字符统计判定第二槽语言。photonmelodies 的 352 条 `CRio` 占位保存在独立表与 `voice_placeholder` 类别中，保留台词和人物但不伪装成可播放音频，也不计入缺失 WAV。

## 当前覆盖

以下为维护者在自己合法持有的四作 Steam 副本上运行本地审计得到的统计，对应素材与数据库不随仓库分发。

| 作品 | 生效脚本 | 配音脚本 | 实际语音片段 | 无音频占位 | BGM 引用 | 音效引用 |
|---|---:|---:|---:|---:|---:|---:|
| Muv-Luv | 253 | 101 | 26,937 | 0 | 1,271 | 7,023 |
| Muv-Luv Alternative | 255 | 76 | 25,161 | 0 | 743 | 11,634 |
| Muv-Luv photonflowers | 201 | 47 | 7,707 | 0 | 287 | 3,396 |
| Muv-Luv photonmelodies | 265 | 98 | 20,940 | 352 | 758 | 6,324 |

全量审计：脚本解析错误 0、结构不变量失败 0、命令资源未解析 0、缺失语音资源 0、目录未覆盖资产 0。四作共 80,978 条 OOR 均已在本地解码，四作缺失 WAV 均为 0；PM 另有 352 条 `voice_placeholder`，属于无音频占位而非缺失音频。

## 数据文件

下列文件只存在于使用者本机的 `data/` 目录，已被 `.gitignore` 排除，不属于公开源码内容：

- `data/voice_atlas.sqlite`：主数据库，保存脚本、台词、语音片段、音频事件、资产与统一检索表。
- `data/ml_voice_atlas.tsv`、`data/mla_voice_atlas.tsv`、`data/pf_voice_atlas.tsv`、`data/pm_voice_atlas.tsv`：带 UTF-8 BOM 的统一映射表，可直接用 Excel 打开。
- `data/audit_report.json`：每次构建后的完整审计结果。
- `local/exports/`：GUI 导出的目录。默认按角色或类别建子目录，并生成 `index.tsv` 与 `manifest.json`。

## 命令行

```powershell
python -m muv_voice.prepare --workers 8
python -m muv_voice.core
python -m muv_voice.gui
python -m unittest discover -s tests -v
```

`muv_voice.prepare` 负责首次扫描、解码与建库，可断点续跑；`muv_voice.core` 只根据已有缓存和 WAV 重建 `muv_voice/data`。两者都不会修改原始 `.rio`、`.ruo1`、`.ici` 或已有导出。请勿将 `data/`、`local/`、`tools/` 中的本地派生数据或第三方二进制纳入公开 Git 提交。
