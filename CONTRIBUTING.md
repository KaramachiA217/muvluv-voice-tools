# Contributing Voice Labels (English)

## Quick Path

1. **Fork** this repository
2. **Edit** the runs CSV for your game:
   - Muv-Luv → `data/muvluv_runs.csv`
   - MLA → `data/mla_runs.csv`
3. **Submit a Pull Request**

No programming required — open the CSV in any text editor and add lines.

## CSV Format

```csv
start,end,character,notes
8,8,Kouzuki Yuuko,
9,9,Mitsurugi Meiya,
82,227,Kagami Sumika,long solo monologue
15,79,BGM/SFX,
```

| Column | Description |
|---|---|
| start | First file number of the contiguous segment |
| end | Last file number |
| character | Speaker name (or `BGM/SFX` / `SE`) |
| notes | Optional remarks |

File numbers correspond to `muvluv16_XXXXX.mp3` where XXXXX is zero-padded to 5 digits.

## Rules

- File numbers start from 0
- No overlapping ranges (validation rejects overlaps)
- Use consistent character names across entries (see `characters/`)
- Mark BGM/SFX blocks explicitly so they can be excluded from voice datasets
- If unsure about a segment, leave it out rather than guessing wrong

## Validation

Run locally before submitting:

```bash
python3 scripts/expand_runs.py muvluv --check
```

No ERROR output = safe to submit PR.

## Character Name Reference

See [`characters/characters_muvluv.json`](characters/characters_muvluv.json)
and [`characters/characters_mla.json`](characters/characters_mla.json).

---

# 贡献标注（中文版）

## 快速路径

1. **Fork** 本仓库到你的 GitHub 账号
2. **编辑** 对应游戏的 runs 文件：
   - Muv-Luv → `data/muvluv_runs.csv`
   - MLA → `data/mla_runs.csv`
3. **提交 PR**

不需要会编程——用任何文本编辑器打开 CSV 加几行即可。

## CSV 格式

```csv
start,end,character,notes
8,8,香月夕呼,
9,9,御剣冥夜,
82,227,鑑純夏,长独白段
15,79,BGM/SFX,
```

| 列 | 说明 |
|---|---|
| start | 连续段起始编号 |
| end | 连续段结束编号 |
| character | 角色名（或 BGM/SFX/音效） |
| notes | 备注（可选） |

编号对应 `muvluv16_XXXXX.mp3` 中的 XXXXX（5位零填充）。

## 规则

- 编号从 0 开始
- 同一编号不能出现在多行（重叠会被校验拒绝）
- 角色名请使用全表统一写法（参考 `characters/characters_muvluv.json`）
- BGM/SFX 段明确标注以便排除出语音数据集
- 不确定的段先不标，留空比标错好

## 本地校验

提交前可运行：

```bash
python3 scripts/expand_runs.py muvluv --check
```

无 ERROR 输出即可放心提交 PR。

## 角色名参考表

见 [`characters/characters_muvluv.json`](characters/characters_muvluv.json)
和 [`characters/characters_mla.json`](characters/characters_mla.json)。
