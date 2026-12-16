from __future__ import annotations

import argparse
import ctypes
import locale
import os
import queue
import sys
import threading
import traceback
from copy import deepcopy
from pathlib import Path
from typing import Any, Sequence
import tkinter as tk
from tkinter import font as tkfont
from tkinter import messagebox, ttk

try:
    from . import core
except ImportError:
    import core  # type: ignore


_LANGUAGE = "zh"

EN_TRANSLATIONS = {
    "全部音频": "All audio",
    "单人语音": "Single voice",
    "群体语音": "Group voice",
    "旁白 / 未标注": "Narration / untagged",
    "无音频占位": "Audio-less placeholder",
    "音效": "Sound effects",
    "其他音频": "Other audio",
    "脚本附属": "Script suffix",
    "未引用立体声": "Unreferenced stereo",
    "未引用单声道": "Unreferenced mono",
    "缺失音频": "Missing audio",
    "旁白": "Narration",
    "未引用·立体声": "Unref. stereo",
    "未引用·单声道": "Unref. mono",
    "缺失": "Missing",
    "单说话人标签": "Single speaker label",
    "未标注": "Untagged",
    "群体标签 · 单片段": "Group label · single clip",
    "多标签按片段拆分": "Multi-speaker, split by clip",
    "同说话人 · 多片段": "Same speaker · multiple clips",
    "多人未拆分": "Unresolved multi-speaker",
    "显式说话人": "Explicit speaker",
    "语音 ID 人物": "Voice-ID character",
    "占位符 · 语音 ID 人物": "Placeholder · voice-ID character",
    "跨人物共享冲突": "Shared-speaker conflict",
    "剧情顺序": "Story order",
    "时长从长到短": "Duration: long to short",
    "时长从短到长": "Duration: short to long",
    "WAV 文件名": "WAV filename",
    "导出当前筛选": "Export current results",
    "当前筛选 {count:,} 条": "{count:,} items in current filter",
    "目标目录：local/exports": "Destination: local/exports",
    "按角色与类别分目录": "Organize by speaker and category",
    "仅导出安全单人语音": "Export safe single-speaker voices only",
    "音频写入方式": "Audio file handling",
    "硬链接（同盘不额外占用空间）": "Hard link (no extra space on same drive)",
    "复制 WAV（可独立移动）": "Copy WAV files (portable)",
    "取消": "Cancel",
    "导出": "Export",
    "Muv-Luv 语音地图": "Muv-Luv Voice Atlas",
    "数据库不存在，正在检查游戏文件并准备音频...": "Database not found. Checking game files and preparing audio...",
    "导出目录": "Open exports",
    "↻ 重建索引": "↻ Rebuild index",
    "作品": "Titles",
    "类别": "Category",
    "角色": "Speaker",
    "仅安全单人": "Safe single-speaker only",
    "搜索": "Search",
    "排序": "Sort",
    "清空筛选": "Clear filters",
    "上一页": "Previous",
    "下一页": "Next",
    "时长": "Duration",
    "脚本位置": "Script location",
    "台词 / 场景": "Dialogue / scene",
    "没有匹配项": "No matching items",
    "未选择记录": "No item selected",
    "▶ 试听": "▶ Play",
    "■ 停止": "■ Stop",
    "打开目录": "Open folder",
    "原始标签": "Raw label",
    "归一角色": "Canonical speaker",
    "归因": "Attribution",
    "声轨": "Tracks",
    "声道": "Channels",
    "引用": "References",
    "位置": "Location",
    "台词": "Dialogue",
    "结构": "Structure",
    "就绪": "Ready",
    "全部角色": "All speakers",
    "当前范围共 {total:,} 条索引记录\n角色 {count:,} 个": "{total:,} indexed items in current scope\n{count:,} speakers",
    "共 {total:,} 条": "{total:,} items",
    "{page} / {pages} 页 · 每页 {size} 条 · 双击试听": "Page {page} / {pages} · {size} per page · double-click to play",
    "导出当前筛选 ({total:,})": "Export current results ({total:,})",
    "显示 {shown:,} / {total:,} 条": "Showing {shown:,} / {total:,}",
    "没有可显示的记录": "No record to display",
    " · 缺失": " · missing",
    "无音频：2 字节 CRio 占位资源": "No audio: 2-byte CRio placeholder",
    "  [文件缺失]": "  [file missing]",
    "单声道": "Mono",
    "立体声": "Stereo",
    "日本語": "Japanese",
    "中文": "Chinese",
    "备注": "Note",
    "脚本未给此语音提供独立台词；原文中没有可映射的文本字段，不是解析遗漏。": "The script provides no independent dialogue for this voice clip; there is no text field to map, and this is not a parsing failure.",
    "无台词文本": "No dialogue text",
    "音频资产": "Audio asset",
    "路径:": "Path:",
    "状态:": "Status:",
    "存在": "Present",
    "引用: 语音 {voice} · BGM {bgm} · 音效 {sfx} · 其他 {other}": "References: voice {voice} · BGM {bgm} · SFX {sfx} · other {other}",
    "同音频其他引用": "Other references to this audio",
    "没有其他引用": "No other references",
    "该记录是无音频占位，不包含可播放语音": "This is an audio-less placeholder with no playable voice",
    "音频文件缺失": "Audio file is missing",
    "音频文件不存在": "Audio file does not exist",
    "当前平台不支持内置试听": "Built-in playback is not supported on this platform",
    "试听：{wav} · {speaker}": "Playing: {wav} · {speaker}",
    "试听失败：{error}": "Playback failed: {error}",
    "已停止试听": "Playback stopped",
    "该记录没有音频文件目录": "This item has no audio folder",
    "文件目录不存在": "Folder does not exist",
    "无法打开目录：{error}": "Cannot open folder: {error}",
    "当前筛选没有可导出的记录。": "No records match the current filters.",
    "正在导出当前筛选...": "Exporting current results...",
    "重建索引": "Rebuild index",
    "缺少扫描缓存或 WAV 时会先进行本地扫描与解码，然后重新生成数据库。已有导出不会被修改。": "If scan caches or WAV files are missing, the tool scans and decodes locally before rebuilding the database. Existing exports are not changed.",
    "正在准备音频并重建索引...": "Preparing audio and rebuilding index...",
    "操作失败": "Operation failed",
    "已导出 {items:,} 条 · {wavs:,} 个 WAV": "Exported {items:,} items · {wavs:,} WAV files",
    "已导出 {items:,} 条映射记录，音频文件 {wavs:,} 个。\n\n{out}": "Exported {items:,} mapping records and {wavs:,} audio files.\n\n{out}",
    "导出完成": "Export complete",
    "打开导出目录？": "Open the export folder?",
    "准备完成": "Preparation complete",
    "本地准备与索引生成已完成。\n脚本错误 {errors} · 不变量失败 {invariants} · 未解析资源 {unresolved}": "Local preparation and index generation are complete.\nScript errors {errors} · Invariant failures {invariants} · Unresolved resources {unresolved}",
    "错误：{error}": "Error: {error}",
    "{count} 部作品 · {clips:,} 条语音": "{count} titles · {clips:,} voice clips",
    " · 构建 {built_at}": " · built {built_at}",
    "{name}  · {safe:,} 条单人": "{name}  · {safe:,} safe single",
    "{name}  · {total:,} 条": "{name}  · {total:,} total",
    "{count} 次": "{count} uses",
    " · 其他 {count}": " · other {count}",
    "脚本未提供独立台词": "No independent script dialogue",
}


def normalize_language(value: str | None) -> str:
    text = (value or "").strip().lower().replace("_", "-")
    if text in {"zh", "zh-cn", "zh-tw", "cn", "chinese"}:
        return "zh"
    if text in {"en", "en-us", "en-gb", "english"}:
        return "en"
    raise ValueError(f"unsupported GUI language: {value!r}")


def set_language(value: str) -> None:
    global _LANGUAGE
    _LANGUAGE = normalize_language(value)


def current_language() -> str:
    return _LANGUAGE


def tr(text: str) -> str:
    return EN_TRANSLATIONS.get(text, text) if _LANGUAGE == "en" else text


def trf(template: str, **values: Any) -> str:
    return tr(template).format(**values)


def _detect_language() -> str:
    override = os.environ.get("MUV_VOICE_LANG")
    if override:
        try:
            return normalize_language(override)
        except ValueError:
            pass
    if os.name == "nt":
        try:
            lang_id = int(ctypes.windll.kernel32.GetUserDefaultUILanguage())
            if (lang_id & 0x3FF) == 0x04:
                return "zh"
            return "en"
        except Exception:
            pass
    try:
        locale_name = (locale.getlocale()[0] or "").lower()
        if locale_name.startswith("zh"):
            return "zh"
    except Exception:
        pass
    return "en"


def _display_context_label(label: str) -> str:
    if not label:
        return ""
    if _LANGUAGE != "en":
        return label
    replacements = (
        (" · 命令 ", " · command "),
        (" · 片段 ", " · clip "),
        (core.VOICE_NO_TEXT_NOTE, tr(core.VOICE_NO_TEXT_NOTE)),
        (
            "2 字节 CRio 占位（无音频）",
            "2-byte CRio placeholder (no audio)",
        ),
        (
            "未被已解析脚本引用 · 立体声（BGM/音效候选）",
            "Unreferenced by parsed scripts · stereo (BGM/SFX candidate)",
        ),
        (
            "未被已解析脚本引用 · 单声道（语音/音效候选）",
            "Unreferenced by parsed scripts · mono (voice/SFX candidate)",
        ),
        (
            "音频流存在于偏移表，但 WAV 解码文件缺失",
            "Stream exists in offset map, but decoded WAV is missing",
        ),
    )
    for source, target in replacements:
        label = label.replace(source, target)
    return label


COLORS = {
    "bg": "#EEF1F2",
    "sidebar": "#F8FAFA",
    "surface": "#FFFFFF",
    "border": "#D4DCDD",
    "text": "#18252A",
    "muted": "#63747A",
    "header": "#163D3B",
    "header_muted": "#BFDAD6",
    "accent": "#0E766E",
    "accent_dark": "#0A5A54",
    "accent_soft": "#DCEFEA",
    "selection": "#D4EBE6",
    "heading": "#E7ECEC",
    "warning": "#A55612",
    "danger": "#9F3535",
    "row_alt": "#F7F9F9",
}

CATEGORY_LABELS = {
    "all": "全部音频",
    "voice": "单人语音",
    "voice_group": "群体语音",
    "voice_untagged": "旁白 / 未标注",
    "voice_placeholder": "无音频占位",
    "bgm": "BGM",
    "sfx": "音效",
    "other_audio": "其他音频",
    "suffix_audio": "脚本附属",
    "unreferenced_stereo": "未引用立体声",
    "unreferenced_mono": "未引用单声道",
    "missing": "缺失音频",
}

CATEGORY_TABLE_LABELS = {
    "voice": "单人语音",
    "voice_group": "群体语音",
    "voice_untagged": "旁白",
    "voice_placeholder": "无音频占位",
    "bgm": "BGM",
    "sfx": "音效",
    "other_audio": "其他音频",
    "suffix_audio": "脚本附属",
    "unreferenced_stereo": "未引用·立体声",
    "unreferenced_mono": "未引用·单声道",
    "missing": "缺失",
}

ATTRIBUTION_LABELS = {
    "single": "单说话人标签",
    "untagged": "未标注",
    "group_single_clip": "群体标签 · 单片段",
    "split_by_speaker": "多标签按片段拆分",
    "same_speaker_multi_clip": "同说话人 · 多片段",
    "multi_speaker_unresolved": "多人未拆分",
    "explicit": "显式说话人",
    "voice_id_character": "语音 ID 人物",
    "placeholder_voice_id": "占位符 · 语音 ID 人物",
    "shared_conflict": "跨人物共享冲突",
}

SORT_OPTIONS = {
    "剧情顺序": "default",
    "时长从长到短": "duration_desc",
    "时长从短到长": "duration_asc",
    "WAV 文件名": "wav",
}

UI_CATEGORY_ORDER = (
    "all",
    "voice",
    "voice_group",
    "voice_untagged",
    "voice_placeholder",
    "bgm",
    "sfx",
    "other_audio",
    "suffix_audio",
    "unreferenced_stereo",
    "unreferenced_mono",
    "missing",
)


def _enable_dpi_awareness() -> None:
    if os.name != "nt":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def _format_duration(duration_ms: int | None) -> str:
    if duration_ms is None:
        return "-"
    seconds = duration_ms / 1000
    if seconds >= 60:
        minutes, remainder = divmod(seconds, 60)
        return f"{int(minutes)}:{remainder:04.1f}"
    return f"{seconds:.2f}s"


def _relative_display(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(core.ROOT)).replace("\\", "/")
    except ValueError:
        return str(path)


class ExportDialog(tk.Toplevel):
    def __init__(
        self,
        parent: tk.Misc,
        count: int,
        filters: dict,
        fonts: dict[str, tkfont.Font],
    ) -> None:
        super().__init__(parent)
        self.title(tr("导出当前筛选"))
        self.configure(bg=COLORS["surface"])
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()
        self.result: dict | None = None
        self.organize_var = tk.BooleanVar(value=True)
        self.safe_var = tk.BooleanVar(value=bool(filters.get("safe_only")))
        self.link_var = tk.StringVar(value="hardlink")

        body = tk.Frame(self, bg=COLORS["surface"], padx=20, pady=18)
        body.pack(fill="both", expand=True)
        tk.Label(
            body,
            text=trf("当前筛选 {count:,} 条", count=count),
            bg=COLORS["surface"],
            fg=COLORS["text"],
            font=fonts["section"],
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            body,
            text=tr("目标目录：local/exports"),
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=fonts["small"],
            anchor="w",
        ).pack(fill="x", pady=(4, 14))

        ttk.Checkbutton(
            body,
            text=tr("按角色与类别分目录"),
            variable=self.organize_var,
            style="White.TCheckbutton",
        ).pack(anchor="w", pady=3)
        ttk.Checkbutton(
            body,
            text=tr("仅导出安全单人语音"),
            variable=self.safe_var,
            style="White.TCheckbutton",
        ).pack(anchor="w", pady=3)

        tk.Label(
            body,
            text=tr("音频写入方式"),
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=fonts["small_bold"],
            anchor="w",
        ).pack(fill="x", pady=(12, 4))
        ttk.Radiobutton(
            body,
            text=tr("硬链接（同盘不额外占用空间）"),
            variable=self.link_var,
            value="hardlink",
            style="White.TRadiobutton",
        ).pack(anchor="w", pady=2)
        ttk.Radiobutton(
            body,
            text=tr("复制 WAV（可独立移动）"),
            variable=self.link_var,
            value="copy",
            style="White.TRadiobutton",
        ).pack(anchor="w", pady=2)

        buttons = tk.Frame(body, bg=COLORS["surface"])
        buttons.pack(fill="x", pady=(18, 0))
        ttk.Button(
            buttons,
            text=tr("取消"),
            command=self.destroy,
            style="Secondary.TButton",
        ).pack(side="right")
        ttk.Button(
            buttons,
            text=tr("导出"),
            command=self._confirm,
            style="Primary.TButton",
        ).pack(side="right", padx=(0, 8))
        self.bind("<Escape>", lambda _event: self.destroy())
        self.bind("<Return>", lambda _event: self._confirm())
        self.update_idletasks()
        width = max(430, self.winfo_reqwidth())
        height = self.winfo_reqheight()
        parent.update_idletasks()
        x = parent.winfo_rootx() + (parent.winfo_width() - width) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - height) // 2
        self.geometry(f"{width}x{height}+{max(0, x)}+{max(0, y)}")

    def _confirm(self) -> None:
        self.result = {
            "organize_by_character": bool(self.organize_var.get()),
            "safe_only": bool(self.safe_var.get()),
            "link_mode": self.link_var.get(),
        }
        self.destroy()


class VoiceAtlasApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title(tr("Muv-Luv 语音地图"))
        self.root.geometry("1400x860")
        self.root.minsize(1150, 720)
        self.root.configure(bg=COLORS["bg"])
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        self.page_size = 100
        self.offset = 0
        self.total = 0
        self.items_by_id: dict[str, dict] = {}
        self.current_detail: dict | None = None
        self.messages: queue.Queue = queue.Queue()
        self.busy = False
        self.search_job: str | None = None
        self.meta: dict = {}
        self.filter_data: dict = {"characters": []}
        self._category_display_to_id: dict[str, str] = {}
        self._category_id_to_display: dict[str, str] = {}
        self._character_display_to_name: dict[str, str] = {}
        self._character_name_to_display: dict[str, str] = {}
        self.db_ready = False
        if core.DEFAULT_DB.is_file():
            try:
                self.db_ready = (
                    core.get_meta().get("builder_version") == core.BUILDER_VERSION
                )
            except Exception:
                self.db_ready = False

        self._configure_fonts()
        self._configure_styles()
        self._build_layout()
        self._bind_events()
        self.root.after(80, self._drain_messages)

        if self.db_ready:
            self._load_meta_and_filters()
            self.refresh_page(reset=True)
        else:
            self._set_status(tr("数据库不存在，正在检查游戏文件并准备音频..."))
            self.root.after(250, lambda: self._start_rebuild(confirm=False))

    def _configure_fonts(self) -> None:
        families = set(tkfont.families(self.root))
        family = next(
            (
                name
                for name in ("Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI", "Arial")
                if name in families
            ),
            "TkDefaultFont",
        )
        self.fonts = {
            "title": tkfont.Font(family=family, size=15, weight="bold"),
            "section": tkfont.Font(family=family, size=10, weight="bold"),
            "section_bold": tkfont.Font(family=family, size=10, weight="bold"),
            "body": tkfont.Font(family=family, size=9),
            "body_bold": tkfont.Font(family=family, size=9, weight="bold"),
            "small": tkfont.Font(family=family, size=8),
            "small_bold": tkfont.Font(family=family, size=8, weight="bold"),
            "filename": tkfont.Font(family=family, size=11, weight="bold"),
            "mono": tkfont.Font(family="Consolas" if "Consolas" in families else family, size=9),
        }

    def _configure_styles(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure(".", font=self.fonts["body"])
        style.configure("TFrame", background=COLORS["bg"])
        style.configure("Surface.TFrame", background=COLORS["surface"])
        style.configure("Sidebar.TFrame", background=COLORS["sidebar"])

        style.configure(
            "Primary.TButton",
            background=COLORS["accent"],
            foreground="#FFFFFF",
            bordercolor=COLORS["accent"],
            lightcolor=COLORS["accent"],
            darkcolor=COLORS["accent"],
            padding=(13, 7),
            font=self.fonts["body_bold"],
            relief="flat",
        )
        style.map(
            "Primary.TButton",
            background=[("active", COLORS["accent_dark"]), ("disabled", COLORS["border"])],
            foreground=[("disabled", COLORS["muted"])],
        )
        style.configure(
            "Secondary.TButton",
            background=COLORS["surface"],
            foreground=COLORS["text"],
            bordercolor=COLORS["border"],
            lightcolor=COLORS["surface"],
            darkcolor=COLORS["surface"],
            padding=(11, 6),
            font=self.fonts["body"],
            relief="flat",
        )
        style.map(
            "Secondary.TButton",
            background=[("active", COLORS["accent_soft"]), ("disabled", COLORS["bg"])],
            foreground=[("disabled", COLORS["muted"])],
        )
        style.configure(
            "Header.TButton",
            background=COLORS["header"],
            foreground="#FFFFFF",
            bordercolor="#47716E",
            lightcolor="#47716E",
            darkcolor="#47716E",
            padding=(10, 5),
            font=self.fonts["body"],
        )
        style.map(
            "Header.TButton",
            background=[("active", "#285653"), ("disabled", "#355856")],
            foreground=[("disabled", COLORS["header_muted"])],
        )
        style.configure(
            "Small.TButton",
            background=COLORS["surface"],
            foreground=COLORS["text"],
            bordercolor=COLORS["border"],
            padding=(7, 4),
            font=self.fonts["small"],
        )
        style.map(
            "Small.TButton",
            background=[("active", COLORS["accent_soft"]), ("disabled", COLORS["bg"])],
            foreground=[("disabled", COLORS["muted"])],
        )

        style.configure(
            "Sidebar.TCheckbutton",
            background=COLORS["sidebar"],
            foreground=COLORS["text"],
            font=self.fonts["body"],
            padding=(0, 4),
        )
        style.map(
            "Sidebar.TCheckbutton",
            background=[("active", COLORS["sidebar"])],
            foreground=[("active", COLORS["text"])],
        )
        style.configure(
            "SidebarGame.TCheckbutton",
            background=COLORS["sidebar"],
            foreground=COLORS["text"],
            font=self.fonts["small"],
            padding=(0, 2),
        )
        style.map(
            "SidebarGame.TCheckbutton",
            background=[("active", COLORS["sidebar"])],
            foreground=[("active", COLORS["text"])],
        )
        style.configure(
            "White.TCheckbutton",
            background=COLORS["surface"],
            foreground=COLORS["text"],
        )
        style.configure(
            "White.TRadiobutton",
            background=COLORS["surface"],
            foreground=COLORS["text"],
        )
        style.configure(
            "Atlas.TCombobox",
            fieldbackground=COLORS["surface"],
            background=COLORS["surface"],
            foreground=COLORS["text"],
            arrowcolor=COLORS["muted"],
            bordercolor=COLORS["border"],
            lightcolor=COLORS["border"],
            darkcolor=COLORS["border"],
            padding=(7, 5),
        )
        style.map(
            "Atlas.TCombobox",
            fieldbackground=[("readonly", COLORS["surface"])],
            selectbackground=[("readonly", COLORS["surface"])],
            selectforeground=[("readonly", COLORS["text"])],
        )
        style.configure(
            "Atlas.TEntry",
            fieldbackground=COLORS["surface"],
            foreground=COLORS["text"],
            bordercolor=COLORS["border"],
            lightcolor=COLORS["border"],
            darkcolor=COLORS["border"],
            padding=(8, 6),
        )
        style.configure(
            "Atlas.Treeview",
            background=COLORS["surface"],
            fieldbackground=COLORS["surface"],
            foreground=COLORS["text"],
            rowheight=31,
            borderwidth=0,
            font=self.fonts["body"],
        )
        style.map(
            "Atlas.Treeview",
            background=[("selected", COLORS["selection"])],
            foreground=[("selected", COLORS["text"])],
        )
        style.configure(
            "Atlas.Treeview.Heading",
            background=COLORS["heading"],
            foreground=COLORS["muted"],
            bordercolor=COLORS["border"],
            relief="flat",
            padding=(8, 7),
            font=self.fonts["small_bold"],
        )
        style.map(
            "Atlas.Treeview.Heading",
            background=[("active", COLORS["accent_soft"])],
            foreground=[("active", COLORS["text"])],
        )
        style.configure(
            "Atlas.TNotebook",
            background=COLORS["surface"],
            borderwidth=0,
            tabmargins=(0, 0, 0, 0),
        )
        style.configure(
            "Atlas.TNotebook.Tab",
            background=COLORS["surface"],
            foreground=COLORS["muted"],
            padding=(11, 6),
            font=self.fonts["small_bold"],
            borderwidth=0,
        )
        style.map(
            "Atlas.TNotebook.Tab",
            background=[("selected", COLORS["accent_soft"])],
            foreground=[("selected", COLORS["accent_dark"])],
        )
        style.configure(
            "Atlas.Horizontal.TProgressbar",
            troughcolor=COLORS["border"],
            background=COLORS["accent"],
            bordercolor=COLORS["border"],
            lightcolor=COLORS["accent"],
            darkcolor=COLORS["accent"],
        )
        style.configure(
            "Atlas.Vertical.TScrollbar",
            background=COLORS["heading"],
            troughcolor=COLORS["surface"],
            bordercolor=COLORS["surface"],
            arrowcolor=COLORS["muted"],
        )
        style.configure(
            "Atlas.Horizontal.TScrollbar",
            background=COLORS["heading"],
            troughcolor=COLORS["surface"],
            bordercolor=COLORS["surface"],
            lightcolor=COLORS["heading"],
            darkcolor=COLORS["heading"],
            arrowcolor=COLORS["muted"],
        )
        style.map(
            "Atlas.Horizontal.TScrollbar",
            background=[("active", COLORS["accent_soft"])],
        )

    def _build_layout(self) -> None:
        root = self.root
        root.grid_rowconfigure(1, weight=1)
        root.grid_columnconfigure(0, weight=0, minsize=276)
        root.grid_columnconfigure(1, weight=1, minsize=480)
        root.grid_columnconfigure(2, weight=0, minsize=392)

        self._build_header()
        self._build_sidebar()
        self._build_results()
        self._build_detail()
        self._build_statusbar()

    def _build_header(self) -> None:
        header = tk.Frame(self.root, bg=COLORS["header"], height=62)
        header.grid(row=0, column=0, columnspan=3, sticky="ew")
        header.grid_propagate(False)
        header.grid_columnconfigure(1, weight=1)

        title_box = tk.Frame(header, bg=COLORS["header"])
        title_box.grid(row=0, column=0, sticky="w", padx=(20, 12), pady=10)
        tk.Label(
            title_box,
            text=tr("Muv-Luv 语音地图"),
            bg=COLORS["header"],
            fg="#FFFFFF",
            font=self.fonts["title"],
        ).pack(side="left")
        self.header_meta_var = tk.StringVar(value="")
        tk.Label(
            title_box,
            textvariable=self.header_meta_var,
            bg=COLORS["header"],
            fg=COLORS["header_muted"],
            font=self.fonts["small"],
        ).pack(side="left", padx=(14, 0), pady=(5, 0))

        action_box = tk.Frame(header, bg=COLORS["header"])
        action_box.grid(row=0, column=2, sticky="e", padx=(8, 16), pady=12)
        self.open_export_button = ttk.Button(
            action_box,
            text=tr("导出目录"),
            style="Header.TButton",
            command=self._open_export_root,
        )
        self.open_export_button.pack(side="left", padx=(0, 8))
        self.rebuild_button = ttk.Button(
            action_box,
            text=tr("↻ 重建索引"),
            style="Header.TButton",
            command=lambda: self._start_rebuild(confirm=True),
        )
        self.rebuild_button.pack(side="left")

    def _build_sidebar(self) -> None:
        outer = tk.Frame(self.root, bg=COLORS["sidebar"], width=276)
        outer.grid(row=1, column=0, sticky="nsew")
        outer.grid_propagate(False)
        border = tk.Frame(self.root, bg=COLORS["border"], width=1)
        border.place(in_=outer, relx=1.0, y=0, relheight=1.0, width=1)

        content = tk.Frame(outer, bg=COLORS["sidebar"], padx=16, pady=16)
        content.pack(fill="both", expand=True)

        tk.Label(
            content,
            text=tr("作品"),
            bg=COLORS["sidebar"],
            fg=COLORS["muted"],
            font=self.fonts["small_bold"],
            anchor="w",
        ).pack(fill="x")
        self.game_vars: dict[str, tk.BooleanVar] = {}
        game_titles = {
            game_id: profile.title for game_id, profile in core.PROFILES.items()
        }
        for game_id, title in game_titles.items():
            variable = tk.BooleanVar(value=True)
            self.game_vars[game_id] = variable
            ttk.Checkbutton(
                content,
                text=title,
                variable=variable,
                style="SidebarGame.TCheckbutton",
                command=self._on_games_changed,
            ).pack(fill="x")

        self._sidebar_gap(content, 14)
        tk.Label(
            content,
            text=tr("类别"),
            bg=COLORS["sidebar"],
            fg=COLORS["muted"],
            font=self.fonts["small_bold"],
            anchor="w",
        ).pack(fill="x", pady=(0, 5))
        self.category_var = tk.StringVar()
        self.category_combo = ttk.Combobox(
            content,
            textvariable=self.category_var,
            state="readonly",
            style="Atlas.TCombobox",
            width=26,
        )
        self.category_combo.pack(fill="x")

        self._sidebar_gap(content, 14)
        tk.Label(
            content,
            text=tr("角色"),
            bg=COLORS["sidebar"],
            fg=COLORS["muted"],
            font=self.fonts["small_bold"],
            anchor="w",
        ).pack(fill="x", pady=(0, 5))
        self.character_var = tk.StringVar()
        self.character_combo = ttk.Combobox(
            content,
            textvariable=self.character_var,
            state="readonly",
            style="Atlas.TCombobox",
            width=26,
        )
        self.character_combo.pack(fill="x")

        self.safe_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            content,
            text=tr("仅安全单人"),
            variable=self.safe_var,
            style="Sidebar.TCheckbutton",
            command=self._on_filter_changed,
        ).pack(fill="x", pady=(8, 0))

        self._sidebar_gap(content, 14)
        tk.Label(
            content,
            text=tr("搜索"),
            bg=COLORS["sidebar"],
            fg=COLORS["muted"],
            font=self.fonts["small_bold"],
            anchor="w",
        ).pack(fill="x", pady=(0, 5))
        search_row = tk.Frame(content, bg=COLORS["sidebar"])
        search_row.pack(fill="x")
        self.search_var = tk.StringVar()
        self.search_entry = ttk.Entry(
            search_row,
            textvariable=self.search_var,
            style="Atlas.TEntry",
        )
        self.search_entry.pack(side="left", fill="x", expand=True)
        self.search_clear_button = ttk.Button(
            search_row,
            text="×",
            width=3,
            style="Small.TButton",
            command=self._clear_search,
        )
        self.search_clear_button.pack(side="left", padx=(5, 0))

        self._sidebar_gap(content, 14)
        tk.Label(
            content,
            text=tr("排序"),
            bg=COLORS["sidebar"],
            fg=COLORS["muted"],
            font=self.fonts["small_bold"],
            anchor="w",
        ).pack(fill="x", pady=(0, 5))
        self.sort_var = tk.StringVar(value=tr("剧情顺序"))
        self.sort_combo = ttk.Combobox(
            content,
            textvariable=self.sort_var,
            values=[tr(option) for option in SORT_OPTIONS],
            state="readonly",
            style="Atlas.TCombobox",
            width=26,
        )
        self.sort_combo.pack(fill="x")

        reset_button = ttk.Button(
            content,
            text=tr("清空筛选"),
            style="Secondary.TButton",
            command=self._reset_filters,
        )
        reset_button.pack(fill="x", side="bottom")

        self.sidebar_total_var = tk.StringVar(value="")
        tk.Label(
            content,
            textvariable=self.sidebar_total_var,
            bg=COLORS["sidebar"],
            fg=COLORS["muted"],
            font=self.fonts["small"],
            anchor="w",
            justify="left",
        ).pack(fill="x", side="bottom", pady=(0, 12))

    def _build_results(self) -> None:
        container = tk.Frame(self.root, bg=COLORS["bg"], padx=14, pady=12)
        container.grid(row=1, column=1, sticky="nsew")
        container.grid_rowconfigure(2, weight=1)
        container.grid_columnconfigure(0, weight=1)

        toolbar = tk.Frame(container, bg=COLORS["bg"])
        toolbar.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        toolbar.grid_columnconfigure(0, weight=1)
        self.result_summary_var = tk.StringVar(value="")
        tk.Label(
            toolbar,
            textvariable=self.result_summary_var,
            bg=COLORS["bg"],
            fg=COLORS["text"],
            font=self.fonts["section"],
            anchor="w",
        ).grid(row=0, column=0, sticky="w")

        page_controls = tk.Frame(toolbar, bg=COLORS["bg"])
        page_controls.grid(row=0, column=1, sticky="e")
        self.prev_button = ttk.Button(
            page_controls,
            text=tr("上一页"),
            style="Small.TButton",
            command=self._previous_page,
        )
        self.prev_button.pack(side="left")
        self.page_var = tk.StringVar(value="1 / 1")
        tk.Label(
            page_controls,
            textvariable=self.page_var,
            bg=COLORS["bg"],
            fg=COLORS["muted"],
            font=self.fonts["small_bold"],
            width=10,
        ).pack(side="left", padx=5)
        self.next_button = ttk.Button(
            page_controls,
            text=tr("下一页"),
            style="Small.TButton",
            command=self._next_page,
        )
        self.next_button.pack(side="left")

        self.column_hint_var = tk.StringVar(value="")
        tk.Label(
            container,
            textvariable=self.column_hint_var,
            bg=COLORS["bg"],
            fg=COLORS["muted"],
            font=self.fonts["small"],
            anchor="w",
        ).grid(row=1, column=0, sticky="ew", pady=(0, 6))

        table_frame = tk.Frame(
            container,
            bg=COLORS["surface"],
            highlightthickness=1,
            highlightbackground=COLORS["border"],
        )
        table_frame.grid(row=2, column=0, sticky="nsew")
        table_frame.grid_rowconfigure(0, weight=1)
        table_frame.grid_columnconfigure(0, weight=1)

        columns = ("game", "category", "speaker", "duration", "place", "text", "wav")
        self.tree = ttk.Treeview(
            table_frame,
            columns=columns,
            show="headings",
            style="Atlas.Treeview",
            selectmode="browse",
        )
        headings = {
            "game": tr("作品"),
            "category": tr("类别"),
            "speaker": tr("角色"),
            "duration": tr("时长"),
            "place": tr("脚本位置"),
            "text": tr("台词 / 场景"),
            "wav": "WAV",
        }
        widths = {
            "game": 58,
            "category": 112,
            "speaker": 116,
            "duration": 72,
            "place": 142,
            "text": 430,
            "wav": 176,
        }
        for column in columns:
            self.tree.heading(column, text=headings[column], anchor="w")
            self.tree.column(
                column,
                width=widths[column],
                minwidth=50,
                anchor="w",
                stretch=column == "text",
            )
        self.tree.grid(row=0, column=0, sticky="nsew")
        vertical = ttk.Scrollbar(
            table_frame,
            orient="vertical",
            command=self.tree.yview,
            style="Atlas.Vertical.TScrollbar",
        )
        horizontal = ttk.Scrollbar(
            table_frame,
            orient="horizontal",
            command=self.tree.xview,
            style="Atlas.Horizontal.TScrollbar",
        )
        self.tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")

        self.empty_label = tk.Label(
            table_frame,
            text=tr("没有匹配项"),
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=self.fonts["section"],
        )
        self.empty_label.grid(row=0, column=0)
        self.empty_label.grid_remove()

        self.tree.tag_configure("even", background=COLORS["row_alt"])
        self.tree.tag_configure("group", foreground=COLORS["warning"])
        self.tree.tag_configure("untagged", foreground=COLORS["muted"])
        self.tree.tag_configure("missing", foreground=COLORS["danger"])

    def _build_detail(self) -> None:
        border = tk.Frame(self.root, bg=COLORS["border"], width=1)
        border.grid(row=1, column=1, sticky="nse", padx=(0, 0))

        outer = tk.Frame(self.root, bg=COLORS["surface"], width=392)
        outer.grid(row=1, column=2, sticky="nsew")
        outer.grid_propagate(False)
        outer.grid_columnconfigure(0, weight=1)
        outer.grid_rowconfigure(2, weight=1)
        content = tk.Frame(outer, bg=COLORS["surface"], padx=16, pady=14)
        content.grid(row=0, column=0, rowspan=4, sticky="nsew")
        content.grid_columnconfigure(0, weight=1)
        content.grid_rowconfigure(2, weight=1)

        heading = tk.Frame(content, bg=COLORS["surface"])
        heading.grid(row=0, column=0, sticky="ew")
        heading.grid_columnconfigure(0, weight=1)
        self.detail_name_var = tk.StringVar(value=tr("未选择记录"))
        tk.Label(
            heading,
            textvariable=self.detail_name_var,
            bg=COLORS["surface"],
            fg=COLORS["text"],
            font=self.fonts["filename"],
            anchor="w",
        ).grid(row=0, column=0, sticky="w")
        self.detail_badge = tk.Label(
            heading,
            text="",
            bg=COLORS["accent_soft"],
            fg=COLORS["accent_dark"],
            font=self.fonts["small_bold"],
            padx=8,
            pady=2,
        )
        self.detail_badge.grid(row=0, column=1, sticky="e")

        self.detail_path_var = tk.StringVar(value="")
        tk.Label(
            content,
            textvariable=self.detail_path_var,
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=self.fonts["small"],
            anchor="w",
            justify="left",
            wraplength=352,
        ).grid(row=1, column=0, sticky="ew", pady=(3, 10))

        controls = tk.Frame(content, bg=COLORS["surface"])
        controls.grid(row=2, column=0, sticky="new")
        controls.grid_columnconfigure(0, weight=1)

        play_row = tk.Frame(controls, bg=COLORS["surface"])
        play_row.grid(row=0, column=0, sticky="ew")
        self.play_button = ttk.Button(
            play_row,
            text=tr("▶ 试听"),
            style="Primary.TButton",
            command=self._play_selected,
        )
        self.play_button.pack(side="left")
        self.stop_button = ttk.Button(
            play_row,
            text=tr("■ 停止"),
            style="Secondary.TButton",
            command=self._stop_playback,
        )
        self.stop_button.pack(side="left", padx=(7, 0))
        self.folder_button = ttk.Button(
            play_row,
            text=tr("打开目录"),
            style="Secondary.TButton",
            command=self._open_selected_folder,
        )
        self.folder_button.pack(side="left", padx=(7, 0))

        meta = tk.Frame(controls, bg=COLORS["surface"])
        meta.grid(row=1, column=0, sticky="ew", pady=(12, 10))
        meta.grid_columnconfigure(1, weight=1)
        meta.grid_columnconfigure(3, weight=1)
        self.detail_meta_vars: dict[str, tk.StringVar] = {}
        fields = (
            ("作品", "game", 0, 0, 1),
            ("类别", "category", 0, 2, 1),
            ("原始标签", "speaker", 1, 0, 1),
            ("归一角色", "canonical", 1, 2, 1),
            ("归因", "attribution", 2, 0, 1),
            ("声轨", "tracks", 2, 2, 1),
            ("时长", "duration", 3, 0, 1),
            ("声道", "channels", 3, 2, 1),
            ("引用", "usage", 4, 0, 1),
            ("位置", "place", 5, 0, 3),
        )
        for label_text, key, row, column, span in fields:
            tk.Label(
                meta,
                text=tr(label_text),
                bg=COLORS["surface"],
                fg=COLORS["muted"],
                font=self.fonts["small"],
                anchor="nw",
            ).grid(row=row, column=column, sticky="nw", padx=(0, 6), pady=3)
            variable = tk.StringVar(value="-")
            self.detail_meta_vars[key] = variable
            tk.Label(
                meta,
                textvariable=variable,
                bg=COLORS["surface"],
                fg=COLORS["text"],
                font=self.fonts["small_bold"],
                anchor="nw",
                justify="left",
                wraplength=310 if span > 1 else 120,
            ).grid(
                row=row,
                column=column + 1,
                columnspan=span,
                sticky="nw",
                padx=(0, 12),
                pady=3,
            )

        notebook = ttk.Notebook(controls, style="Atlas.TNotebook")
        notebook.grid(row=2, column=0, sticky="nsew")
        controls.grid_rowconfigure(2, weight=1)

        self.detail_text = self._make_text_tab(notebook, tr("台词"))
        self.detail_refs = self._make_text_tab(notebook, tr("引用"))
        self.detail_structure = self._make_text_tab(notebook, tr("结构"))

        self.export_button = ttk.Button(
            content,
            text=tr("导出当前筛选"),
            style="Primary.TButton",
            command=self._open_export_dialog,
        )
        self.export_button.grid(row=3, column=0, sticky="ew", pady=(12, 0))
        self.controls_frame = controls

    def _make_text_tab(self, notebook: ttk.Notebook, title: str) -> tk.Text:
        frame = tk.Frame(notebook, bg=COLORS["surface"])
        frame.grid_rowconfigure(0, weight=1)
        frame.grid_columnconfigure(0, weight=1)
        text = tk.Text(
            frame,
            bg=COLORS["surface"],
            fg=COLORS["text"],
            relief="flat",
            borderwidth=0,
            highlightthickness=0,
            wrap="word",
            font=self.fonts["body"],
            padx=2,
            pady=8,
            state="disabled",
            cursor="arrow",
        )
        scrollbar = ttk.Scrollbar(
            frame,
            orient="vertical",
            command=text.yview,
            style="Atlas.Vertical.TScrollbar",
        )
        text.configure(yscrollcommand=scrollbar.set)
        text.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")
        text.tag_configure("heading", foreground=COLORS["accent_dark"], font=self.fonts["small_bold"])
        text.tag_configure("muted", foreground=COLORS["muted"], font=self.fonts["small"])
        text.tag_configure("body", spacing1=2, spacing3=6)
        text.tag_configure("danger", foreground=COLORS["danger"])
        text.tag_configure("mono", font=self.fonts["mono"])
        notebook.add(frame, text=title)
        return text

    def _build_statusbar(self) -> None:
        bar = tk.Frame(
            self.root,
            bg=COLORS["surface"],
            height=28,
            highlightthickness=1,
            highlightbackground=COLORS["border"],
        )
        bar.grid(row=2, column=0, columnspan=3, sticky="ew")
        bar.grid_propagate(False)
        bar.grid_columnconfigure(0, weight=1)
        self.status_var = tk.StringVar(value=tr("就绪"))
        tk.Label(
            bar,
            textvariable=self.status_var,
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=self.fonts["small"],
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=12)
        self.progress = ttk.Progressbar(
            bar,
            mode="indeterminate",
            length=130,
            style="Atlas.Horizontal.TProgressbar",
        )
        self.progress.grid(row=0, column=1, sticky="e", padx=12, pady=7)
        self.progress.grid_remove()

    def _sidebar_gap(self, parent: tk.Misc, height: int) -> None:
        tk.Frame(parent, bg=COLORS["sidebar"], height=height).pack(fill="x")

    def _bind_events(self) -> None:
        self.category_combo.bind("<<ComboboxSelected>>", self._on_filter_changed)
        self.character_combo.bind("<<ComboboxSelected>>", self._on_filter_changed)
        self.sort_combo.bind("<<ComboboxSelected>>", self._on_filter_changed)
        self.search_var.trace_add("write", self._on_search_changed)
        self.tree.bind("<<TreeviewSelect>>", self._on_tree_select)
        self.tree.bind("<Double-1>", lambda _event: self._play_selected())
        self.tree.bind("<Return>", lambda _event: self._play_selected())
        self.root.bind("<Escape>", lambda _event: self._stop_playback())

    def _load_meta_and_filters(self) -> None:
        try:
            self.meta = core.get_meta()
        except Exception:
            self.meta = {}
        self._refresh_header_meta()
        self._refresh_filter_options()

    def _refresh_header_meta(self) -> None:
        stats = self.meta.get("build_stats", {}) if self.meta else {}
        games = stats.get("games", {})
        total_voice_clips = sum(
            int(data.get("voice_clips") or 0) for data in games.values()
        )
        built_at = str(self.meta.get("built_at") or "")[:16].replace("T", " ")
        if games:
            summary = trf(
                "{count} 部作品 · {clips:,} 条语音",
                count=len(games),
                clips=total_voice_clips,
            )
            suffix = (
                trf(" · 构建 {built_at}", built_at=built_at)
                if built_at
                else ""
            )
            self.header_meta_var.set(summary + suffix)
        else:
            self.header_meta_var.set("")

    def _selected_games(self) -> list[str]:
        return [game_id for game_id, variable in self.game_vars.items() if variable.get()]

    def _refresh_filter_options(self) -> None:
        if not self.db_ready:
            return
        try:
            self.filter_data = core.get_filters(games=self._selected_games())
        except Exception as error:
            self._report_error(error)
            return

        current_category = self._category_display_to_id.get(self.category_var.get(), "all")
        counts = {
            entry["category"]: entry["count"]
            for entry in self.filter_data.get("categories", [])
        }
        total_items = int(self.filter_data.get("total_items", 0))
        self._category_display_to_id.clear()
        self._category_id_to_display.clear()
        category_values: list[str] = []
        for category_id in UI_CATEGORY_ORDER:
            count = total_items if category_id == "all" else counts.get(category_id, 0)
            display = f"{tr(CATEGORY_LABELS[category_id])}  ({count:,})"
            category_values.append(display)
            self._category_display_to_id[display] = category_id
            self._category_id_to_display[category_id] = display
        self.category_combo.configure(values=category_values)
        self.category_var.set(self._category_id_to_display.get(current_category, category_values[0]))

        current_character = self._character_display_to_name.get(
            self.character_var.get(), None
        )
        self._character_display_to_name.clear()
        self._character_name_to_display.clear()
        all_display = tr("全部角色")
        character_values = [all_display]
        self._character_display_to_name[all_display] = None
        for entry in self.filter_data.get("characters", []):
            name = entry["canonical_name"]
            safe_count = int(entry.get("safe_count") or 0)
            total_count = int(entry.get("total_count") or 0)
            if safe_count:
                display = trf(
                    "{name}  · {safe:,} 条单人",
                    name=name,
                    safe=safe_count,
                )
            else:
                display = trf(
                    "{name}  · {total:,} 条",
                    name=name,
                    total=total_count,
                )
            character_values.append(display)
            self._character_display_to_name[display] = name
            self._character_name_to_display[name] = display
        self.character_combo.configure(values=character_values)
        if current_character and current_character in self._character_name_to_display:
            self.character_var.set(self._character_name_to_display[current_character])
        else:
            self.character_var.set(all_display)
        self.sidebar_total_var.set(
            trf(
                "当前范围共 {total:,} 条索引记录\n角色 {count:,} 个",
                total=total_items,
                count=max(0, len(character_values) - 1),
            )
        )

    def _current_filters(self) -> dict:
        category_id = self._category_display_to_id.get(self.category_var.get(), "all")
        speaker = self._character_display_to_name.get(self.character_var.get())
        filters: dict = {
            "games": self._selected_games(),
            "safe_only": bool(self.safe_var.get()),
            "q": self.search_var.get().strip(),
        }
        if category_id and category_id != "all":
            filters["categories"] = [category_id]
        if speaker:
            filters["speakers"] = [speaker]
        return filters

    def _current_sort_key(self) -> str:
        label = self.sort_var.get()
        for option, sort_key in SORT_OPTIONS.items():
            if tr(option) == label:
                return sort_key
        return "default"

    def _on_games_changed(self) -> None:
        if not self._selected_games():
            for variable in self.game_vars.values():
                variable.set(True)
        self._refresh_filter_options()
        self.refresh_page(reset=True)

    def _on_filter_changed(self, _event: object | None = None) -> None:
        self.refresh_page(reset=True)

    def _on_search_changed(self, *_args: object) -> None:
        if self.search_job is not None:
            self.root.after_cancel(self.search_job)
        self.search_job = self.root.after(320, self._apply_search)

    def _apply_search(self) -> None:
        self.search_job = None
        self.refresh_page(reset=True)

    def _clear_search(self) -> None:
        if self.search_var.get():
            self.search_var.set("")
        self.search_entry.focus_set()

    def _reset_filters(self) -> None:
        for variable in self.game_vars.values():
            variable.set(True)
        self.safe_var.set(False)
        self.search_var.set("")
        self.sort_var.set(tr("剧情顺序"))
        self._refresh_filter_options()
        self.category_var.set(self._category_id_to_display.get("all", ""))
        self.character_var.set(tr("全部角色"))
        self.refresh_page(reset=True)

    def refresh_page(self, *, reset: bool = False) -> None:
        if not self.db_ready:
            return
        if reset:
            self.offset = 0
        sort_key = self._current_sort_key()
        filters = self._current_filters()
        try:
            result = core.query_catalog(
                filters=filters,
                sort=sort_key,
                limit=self.page_size,
                offset=self.offset,
            )
        except Exception as error:
            self._report_error(error)
            return
        total = int(result["total"])
        if total and self.offset >= total:
            self.offset = max(0, ((total - 1) // self.page_size) * self.page_size)
            result = core.query_catalog(
                filters=filters,
                sort=sort_key,
                limit=self.page_size,
                offset=self.offset,
            )
            total = int(result["total"])
        self.total = total
        self.items_by_id = {
            str(item["item_id"]): item for item in result.get("items", [])
        }
        selected_id = self._selected_item_id()
        self.tree.delete(*self.tree.get_children())
        for index, item in enumerate(result.get("items", [])):
            item_id = str(item["item_id"])
            category = item["category"]
            tags = []
            if index % 2:
                tags.append("even")
            if category == "voice_group":
                tags.append("group")
            elif category in {"voice_untagged", "voice_placeholder"}:
                tags.append("untagged")
            elif category == "missing" or not item.get("exists", False):
                tags.append("missing")
            preview = item.get("text_primary") or _display_context_label(
                item.get("context_label") or ""
            )
            if not item.get("text_primary") and " · " in preview:
                preview = preview.split(" · ", 1)[1]
            text = preview.replace("\n", " / ")
            if len(text) > 96:
                text = text[:95] + "…"
            self.tree.insert(
                "",
                "end",
                iid=item_id,
                values=(
                    str(item.get("game_id") or "").upper(),
                    tr(CATEGORY_TABLE_LABELS.get(category, category)),
                    item.get("canonical_speaker") or "-",
                    _format_duration(item.get("duration_ms")),
                    f"{item.get('script_volume') or '-'} @ {int(item.get('script_offset') or 0):#x}"
                    if item.get("script_offset") is not None
                    else "-",
                    text,
                    item.get("wav_name") or "-",
                ),
                tags=tuple(tags),
            )
        pages = max(1, (total + self.page_size - 1) // self.page_size)
        page = self.offset // self.page_size + 1
        self.result_summary_var.set(trf("共 {total:,} 条", total=total))
        self.page_var.set(f"{page} / {pages}")
        self.column_hint_var.set(
            trf(
                "{page} / {pages} 页 · 每页 {size} 条 · 双击试听",
                page=page,
                pages=pages,
                size=self.page_size,
            )
        )
        self.prev_button.configure(state="normal" if self.offset > 0 else "disabled")
        self.next_button.configure(
            state="normal" if self.offset + self.page_size < total else "disabled"
        )
        self.export_button.configure(
            text=trf("导出当前筛选 ({total:,})", total=total),
            state="normal" if total and not self.busy else "disabled",
        )
        if total == 0:
            self.empty_label.grid()
            self._render_detail(None)
        else:
            self.empty_label.grid_remove()
            children = self.tree.get_children()
            target = selected_id if selected_id in self.items_by_id else children[0]
            self.tree.selection_set(target)
            self.tree.focus(target)
            self.tree.see(target)
            self._load_detail(target)
        self._set_status(
            trf(
                "显示 {shown:,} / {total:,} 条",
                shown=len(self.items_by_id),
                total=total,
            )
        )

    def _selected_item_id(self) -> str | None:
        selection = self.tree.selection()
        return selection[0] if selection else None

    def _on_tree_select(self, _event: object | None = None) -> None:
        item_id = self._selected_item_id()
        if item_id:
            self._load_detail(item_id)

    def _load_detail(self, item_id: str) -> None:
        try:
            detail = core.get_item_detail(item_id=int(item_id))
        except Exception as error:
            self._report_error(error)
            return
        self._render_detail(detail)

    def _render_detail(self, detail: dict | None) -> None:
        self.current_detail = detail
        if detail is None:
            self.detail_name_var.set(tr("未选择记录"))
            self.detail_badge.configure(text="")
            self.detail_path_var.set("")
            for variable in self.detail_meta_vars.values():
                variable.set("-")
            self._set_text(self.detail_text, tr("没有可显示的记录"))
            self._set_text(self.detail_refs, "")
            self._set_text(self.detail_structure, "")
            self.play_button.configure(state="disabled")
            self.stop_button.configure(state="disabled")
            self.folder_button.configure(state="disabled")
            return

        category = detail["category"]
        exists = bool(detail.get("exists"))
        is_placeholder = category == "voice_placeholder"
        self.detail_name_var.set(
            detail.get("wav_name")
            or (tr("无音频占位") if is_placeholder else "-")
        )
        badge_text = tr(CATEGORY_TABLE_LABELS.get(category, category))
        if not exists and not is_placeholder:
            badge_text += tr(" · 缺失")
        self.detail_badge.configure(
            text=badge_text,
            bg=COLORS["accent_soft"] if exists else "#F8E0E0",
            fg=COLORS["accent_dark"] if exists else COLORS["danger"],
        )
        path_text = detail.get("wav_path") or ""
        if is_placeholder:
            path_text = tr("无音频：2 字节 CRio 占位资源")
        elif not exists:
            path_text += tr("  [文件缺失]")
        self.detail_path_var.set(path_text)
        game_title = core.PROFILES.get(detail.get("game_id", ""), None)
        canonical = detail.get("canonical_speakers") or []
        tracks = detail.get("track_ids") or []
        asset = detail.get("asset") or {}
        total_usage = int(asset.get("total_usage_count") or 0)
        self.detail_meta_vars["game"].set(game_title.title if game_title else detail.get("game_id", "-"))
        self.detail_meta_vars["category"].set(tr(CATEGORY_LABELS.get(category, category)))
        self.detail_meta_vars["speaker"].set(detail.get("speaker_label") or "-")
        self.detail_meta_vars["canonical"].set(" / ".join(canonical) or "-")
        self.detail_meta_vars["attribution"].set(
            tr(
                ATTRIBUTION_LABELS.get(
                    detail.get("attribution", ""),
                    detail.get("attribution") or "-",
                )
            )
        )
        self.detail_meta_vars["tracks"].set(", ".join(str(item) for item in tracks) or "-")
        duration = detail.get("duration_ms")
        sample_rate = detail.get("sample_rate")
        if duration is not None:
            duration_text = f"{duration / 1000:.2f}s" + (
                f" · {sample_rate} Hz" if sample_rate else ""
            )
        else:
            duration_text = "-"
        self.detail_meta_vars["duration"].set(duration_text)
        channels = detail.get("channels")
        self.detail_meta_vars["channels"].set(
            tr("单声道")
            if channels == 1
            else tr("立体声")
            if channels == 2
            else str(channels or "-")
        )
        self.detail_meta_vars["place"].set(
            _display_context_label(detail.get("context_label") or "") or "-"
        )
        usage_text = trf("{count} 次", count=total_usage)
        if detail.get("other_usage_count"):
            usage_text += trf(
                " · 其他 {count}",
                count=detail.get("other_usage_count", 0),
            )
        self.detail_meta_vars["usage"].set(
            usage_text
        )

        self.play_button.configure(state="normal" if exists else "disabled")
        self.stop_button.configure(state="normal")
        self.folder_button.configure(
            state="normal"
            if not is_placeholder
            and detail.get("wav_path")
            and (core.ROOT / detail["wav_path"]).exists()
            else "disabled"
        )
        self._render_detail_text(detail)
        self._render_detail_refs(detail)
        self._render_detail_structure(detail)

    def _render_detail_text(self, detail: dict) -> None:
        text_widget = self.detail_text
        text_widget.configure(state="normal")
        text_widget.delete("1.0", "end")
        sections = (
            (tr("日本語"), detail.get("text_ja") or ""),
            ("English", detail.get("text_en") or ""),
            (tr("中文"), detail.get("text_zh") or ""),
        )
        wrote = False
        for heading, value in sections:
            if not value:
                continue
            wrote = True
            text_widget.insert("end", heading + "\n", "heading")
            text_widget.insert("end", value + "\n", "body")
        if not wrote:
            if detail.get("source_note"):
                text_widget.insert("end", tr("备注") + "\n", "heading")
                text_widget.insert(
                    "end",
                    tr(
                        "脚本未给此语音提供独立台词；原文中没有可映射的文本字段，"
                        "不是解析遗漏。"
                    )
                    + "\n",
                    "body",
                )
            else:
                text_widget.insert(
                    "end",
                    _display_context_label(detail.get("context_label") or "")
                    or tr("无台词文本"),
                    "muted",
                )
        text_widget.configure(state="disabled")

    def _render_detail_refs(self, detail: dict) -> None:
        widget = self.detail_refs
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("end", tr("脚本位置") + "\n", "heading")
        widget.insert(
            "end",
            (_display_context_label(detail.get("context_label") or "") or "-") + "\n",
            "body",
        )
        widget.insert("end", tr("音频资产") + "\n", "heading")
        asset = detail.get("asset") or {}
        lines = [
            f"WAV: {detail.get('wav_name') or '-'}",
            f"{tr('路径:')} {detail.get('wav_path') or '-'}",
            f"{tr('状态:')} {tr('存在') if detail.get('exists') else tr('缺失')}",
            f"Asset ID: {detail.get('asset_id') if detail.get('asset_id') is not None else '-'}",
        ]
        if asset:
            lines.append(
                trf(
                    "引用: 语音 {voice} · BGM {bgm} · 音效 {sfx} · 其他 {other}",
                    voice=asset.get("voice_usage_count", 0),
                    bgm=asset.get("bgm_usage_count", 0),
                    sfx=asset.get("sfx_usage_count", 0),
                    other=asset.get("other_usage_count", 0),
                )
            )
        widget.insert("end", "\n".join(lines) + "\n", "body")
        usages = detail.get("other_usages") or []
        if usages:
            widget.insert("end", tr("同音频其他引用") + "\n", "heading")
            for usage in usages:
                text = (
                    usage.get("text_primary")
                    or _display_context_label(usage.get("context_label") or "")
                ).replace("\n", " / ")
                if len(text) > 110:
                    text = text[:109] + "…"
                widget.insert(
                    "end",
                    f"{tr(CATEGORY_TABLE_LABELS.get(usage.get('category'), usage.get('category')))}"
                    f" · {usage.get('script_volume') or '-'} @ "
                    f"{int(usage.get('script_offset') or 0):#x}\n{text}\n\n",
                    "body",
                )
        else:
            widget.insert("end", tr("没有其他引用") + "\n", "muted")
        widget.configure(state="disabled")

    def _render_detail_structure(self, detail: dict) -> None:
        widget = self.detail_structure
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        lines = [
            ("item_id", detail.get("item_id")),
            ("dialogue_id", detail.get("dialogue_id")),
            ("clip_id", detail.get("clip_id")),
            ("asset_id", detail.get("asset_id")),
            ("script_id", detail.get("script_id")),
            ("command_order", detail.get("command_order")),
            ("clip_order", detail.get("clip_order")),
            ("speaker_label", detail.get("speaker_label")),
            ("canonical_speakers", detail.get("canonical_speakers")),
            ("attribution", detail.get("attribution")),
            ("track_ids", detail.get("track_ids")),
            ("safe_single", detail.get("safe_single")),
        ]
        for key, value in lines:
            widget.insert("end", f"{key}\n", "heading")
            widget.insert("end", f"{value if value is not None else '-'}\n\n", "mono")
        widget.configure(state="disabled")

    def _set_text(self, widget: tk.Text, value: str) -> None:
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        if value:
            widget.insert("end", value, "muted")
        widget.configure(state="disabled")

    def _previous_page(self) -> None:
        if self.offset > 0:
            self.offset = max(0, self.offset - self.page_size)
            self.refresh_page()

    def _next_page(self) -> None:
        if self.offset + self.page_size < self.total:
            self.offset += self.page_size
            self.refresh_page()

    def _play_selected(self) -> None:
        detail = self.current_detail
        if detail and detail.get("category") == "voice_placeholder":
            self._set_status(tr("该记录是无音频占位，不包含可播放语音"))
            return
        if not detail or not detail.get("exists"):
            self._set_status(tr("音频文件缺失"))
            return
        source = core.ROOT / detail["wav_path"]
        if not source.is_file():
            self._set_status(tr("音频文件不存在"))
            return
        try:
            if os.name == "nt":
                import winsound

                flags = winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT
                winsound.PlaySound(str(source), flags)
            else:
                self._set_status(tr("当前平台不支持内置试听"))
                return
            self._set_status(
                trf(
                    "试听：{wav} · {speaker}",
                    wav=detail.get("wav_name"),
                    speaker=detail.get("canonical_speaker")
                    or detail.get("category"),
                )
            )
        except Exception as error:
            self._set_status(trf("试听失败：{error}", error=error))

    def _stop_playback(self) -> None:
        if os.name == "nt":
            try:
                import winsound

                winsound.PlaySound(None, 0)
                self._set_status(tr("已停止试听"))
            except Exception:
                pass

    def _open_selected_folder(self) -> None:
        detail = self.current_detail
        if not detail:
            return
        path_text = detail.get("wav_path") or ""
        if not path_text:
            self._set_status(tr("该记录没有音频文件目录"))
            return
        path = core.ROOT / path_text
        if not path.exists():
            self._set_status(tr("文件目录不存在"))
            return
        self._open_path(path.parent)

    def _open_export_root(self) -> None:
        core.DEFAULT_EXPORT_DIR.mkdir(parents=True, exist_ok=True)
        self._open_path(core.DEFAULT_EXPORT_DIR)

    def _open_path(self, path: Path) -> None:
        if os.name == "nt":
            try:
                os.startfile(str(path))
            except Exception as error:
                self._set_status(trf("无法打开目录：{error}", error=error))
        else:
            self._set_status(str(path))

    def _open_export_dialog(self) -> None:
        if self.busy or not self.db_ready:
            return
        if not self.total:
            messagebox.showinfo(
                tr("导出"),
                tr("当前筛选没有可导出的记录。"),
                parent=self.root,
            )
            return
        dialog = ExportDialog(
            self.root,
            count=self.total,
            filters=self._current_filters(),
            fonts=self.fonts,
        )
        self.root.wait_window(dialog)
        if dialog.result:
            self._start_export(dialog.result)

    def _start_export(self, options: dict) -> None:
        filters = deepcopy(self._current_filters())
        self._set_busy(True, tr("正在导出当前筛选..."))

        def worker() -> None:
            try:
                manifest = core.export_items(filters=filters, options=options)
                self.messages.put(("export_done", manifest))
            except Exception as error:
                self.messages.put(("error", f"{type(error).__name__}: {error}\n{traceback.format_exc()}"))

        threading.Thread(target=worker, daemon=True).start()

    def _start_rebuild(self, *, confirm: bool) -> None:
        if self.busy:
            return
        if confirm and not messagebox.askyesno(
            tr("重建索引"),
            tr("缺少扫描缓存或 WAV 时会先进行本地扫描与解码，然后重新生成数据库。已有导出不会被修改。"),
            parent=self.root,
        ):
            return
        self._set_busy(True, tr("正在准备音频并重建索引..."))

        def progress(message: str) -> None:
            self.messages.put(("progress", message))

        def worker() -> None:
            try:
                from . import prepare

                stats = prepare.prepare_all(progress=progress, build=True)
                self.messages.put(("rebuild_done", stats))
            except Exception as error:
                self.messages.put(("error", f"{type(error).__name__}: {error}\n{traceback.format_exc()}"))

        threading.Thread(target=worker, daemon=True).start()

    def _set_busy(self, busy: bool, message: str = "") -> None:
        self.busy = busy
        state = "disabled" if busy else "normal"
        self.rebuild_button.configure(state=state)
        self.open_export_button.configure(state=state)
        self.export_button.configure(state=state if self.total else "disabled")
        if busy:
            self.progress.grid()
            self.progress.start(12)
        else:
            self.progress.stop()
            self.progress.grid_remove()
        if message:
            self._set_status(message)

    def _drain_messages(self) -> None:
        try:
            while True:
                kind, payload = self.messages.get_nowait()
                if kind == "progress":
                    self._set_status(str(payload))
                elif kind == "export_done":
                    self._handle_export_done(payload)
                elif kind == "rebuild_done":
                    self._handle_rebuild_done(payload)
                elif kind == "error":
                    self._set_busy(False, tr("操作失败"))
                    messagebox.showerror(
                        tr("操作失败"),
                        str(payload),
                        parent=self.root,
                    )
        except queue.Empty:
            pass
        self.root.after(80, self._drain_messages)

    def _handle_export_done(self, manifest: dict) -> None:
        self._set_busy(False)
        exported_items = manifest.get("exported_items", 0)
        unique_wavs = manifest.get("unique_wav_files", 0)
        self._set_status(
            trf(
                "已导出 {items:,} 条 · {wavs:,} 个 WAV",
                items=exported_items,
                wavs=unique_wavs,
            )
        )
        out_dir = Path(manifest["directory"])
        if not out_dir.is_absolute():
            out_dir = core.ROOT / out_dir
        message = trf(
            "已导出 {items:,} 条映射记录，音频文件 {wavs:,} 个。\n\n{out}",
            items=exported_items,
            wavs=unique_wavs,
            out=out_dir,
        )
        if messagebox.askyesno(
            tr("导出完成"),
            message + "\n\n" + tr("打开导出目录？"),
            parent=self.root,
        ):
            self._open_path(out_dir)

    def _handle_rebuild_done(self, stats: dict) -> None:
        self.db_ready = core.DEFAULT_DB.is_file()
        self._set_busy(False)
        self._load_meta_and_filters()
        self.refresh_page(reset=True)
        audit = stats.get("audit", {})
        messagebox.showinfo(
            tr("准备完成"),
            trf(
                "本地准备与索引生成已完成。\n"
                "脚本错误 {errors} · 不变量失败 {invariants} · 未解析资源 {unresolved}",
                errors=audit.get("total_script_errors", 0),
                invariants=audit.get("total_invariant_failures", 0),
                unresolved=audit.get("total_unresolved_command_assets", 0),
            ),
            parent=self.root,
        )

    def _report_error(self, error: Exception) -> None:
        self._set_status(trf("错误：{error}", error=error))

    def _set_status(self, message: str) -> None:
        self.status_var.set(message)

    def _on_close(self) -> None:
        self._stop_playback()
        self.root.destroy()


def main(argv: Sequence[str] | None = None) -> int:
    try:
        parser = argparse.ArgumentParser(description="Muv-Luv Voice Atlas GUI")
        parser.add_argument(
            "--lang",
            choices=("zh", "en"),
            help="UI language (default: environment MUV_VOICE_LANG or system locale)",
        )
        args = parser.parse_args(list(argv) if argv is not None else None)
        set_language(args.lang or _detect_language())
        _enable_dpi_awareness()
        root = tk.Tk()
        VoiceAtlasApp(root)
        root.mainloop()
        return 0
    except Exception:
        core.DATA_DIR.mkdir(parents=True, exist_ok=True)
        (core.DATA_DIR / "gui_error.log").write_text(
            traceback.format_exc(), encoding="utf-8"
        )
        raise


if __name__ == "__main__":
    raise SystemExit(main())
