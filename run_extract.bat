@echo off
rem HISTORICAL: early prototype only; superseded by "python -m muv_voice.prepare". Its old size filter can miss short clips.
rem 用法: 把本目录放到任意位置, 修改下方游戏路径后双击运行
set GAME=E:\Games\Muv-Luv
set OUT=%cd%\out
if not exist %OUT% mkdir %OUT%
oor_extractor.exe -s 0x2000 -b "%OUT%\" "%GAME%\muvluv16.rio" "%GAME%\muvluv16.rio.002"
for %%f in (%OUT%\*.oor) do "vgmstream-cli.exe" -o "%%~nf.wav" "%%f"
for %%f in (%OUT%\*.wav) do ffmpeg -y -i "%%f" -codec:a libmp3lame -b:a 192k "%%~nf.mp3"
del /q %OUT%\*.oor %OUT%\*.wav
echo 完成! 请对照 标注说明.md 标注连续段
pause
