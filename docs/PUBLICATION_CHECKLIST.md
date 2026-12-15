# 公开仓库发布检查表

状态日期：2026-12-15

本次清理前的远端基线为 `main` 提交 `25d988cb6d79fc0ca7b2b41806579757a21a0665`。清理采用在既有历史上追加正常提交的方式，不重写历史、不强推。

## 本次清理结论

- 当前仓库只保留与现行 `muv_voice` 工具链直接相关的源码、测试、双语说明、第三方声明、许可证和本检查表。
- 早期实验脚本、社区连续段标注、旧 TOC 角色表、旧研究笔记、旧原型脚本和已不再调用的 Linux 二进制已从当前树移除，完整历史仍可在 Git 历史中查看。
- 四部已接入作品（ML、MLA、photonflowers、photonmelodies）的映射、解码、SQLite/GUI 与审计保持完整，本次清理不修改 `muv_voice/` 或 `tests/` 的行为。
- 新增/修改文件不含游戏封包、音频、脚本原文、台词映射成品、数据库、TSV、凭据或维护者机器绝对路径。

## 已移除的历史内容

| 原路径 | 移除原因 |
|---|---|
| `bin/oor-extractor`、`bin/vgmstream-cli` | 早期 Linux ELF 研究二进制，当前 Windows 管线不调用；`oor-extractor` 再分发许可也不明确 |
| `characters/*.json` | 早期 ML/MLA TOC 角色名表与卷指纹，已由当前解析逻辑和本地数据取代 |
| `data/muvluv_runs.csv`、`data/mla_runs.csv`、`data/attribution_muvluv.*` | 早期社区听辨/连续段标注，不是当前四作结构映射来源 |
| `docs/research-log.md`、`docs/technical-notes.md` | 早期研究记录，包含“CRsa 仅为桩”等已被结构映射取代的旧结论 |
| `run_extract.bat`、`run_extract.sh` | 旧原型提取脚本，使用过时的大小过滤器和旧目录假设，可能漏掉短语音 |
| `scripts/*.py` | 早期聚类、特征、人工标注展开和提取实验脚本，已由 `muv_voice/` 与测试取代 |

以上路径仍保留在 Git 历史中，不改变既有提交和署名。

## 当前公开文件

| 路径 | 内容 |
|---|---|
| `README.md`、`README_CN.md` | 双语公开说明、精简时间线、详细致谢、Windows/Agent 部署和故障排查 |
| `CONTRIBUTING.md`、`THIRD-PARTY-NOTICES.md`、`LICENSE` | 贡献边界、第三方声明和 MIT 许可证 |
| `docs/PUBLICATION_CHECKLIST.md` | 本发布检查与数据边界记录 |
| `muv_voice/__init__.py`、`prepare.py`、`core.py`、`gui.py`、`README.md` | 首次准备、结构映射、SQLite/GUI 源码与包内说明 |
| `tests/test_mapping.py`、`test_vm_parser.py`、`test_prepare.py` | 回归测试；缺游戏、数据库或解析器依赖时按测试条件跳过集成项 |
| `start_voice_gui.cmd` | 标准 Windows GUI 本地启动器 |
| `启动语音检索.cmd` | 中文名兼容入口，转调 `start_voice_gui.cmd` |
| `.gitignore` | 排除 `local/`、`tools/`、`bin/`、`muv_voice/data/`、音频、缓存、数据库和 TSV |

`local/`、`tools/`、`muv_voice/data/` 及生成缓存均不得进入公开仓库。

## 发布前验证结果

1. 当前跟踪文件不含 `.rio`、`.ruo*`、`.ici`、`.oor`、`.wav`、`.mp3`、`.ogg`、`.flac`、`.sqlite*`、`.tsv`、`.exe`、`.dll` 等禁止扩展名，也不含 `local/`、`tools/`、`muv_voice/data/`。
2. 全量数据库审计 `ok=true`：脚本解析错误 0、结构不变量失败 0、未解析命令资源 0、缺失语音资产 0、目录未覆盖资产 0；PM 的 352 条 `voice_placeholder` 为无音频占位，单独统计。
3. 主工作区与隔离目录的单元测试均 19 项通过；无游戏目录测试 19 项通过、9 项按预期跳过；幂等准备重跑 `decoded=0`、`undecoded=0`。
4. 干净隔离测试从零解码四作 80,978 条 OOR 并建库，80,978 个 WAV 均可读且非空；GUI 冒烟确认四作、112,575 条目录记录、缺失类别为 0。
5. 文档本地 Markdown 链接全部有效；提交差异未发现私密绝对路径、会话标识、访问令牌或密钥。

## 后续事项（不阻塞当前公开树）

- 尚未制作面向普通用户的公开便携压缩包/Release；`tools/AgeReVerse_rUGP/` 与 `vgmstream` 的 Release 打包与最小文件集合仍需维护者决定。
- `oor-extractor.exe` 按既定策略不随仓库、Release 或便携包分发；使用者按 README 从上游固定提交获取或自行编译。
- `start_voice_gui.cmd` 的查找逻辑已核对；`启动语音检索.cmd` 仅转发到标准启动器。GUI 已通过 Python/Tk 冒烟；桌面环境下的最终双击验收可由维护者在本地完成。
