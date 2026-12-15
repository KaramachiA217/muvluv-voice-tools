#!/bin/bash
# HISTORICAL: early prototype only; superseded by "python -m muv_voice.prepare". Its old size filter can miss short clips.
# 用法: ./run_extract.sh <游戏目录> <输出目录>
# 游戏目录 = 含 muvluv16.rio(.002) 或 alternative16.rio(.002/.003) 的文件夹
GDIR="$1"; OUT="$2"; mkdir -p "$OUT"
EXE_DIR="$(cd "$(dirname "$0")" && pwd)"
VOLS=("$GDIR"/muvluv16.rio* "$GDIR"/alternative16.rio*)
"$EXE_DIR/oor-extractor" -s 0x2000 -b "$OUT/" "${VOLS[@]}"
for f in "$OUT"/*.oor; do
  "$EXE_DIR/vgmstream-cli" -o "${f%.oor}.wav" "$f" && rm "$f"
done
echo "完成: $OUT 下 $(ls "$OUT" | wc -l) 个 wav，请对照 标注说明.md 标注连续段"
