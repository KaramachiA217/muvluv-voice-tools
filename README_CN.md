# Muv-Luv 语音解包工具链

> 从 Steam 版《Muv-Luv / Muv-Luv Alternative》的 `.rio` 封包中提取全部 44,928 条语音，
> 并完成 TOC 解密、角色名表、双语剧本的逆向。

**状态**: ✅ 音频全量提取 ｜ ✅ TOC 解密 ｜ ✅ 剧本破译 ｜ 🔶 角色归属（社区标注进行中）

> English documentation: [README.md](README.md)

## 背景

公开渠道没有任何工具能提取 Steam 版 Muv-Luv 的语音。RioX 只支持图/文，
GARbro 无法打开新版封包，传统 Galgame 工具全线失效。
本项目从零逆向了 rUGP 引擎的全部加密层，构建了完整可复现的工具链。

### 已完成

| 里程碑 | 结果 |
|---|---|
| 语音全量提取 | ML 25,569 条 + MLA 提取完成，零失败 |
| TOC 解密 | 完整对象树遍历（ML 1080 / MLA 1938 节点） |
| 角色名表 | 22 + 30 个语音注册槽位解码 |
| 双语剧本 | 34 个解密体含可读日英双语文本 |
| 引擎逆向 | 解密函数定位 muvluv16.exe RVA 0x1b5850 |

## 快速开始（只想要语音）

Linux/macOS，依赖 `gcc` 和 `ffmpeg`：

```bash
git clone https://github.com/<你>/muvluv-voice-tools.git
cd muvluv-voice-tools

# ① 提取全部音频（约 8 秒）
./bin/oor-extractor -s 0x100 -b out/ \
    "/游戏目录/muvluv16.rio" "/游戏目录/muvluv16.rio.002"

# ② 解码为 wav（约 90 秒）
for f in out/*.oor; do ./bin/vgmstream-cli -o "${f%.oor}.wav" "$f"; done

# ③ 压缩为 mp3 分发版（可选）
for f in out/*.wav; do ffmpeg -y -i "$f" -codec:a libmp3lame -b:a 192k "${f%.wav}.mp3"; done
```

Windows 用户见 `run_extract.bat` 和说明文档中的工具下载指引。

产出编号 = 封包物理顺序 = **游戏剧情顺序**（打包顺序 Unlimited→Extra→Unlimited）。
同一角色的台词倾向连续成段，BGM/音效块是天然的场景分界线。

## 进阶：TOC 解密与对象树

```bash
python3 scripts/rio_decrypt.py "/游戏目录/muvluv16.rio.ici"
python3 scripts/toc_parse3.py "/游戏目录/muvluv16.rio"
```

产出角色名表（22/30 人）、34 个双语剧本文体、完整节点元数据。
字段级格式规范见 [`docs/technical-notes.md`](docs/technical-notes.md)。

## 帮我们标注语音归属

需要人耳判断每条语音属于哪个角色。如果你熟悉游戏角色声音：

1. 跑上面的提取脚本得到编号 MP3/WAV 文件
2. 试听后编辑 `data/muvluv_runs.csv`（连续段格式）
3. 提交 PR

详见 [CONTRIBUTING.md](CONTRIBUTING.md) · 中文版 [CONTRIBUTING_CN.md](CONTRIBUTING_CN.md)

已知锚点：

| 编号 | 角色 |
|---|---|
| 8,10 | 香月夕呼 |
| 9 | 御剣冥夜 |
| 11 | 珠瀬壬姫 |
| 12 | 榊千鶴 |
| 13 | 彩峰慧 |
| 82–227 | 鑑純夏（独场戏） |

## 目录结构

```
├── bin/                     # 预编译 Linux x86_64 二进制
├── scripts/                 # Python 工具（解密/遍历/聚类/校验）
├── characters/              # 角色名表 + 卷指纹
├── data/                    # 标注 CSV（PR 目标文件）
├── docs/
│   ├── technical-notes.md   # 字段级格式规范（英文）
│   └── research-log.md      # 研究日志含失败尝试（英文）
├── run_extract.sh           # Linux/Mac 一键提取
├── run_extract.bat          # Windows 一键提取
├── README.md                # 英文主文档
└── README_CN.md             # 本文件
```

## 已知限制与未解之谜

- 160 个包装体密钥未知（非 IciKey/RioKey）
- 音频名字索引位置未定位；音频海洋不被 TOC 编目
- Scrambled 类名表有系统性 `c→u` 缺陷 vs schema=4
- 说话人标签 2081 vs 语音 22502 比例差未解释
- 声纹聚类同场景内有效（分离度+0.07），跨场景全局失败（声学漂移）

## 免责声明与致谢

- 本工具链仅解析用户本地拥有的游戏数据文件，不运行游戏、不接触 Steam DRM
- 《Muv-Luv》系列音频/文本版权归 âge / aNCHOR 及各声优所有
- 请勿分发提取出的音频本身；标注结果（事实性信息）不受此限
- 致谢：bnnm/vgm-tools · vgmstream 团队 · tsdko/deoptimizeobs · morkt/GARbro · Fuwanovel 社区

## 许可证

工具代码：MIT。提取资产相关权利归原作者所有。
