# 公开仓库发布检查表

状态日期：2026-12-16

本轮扩展的远端基线为 `main` 提交 `91beabe88aff39e7df1ef64468e7225bf1a32369`。此前结构与目录清理的提交保留在 Git 历史中；本轮继续追加，不重写历史、不强推。

## 当前发布结论

- 公开树支持十部 Steam 作品：rUGP/CRSA 四部（ML、MLA、photonflowers、photonmelodies）与 FPD 六部（Total Eclipse、The Imperial Capital Burns、UNLIMITED TDA00–TDA03）。
- 十部作品均已接入 `muv_voice` 的本地音频解码、结构化映射、SQLite 索引、TSV 导出和 GUI；`muv_voice/fpd.py` 为项目自有的纯 Python 标准库实现，支持 FPD v1/v2。
- rUGP/CRSA 四部复用公开的 AgeReVerse 最小解析器子集；FPD 六部不依赖 AgeReVerse，也不调用 `oor-extractor.exe`。
- 当前公开树与即将提交的差异不包含游戏封包、可执行文件、动态库、脚本原文、音频、台词映射成品、数据库、TSV、缓存、凭据或维护者机器绝对路径。
- `oor-extractor.exe` 继续不随仓库、Release 或便携包分发；使用者按 README 从上游固定提交获取或自行编译。

## 已清理的历史内容

下表记录此前从当前树移除的研究遗留；这些路径保留在 Git 历史中，不改变既有提交和署名。

| 原路径 | 移除原因 |
|---|---|
| `bin/oor-extractor`、`bin/vgmstream-cli` | 早期 Linux ELF 研究二进制，当前 Windows 管线不调用；`oor-extractor` 再分发许可也不明确 |
| `characters/*.json` | 早期 ML/MLA TOC 角色名表与卷指纹，已由当前解析逻辑和本地数据取代 |
| `data/muvluv_runs.csv`、`data/mla_runs.csv`、`data/attribution_muvluv.*` | 早期社区听辨/连续段标注，不是当前十作结构映射来源 |
| `docs/research-log.md`、`docs/technical-notes.md` | 早期研究记录，包含“CRsa 仅为桩”等已被结构映射取代的旧结论 |
| `run_extract.bat`、`run_extract.sh` | 旧原型提取脚本，使用过时的大小过滤器和旧目录假设，可能漏掉短语音 |
| `scripts/*.py` | 早期聚类、特征、人工标注展开和提取实验脚本，已由 `muv_voice/` 与测试取代 |

## 当前公开文件

| 路径 | 内容 |
|---|---|
| `README.md`、`README_CN.md` | 十作范围、精简调查时间线、技术结论、详细致谢、Windows/Agent 部署、故障排查和数据边界 |
| `CONTRIBUTING.md`、`THIRD-PARTY-NOTICES.md`、`LICENSE` | 贡献边界、第三方声明和 MIT 许可证 |
| `docs/PUBLICATION_CHECKLIST.md` | 本发布检查与验证记录 |
| `muv_voice/__init__.py`、`prepare.py`、`core.py`、`fpd.py`、`gui.py`、`README.md` | 首次准备、rUGP/CRSA 与 FPD v1/v2 解析、SQLite/GUI 源码与包内说明 |
| `tests/test_fpd.py`、`test_mapping.py`、`test_prepare.py`、`test_vm_parser.py`、`test_gui_i18n.py` | FPD 合成测试、映射/导出测试、准备流程测试、VM 解析与 GUI 中英文案测试；缺游戏、数据库或解析依赖时集成项按条件跳过 |
| `start_voice_gui.cmd` | 标准 Windows GUI 本地启动器 |
| `start_voice_gui_en.cmd` | 强制英文界面的 Windows GUI 启动器 |
| `启动语音检索.cmd` | 中文名兼容入口，转调 `start_voice_gui.cmd` |
| `tools/AgeReVerse_rUGP/` | AgeReVerse MIT 最小运行子集、ML/MLA 本地扩展、许可证与 GARbro 声明 |
| `.gitignore` | 白名单保留 `tools/AgeReVerse_rUGP/`；排除 `local/`、其余 `tools/`、缓存、音频、数据库、TSV、`.pak`、`.fcd`、`.exe`、`.dll` 等生成或版权素材 |

`local/`、`tools/decoders/`、`tools/cache/`、`muv_voice/data/` 及未列入白名单的 `tools/` 内容均不得进入公开仓库。

## 发布前验证结果

1. 当前公开树与差异中受版本控制的文件均为源码、测试、文档、许可证、启动脚本或白名单内的 MIT 解析器文件；不含 `.rio`、`.ruo*`、`.ici`、`.pak`、`.fcd`、`obb/pack.bin`、`.oor`、`.wav`、`.mp3`、`.ogg`、`.flac`、`.sqlite*`、`.tsv`、`.exe`、`.dll` 等禁止文件。
2. 十作合并库 `core.audit_database()` 返回 `ok=true`：脚本/场景解析错误 0、结构不变量失败 0、未解析命令资源 0、缺失语音资源 0、目录未覆盖资产 0；PM 的 352 条 `voice_placeholder` 单独统计且不视为缺失 WAV。
3. 本地真实数据解码结果：rUGP/CRSA 四作 80,978 条 OOR 与 FPD 六作 43,828 个 FCD 音频资产合计 124,806 个 WAV，全部存在且可读；每一部的 `decode_<game>_failures.json` 均为空数组。TM 的 4,366 个 WAV 已逐一用 `wave` 校验 PCM，全部成功。FPD 重复运行 `python -m muv_voice.prepare --games tm --workers 8 --skip-build` 返回 `decoded=0, undecoded=0`。
4. 带本地十作数据运行 `python -m unittest discover -s tests -v`：30 项全部通过，包括十作精确语音片段数、六部 FPD 计数/审计、FPD v2 压缩名称表与逐项解压、四槽消息与合并群组语音、空台词语音备注、显式 `speaker` 与跨人物复用冲突降级、Windows 输出 WAV 的 ACL 继承回归、TE 目录筛选与导出、OOR 兼容适配、合成 FPD 解析与 GUI 中英文案测试。
5. 在只复制公开非忽略文件、无游戏数据、无数据库、无解码器的隔离目录运行同一测试命令：退出码 0；30 项全部执行，依赖真实游戏/数据库的集成项按预期跳过，合成与单元项通过。
6. GUI 中英文界面冒烟成功：中文页头显示“10 部作品 · 121,649 条语音”，英文页头显示“10 titles · 121,649 voice clips”；两边均识别 10 个作品复选框，切换到 TM 可正常查询，备注与详情标签随之切换；筛选与导出路径不修改原始游戏文件。
7. 文档本地 Markdown 链接有效；`git diff --check` 无空白错误。

## 后续事项（不阻塞当前公开树）

- 面向普通用户的单文件 exe 或“放进游戏根目录直接运行”的封装仍未实现；当前支持独立 Windows 工具目录配合使用者自己的游戏副本。
- 尚未制作公开便携压缩包或 Release 资产；`vgmstream` 的 Release 打包方式由维护者决定，`oor-extractor.exe` 继续不随任何发布包分发。
- 当前合并数据库要求十部作品均已准备；只准备部分作品时使用 `python -m muv_voice.prepare --games <逗号分隔 profile> --skip-build`。
- `tools/AgeReVerse_rUGP/` 与 `muv_voice/fpd.py` 均可随公开源码分发；`muv_voice/fpd.py` 为项目自有 MIT 代码，不再引入新的第三方解析器。
