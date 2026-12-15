# 公开仓库发布检查表

状态日期：2026-12-15

本次更新的远端基线为 `main` 提交 `0054e8027e1f2d3524ea4a8ae7a30cb79d06ff5d`。整合方式是在既有历史上追加正常提交，不重写历史、不强推，也不把任何游戏文件、音频、缓存或本地私人数据带入仓库。

## 本次发布结论

- 本地公开候选、测试、文档与远端既有历史目录已整合到同一工作树。
- 四部已接入作品（ML、MLA、photonflowers、photonmelodies）的映射、解码、SQLite/GUI 与审计均已完成；首次运行 `muv_voice.prepare` 已通过无缓存、无 WAV、无数据库的隔离干净测试，80,978 条 OOR 全部解码并建库。
- 清理后的工作区单元测试 19 项通过；无游戏目录的单元测试为 19 项通过、9 项按预期跳过；缺游戏文件时 `muv_voice.prepare` 以退出码 1 输出明确错误。
- 新增/修改文件已检查，不含游戏封包、音频、脚本原文、台词映射成品、数据库、TSV、凭据或维护者机器绝对路径。
- 维护者已确认社区方法提供者为 Okusama-daze，双语 README 保留了精简时间线与详细致谢；本地历史笔记不进入公开提交。

## 远端既有文件处置

| 远端路径 | 本次处理 |
|---|---|
| `README.md`、`README_CN.md` | 更新为当前双语发布说明，包含时间线、Okusama-daze 致谢、四作统计、Windows 部署与故障排查 |
| `LICENSE` | 原样保留（MIT） |
| `CONTRIBUTING.md`、`THIRD-PARTY-NOTICES.md` | 更新贡献边界、第三方署名与再分发说明 |
| `docs/research-log.md`、`docs/technical-notes.md` | 保留为早期研究历史，并在顶部明确标注已被后续结构映射部分取代 |
| `characters/*.json` | 保留为 TOC 角色名表与技术元数据，不含音频或台词正文 |
| `data/muvluv_runs.csv`、`data/mla_runs.csv`、`data/attribution_muvluv.*` | 保留为早期社区听辨/连续段标注历史记录；不再作为当前四作映射来源，CONTRIBUTING 中已说明 |
| `bin/oor-extractor`、`bin/vgmstream-cli` | 保留远端已公开的历史 Linux 二进制，不新增、不替换；当前 Windows 管线不调用它们，第三方声明已更新 |
| `scripts/`、`run_extract.bat`、`run_extract.sh` | 保留为历史研究与原型脚本；README 明确当前流程使用 `muv_voice.prepare`，原型脚本已加历史提示 |

## 本地公开候选

| 路径 | 性质 | 公开处理 |
|---|---|---|
| `README.md`、`README_CN.md` | 双语公开说明 | 已更新 |
| `CONTRIBUTING.md`、`THIRD-PARTY-NOTICES.md`、`LICENSE` | 贡献边界、第三方声明、MIT 许可证 | 已核对 |
| `docs/PUBLICATION_CHECKLIST.md` | 发布检查与边界记录 | 已更新 |
| `muv_voice/__init__.py`、`prepare.py`、`core.py`、`gui.py`、`README.md` | 首次准备、索引、GUI 源码与包内说明 | 已核对 |
| `tests/test_mapping.py`、`test_vm_parser.py`、`test_prepare.py` | 回归测试，缺游戏/数据库时跳过集成项 | 已核对 |
| `启动语音检索.cmd` | Windows GUI 本地启动器 | 已核对 |
| `.gitignore` | 排除 `local/`、`tools/`、`bin/`、数据库、TSV、音频与缓存 | 已核对；远端已跟踪的 `bin/` 历史文件保持跟踪 |
| `muv_voice/data/` | 含台词文本、映射与生成数据库 | **禁止提交** |
| `local/` | 所有本地私有数据、游戏目录、WAV、历史笔记和干净测试 | **禁止提交** |
| `tools/AgeReVerse_rUGP/` | 上游 MIT 解析器副本与本地 ML/MLA 补丁（本地已放 `LICENSE`） | **不进入本次公开提交**；便携发布时另行打包并保留许可证与 GARbro 声明 |
| `tools/decoders/win64/oor-extractor.exe` | 上游同字节的 Windows 扫描器，仅本地暂存 | **不进入公开仓库、Release 或便携分发包**；README 已写明从上游固定提交获取或自行编译 |
| `tools/decoders/win64/vgmstream/` | vgmstream r2168 Windows 文件，含 `COPYING`、`README.md`、`USAGE.md` | 暂不进入公开提交；便携包如需附带必须保留完整许可与文档 |
| `tools/cache/`、`tools/pylibs/`、`tools/legacy/` | 扫描缓存、第三方库与旧实验脚本 | **禁止提交** |

## 发布前验证结果

1. 新提交仅包含源码、测试、文档、历史元数据与远端既有历史文件；没有 `.rio`、`.ruo*`、`.ici`、`.oor`、`.wav`、`.mp3`、`.ogg`、`.flac`、`.sqlite*`、`.tsv`、`.exe`、`.dll` 等禁止文件被新增。
2. `.gitignore` 会排除 `local/`、`tools/`、`muv_voice/data/`、`/bin/` 及生成文件；已跟踪的远端历史文件不受忽略规则影响。
3. 全量数据库审计 `ok=true`：脚本解析错误 0、结构不变量失败 0、未解析命令资源 0、缺失语音资产 0、目录未覆盖资产 0；PM 的 352 条 `voice_placeholder` 为无音频占位，单独统计。
4. 四作资产 80,978/80,978 均存在，80,978 个 WAV 均可读且非空；隔离测试与主工作区测试均为 19 项通过，幂等重跑 `decoded=0`、`undecoded=0`。
5. 隔离目录 GUI 冒烟通过：四作可见、112,575 条目录记录、缺失类别为 0。
6. 公开文档本地 Markdown 链接全部有效；公开候选与隔离测试副本已同步。

## 剩余后续事项（不阻塞本次公开源码更新）

- 尚未制作面向普通用户的公开便携压缩包/Release；`tools/AgeReVerse_rUGP/` 与 `vgmstream` 的 Release 打包与最小文件集合仍需维护者决定。
- `oor-extractor.exe` 按既定策略不随仓库、Release 或便携包分发；使用者按 README 从上游固定提交获取或自行编译。
- 远端历史 `bin/` 二进制的去留与许可说明可在后续版本单独处理；本次不重写历史、不替换既有文件。
- `启动语音检索.cmd` 已核对查找逻辑，GUI 已通过 Python/Tk 冒烟；桌面环境下的最终双击验收可由维护者在本地完成。
