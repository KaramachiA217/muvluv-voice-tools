from __future__ import annotations

import csv
import hashlib
import json
import mmap
import os
import re
import shutil
import sqlite3
import struct
import sys
import types
from bisect import bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence


ROOT = Path(__file__).resolve().parents[1]
PACKAGE_DIR = Path(__file__).resolve().parent
DATA_DIR = PACKAGE_DIR / "data"
DEFAULT_DB = DATA_DIR / "voice_atlas.sqlite"
DEFAULT_EXPORT_DIR = ROOT / "local" / "exports"
AGE_REVERSE = ROOT / "tools" / "AgeReVerse_rUGP"

if str(AGE_REVERSE) not in sys.path:
    sys.path.insert(0, str(AGE_REVERSE))
if "rUGP" not in sys.modules:
    _rUGP = types.ModuleType("rUGP")
    _rUGP.__path__ = [str(AGE_REVERSE)]
    sys.modules["rUGP"] = _rUGP

from rUGP.formats.rio.crsa import (  # noqa: E402
    CRSA_HEADER_SIZE,
    CRSA_PREFIX,
    crsa_encrypted_storage_size,
    decode_crsa_encrypted,
    decode_encrypted_header,
    read_crsa_record,
)
from rUGP.formats.rio.crsa_vm_stream import parse_crsa_vm_stream  # noqa: E402
from rUGP.formats.rio.crypto import (  # noqa: E402
    decode_extent_offset,
    decode_extent_size,
)
from rUGP.formats.rio.ruo import read_footer  # noqa: E402

from . import fpd as fpd_format  # noqa: E402


BUILDER_VERSION = "voice-atlas-3"
DB_SCHEMA_VERSION = 2
VOICE_NO_TEXT_NOTE = "脚本未提供独立台词"
U32_MASK = 0xFFFFFFFF
KEY_BASE_A = 0xA2FB6AD1
KEY_BASE_B = 0x22FACF27
UNIT_SIZE = 2
TAG_RE = re.compile(r"【([^【】\n]{1,50})】")
CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


@dataclass(frozen=True)
class GameProfile:
    game_id: str
    title: str
    short_title: str
    schema_name: str
    volume_paths: tuple[str, ...]
    volume_labels: tuple[str, ...]
    scan_prefix: str
    offset_map_path: str
    offset_map_mode: str
    wav_dir: str
    wav_prefix: str
    languages: tuple[str, ...]
    overlay_path: str
    characters_json: str = ""
    scan_json: str = "tools/cache/crsa_scan.json"
    overlay_unit_size: int = UNIT_SIZE
    offset_shift: int = 1
    mask_shifted_offset: bool = True
    language_mode: str = "positional"
    allow_crio_placeholders: bool = False
    format_kind: str = "crsa"
    game_dir_path: str = ""
    executable_path: str = ""
    codec_dll_path: str = ""
    fcd_values_rva: int = 0
    fcd_salt_rva: int = 0
    fpd_active_story_only: bool = False

    @property
    def volumes(self) -> tuple[Path, ...]:
        return tuple(ROOT / item for item in self.volume_paths)

    @property
    def wav_root(self) -> Path:
        return ROOT / self.wav_dir

    @property
    def overlay_file(self) -> Path | None:
        return ROOT / self.overlay_path if self.overlay_path else None

    @property
    def executable_file(self) -> Path | None:
        return ROOT / self.executable_path if self.executable_path else None

    @property
    def codec_dll_file(self) -> Path | None:
        return ROOT / self.codec_dll_path if self.codec_dll_path else None


PROFILES: dict[str, GameProfile] = {
    "ml": GameProfile(
        game_id="ml",
        title="Muv-Luv",
        short_title="ML",
        schema_name="ml",
        volume_paths=(
            "local/games/muvluv/muvluv16.rio",
            "local/games/muvluv/muvluv16.rio.002",
        ),
        volume_labels=("ML-vol1", "ML-vol2"),
        scan_prefix="ML-",
        offset_map_path="tools/cache/oor_offset_index.json",
        offset_map_mode="flat",
        wav_dir="local/extracted/wav/muvluv",
        wav_prefix="muvluv16_",
        languages=("ja", "en"),
        overlay_path="local/games/muvluv/muvluv16.rio.ruo1",
        characters_json="local/extracted/wav/characters.json",
    ),
    "mla": GameProfile(
        game_id="mla",
        title="Muv-Luv Alternative",
        short_title="MLA",
        schema_name="mla",
        volume_paths=(
            "local/games/muvluv-alternative/alternative16.rio",
            "local/games/muvluv-alternative/alternative16.rio.002",
            "local/games/muvluv-alternative/alternative16.rio.003",
        ),
        volume_labels=("MLA-vol1", "MLA-vol2", "MLA-vol3"),
        scan_prefix="MLA-",
        offset_map_path="tools/cache/oor_offset_index_mla_vols.json",
        offset_map_mode="per_volume",
        wav_dir="local/extracted/wav/mla",
        wav_prefix="alternative16_",
        languages=("ja", "en", "zh"),
        overlay_path="local/games/muvluv-alternative/alternative16.rio.ruo1",
        characters_json="local/extracted/wav/characters_mla.json",
    ),
    "pf": GameProfile(
        game_id="pf",
        title="Muv-Luv photonflowers",
        short_title="PF",
        schema_name="pf",
        volume_paths=(
            "local/games/Muv-Luv photonflowers/photonflowers11.rio",
            "local/games/Muv-Luv photonflowers/photonflowers11.rio.002",
        ),
        volume_labels=("PF-vol1", "PF-vol2"),
        scan_prefix="PF-",
        offset_map_path="tools/cache/oor_offset_index_pf_vols.json",
        offset_map_mode="per_volume",
        wav_dir="local/extracted/wav/photonflowers",
        wav_prefix="photonflowers11_",
        languages=("ja", "en", "zh"),
        overlay_path="local/games/Muv-Luv photonflowers/photonflowers11.rio.ruo1",
        scan_json="tools/cache/crsa_scan_pf.json",
        overlay_unit_size=4,
        offset_shift=2,
        mask_shifted_offset=False,
        language_mode="ja_en_or_zh",
    ),
    "pm": GameProfile(
        game_id="pm",
        title="Muv-Luv photonmelodies",
        short_title="PM",
        schema_name="pm",
        volume_paths=(
            "local/games/Muv-Luv photonmelodies/photonmelodies11.rio",
            "local/games/Muv-Luv photonmelodies/photonmelodies11.rio.002",
            "local/games/Muv-Luv photonmelodies/photonmelodies11.rio.003",
            "local/games/Muv-Luv photonmelodies/photonmelodies11.rio.004",
        ),
        volume_labels=("PM-vol1", "PM-vol2", "PM-vol3", "PM-vol4"),
        scan_prefix="PM-",
        offset_map_path="tools/cache/oor_offset_index_pm_vols.json",
        offset_map_mode="per_volume",
        wav_dir="local/extracted/wav/photonmelodies",
        wav_prefix="photonmelodies11_",
        languages=("ja", "en"),
        overlay_path="",
        scan_json="tools/cache/crsa_scan_pm.json",
        overlay_unit_size=4,
        offset_shift=2,
        mask_shifted_offset=False,
        allow_crio_placeholders=True,
    ),
    "te": GameProfile(
        game_id="te",
        title="Muv-Luv Alternative Total Eclipse",
        short_title="TE",
        schema_name="fpd",
        volume_paths=(
            "local/games/Muv-Luv Alternative Total Eclipse/obb/pack.bin",
        ),
        volume_labels=("TE-pack",),
        scan_prefix="TE-",
        offset_map_path="",
        offset_map_mode="",
        wav_dir="local/extracted/wav/te",
        wav_prefix="te_",
        languages=("ja",),
        overlay_path="",
        characters_json="",
        scan_json="",
        format_kind="fpd",
        game_dir_path="local/games/Muv-Luv Alternative Total Eclipse",
        executable_path=(
            "local/games/Muv-Luv Alternative Total Eclipse/"
            "te-win64vc14-release.exe"
        ),
        codec_dll_path=(
            "local/games/Muv-Luv Alternative Total Eclipse/"
            "fzmedia-win64vc14-release-dynamic.dll"
        ),
        fcd_values_rva=0x29A090,
        fcd_salt_rva=0x2B4F10,
    ),
    "tm": GameProfile(
        game_id="tm",
        title="Muv-Luv Alternative: The Imperial Capital Burns",
        short_title="TM",
        schema_name="fpd",
        volume_paths=(
            "local/games/The Imperial Capital Burns/obb/pack.bin",
        ),
        volume_labels=("TM-pack",),
        scan_prefix="TM-",
        offset_map_path="",
        offset_map_mode="",
        wav_dir="local/extracted/wav/tm",
        wav_prefix="tm_",
        languages=("ja",),
        overlay_path="",
        characters_json="",
        scan_json="",
        format_kind="fpd",
        game_dir_path="local/games/The Imperial Capital Burns",
        executable_path=(
            "local/games/The Imperial Capital Burns/tm-win64vc14-release.exe"
        ),
        codec_dll_path=(
            "local/games/The Imperial Capital Burns/"
            "fzmedia-win64vc14-release-dynamic.dll"
        ),
        fcd_values_rva=0x29A150,
        fcd_salt_rva=0x2AFF10,
        fpd_active_story_only=True,
    ),
    "tda00": GameProfile(
        game_id="tda00",
        title="Muv-Luv UNLIMITED TDA00",
        short_title="TDA00",
        schema_name="fpd",
        volume_paths=(
            "local/games/Muv-Luv UNLIMITED TDA00/obb/pack.bin",
        ),
        volume_labels=("TDA00-pack",),
        scan_prefix="TDA00-",
        offset_map_path="",
        offset_map_mode="",
        wav_dir="local/extracted/wav/tda00",
        wav_prefix="tda00_",
        languages=("ja",),
        overlay_path="",
        characters_json="",
        scan_json="",
        format_kind="fpd",
        game_dir_path="local/games/Muv-Luv UNLIMITED TDA00",
        executable_path=(
            "local/games/Muv-Luv UNLIMITED TDA00/tda00-win64vc14-release.exe"
        ),
    ),
    "tda01": GameProfile(
        game_id="tda01",
        title="Muv-Luv UNLIMITED TDA01",
        short_title="TDA01",
        schema_name="fpd",
        volume_paths=(
            "local/games/Muv-Luv UNLIMITED TDA01/obb/pack.bin",
        ),
        volume_labels=("TDA01-pack",),
        scan_prefix="TDA01-",
        offset_map_path="",
        offset_map_mode="",
        wav_dir="local/extracted/wav/tda01",
        wav_prefix="tda01_",
        languages=("ja",),
        overlay_path="",
        characters_json="",
        scan_json="",
        format_kind="fpd",
        game_dir_path="local/games/Muv-Luv UNLIMITED TDA01",
        executable_path=(
            "local/games/Muv-Luv UNLIMITED TDA01/tda01-win64vc14-release.exe"
        ),
    ),
    "tda02": GameProfile(
        game_id="tda02",
        title="Muv-Luv UNLIMITED TDA02",
        short_title="TDA02",
        schema_name="fpd",
        volume_paths=(
            "local/games/Muv-Luv UNLIMITED TDA02/obb/pack.bin",
        ),
        volume_labels=("TDA02-pack",),
        scan_prefix="TDA02-",
        offset_map_path="",
        offset_map_mode="",
        wav_dir="local/extracted/wav/tda02",
        wav_prefix="tda02_",
        languages=("ja",),
        overlay_path="",
        characters_json="",
        scan_json="",
        format_kind="fpd",
        game_dir_path="local/games/Muv-Luv UNLIMITED TDA02",
        executable_path=(
            "local/games/Muv-Luv UNLIMITED TDA02/tda02-win64vc14-release.exe"
        ),
    ),
    "tda03": GameProfile(
        game_id="tda03",
        title="Muv-Luv UNLIMITED TDA03",
        short_title="TDA03",
        schema_name="fpd",
        volume_paths=(
            "local/games/Muv-Luv UNLIMITED TDA03/obb/pack.bin",
        ),
        volume_labels=("TDA03-pack",),
        scan_prefix="TDA03-",
        offset_map_path="",
        offset_map_mode="",
        wav_dir="local/extracted/wav/tda03",
        wav_prefix="tda03_",
        languages=("ja",),
        overlay_path="",
        characters_json="",
        scan_json="",
        format_kind="fpd",
        game_dir_path="local/games/Muv-Luv UNLIMITED TDA03",
        executable_path=(
            "local/games/Muv-Luv UNLIMITED TDA03/tda03-win64vc14-release.exe"
        ),
    ),
}


ML_ALIASES = {
    "武": "白銀武",
    "白銀武": "白銀武",
    "純夏": "鑑純夏",
    "鑑純夏": "鑑純夏",
    "冥夜": "御剣冥夜",
    "御剣冥夜": "御剣冥夜",
    "壬姫": "珠瀬壬姫",
    "珠瀬壬姫": "珠瀬壬姫",
    "千鶴": "榊千鶴",
    "榊千鶴": "榊千鶴",
    "慧": "彩峰慧",
    "彩峰": "彩峰慧",
    "彩峰慧": "彩峰慧",
    "美琴": "鎧衣美琴",
    "鎧衣美琴": "鎧衣美琴",
    "尊人": "鎧衣尊人",
    "鎧衣尊人": "鎧衣尊人",
    "まりも": "神宮司まりも",
    "神宮司まりも": "神宮司まりも",
    "夕呼": "香月夕呼",
    "香月夕呼": "香月夕呼",
    "柏木": "柏木晴子",
    "柏木晴子": "柏木晴子",
    "茜": "涼宮茜",
    "涼宮茜": "涼宮茜",
    "月詠": "月詠真那",
    "月詠中尉": "月詠真那",
    "月詠真那": "月詠真那",
    "神代": "神代巽",
    "神代巽": "神代巽",
    "戎": "戎美凪",
    "戎美凪": "戎美凪",
    "巴": "巴雪乃",
    "巴雪乃": "巴雪乃",
    "弦丞斎": "珠瀬弦丞斎",
    "玄丞斎": "珠瀬弦丞斎",
    "珠瀬弦丞斎": "珠瀬弦丞斎",
    "沙霧": "沙霧尚哉",
    "沙霧大尉": "沙霧尚哉",
    "沙霧尚哉": "沙霧尚哉",
    "霞": "社霞",
    "社霞": "社霞",
    "京塚": "京塚志津江",
    "京塚志津江": "京塚志津江",
    "ラダビノッド司令": "ラダビノッド司令",
}


MLA_ALIASES = {
    **ML_ALIASES,
    "柏木少尉": "柏木晴子",
    "涼宮中尉": "涼宮茜",
    "涼宮少尉": "涼宮茜",
    "伊隅大尉": "伊隅みちる",
    "伊隅みちる": "伊隅みちる",
    "速瀬中尉": "速瀬水月",
    "速瀬水月": "速瀬水月",
    "宗像中尉": "宗像美冴",
    "宗像美冴": "宗像美冴",
    "風間": "風間祷子",
    "風間少尉": "風間祷子",
    "風間祷子": "風間祷子",
    "ウォーケン少佐": "アルフレッド・ウォーケン",
    "アルフレッド・ウォーケン": "アルフレッド・ウォーケン",
    "イルマ": "イルマ・テスレフ",
    "イルマ・テスレフ": "イルマ・テスレフ",
}


ALIASES: dict[str, dict[str, str]] = {"ml": ML_ALIASES, "mla": MLA_ALIASES}

EXACT_GROUP_LABELS = {
    "一同",
    "全員",
    "みんな",
    "クラスのみんな",
    "クラスメイト",
    "クラスメイトの男女",
    "女共",
    "女２・３",
    "カップル",
    "カップル男",
    "カップル女",
    "親子",
    "夫婦",
    "両親",
    "００ユニット",
    "鎧衣尊人・美琴",
}

CATEGORY_ORDER = (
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


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _progress(message: str, callback: Callable[[str], None] | None = None) -> None:
    if callback:
        callback(message)
    else:
        print(message, flush=True)


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _registered_characters(profile: GameProfile) -> list[str]:
    if not profile.characters_json:
        return []
    path = ROOT / profile.characters_json
    if not path.is_file():
        return []
    data = _load_json(path)
    return [item["name"] for item in data.get("characters", []) if item.get("name")]


def _character_config(profile: GameProfile) -> tuple[dict[str, str], set[str]]:
    aliases = dict(ALIASES.get(profile.game_id, {}))
    canonical = set(aliases.values()) | set(_registered_characters(profile))
    canonical.update(
        {
            "白銀武",
            "鑑純夏",
            "御剣冥夜",
            "珠瀬壬姫",
            "榊千鶴",
            "彩峰慧",
            "鎧衣尊人",
            "鎧衣美琴",
            "神宮司まりも",
            "香月夕呼",
            "柏木晴子",
            "涼宮茜",
            "月詠真那",
            "神代巽",
            "戎美凪",
            "巴雪乃",
            "珠瀬弦丞斎",
            "沙霧尚哉",
            "社霞",
            "京塚志津江",
            "ラダビノッド司令",
        }
    )
    return aliases, canonical


def _canonicalize_label(
    label: str,
    aliases: Mapping[str, str],
    canonical_set: set[str],
) -> tuple[list[str], bool]:
    label = label.strip()
    if label == "鎧衣尊人・美琴":
        return ["鎧衣尊人", "鎧衣美琴"], True
    if label in aliases:
        return [aliases[label]], True
    if label in canonical_set:
        return [label], True
    parts = [part.strip() for part in label.split("・") if part.strip()]
    if len(parts) > 1:
        mapped: list[str] = []
        for part in parts:
            if part in aliases:
                mapped.append(aliases[part])
            elif part in canonical_set:
                mapped.append(part)
            else:
                return [label], False
        return list(dict.fromkeys(mapped)), True
    return [label], False


def _is_group_label(label: str) -> bool:
    if label in EXACT_GROUP_LABELS:
        return True
    return label.endswith(
        ("たち", "達", "一同", "全員", "男女", "夫婦", "両親", "軍団", "小隊", "部隊")
    )


def _clean_text(text: str) -> str:
    text = text.replace("\x01", "")
    text = text.replace("\x03", " ")
    text = CONTROL_RE.sub("", text)
    text = text.replace("\u3000", " ")
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\t", " ")
    text = re.sub(r"[ ]{2,}", " ", text)
    return text.strip()


def _extract_pool_text(pool: bytes, pool_base: int, index: int) -> str:
    if not index:
        return ""
    offset = pool_base + index * 2
    if offset < 0 or offset >= len(pool):
        return ""
    end = offset
    while end + 2 <= len(pool) and pool[end : end + 2] != b"\x00\x00":
        end += 2
    if end <= offset:
        return ""
    try:
        raw = pool[offset:end].decode("utf-16-le", errors="replace")
    except Exception:
        return ""
    return _clean_text(raw)


def _walk_copt_refs(
    value: Any,
    path: str = "",
) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []
    if isinstance(value, dict):
        if value.get("name") == "COptimizedObs" and isinstance(value.get("key"), int):
            found.append((value["key"], path))
        for key, child in value.items():
            if key == "parent":
                continue
            child_path = f"{path}.{key}" if path else key
            found.extend(_walk_copt_refs(child, child_path))
    elif isinstance(value, (list, tuple)):
        for index, child in enumerate(value):
            found.extend(_walk_copt_refs(child, f"{path}[{index}]"))
    return found


def _attribute_clips(
    texts: Mapping[str, str],
    clip_count: int,
    aliases: Mapping[str, str],
    canonical_set: set[str],
) -> tuple[str, list[str], list[str], list[dict[str, Any]]]:
    primary = next((texts.get(lang, "") for lang in ("ja", "en", "zh") if texts.get(lang)), "")
    tags = [tag.strip() for tag in TAG_RE.findall(primary) if tag.strip()]
    if not tags:
        entry = {
            "label": "(narration)",
            "canonical": ["(narration)"],
            "attribution": "untagged",
            "category": "voice_untagged",
            "safe_single": 0,
        }
        return "(narration)", ["(narration)"], ["(narration)"], [dict(entry) for _ in range(clip_count)]

    tags_display = list(dict.fromkeys(tags))

    def make_entry(
        label: str,
        attribution: str,
        *,
        force_group: bool = False,
    ) -> dict[str, Any]:
        canon, known = _canonicalize_label(label, aliases, canonical_set)
        group = (
            force_group
            or len(canon) > 1
            or _is_group_label(label)
            or ("・" in label and not known)
        )
        if group:
            return {
                "label": label,
                "canonical": canon,
                "attribution": attribution,
                "category": "voice_group",
                "safe_single": 0,
            }
        return {
            "label": label,
            "canonical": canon,
            "attribution": attribution,
            "category": "voice",
            "safe_single": 1,
        }

    if clip_count == 1:
        label = " / ".join(tags_display)
        canon: list[str] = []
        for tag in tags_display:
            values, _known = _canonicalize_label(tag, aliases, canonical_set)
            canon.extend(values)
        canon = list(dict.fromkeys(canon))
        force_group = len(tags_display) > 1 or len(canon) > 1 or any(_is_group_label(tag) for tag in tags_display)
        entry = make_entry(label, "group_single_clip" if force_group else "single", force_group=force_group)
        entry["canonical"] = canon
        return tags[0], tags_display, canon, [entry]

    candidates: list[str] | None = None
    if len(tags) == clip_count:
        candidates = list(tags)
    else:
        expanded: list[str] = []
        for tag in tags:
            values, known = _canonicalize_label(tag, aliases, canonical_set)
            if known and len(values) > 1:
                expanded.extend(values)
            else:
                expanded.append(tag)
        if len(expanded) == clip_count:
            candidates = expanded
        elif len(tags) == 1 and "・" in tags[0]:
            parts = [part.strip() for part in tags[0].split("・") if part.strip()]
            if len(parts) == clip_count:
                candidates = parts

    if candidates is not None:
        entries = [make_entry(label, "split_by_speaker") for label in candidates]
        all_canon: list[str] = []
        for entry in entries:
            all_canon.extend(entry["canonical"])
        all_canon = list(dict.fromkeys(all_canon))
        return tags[0], tags_display, all_canon, entries

    if len(set(tags)) == 1:
        tag = tags[0]
        canon, _known = _canonicalize_label(tag, aliases, canonical_set)
        if len(canon) == 1 and not _is_group_label(tag):
            entries = [make_entry(tag, "same_speaker_multi_clip") for _ in range(clip_count)]
            return tag, tags_display, canon, entries

    label = " / ".join(tags_display)
    all_canon = []
    for tag in tags_display:
        values, _known = _canonicalize_label(tag, aliases, canonical_set)
        all_canon.extend(values)
    all_canon = list(dict.fromkeys(all_canon))
    entries = []
    for _ in range(clip_count):
        entry = make_entry(label, "multi_speaker_unresolved", force_group=True)
        entry["canonical"] = all_canon
        entries.append(entry)
    return tags[0], tags_display, all_canon, entries


def _read_wav_info(path: Path) -> dict[str, int] | None:
    try:
        with path.open("rb") as stream:
            header = stream.read(12)
            if len(header) != 12 or header[:4] != b"RIFF" or header[8:12] != b"WAVE":
                return None
            channels = sample_rate = bits = block_align = None
            frames = None
            while True:
                chunk = stream.read(8)
                if len(chunk) != 8:
                    break
                chunk_id, size = struct.unpack("<4sI", chunk)
                if chunk_id == b"fmt ":
                    body = stream.read(size + (size & 1))
                    if len(body) < 16:
                        return None
                    _fmt, channels, sample_rate, _byte_rate, block_align, bits = struct.unpack_from(
                        "<HHIIHH", body, 0
                    )
                elif chunk_id == b"data":
                    if channels and sample_rate and block_align:
                        frames = size // block_align
                    break
                else:
                    stream.seek(size + (size & 1), os.SEEK_CUR)
            if not channels or not sample_rate or frames is None:
                return None
            return {
                "sample_rate": int(sample_rate),
                "channels": int(channels),
                "bits": int(bits or 16),
                "frames": int(frames),
                "duration_ms": int(round(frames * 1000 / sample_rate)),
            }
    except OSError:
        return None


def _locate_global(sizes: Sequence[int], global_offset: int) -> tuple[int, int] | None:
    base = 0
    for volume, size in enumerate(sizes, 1):
        if base <= global_offset < base + size:
            return volume, global_offset - base
        base += size
    return None


def _looks_like_oor_header(mapping: mmap.mmap, offset: int) -> bool:
    if offset < 0 or offset + 0x50 > len(mapping):
        return False
    first = mapping[offset]
    if first == 0x48:
        if mapping[offset + 1 : offset + 10] != b"\x00" * 9:
            return False
        header_offset, expected_version = 10, 1
    elif first == 0x08:
        header_offset, expected_version = 1, 0
    else:
        return False
    head = (mapping[offset + header_offset] << 8) | mapping[offset + header_offset + 1]
    version = (head >> 14) & 3
    channels = (head >> 11) & 7
    return version == expected_version and channels > 0


def _flat_reference_hints(
    scripts: Sequence[Mapping[str, Any]],
    sizes: Sequence[int],
    known_offsets: set[int],
) -> dict[int, set[int]]:
    hints: dict[int, set[int]] = defaultdict(set)
    for script in scripts:
        parsed = script.get("parsed")
        if not parsed:
            continue
        keys: list[int] = []
        for command in parsed.get("commands", []):
            keys.extend(key for key, _path in _walk_copt_refs(command))
        for ref in parsed.get("suffix_references", []):
            if isinstance(ref, dict) and isinstance(ref.get("key"), int):
                keys.append(ref["key"])
        for key in keys:
            global_offset = (((key - KEY_BASE_A) & U32_MASK) << 1) & U32_MASK
            location = _locate_global(sizes, global_offset)
            if location is not None and location[1] in known_offsets:
                hints[location[1]].add(location[0])
    return hints


def _flat_offset_locations(
    profile: GameProfile,
    sizes: Sequence[int],
    raw_map: Mapping[str, int],
    scripts: Sequence[Mapping[str, Any]],
) -> tuple[dict[tuple[int, int], int], list[str]]:
    raw_offsets = {int(rel_text): int(stream_index) for rel_text, stream_index in raw_map.items()}
    hints = _flat_reference_hints(scripts, sizes, set(raw_offsets))
    warnings: list[str] = []
    by_location: dict[tuple[int, int], int] = {}
    streams: list[tuple[Any, Any]] = []
    try:
        for path in profile.volumes:
            handle = path.open("rb")
            streams.append((mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ), handle))
        for rel, stream_index in sorted(raw_offsets.items()):
            matches = [
                volume
                for volume, (mapping, _handle) in enumerate(streams, 1)
                if _looks_like_oor_header(mapping, rel)
            ]
            candidates = [volume for volume in matches if volume in hints.get(rel, set())]
            if len(candidates) == 1:
                volume = candidates[0]
            elif len(matches) == 1:
                volume = matches[0]
            elif candidates:
                volume = candidates[0]
                warnings.append(
                    f"{profile.short_title}: ambiguous OOR offset {rel:#x} resolved to vol{volume}; "
                    f"candidates={candidates}"
                )
            elif matches:
                volume = matches[0]
                warnings.append(
                    f"{profile.short_title}: ambiguous OOR offset {rel:#x} had no reference hint; "
                    f"using vol{volume}; candidates={matches}"
                )
            else:
                hinted = sorted(hints.get(rel, set()))
                if len(hinted) == 1:
                    volume = hinted[0]
                    warnings.append(
                        f"{profile.short_title}: OOR header not found at {rel:#x}; "
                        f"using reference hint vol{volume}"
                    )
                else:
                    warnings.append(
                        f"{profile.short_title}: OOR header not found at {rel:#x}; skipped"
                    )
                    continue
            by_location[(volume, rel)] = stream_index
    finally:
        for mapping, handle in streams:
            mapping.close()
            handle.close()
    return by_location, warnings


def _scan_overlay_scripts(profile: GameProfile, sizes: Sequence[int]) -> list[dict[str, Any]]:
    overlay = profile.overlay_file
    if overlay is None or not overlay.is_file():
        return []
    unit_size = profile.overlay_unit_size
    raw = overlay.read_bytes()
    footer_offset, redirects = read_footer(overlay, unit_size)
    spans: list[tuple[int, int, Any]] = []
    for item in redirects:
        destination = decode_extent_offset(item.ruo_raw_offset, unit_size)
        extent = decode_extent_size(item.replacement_raw_size)
        spans.append((destination, destination + extent, item))
    spans.sort(key=lambda span: span[0])
    starts = [span[0] for span in spans]

    result: list[dict[str, Any]] = []
    cursor = 0
    while True:
        cursor = raw.find(CRSA_PREFIX, cursor, footer_offset)
        if cursor < 0:
            break
        try:
            encrypted_start = cursor + CRSA_HEADER_SIZE
            header = raw[encrypted_start : encrypted_start + 8]
            plain_size = decode_encrypted_header(header)
            storage_size = crsa_encrypted_storage_size(plain_size)
            encrypted = raw[encrypted_start : encrypted_start + storage_size]
            plaintext, consumed, _checksums = decode_crsa_encrypted(encrypted)
            if consumed != storage_size:
                raise ValueError("overlay CRSA extent mismatch")
            span_index = bisect_right(starts, cursor) - 1
            if span_index >= 0 and encrypted_start + storage_size <= spans[span_index][1]:
                redirect = spans[span_index][2]
                source_global = decode_extent_offset(redirect.source_raw_offset, unit_size)
                location = _locate_global(sizes, source_global)
                if location is not None:
                    volume, rel_offset = location
                    result.append(
                        {
                            "volume": volume,
                            "rel_offset": rel_offset,
                            "overlay_offset": cursor,
                            "plaintext": plaintext,
                            "extent": decode_extent_size(redirect.replacement_raw_size),
                            "sha256": hashlib.sha256(plaintext).hexdigest(),
                        }
                    )
            cursor = encrypted_start + storage_size
        except Exception:
            cursor += 1
    return result


def _build_asset_tables(
    conn: sqlite3.Connection,
    profile: GameProfile,
    scripts: Sequence[Mapping[str, Any]],
    progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    volumes = profile.volumes
    sizes = [path.stat().st_size for path in volumes]
    bases: list[int] = []
    running = 0
    for size in sizes:
        bases.append(running)
        running += size
    raw_map = _load_json(ROOT / profile.offset_map_path)
    by_location: dict[tuple[int, int], int] = {}
    by_index: dict[int, int] = {}
    map_warnings: list[str] = []
    if profile.offset_map_mode == "flat":
        by_location, map_warnings = _flat_offset_locations(profile, sizes, raw_map, scripts)
    else:
        for volume_text, table in raw_map.items():
            volume = int(volume_text) + 1
            for rel_text, stream_index in table.items():
                by_location[(volume, int(rel_text))] = int(stream_index)

    wav_files: dict[str, Path] = {}
    if profile.wav_root.is_dir():
        with os.scandir(profile.wav_root) as entries:
            for entry in entries:
                if entry.is_file() and entry.name.lower().endswith(".wav"):
                    wav_files[entry.name] = Path(entry.path)
    _progress(
        f"[{profile.short_title}] indexing {len(by_location):,} audio streams "
        f"({len(wav_files):,} WAV files present)",
        progress,
    )

    records: list[tuple[Any, ...]] = []
    loc_to_asset: dict[tuple[int, int], int] = {}
    index_to_asset: dict[int, int] = {}
    missing_indices: list[int] = []
    readable = 0
    asset_base = int(
        conn.execute("SELECT COALESCE(MAX(asset_id), 0) FROM audio_assets").fetchone()[0]
    )
    for (volume, rel), stream_index in sorted(
        by_location.items(), key=lambda item: (item[0][0], item[1], item[0][1])
    ):
        wav_name = f"{profile.wav_prefix}{stream_index:05d}.wav"
        wav_path = wav_files.get(wav_name)
        exists = wav_path is not None
        info = _read_wav_info(wav_path) if wav_path is not None else None
        if info is not None:
            readable += 1
        elif not exists:
            missing_indices.append(stream_index)
        asset_id = asset_base + len(records) + 1
        global_offset = bases[volume - 1] + rel
        rel_path = f"{profile.wav_dir}/{wav_name}".replace("\\", "/")
        records.append(
            (
                asset_id,
                profile.game_id,
                volume,
                rel,
                global_offset,
                stream_index,
                wav_name,
                rel_path,
                int(exists),
                info["sample_rate"] if info else None,
                info["channels"] if info else None,
                info["bits"] if info else None,
                info["frames"] if info else None,
                info["duration_ms"] if info else None,
            )
        )
        loc_to_asset[(volume, rel)] = asset_id
        index_to_asset[stream_index] = asset_id

    conn.executemany(
        """
        INSERT INTO audio_assets(
            asset_id, game_id, volume, rel_offset, global_offset, stream_index,
            wav_name, wav_path, exists_flag, sample_rate, channels, bits,
            frames, duration_ms
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        records,
    )
    return {
        "sizes": sizes,
        "bases": bases,
        "volume_paths": volumes,
        "loc_to_asset": loc_to_asset,
        "index_to_asset": index_to_asset,
        "asset_count": len(records),
        "wav_count": len(wav_files),
        "readable_count": readable,
        "missing_indices": missing_indices,
        "warnings": map_warnings,
    }


def _decode_reference_offset(
    profile: GameProfile,
    key: int,
    key_base: int = KEY_BASE_A,
) -> int:
    value = ((key - key_base) & U32_MASK) << profile.offset_shift
    return value & U32_MASK if profile.mask_shifted_offset else value


def _resolve_asset(
    profile: GameProfile,
    key: int,
    size_info: Mapping[str, Any],
) -> int | None:
    sizes = size_info["sizes"]
    loc_map = size_info["loc_to_asset"]
    global_offset = _decode_reference_offset(profile, key)
    location = _locate_global(sizes, global_offset)
    if location is not None:
        asset_id = loc_map.get(location)
        if asset_id is not None:
            return asset_id
    if profile.game_id == "mla" and len(sizes) >= 3:
        alt = _decode_reference_offset(profile, key, KEY_BASE_B)
        asset_id = loc_map.get((3, alt))
        if asset_id is not None:
            return asset_id
    return None


def _is_crio_placeholder(
    profile: GameProfile,
    ref: Mapping[str, Any],
    size_info: Mapping[str, Any],
) -> bool:
    if not profile.allow_crio_placeholders or ref.get("name") != "CRio":
        return False
    raw_size = ref.get("size")
    key = ref.get("key")
    if not isinstance(raw_size, int) or not isinstance(key, int):
        return False
    if decode_extent_size(raw_size) != 2:
        return False
    location = _locate_global(
        size_info["sizes"],
        _decode_reference_offset(profile, key),
    )
    if location is None:
        return False
    volume, rel_offset = location
    path = size_info["volume_paths"][volume - 1]
    try:
        with path.open("rb") as stream:
            stream.seek(rel_offset)
            return stream.read(2) == b"\x00\x01"
    except OSError:
        return False


def _logical_scripts(
    profile: GameProfile,
    sizes: Sequence[int],
) -> tuple[list[dict[str, Any]], list[str]]:
    warnings: list[str] = []
    overlay_records = _scan_overlay_scripts(profile, sizes)
    overlay_by_loc: dict[tuple[int, int], dict[str, Any]] = {}
    for record in overlay_records:
        loc = (record["volume"], record["rel_offset"])
        if loc in overlay_by_loc:
            warnings.append(
                f"{profile.short_title}: duplicate overlay target "
                f"{profile.volume_labels[loc[0] - 1]}@{loc[1]:#x}"
            )
        overlay_by_loc[loc] = record

    scan_rows = _load_json(ROOT / profile.scan_json)
    scan_by_loc: dict[tuple[int, int], dict[str, Any]] = {}
    for row in scan_rows:
        if not str(row.get("vol", "")).startswith(profile.scan_prefix):
            continue
        try:
            volume = int(str(row["vol"]).rsplit("vol", 1)[-1])
        except Exception:
            continue
        scan_by_loc[(volume, int(row["off"]))] = row

    scripts: list[dict[str, Any]] = []
    seen: set[tuple[int, int]] = set()

    def add_script(script: dict[str, Any]) -> None:
        try:
            script["parsed"] = parse_crsa_vm_stream(script["plaintext"], profile.schema_name)
        except Exception as error:
            script["parsed"] = None
            script["parse_error"] = f"{type(error).__name__}: {error}"
        scripts.append(script)

    for loc, record in sorted(overlay_by_loc.items()):
        seen.add(loc)
        scan_row = scan_by_loc.get(loc, {})
        add_script(
            {
                "volume": loc[0],
                "volume_label": profile.volume_labels[loc[0] - 1],
                "rel_offset": loc[1],
                "source_kind": "ruo1",
                "overlay_offset": record["overlay_offset"],
                "kana_hint": int(scan_row.get("kana", 0)),
                "plaintext": record["plaintext"],
                "sha256": record["sha256"],
            }
        )

    for loc, row in sorted(scan_by_loc.items()):
        if loc in seen:
            continue
        volume, rel = loc
        path = profile.volumes[volume - 1]
        record = read_crsa_record(path, rel)
        add_script(
            {
                "volume": volume,
                "volume_label": profile.volume_labels[volume - 1],
                "rel_offset": rel,
                "source_kind": "rio",
                "overlay_offset": None,
                "kana_hint": int(row.get("kana", 0)),
                "plaintext": record.plaintext,
                "sha256": hashlib.sha256(record.plaintext).hexdigest(),
            }
        )
    return scripts, warnings


def _event_context(command: Mapping[str, Any]) -> dict[str, Any]:
    fields = command.get("fields", {})
    context: dict[str, Any] = {}
    if command.get("name") == "CVmSound":
        obj = fields.get("object")
        context = {
            "object_name": obj.get("name") if isinstance(obj, dict) else None,
            "kind": fields.get("kind"),
            "options": fields.get("options"),
            "parameters": fields.get("parameters"),
        }
    return context


def _detect_secondary_language(
    plaintext: bytes,
    pool_base: int,
    msg_commands: Sequence[Mapping[str, Any]],
) -> str:
    cjk_count = 0
    latin_count = 0
    for command in msg_commands:
        records = command.get("fields", {}).get("first_records", []) or []
        if len(records) < 2:
            continue
        record = records[1]
        index_text = record[0] if isinstance(record, (list, tuple)) and record else 0
        text = _extract_pool_text(plaintext, pool_base, int(index_text))
        cjk_count += sum(1 for char in text if "\u3400" <= char <= "\u9fff")
        latin_count += sum(
            1 for char in text if char.isascii() and char.isalpha()
        )
    return "zh" if cjk_count > latin_count else "en"


def _process_script(
    conn: sqlite3.Connection,
    profile: GameProfile,
    script: Mapping[str, Any],
    size_info: Mapping[str, Any],
    aliases: Mapping[str, str],
    canonical_set: set[str],
) -> dict[str, Any]:
    plaintext = script["plaintext"]
    stats: dict[str, Any] = {
        "status": "ok",
        "error": None,
        "command_count": 0,
        "dialogue_count": 0,
        "voice_dialogue_count": 0,
        "voice_clip_count": 0,
        "voice_placeholder_count": 0,
        "suffix_audio_count": 0,
        "sound_event_count": 0,
        "voice_invariant": True,
        "unresolved_voice_assets": 0,
        "unresolved_command_assets": 0,
    }
    try:
        if script.get("parsed") is None:
            raise ValueError(script.get("parse_error") or "VM script was not parsed")
        parsed = script["parsed"]
    except Exception as error:
        stats["status"] = "error"
        stats["error"] = f"{type(error).__name__}: {error}"
        conn.execute(
            """
            INSERT INTO scripts(
                game_id, volume_label, volume_index, block_offset, block_offset_hex,
                source_kind, overlay_offset, kana_hint, status, error
            ) VALUES (?,?,?,?,?,?,?,?,?,?)
            """,
            (
                profile.game_id,
                script["volume_label"],
                script["volume"],
                script["rel_offset"],
                f"{script['rel_offset']:#x}",
                script["source_kind"],
                script["overlay_offset"],
                script["kana_hint"],
                stats["status"],
                stats["error"],
            ),
        )
        return stats

    commands = parsed["commands"]
    stats["command_count"] = len(commands)
    all_msg_commands = [
        command
        for command in commands
        if command.get("name") == "CVmMsg3"
    ]
    msg_commands = [
        command
        for command in all_msg_commands
        if command.get("fields", {}).get("second_records")
    ]
    counters = sorted(
        {
            record[0]
            for command in msg_commands
            for record in command["fields"]["second_records"]
            if record and record[0]
        }
    )
    rank = {counter: index for index, counter in enumerate(counters)}

    suffix_copt = [
        ref
        for ref in parsed.get("suffix_references", [])
        if isinstance(ref, dict)
        and ref.get("name") == "COptimizedObs"
        and isinstance(ref.get("key"), int)
    ]
    suffix_resolved: list[int | None] = [
        _resolve_asset(profile, ref["key"], size_info) for ref in suffix_copt
    ]
    voice_slots: list[dict[str, Any]] = []
    for ref in parsed.get("suffix_references", []):
        if not isinstance(ref, dict) or not isinstance(ref.get("key"), int):
            continue
        name = ref.get("name")
        if name == "COptimizedObs":
            voice_slots.append(
                {
                    "ref": ref,
                    "asset_id": _resolve_asset(profile, ref["key"], size_info),
                    "placeholder": False,
                }
            )
        elif profile.allow_crio_placeholders and name == "CRio":
            voice_slots.append(
                {
                    "ref": ref,
                    "asset_id": None,
                    "placeholder": _is_crio_placeholder(profile, ref, size_info),
                }
            )
    stats["suffix_audio_count"] = sum(
        slot["asset_id"] is not None for slot in voice_slots
    )
    stats["unresolved_voice_assets"] = sum(
        slot["asset_id"] is None and not slot["placeholder"]
        for slot in voice_slots
    )
    if counters:
        stats["voice_invariant"] = (
            len(counters) == len(voice_slots)
            and stats["unresolved_voice_assets"] == 0
        )

    cursor = conn.execute(
        """
        INSERT INTO scripts(
            game_id, volume_label, volume_index, block_offset, block_offset_hex,
            source_kind, overlay_offset, kana_hint, status, command_count
        ) VALUES (?,?,?,?,?,?,?,?,?,?)
        """,
        (
            profile.game_id,
            script["volume_label"],
            script["volume"],
            script["rel_offset"],
            f"{script['rel_offset']:#x}",
            script["source_kind"],
            script["overlay_offset"],
            script["kana_hint"],
            "ok",
            len(commands),
        ),
    )
    script_id = int(cursor.lastrowid)

    secondary_language = "en"
    if profile.language_mode == "ja_en_or_zh":
        secondary_language = _detect_secondary_language(
            plaintext,
            parsed["pool_base"],
            all_msg_commands,
        )

    voice_dialogue = False
    message_cache: list[dict[str, Any]] = []
    for command in commands:
        if command.get("name") != "CVmMsg3":
            continue
        fields = command.get("fields", {})
        first_records = fields.get("first_records", []) or []
        texts: dict[str, str] = {"ja": "", "en": "", "zh": ""}
        raw_first: list[Any] = []
        record_texts: list[str] = []
        for index, record in enumerate(first_records):
            index_text = record[0] if isinstance(record, (list, tuple)) and record else 0
            raw_first.append(list(record) if isinstance(record, (list, tuple)) else record)
            text = _extract_pool_text(plaintext, parsed["pool_base"], int(index_text))
            record_texts.append(text)
            if profile.language_mode == "positional" and index < len(profile.languages):
                texts[profile.languages[index]] = text
        if profile.language_mode == "ja_en_or_zh":
            if record_texts:
                texts["ja"] = record_texts[0]
            if len(record_texts) > 1:
                texts[secondary_language] = record_texts[1]
        second_records = [tuple(record) for record in fields.get("second_records", [])]
        track_ids = list(
            dict.fromkeys(
                record[1]
                for record in second_records
                if len(record) > 1 and record[1]
            )
        )
        clip_records = [
            (
                clip_order,
                record[0],
                record[1] if len(record) > 1 and record[1] else None,
            )
            for clip_order, record in enumerate(
                [record for record in second_records if record and record[0]]
            )
        ]
        speaker_primary, speakers, canonical_speakers, attributions = _attribute_clips(
            texts, len(clip_records), aliases, canonical_set
        )
        status_text = texts["ja"] or texts["en"] or texts["zh"]
        cursor = conn.execute(
            """
            INSERT INTO dialogues(
                game_id, script_id, command_order, command_offset, group_id, index_id,
                text_ja, text_en, text_zh, speaker_primary, speakers_json,
                canonical_speakers_json, track_ids_json, has_voice
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                profile.game_id,
                script_id,
                command.get("order"),
                command.get("offset"),
                fields.get("group"),
                fields.get("index"),
                texts["ja"],
                texts["en"],
                texts["zh"],
                speaker_primary,
                _json(speakers),
                _json(canonical_speakers),
                _json(track_ids),
                int(bool(clip_records)),
            ),
        )
        dialogue_id = int(cursor.lastrowid)
        stats["dialogue_count"] += 1
        if clip_records:
            voice_dialogue = True
            stats["voice_dialogue_count"] += 1
        message_cache.append(
            {
                "dialogue_id": dialogue_id,
                "command_order": command.get("order"),
                "clip_records": clip_records,
                "track_ids": track_ids,
                "attributions": attributions,
            }
        )

    if msg_commands and counters and stats["voice_invariant"]:
        for item in message_cache:
            clip_records = item["clip_records"]
            clip_total = len(clip_records)
            for position, (_stored_order, counter, clip_track_id) in enumerate(clip_records):
                voice_index = rank[counter]
                voice_slot = voice_slots[voice_index]
                asset_id = voice_slot["asset_id"]
                attribution = item["attributions"][position]
                canonical = attribution["canonical"]
                display_canonical = " / ".join(canonical) if canonical else attribution["label"]
                clip_track_ids = [clip_track_id] if clip_track_id else list(item["track_ids"])
                if voice_slot["placeholder"]:
                    ref = voice_slot["ref"]
                    cursor = conn.execute(
                        """
                        INSERT INTO voice_placeholders(
                            game_id, dialogue_id, script_id, clip_order, clip_total,
                            counter, voice_index, speaker_label, canonical_speaker,
                            attribution, canonical_speakers_json, track_ids_json,
                            resource_key, resource_size
                        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                        """,
                        (
                            profile.game_id,
                            item["dialogue_id"],
                            script_id,
                            position,
                            clip_total,
                            counter,
                            voice_index,
                            attribution["label"],
                            display_canonical,
                            attribution["attribution"],
                            _json(canonical),
                            _json(clip_track_ids),
                            ref["key"],
                            decode_extent_size(ref["size"]),
                        ),
                    )
                    placeholder_id = int(cursor.lastrowid)
                    conn.executemany(
                        "INSERT OR IGNORE INTO placeholder_characters(placeholder_id, canonical_speaker) VALUES (?,?)",
                        [(placeholder_id, name) for name in canonical],
                    )
                    stats["voice_placeholder_count"] += 1
                    continue
                if asset_id is None:
                    continue
                cursor = conn.execute(
                    """
                    INSERT INTO voice_clips(
                        game_id, dialogue_id, script_id, asset_id, clip_order, clip_total,
                        counter, voice_index, speaker_label, canonical_speaker,
                        attribution, category, safe_single, canonical_speakers_json,
                        track_ids_json
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        profile.game_id,
                        item["dialogue_id"],
                        script_id,
                        asset_id,
                        position,
                        clip_total,
                        counter,
                        voice_index,
                        attribution["label"],
                        display_canonical,
                        attribution["attribution"],
                        attribution["category"],
                        attribution["safe_single"],
                        _json(canonical),
                        _json(clip_track_ids),
                    ),
                )
                clip_id = int(cursor.lastrowid)
                conn.executemany(
                    "INSERT OR IGNORE INTO clip_characters(clip_id, canonical_speaker) VALUES (?,?)",
                    [(clip_id, name) for name in canonical],
                )
                stats["voice_clip_count"] += 1

    for command in commands:
        command_refs = _walk_copt_refs(command)
        command_name = command.get("name", "")
        if command_name == "CVmSound":
            fields = command.get("fields", {})
            obj = fields.get("object")
            object_name = obj.get("name") if isinstance(obj, dict) else None
            has_resource = bool(fields.get("resource"))
            if object_name == "CPmBgm":
                role = "bgm" if has_resource else "bgm_control"
            elif object_name == "CPmEffect":
                role = "sfx" if has_resource else "sfx_control"
            else:
                role = "other_audio" if has_resource else "sound_control"
            resource_refs = [(key, path) for key, path in command_refs if path.startswith("fields.resource")]
            if not resource_refs:
                resource_refs = [(None, "fields.resource")] if has_resource else [(None, "")]
            for key, path in resource_refs:
                asset_id = _resolve_asset(profile, key, size_info) if key is not None else None
                if key is not None and asset_id is None:
                    stats["unresolved_command_assets"] += 1
                conn.execute(
                    """
                    INSERT INTO audio_events(
                        game_id, script_id, asset_id, role, command_order, command_offset,
                        command_name, object_name, kind, options, parameters_json,
                        field_path, resource_key, is_play, context_json
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        profile.game_id,
                        script_id,
                        asset_id,
                        role,
                        command.get("order"),
                        command.get("offset"),
                        command_name,
                        object_name,
                        fields.get("kind"),
                        fields.get("options"),
                        _json(fields.get("parameters")),
                        path or None,
                        key,
                        int(asset_id is not None and has_resource),
                        _json(_event_context(command)),
                    ),
                )
                stats["sound_event_count"] += 1
        else:
            for key, path in command_refs:
                asset_id = _resolve_asset(profile, key, size_info)
                if asset_id is None:
                    stats["unresolved_command_assets"] += 1
                conn.execute(
                    """
                    INSERT INTO audio_events(
                        game_id, script_id, asset_id, role, command_order, command_offset,
                        command_name, object_name, kind, options, parameters_json,
                        field_path, resource_key, is_play, context_json
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        profile.game_id,
                        script_id,
                        asset_id,
                        "other_audio",
                        command.get("order"),
                        command.get("offset"),
                        command_name,
                        None,
                        None,
                        None,
                        None,
                        path or None,
                        key,
                        int(asset_id is not None),
                        _json({"field_path": path}),
                    ),
                )
                stats["sound_event_count"] += 1

    if not voice_dialogue:
        for index, (ref, asset_id) in enumerate(zip(suffix_copt, suffix_resolved)):
            conn.execute(
                """
                INSERT INTO audio_events(
                    game_id, script_id, asset_id, role, command_order, command_offset,
                    command_name, object_name, field_path, resource_key, is_play, context_json
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    profile.game_id,
                    script_id,
                    asset_id,
                    "suffix_audio",
                    None,
                    None,
                    "suffix_reference",
                    "COptimizedObs",
                    f"suffix[{index}]",
                    ref["key"],
                    int(asset_id is not None),
                    _json({"suffix_index": index}),
                ),
            )
            stats["sound_event_count"] += 1

    conn.execute(
        """
        UPDATE scripts SET
            dialogue_count=?, voice_dialogue_count=?, voice_clip_count=?,
            voice_placeholder_count=?, suffix_audio_count=?, sound_event_count=?,
            voice_invariant=?
        WHERE script_id=?
        """,
        (
            stats["dialogue_count"],
            stats["voice_dialogue_count"],
            stats["voice_clip_count"],
            stats["voice_placeholder_count"],
            stats["suffix_audio_count"],
            stats["sound_event_count"],
            int(stats["voice_invariant"]),
            script_id,
        ),
    )
    return stats


def _create_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        PRAGMA journal_mode=OFF;
        PRAGMA synchronous=OFF;
        PRAGMA temp_store=MEMORY;

        CREATE TABLE meta(
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        CREATE TABLE games(
            game_id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            short_title TEXT NOT NULL,
            schema_name TEXT NOT NULL,
            languages_json TEXT NOT NULL,
            volume_count INTEGER NOT NULL
        );
        CREATE TABLE audio_assets(
            asset_id INTEGER PRIMARY KEY,
            game_id TEXT NOT NULL,
            volume INTEGER NOT NULL,
            rel_offset INTEGER NOT NULL,
            global_offset INTEGER NOT NULL,
            stream_index INTEGER NOT NULL,
            wav_name TEXT NOT NULL,
            wav_path TEXT NOT NULL,
            exists_flag INTEGER NOT NULL,
            sample_rate INTEGER,
            channels INTEGER,
            bits INTEGER,
            frames INTEGER,
            duration_ms INTEGER,
            category TEXT,
            voice_usage_count INTEGER NOT NULL DEFAULT 0,
            bgm_usage_count INTEGER NOT NULL DEFAULT 0,
            sfx_usage_count INTEGER NOT NULL DEFAULT 0,
            other_usage_count INTEGER NOT NULL DEFAULT 0,
            total_usage_count INTEGER NOT NULL DEFAULT 0,
            UNIQUE(game_id, volume, rel_offset),
            UNIQUE(game_id, wav_name)
        );
        CREATE TABLE scripts(
            script_id INTEGER PRIMARY KEY,
            game_id TEXT NOT NULL,
            volume_label TEXT NOT NULL,
            volume_index INTEGER NOT NULL,
            block_offset INTEGER NOT NULL,
            block_offset_hex TEXT NOT NULL,
            source_kind TEXT NOT NULL,
            overlay_offset INTEGER,
            kana_hint INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL,
            error TEXT,
            command_count INTEGER NOT NULL DEFAULT 0,
            dialogue_count INTEGER NOT NULL DEFAULT 0,
            voice_dialogue_count INTEGER NOT NULL DEFAULT 0,
            voice_clip_count INTEGER NOT NULL DEFAULT 0,
            voice_placeholder_count INTEGER NOT NULL DEFAULT 0,
            suffix_audio_count INTEGER NOT NULL DEFAULT 0,
            sound_event_count INTEGER NOT NULL DEFAULT 0,
            voice_invariant INTEGER NOT NULL DEFAULT 1,
            UNIQUE(game_id, volume_label, block_offset)
        );
        CREATE TABLE dialogues(
            dialogue_id INTEGER PRIMARY KEY,
            game_id TEXT NOT NULL,
            script_id INTEGER NOT NULL,
            command_order INTEGER,
            command_offset INTEGER,
            group_id INTEGER,
            index_id INTEGER,
            text_ja TEXT NOT NULL DEFAULT '',
            text_en TEXT NOT NULL DEFAULT '',
            text_zh TEXT NOT NULL DEFAULT '',
            speaker_primary TEXT,
            speakers_json TEXT NOT NULL,
            canonical_speakers_json TEXT NOT NULL,
            track_ids_json TEXT NOT NULL,
            has_voice INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE voice_clips(
            clip_id INTEGER PRIMARY KEY,
            game_id TEXT NOT NULL,
            dialogue_id INTEGER NOT NULL,
            script_id INTEGER NOT NULL,
            asset_id INTEGER NOT NULL,
            clip_order INTEGER NOT NULL,
            clip_total INTEGER NOT NULL,
            counter INTEGER NOT NULL,
            voice_index INTEGER NOT NULL,
            speaker_label TEXT NOT NULL,
            canonical_speaker TEXT NOT NULL,
            attribution TEXT NOT NULL,
            category TEXT NOT NULL,
            safe_single INTEGER NOT NULL,
            canonical_speakers_json TEXT NOT NULL,
            track_ids_json TEXT NOT NULL
        );
        CREATE TABLE clip_characters(
            clip_id INTEGER NOT NULL,
            canonical_speaker TEXT NOT NULL,
            PRIMARY KEY(clip_id, canonical_speaker)
        );
        CREATE TABLE voice_placeholders(
            placeholder_id INTEGER PRIMARY KEY,
            game_id TEXT NOT NULL,
            dialogue_id INTEGER NOT NULL,
            script_id INTEGER NOT NULL,
            clip_order INTEGER NOT NULL,
            clip_total INTEGER NOT NULL,
            counter INTEGER NOT NULL,
            voice_index INTEGER NOT NULL,
            speaker_label TEXT NOT NULL,
            canonical_speaker TEXT NOT NULL,
            attribution TEXT NOT NULL,
            canonical_speakers_json TEXT NOT NULL,
            track_ids_json TEXT NOT NULL,
            resource_key INTEGER NOT NULL,
            resource_size INTEGER NOT NULL
        );
        CREATE TABLE placeholder_characters(
            placeholder_id INTEGER NOT NULL,
            canonical_speaker TEXT NOT NULL,
            PRIMARY KEY(placeholder_id, canonical_speaker)
        );
        CREATE TABLE audio_events(
            event_id INTEGER PRIMARY KEY,
            game_id TEXT NOT NULL,
            script_id INTEGER NOT NULL,
            asset_id INTEGER,
            role TEXT NOT NULL,
            command_order INTEGER,
            command_offset INTEGER,
            command_name TEXT NOT NULL,
            object_name TEXT,
            kind INTEGER,
            options INTEGER,
            parameters_json TEXT,
            field_path TEXT,
            resource_key INTEGER,
            is_play INTEGER NOT NULL DEFAULT 0,
            context_json TEXT NOT NULL
        );
        CREATE TABLE catalog_items(
            item_id INTEGER PRIMARY KEY,
            game_id TEXT NOT NULL,
            item_type TEXT NOT NULL,
            category TEXT NOT NULL,
            safe_single INTEGER NOT NULL DEFAULT 0,
            clip_id INTEGER,
            dialogue_id INTEGER,
            asset_id INTEGER,
            wav_name TEXT NOT NULL,
            wav_path TEXT NOT NULL,
            exists_flag INTEGER NOT NULL,
            duration_ms INTEGER,
            sample_rate INTEGER,
            channels INTEGER,
            speaker_label TEXT NOT NULL DEFAULT '',
            canonical_speaker TEXT NOT NULL DEFAULT '',
            canonical_speakers_json TEXT NOT NULL DEFAULT '[]',
            attribution TEXT NOT NULL DEFAULT '',
            text_ja TEXT NOT NULL DEFAULT '',
            text_en TEXT NOT NULL DEFAULT '',
            text_zh TEXT NOT NULL DEFAULT '',
            text_primary TEXT NOT NULL DEFAULT '',
            script_id INTEGER,
            script_volume TEXT,
            script_offset INTEGER,
            command_order INTEGER,
            clip_order INTEGER,
            context_label TEXT NOT NULL DEFAULT '',
            search_text TEXT NOT NULL DEFAULT ''
        );
        CREATE TABLE character_counts(
            game_id TEXT NOT NULL,
            canonical_name TEXT NOT NULL,
            safe_count INTEGER NOT NULL DEFAULT 0,
            group_count INTEGER NOT NULL DEFAULT 0,
            untagged_count INTEGER NOT NULL DEFAULT 0,
            placeholder_count INTEGER NOT NULL DEFAULT 0,
            total_count INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY(game_id, canonical_name)
        );
        """
    )


def _populate_catalog(conn: sqlite3.Connection) -> None:
    voice_rows = conn.execute(
        """
        SELECT
            vc.game_id, vc.clip_id, vc.dialogue_id, vc.asset_id,
            aa.wav_name, aa.wav_path, aa.exists_flag, aa.duration_ms,
            aa.sample_rate, aa.channels,
            vc.speaker_label, vc.canonical_speaker, vc.canonical_speakers_json,
            vc.attribution, vc.safe_single,
            d.text_ja, d.text_en, d.text_zh,
            vc.script_id, s.volume_label, s.block_offset,
            d.command_order, vc.clip_order, vc.clip_total, vc.track_ids_json
        FROM voice_clips vc
        JOIN dialogues d ON d.dialogue_id = vc.dialogue_id
        JOIN scripts s ON s.script_id = vc.script_id
        JOIN audio_assets aa ON aa.asset_id = vc.asset_id
        ORDER BY vc.clip_id
        """
    ).fetchall()
    catalog_rows: list[tuple[Any, ...]] = []
    for row in voice_rows:
        (
            game_id,
            clip_id,
            dialogue_id,
            asset_id,
            wav_name,
            wav_path,
            exists_flag,
            duration_ms,
            sample_rate,
            channels,
            speaker_label,
            canonical_speaker,
            canonical_speakers_json,
            attribution,
            safe_single,
            text_ja,
            text_en,
            text_zh,
            script_id,
            volume_label,
            rel_offset,
            command_order,
            clip_order,
            clip_total,
            track_ids_json,
        ) = row
        category = "voice" if safe_single else (
            "voice_untagged" if attribution == "untagged" else "voice_group"
        )
        primary_text = text_ja or text_en or text_zh
        context_label = (
            f"{volume_label} @ {rel_offset:#x} · 命令 {command_order} · "
            f"片段 {clip_order + 1}/{clip_total}"
        )
        source_note = (
            VOICE_NO_TEXT_NOTE
            if category in {"voice", "voice_group"} and not primary_text
            else ""
        )
        if source_note:
            context_label = f"{context_label} · {source_note}"
        search_text = " ".join(
            part
            for part in (
                game_id,
                speaker_label,
                canonical_speaker,
                text_ja,
                text_en,
                text_zh,
                source_note,
                wav_name,
                volume_label,
                f"{rel_offset:#x}",
            )
            if part
        )
        catalog_rows.append(
            (
                game_id,
                "voice",
                category,
                int(safe_single),
                clip_id,
                dialogue_id,
                asset_id,
                wav_name,
                wav_path,
                int(exists_flag),
                duration_ms,
                sample_rate,
                channels,
                speaker_label,
                canonical_speaker,
                canonical_speakers_json,
                attribution,
                text_ja,
                text_en,
                text_zh,
                primary_text,
                script_id,
                volume_label,
                rel_offset,
                command_order,
                clip_order,
                context_label,
                search_text,
            )
        )

    placeholder_rows = conn.execute(
        """
        SELECT
            vp.game_id, vp.dialogue_id, vp.script_id,
            d.text_ja, d.text_en, d.text_zh,
            vp.speaker_label, vp.canonical_speaker, vp.canonical_speakers_json,
            vp.attribution, vp.clip_order, vp.clip_total,
            s.volume_label, s.block_offset, d.command_order
        FROM voice_placeholders vp
        JOIN dialogues d ON d.dialogue_id = vp.dialogue_id
        JOIN scripts s ON s.script_id = vp.script_id
        ORDER BY vp.placeholder_id
        """
    ).fetchall()
    for row in placeholder_rows:
        (
            game_id,
            dialogue_id,
            script_id,
            text_ja,
            text_en,
            text_zh,
            speaker_label,
            canonical_speaker,
            canonical_speakers_json,
            attribution,
            clip_order,
            clip_total,
            volume_label,
            rel_offset,
            command_order,
        ) = row
        primary_text = text_ja or text_en or text_zh
        context_label = (
            f"{volume_label} @ {rel_offset:#x} · 命令 {command_order} · "
            f"片段 {clip_order + 1}/{clip_total} · 2 字节 CRio 占位（无音频）"
        )
        search_text = " ".join(
            part
            for part in (
                game_id,
                "voice_placeholder",
                speaker_label,
                canonical_speaker,
                text_ja,
                text_en,
                text_zh,
                volume_label,
                f"{rel_offset:#x}",
            )
            if part
        )
        catalog_rows.append(
            (
                game_id,
                "voice_placeholder",
                "voice_placeholder",
                0,
                None,
                dialogue_id,
                None,
                "",
                "",
                0,
                None,
                None,
                None,
                speaker_label,
                canonical_speaker,
                canonical_speakers_json,
                attribution,
                text_ja,
                text_en,
                text_zh,
                primary_text,
                script_id,
                volume_label,
                rel_offset,
                command_order,
                clip_order,
                context_label,
                search_text,
            )
        )

    event_rows = conn.execute(
        """
        SELECT
            e.game_id, e.asset_id, aa.wav_name, aa.wav_path, aa.exists_flag,
            aa.duration_ms, aa.sample_rate, aa.channels, e.role, e.command_name,
            e.object_name, e.kind, e.options, e.parameters_json, e.field_path,
            e.command_order, e.script_id, s.volume_label, s.block_offset
        FROM audio_events e
        JOIN scripts s ON s.script_id = e.script_id
        JOIN audio_assets aa ON aa.asset_id = e.asset_id
        WHERE e.asset_id IS NOT NULL
        ORDER BY e.event_id
        """
    ).fetchall()
    for row in event_rows:
        (
            game_id,
            asset_id,
            wav_name,
            wav_path,
            exists_flag,
            duration_ms,
            sample_rate,
            channels,
            role,
            command_name,
            object_name,
            kind,
            options,
            parameters_json,
            field_path,
            command_order,
            script_id,
            volume_label,
            rel_offset,
        ) = row
        if role in {"bgm", "sfx", "other_audio", "suffix_audio"}:
            item_type = role
            category = role
        else:
            item_type = "other_audio"
            category = "other_audio"
        parts = [object_name or command_name, f"kind {kind}" if kind is not None else None]
        if command_order is not None:
            parts.append(f"命令 {command_order}")
        if field_path:
            parts.append(field_path)
        context_label = " · ".join(str(part) for part in parts if part)
        context_label = f"{volume_label} @ {rel_offset:#x} · {context_label}"
        search_text = " ".join(
            part
            for part in (
                game_id,
                role,
                wav_name,
                command_name,
                object_name or "",
                field_path or "",
                volume_label,
                f"{rel_offset:#x}",
                f"kind {kind}" if kind is not None else "",
            )
            if part
        )
        catalog_rows.append(
            (
                game_id,
                item_type,
                category,
                0,
                None,
                None,
                asset_id,
                wav_name,
                wav_path,
                int(exists_flag),
                duration_ms,
                sample_rate,
                channels,
                "",
                "",
                "[]",
                "",
                "",
                "",
                "",
                "",
                script_id,
                volume_label,
                rel_offset,
                command_order,
                None,
                context_label,
                search_text,
            )
        )

    unreferenced = conn.execute(
        """
        SELECT
            aa.game_id, aa.asset_id, aa.wav_name, aa.wav_path, aa.exists_flag,
            aa.duration_ms, aa.sample_rate, aa.channels
        FROM audio_assets aa
        WHERE aa.total_usage_count = 0
        ORDER BY aa.asset_id
        """
    ).fetchall()
    for row in unreferenced:
        (
            game_id,
            asset_id,
            wav_name,
            wav_path,
            exists_flag,
            duration_ms,
            sample_rate,
            channels,
        ) = row
        if not exists_flag:
            item_type = "missing"
            category = "missing"
            context_label = "音频流存在于偏移表，但 WAV 解码文件缺失"
        elif channels == 2:
            item_type = "unreferenced"
            category = "unreferenced_stereo"
            context_label = "未被已解析脚本引用 · 立体声（BGM/音效候选）"
        else:
            item_type = "unreferenced"
            category = "unreferenced_mono"
            context_label = "未被已解析脚本引用 · 单声道（语音/音效候选）"
        search_text = " ".join(
            part
            for part in (
                game_id,
                category,
                wav_name,
                context_label,
            )
            if part
        )
        catalog_rows.append(
            (
                game_id,
                item_type,
                category,
                0,
                None,
                None,
                asset_id,
                wav_name,
                wav_path,
                int(exists_flag),
                duration_ms,
                sample_rate,
                channels,
                "",
                "",
                "[]",
                "",
                "",
                "",
                "",
                "",
                None,
                None,
                None,
                None,
                None,
                context_label,
                search_text,
            )
        )

    conn.executemany(
        """
        INSERT INTO catalog_items(
            game_id, item_type, category, safe_single, clip_id, dialogue_id, asset_id,
            wav_name, wav_path, exists_flag, duration_ms, sample_rate, channels,
            speaker_label, canonical_speaker, canonical_speakers_json, attribution,
            text_ja, text_en, text_zh, text_primary, script_id, script_volume,
            script_offset, command_order, clip_order, context_label, search_text
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        catalog_rows,
    )


def _finalize_assets_and_counts(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE INDEX idx_voice_clips_asset ON voice_clips(asset_id);
        CREATE INDEX idx_audio_events_asset ON audio_events(asset_id);
        """
    )
    conn.executescript(
        """
        UPDATE audio_assets SET
            voice_usage_count = COALESCE((
                SELECT COUNT(*) FROM voice_clips vc WHERE vc.asset_id = audio_assets.asset_id
            ), 0),
            bgm_usage_count = COALESCE((
                SELECT COUNT(*) FROM audio_events e
                WHERE e.asset_id = audio_assets.asset_id AND e.role = 'bgm'
            ), 0),
            sfx_usage_count = COALESCE((
                SELECT COUNT(*) FROM audio_events e
                WHERE e.asset_id = audio_assets.asset_id AND e.role = 'sfx'
            ), 0),
            other_usage_count = COALESCE((
                SELECT COUNT(*) FROM audio_events e
                WHERE e.asset_id = audio_assets.asset_id
                  AND e.role IN ('other_audio', 'suffix_audio')
            ), 0);

        UPDATE audio_assets SET total_usage_count =
            voice_usage_count + bgm_usage_count + sfx_usage_count + other_usage_count;

        UPDATE audio_assets SET category = CASE
            WHEN voice_usage_count > 0 THEN 'voice'
            WHEN bgm_usage_count > 0 THEN 'bgm'
            WHEN sfx_usage_count > 0 THEN 'sfx'
            WHEN other_usage_count > 0 THEN 'other_audio'
            WHEN exists_flag = 0 THEN 'missing'
            WHEN channels = 2 THEN 'unreferenced_stereo'
            WHEN channels IS NOT NULL THEN 'unreferenced_mono'
            ELSE 'unknown_audio'
        END;

        DELETE FROM character_counts;
        INSERT INTO character_counts(
            game_id, canonical_name, safe_count, group_count, untagged_count,
            placeholder_count, total_count
        )
        SELECT
            game_id,
            canonical_name,
            SUM(safe_count),
            SUM(group_count),
            SUM(untagged_count),
            SUM(placeholder_count),
            SUM(total_count)
        FROM (
            SELECT
                vc.game_id AS game_id,
                cc.canonical_speaker AS canonical_name,
                CASE WHEN vc.safe_single = 1 THEN 1 ELSE 0 END AS safe_count,
                CASE WHEN vc.category = 'voice_group' THEN 1 ELSE 0 END AS group_count,
                CASE WHEN vc.category = 'voice_untagged' THEN 1 ELSE 0 END AS untagged_count,
                0 AS placeholder_count,
                1 AS total_count
            FROM voice_clips vc
            JOIN clip_characters cc ON cc.clip_id = vc.clip_id
            UNION ALL
            SELECT
                vp.game_id AS game_id,
                pc.canonical_speaker AS canonical_name,
                0 AS safe_count,
                0 AS group_count,
                0 AS untagged_count,
                1 AS placeholder_count,
                1 AS total_count
            FROM voice_placeholders vp
            JOIN placeholder_characters pc ON pc.placeholder_id = vp.placeholder_id
        )
        GROUP BY game_id, canonical_name;
        """
    )
    conn.executescript(
        """
        CREATE INDEX idx_assets_game_category ON audio_assets(game_id, category);
        CREATE INDEX idx_scripts_game ON scripts(game_id, status);
        CREATE INDEX idx_voice_clips_script ON voice_clips(script_id);
        CREATE INDEX idx_clip_characters_name ON clip_characters(canonical_speaker, clip_id);
        CREATE INDEX idx_voice_placeholders_script ON voice_placeholders(script_id);
        CREATE INDEX idx_placeholder_characters_name ON placeholder_characters(canonical_speaker, placeholder_id);
        CREATE INDEX idx_audio_events_script ON audio_events(script_id);
        CREATE INDEX idx_catalog_game_category ON catalog_items(game_id, category);
        CREATE INDEX idx_catalog_asset ON catalog_items(asset_id, item_id);
        CREATE INDEX idx_catalog_script ON catalog_items(script_id, command_order, clip_order);
        CREATE INDEX idx_catalog_wav ON catalog_items(wav_name, item_id);
        """
    )


def _write_tsv_exports(db_path: Path) -> dict[str, Any]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    columns = (
        "item_id",
        "game_id",
        "category",
        "item_type",
        "safe_single",
        "wav_name",
        "speaker_label",
        "canonical_speaker",
        "canonical_speakers_json",
        "attribution",
        "duration_ms",
        "channels",
        "script_volume",
        "script_offset",
        "command_order",
        "clip_order",
        "context_label",
        "text_ja",
        "text_en",
        "text_zh",
    )

    def escape(value: Any) -> str:
        if value is None:
            return ""
        return str(value).replace("\t", " ").replace("\r", " ").replace("\n", "\\n")

    outputs: dict[str, Any] = {}
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        for game_id in PROFILES:
            out_path = DATA_DIR / f"{game_id}_voice_atlas.tsv"
            rows = conn.execute(
                f"""
                SELECT {', '.join(columns)} FROM catalog_items
                WHERE game_id = ?
                ORDER BY script_volume, script_offset, command_order, clip_order, item_id
                """,
                (game_id,),
            )
            count = 0
            with out_path.open("w", encoding="utf-8-sig", newline="") as stream:
                writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
                writer.writerow(columns)
                for row in rows:
                    item = _add_item_notes(dict(row))
                    writer.writerow([escape(item[name]) for name in columns])
                    count += 1
            outputs[out_path.name] = {"rows": count, "bytes": out_path.stat().st_size}
    return outputs


def build_database(
    db_path: Path | str = DEFAULT_DB,
    *,
    write_tsv: bool = True,
    progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = db_path.with_suffix(db_path.suffix + ".tmp")
    if tmp_path.exists():
        tmp_path.unlink()

    started = datetime.now().astimezone()
    conn = sqlite3.connect(tmp_path)
    conn.row_factory = sqlite3.Row
    _create_schema(conn)
    game_stats: dict[str, Any] = {}
    warnings: list[str] = []
    try:
        for profile in PROFILES.values():
            _progress(f"=== {profile.title} ===", progress)
            conn.execute(
                "INSERT INTO games VALUES (?,?,?,?,?,?)",
                (
                    profile.game_id,
                    profile.title,
                    profile.short_title,
                    profile.schema_name,
                    _json(list(profile.languages)),
                    len(profile.volume_paths),
                ),
            )
            if profile.format_kind == "fpd":
                fpd_result = fpd_format.populate_database(
                    conn,
                    profile,
                    progress=progress,
                    read_wav_info=_read_wav_info,
                    is_group_label=_is_group_label,
                )
                game_stats[profile.game_id] = fpd_result["stats"]
                warnings.extend(fpd_result["warnings"])
                continue
            sizes = [path.stat().st_size for path in profile.volumes]
            scripts, script_warnings = _logical_scripts(profile, sizes)
            warnings.extend(script_warnings)
            asset_info = _build_asset_tables(conn, profile, scripts, progress)
            warnings.extend(asset_info["warnings"])
            aliases, canonical_set = _character_config(profile)
            _progress(
                f"[{profile.short_title}] processing {len(scripts):,} authoritative scripts",
                progress,
            )
            aggregate: dict[str, Any] = {
                "scripts_total": len(scripts),
                "scripts_ok": 0,
                "scripts_error": 0,
                "voice_scripts": 0,
                "dialogues": 0,
                "voice_dialogues": 0,
                "voice_clips": 0,
                "voice_placeholders": 0,
                "sound_events": 0,
                "invariant_failures": 0,
                "unresolved_voice_assets": 0,
                "unresolved_command_assets": 0,
                "overlay_scripts": sum(1 for script in scripts if script["source_kind"] == "ruo1"),
                "base_scripts": sum(1 for script in scripts if script["source_kind"] == "rio"),
            }
            for index, script in enumerate(scripts, 1):
                result = _process_script(
                    conn, profile, script, asset_info, aliases, canonical_set
                )
                if result["status"] == "ok":
                    aggregate["scripts_ok"] += 1
                else:
                    aggregate["scripts_error"] += 1
                    warnings.append(
                        f"{profile.short_title}:{script['volume_label']}@{script['rel_offset']:#x}: "
                        f"{result['error']}"
                    )
                if result["voice_dialogue_count"]:
                    aggregate["voice_scripts"] += 1
                aggregate["dialogues"] += result["dialogue_count"]
                aggregate["voice_dialogues"] += result["voice_dialogue_count"]
                aggregate["voice_clips"] += result["voice_clip_count"]
                aggregate["voice_placeholders"] += result["voice_placeholder_count"]
                aggregate["sound_events"] += result["sound_event_count"]
                if not result["voice_invariant"]:
                    aggregate["invariant_failures"] += 1
                aggregate["unresolved_voice_assets"] += result["unresolved_voice_assets"]
                aggregate["unresolved_command_assets"] += result["unresolved_command_assets"]
                if index % 50 == 0 or index == len(scripts):
                    _progress(
                        f"[{profile.short_title}] scripts {index}/{len(scripts)} · "
                        f"voice clips {aggregate['voice_clips']:,}",
                        progress,
                    )
            aggregate.update(
                {
                    "assets_total": asset_info["asset_count"],
                    "wav_present": asset_info["wav_count"],
                    "wav_readable": asset_info["readable_count"],
                    "missing_stream_indices": asset_info["missing_indices"],
                }
            )
            game_stats[profile.game_id] = aggregate

        _finalize_assets_and_counts(conn)
        _populate_catalog(conn)
        conn.commit()

        category_counts = {
            f"{row['game_id']}:{row['category']}": row["count"]
            for row in conn.execute(
                "SELECT game_id, category, COUNT(*) AS count FROM catalog_items "
                "GROUP BY game_id, category"
            )
        }
        build_stats = {
            "schema_version": DB_SCHEMA_VERSION,
            "builder_version": BUILDER_VERSION,
            "built_at": started.isoformat(timespec="seconds"),
            "games": game_stats,
            "catalog_counts": category_counts,
            "warnings": warnings,
        }
        conn.executemany(
            "INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)",
            [
                ("schema_version", str(DB_SCHEMA_VERSION)),
                ("builder_version", BUILDER_VERSION),
                ("built_at", build_stats["built_at"]),
                ("build_stats", _json(build_stats)),
            ],
        )
        conn.commit()
        conn.execute("ANALYZE")
        conn.commit()
    finally:
        conn.close()

    os.replace(tmp_path, db_path)
    if write_tsv:
        _progress("writing TSV mapping tables", progress)
        build_stats["tsv_exports"] = _write_tsv_exports(db_path)
    audit = audit_database(db_path)
    build_stats["audit"] = audit
    with sqlite3.connect(db_path) as final_conn:
        final_conn.execute(
            "INSERT OR REPLACE INTO meta(key, value) VALUES ('audit_report', ?)",
            (_json(audit),),
        )
        final_conn.commit()
    report_path = DATA_DIR / "audit_report.json"
    report_path.write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")
    _progress(f"built {db_path}", progress)
    return build_stats


def connect(db_path: Path | str = DEFAULT_DB) -> sqlite3.Connection:
    conn = sqlite3.connect(Path(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def get_meta(db_path: Path | str = DEFAULT_DB) -> dict[str, Any]:
    with connect(db_path) as conn:
        rows = conn.execute("SELECT key, value FROM meta").fetchall()
        values: dict[str, Any] = {}
        for row in rows:
            if row["key"] in {"build_stats", "audit_report"}:
                values[row["key"]] = json.loads(row["value"])
            else:
                values[row["key"]] = row["value"]
        values["db_path"] = str(Path(db_path).resolve())
        values["db_bytes"] = Path(db_path).stat().st_size if Path(db_path).exists() else 0
        return values


def audit_database(db_path: Path | str = DEFAULT_DB) -> dict[str, Any]:
    with connect(db_path) as conn:
        by_game: dict[str, Any] = {}
        for game_id in PROFILES:
            script_counts = {
                row["status"]: row["count"]
                for row in conn.execute(
                    "SELECT status, COUNT(*) AS count FROM scripts WHERE game_id=? GROUP BY status",
                    (game_id,),
                )
            }
            category_counts = {
                row["category"]: row["count"]
                for row in conn.execute(
                    "SELECT category, COUNT(*) AS count FROM catalog_items "
                    "WHERE game_id=? GROUP BY category",
                    (game_id,),
                )
            }
            asset_total = conn.execute(
                "SELECT COUNT(*) FROM audio_assets WHERE game_id=?", (game_id,)
            ).fetchone()[0]
            asset_present = conn.execute(
                "SELECT COUNT(*) FROM audio_assets WHERE game_id=? AND exists_flag=1",
                (game_id,),
            ).fetchone()[0]
            unresolved_command_assets = conn.execute(
                "SELECT COUNT(*) FROM audio_events WHERE game_id=? "
                "AND asset_id IS NULL AND (resource_key IS NOT NULL OR is_play=1)",
                (game_id,),
            ).fetchone()[0]
            invariant_failures = conn.execute(
                "SELECT COUNT(*) FROM scripts WHERE game_id=? AND voice_invariant=0",
                (game_id,),
            ).fetchone()[0]
            missing_voice_assets = conn.execute(
                """
                SELECT COUNT(*) FROM voice_clips vc
                LEFT JOIN audio_assets aa ON aa.asset_id = vc.asset_id
                WHERE vc.game_id=? AND (aa.asset_id IS NULL OR aa.exists_flag=0)
                """,
                (game_id,),
            ).fetchone()[0]
            voice_placeholder_slots = conn.execute(
                "SELECT COUNT(*) FROM voice_placeholders WHERE game_id=?",
                (game_id,),
            ).fetchone()[0]
            catalog_uncovered_assets = conn.execute(
                """
                SELECT COUNT(*) FROM audio_assets aa
                WHERE aa.game_id=? AND NOT EXISTS (
                    SELECT 1 FROM catalog_items c WHERE c.asset_id = aa.asset_id
                )
                """,
                (game_id,),
            ).fetchone()[0]
            shared_audio = conn.execute(
                """
                SELECT COUNT(*) FROM (
                    SELECT vc.asset_id
                    FROM voice_clips vc
                    JOIN clip_characters cc ON cc.clip_id = vc.clip_id
                    WHERE vc.game_id=? AND vc.safe_single=1
                    GROUP BY vc.asset_id
                    HAVING COUNT(DISTINCT cc.canonical_speaker) > 1
                )
                """,
                (game_id,),
            ).fetchone()[0]
            untagged_dialogues = conn.execute(
                "SELECT COUNT(*) FROM dialogues WHERE game_id=? "
                "AND canonical_speakers_json LIKE '%(narration)%'",
                (game_id,),
            ).fetchone()[0]
            by_game[game_id] = {
                "scripts": script_counts,
                "categories": category_counts,
                "assets_total": asset_total,
                "assets_present": asset_present,
                "assets_missing": asset_total - asset_present,
                "voice_placeholders": voice_placeholder_slots,
                "invariant_failures": invariant_failures,
                "unresolved_command_assets": unresolved_command_assets,
                "missing_voice_assets": missing_voice_assets,
                "catalog_uncovered_assets": catalog_uncovered_assets,
                "shared_audio_across_safe_speakers": shared_audio,
                "untagged_dialogues": untagged_dialogues,
            }
        total_errors = sum(
            game["scripts"].get("error", 0) for game in by_game.values()
        )
        total_invariants = sum(game["invariant_failures"] for game in by_game.values())
        total_unresolved = sum(
            game["unresolved_command_assets"] for game in by_game.values()
        )
        total_voice_placeholders = sum(
            game["voice_placeholders"] for game in by_game.values()
        )
        total_missing_voice = sum(
            game["missing_voice_assets"] for game in by_game.values()
        )
        total_catalog_uncovered = sum(
            game["catalog_uncovered_assets"] for game in by_game.values()
        )
        return {
            "ok": (
                total_errors == 0
                and total_invariants == 0
                and total_unresolved == 0
                and total_missing_voice == 0
                and total_catalog_uncovered == 0
            ),
            "total_script_errors": total_errors,
            "total_invariant_failures": total_invariants,
            "total_unresolved_command_assets": total_unresolved,
            "total_voice_placeholders": total_voice_placeholders,
            "total_missing_voice_assets": total_missing_voice,
            "total_catalog_uncovered_assets": total_catalog_uncovered,
            "games": by_game,
        }


def _as_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [part for part in value.split(",") if part]
    return [str(part) for part in value if str(part)]


def _escape_like(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _where_clause(filters: Mapping[str, Any] | None) -> tuple[str, list[Any]]:
    filters = filters or {}
    clauses: list[str] = []
    params: list[Any] = []
    games = _as_list(filters.get("games") or filters.get("game"))
    games = [game for game in games if game and game != "all"]
    if games:
        clauses.append(f"c.game_id IN ({','.join('?' for _ in games)})")
        params.extend(games)
    categories = _as_list(filters.get("categories") or filters.get("category"))
    categories = [category for category in categories if category and category != "all"]
    if categories:
        wants_missing = "missing" in categories
        other_categories = [category for category in categories if category != "missing"]
        alternatives: list[str] = []
        if other_categories:
            alternatives.append(
                f"c.category IN ({','.join('?' for _ in other_categories)})"
            )
            params.extend(other_categories)
        if wants_missing:
            alternatives.append("(c.exists_flag = 0 AND c.category <> 'voice_placeholder')")
        clauses.append("(" + " OR ".join(alternatives) + ")")
    speakers = _as_list(filters.get("speakers") or filters.get("speaker"))
    if speakers:
        placeholders = ",".join("?" for _ in speakers)
        clauses.append(
            "((c.category <> 'voice_placeholder' AND EXISTS ("
            "SELECT 1 FROM clip_characters cc "
            "WHERE cc.clip_id = c.clip_id "
            f"AND cc.canonical_speaker IN ({placeholders}))) OR "
            "(c.category = 'voice_placeholder' AND EXISTS ("
            "SELECT 1 FROM voice_placeholders vp "
            "JOIN placeholder_characters pc ON pc.placeholder_id = vp.placeholder_id "
            "WHERE vp.game_id = c.game_id AND vp.dialogue_id = c.dialogue_id "
            "AND vp.clip_order = c.clip_order "
            f"AND pc.canonical_speaker IN ({placeholders}))))"
        )
        params.extend(speakers)
        params.extend(speakers)
    query = str(filters.get("q") or "").strip()
    for term in query.split():
        clauses.append("c.search_text LIKE ? ESCAPE '\\'")
        params.append(f"%{_escape_like(term)}%")
    if filters.get("safe_only"):
        clauses.append("c.safe_single = 1")
    if filters.get("asset_id") is not None:
        clauses.append("c.asset_id = ?")
        params.append(int(filters["asset_id"]))
    if filters.get("script_id") is not None:
        clauses.append("c.script_id = ?")
        params.append(int(filters["script_id"]))
    if filters.get("exclude_untagged"):
        clauses.append("c.category <> 'voice_untagged'")
    return (" WHERE " + " AND ".join(clauses)) if clauses else "", params


def _add_item_notes(item: dict[str, Any]) -> dict[str, Any]:
    note = ""
    if (
        item.get("category") in {"voice", "voice_group"}
        and not any(item.get(field) for field in ("text_ja", "text_en", "text_zh"))
    ):
        note = VOICE_NO_TEXT_NOTE
    item["source_note"] = note
    if note:
        label = str(item.get("context_label") or "").strip()
        if note not in label:
            item["context_label"] = f"{label} · {note}" if label else note
    return item


def _row_to_item(row: sqlite3.Row) -> dict[str, Any]:
    item = dict(row)
    try:
        item["canonical_speakers"] = json.loads(item.pop("canonical_speakers_json") or "[]")
    except Exception:
        item["canonical_speakers"] = []
    item["safe_single"] = bool(item.get("safe_single"))
    item["exists"] = bool(item.get("exists_flag"))
    return _add_item_notes(item)


def query_catalog(
    db_path: Path | str = DEFAULT_DB,
    filters: Mapping[str, Any] | None = None,
    *,
    sort: str = "default",
    limit: int = 60,
    offset: int = 0,
) -> dict[str, Any]:
    where, params = _where_clause(filters)
    order_map = {
        "default": (
            "CASE WHEN c.script_offset IS NULL THEN 1 ELSE 0 END, "
            "c.game_id, c.script_volume, c.script_offset, "
            "COALESCE(c.command_order, 2147483647), "
            "COALESCE(c.clip_order, 0), c.item_id"
        ),
        "duration_asc": "COALESCE(c.duration_ms, 2147483647), c.item_id",
        "duration_desc": "COALESCE(c.duration_ms, -1) DESC, c.item_id",
        "wav": "c.game_id, c.wav_name, c.item_id",
        "newest": "c.item_id DESC",
    }
    order = order_map.get(sort, order_map["default"])
    limit = max(1, min(int(limit), 250))
    offset = max(0, int(offset))
    with connect(db_path) as conn:
        total = conn.execute(f"SELECT COUNT(*) FROM catalog_items c{where}", params).fetchone()[0]
        rows = conn.execute(
            f"SELECT c.* FROM catalog_items c{where} ORDER BY {order} LIMIT ? OFFSET ?",
            [*params, limit, offset],
        ).fetchall()
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [_row_to_item(row) for row in rows],
    }


def get_filters(
    db_path: Path | str = DEFAULT_DB,
    *,
    games: Sequence[str] | None = None,
) -> dict[str, Any]:
    selected_games = [game for game in (games or []) if game in PROFILES] or list(PROFILES)
    placeholders = ",".join("?" for _ in selected_games)
    with connect(db_path) as conn:
        category_counts = {
            row["category"]: row["count"]
            for row in conn.execute(
                f"SELECT category, COUNT(*) AS count FROM catalog_items "
                f"WHERE game_id IN ({placeholders}) GROUP BY category",
                selected_games,
            )
        }
        missing_count = conn.execute(
            f"SELECT COUNT(*) FROM catalog_items "
            f"WHERE game_id IN ({placeholders}) AND exists_flag = 0 "
            "AND category <> 'voice_placeholder'",
            selected_games,
        ).fetchone()[0]
        character_rows = conn.execute(
            f"""
            SELECT canonical_name,
                   SUM(safe_count) AS safe_count,
                   SUM(group_count) AS group_count,
                   SUM(untagged_count) AS untagged_count,
                   SUM(placeholder_count) AS placeholder_count,
                   SUM(total_count) AS total_count
            FROM character_counts
            WHERE game_id IN ({placeholders})
            GROUP BY canonical_name
            HAVING SUM(total_count) > 0
            ORDER BY SUM(safe_count) DESC, SUM(total_count) DESC, canonical_name
            """,
            selected_games,
        ).fetchall()
        total_items = conn.execute(
            f"SELECT COUNT(*) FROM catalog_items WHERE game_id IN ({placeholders})",
            selected_games,
        ).fetchone()[0]
    return {
        "games": [
            {
                "game_id": game_id,
                "title": PROFILES[game_id].title,
                "short_title": PROFILES[game_id].short_title,
            }
            for game_id in PROFILES
        ],
        "selected_games": selected_games,
        "categories": [
            {
                "category": name,
                "count": missing_count if name == "missing" else category_counts.get(name, 0),
            }
            for name in CATEGORY_ORDER
        ],
        "characters": [dict(row) for row in character_rows],
        "total_items": total_items,
    }


def get_item_detail(
    db_path: Path | str = DEFAULT_DB,
    item_id: int = 0,
) -> dict[str, Any] | None:
    with connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM catalog_items WHERE item_id=?", (int(item_id),)
        ).fetchone()
        if row is None:
            return None
        item = _row_to_item(row)
        usages: list[dict[str, Any]] = []
        if item.get("asset_id") is not None:
            usages = [
                dict(usage)
                for usage in conn.execute(
                    """
                    SELECT item_id, category, speaker_label, canonical_speaker,
                           text_primary, script_volume, script_offset,
                           command_order, clip_order, context_label
                    FROM catalog_items
                    WHERE asset_id=? AND item_id<>?
                    ORDER BY item_id LIMIT 24
                    """,
                    (item["asset_id"], item["item_id"]),
                ).fetchall()
            ]
        item["other_usages"] = usages
        item["other_usage_count"] = len(usages)
        if item.get("asset_id") is not None:
            asset = conn.execute(
                "SELECT * FROM audio_assets WHERE asset_id=?", (item["asset_id"],)
            ).fetchone()
            item["asset"] = dict(asset) if asset else None
        else:
            item["asset"] = None
        if item.get("clip_id") is not None:
            clip = conn.execute(
                "SELECT * FROM voice_clips WHERE clip_id=?", (item["clip_id"],)
            ).fetchone()
            item["clip"] = dict(clip) if clip else None
            if clip:
                try:
                    item["track_ids"] = json.loads(clip["track_ids_json"] or "[]")
                except Exception:
                    item["track_ids"] = []
            else:
                item["track_ids"] = []
        else:
            item["clip"] = None
            item["track_ids"] = []
        return item


def _safe_folder_name(name: str, fallback: str = "_other") -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", name).strip(" .")
    return (cleaned[:80] or fallback)


def _export_group(item: Mapping[str, Any], organize: bool) -> str:
    if not organize:
        mapping = {
            "voice": "voice",
            "voice_group": "mixed",
            "voice_untagged": "untagged",
            "bgm": "bgm",
            "sfx": "sfx",
            "other_audio": "other_audio",
            "suffix_audio": "other_audio",
            "unreferenced_stereo": "unreferenced",
            "unreferenced_mono": "unreferenced",
            "missing": "missing",
        }
        return mapping.get(item["category"], "other")
    category = item["category"]
    if category == "voice":
        return _safe_folder_name(item.get("canonical_speaker") or item.get("speaker_label") or "")
    if category in {"voice_group", "voice_untagged"}:
        return "_mixed" if category == "voice_group" else "_untagged"
    if category in {"bgm", "sfx", "other_audio", "suffix_audio"}:
        return "bgm" if category == "bgm" else "sfx" if category == "sfx" else "other_audio"
    return "unreferenced"


def export_items(
    db_path: Path | str = DEFAULT_DB,
    filters: Mapping[str, Any] | None = None,
    *,
    options: Mapping[str, Any] | None = None,
    export_root: Path | str = DEFAULT_EXPORT_DIR,
) -> dict[str, Any]:
    options = dict(options or {})
    effective_filters = dict(filters or {})
    if options.get("safe_only"):
        effective_filters["safe_only"] = True
    where, params = _where_clause(effective_filters)
    with connect(db_path) as conn:
        rows = [
            _row_to_item(row)
            for row in conn.execute(
                f"""
                SELECT c.* FROM catalog_items c{where}
                ORDER BY c.game_id, c.script_volume, c.script_offset,
                         COALESCE(c.command_order,0), COALESCE(c.clip_order,0), c.item_id
                """,
                params,
            ).fetchall()
        ]
    if not rows:
        raise ValueError("当前筛选条件下没有可导出条目")

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    label = _safe_folder_name(str(options.get("label") or "export"), fallback="export")
    export_root = Path(export_root)
    export_root.mkdir(parents=True, exist_ok=True)
    out_dir = export_root / f"{stamp}_{label}"
    suffix = 1
    while out_dir.exists():
        suffix += 1
        out_dir = export_root / f"{stamp}_{label}_{suffix}"
    out_dir.mkdir(parents=True)

    organize = bool(options.get("organize_by_character", True))
    link_mode = str(options.get("link_mode") or "hardlink")
    file_groups: dict[str, set[str]] = defaultdict(set)
    rows_by_wav: dict[str, list[dict[str, Any]]] = defaultdict(list)
    selected_rows: list[dict[str, Any]] = []
    for item in rows:
        if not item.get("exists") or not item.get("wav_path"):
            continue
        source = ROOT / item["wav_path"]
        if not source.is_file():
            continue
        group = _export_group(item, organize)
        file_groups[item["wav_path"]].add(group)
        rows_by_wav[item["wav_path"]].append(item)
        selected_rows.append(item)

    linked = 0
    copied = 0
    shared_files = 0
    total_bytes = 0
    for wav_path, groups in sorted(file_groups.items()):
        item = rows_by_wav[wav_path][0]
        source = ROOT / wav_path
        if len(groups) == 1:
            group = next(iter(groups))
            destination = out_dir / group / item["wav_name"]
        else:
            destination = out_dir / "_shared" / item["wav_name"]
            shared_files += 1
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            continue
        if link_mode == "copy":
            shutil.copy2(source, destination)
            copied += 1
        else:
            try:
                os.link(source, destination)
                linked += 1
            except OSError:
                shutil.copy2(source, destination)
                copied += 1
        total_bytes += source.stat().st_size

    columns = (
        "item_id",
        "game_id",
        "category",
        "wav_name",
        "speaker_label",
        "canonical_speaker",
        "canonical_speakers_json",
        "attribution",
        "safe_single",
        "duration_ms",
        "script_volume",
        "script_offset",
        "command_order",
        "clip_order",
        "context_label",
        "text_ja",
        "text_en",
        "text_zh",
    )

    def tsv_cell(value: Any) -> str:
        if value is None:
            return ""
        if isinstance(value, (list, tuple)):
            value = " / ".join(str(part) for part in value)
        return str(value).replace("\t", " ").replace("\r", " ").replace("\n", "\\n")

    index_path = out_dir / "index.tsv"
    with index_path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(columns)
        for item in selected_rows:
            writer.writerow([tsv_cell(item.get(column)) for column in columns])

    try:
        directory_label = str(out_dir.relative_to(ROOT)).replace("\\", "/")
    except ValueError:
        directory_label = str(out_dir.resolve()).replace("\\", "/")
    manifest = {
        "schema": "muv-voice-atlas-export/v1",
        "exported_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "directory": directory_label,
        "filters": effective_filters,
        "options": {"organize_by_character": organize, "link_mode": link_mode},
        "matched_items": len(rows),
        "exported_items": len(selected_rows),
        "skipped_missing_items": len(rows) - len(selected_rows),
        "unique_wav_files": len(file_groups),
        "shared_wav_files": shared_files,
        "linked_files": linked,
        "copied_files": copied,
        "wav_bytes": total_bytes,
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    try:
        manifest["index_path"] = str(
            (out_dir / "index.tsv").relative_to(ROOT)
        ).replace("\\", "/")
    except ValueError:
        manifest["index_path"] = str((out_dir / "index.tsv").resolve()).replace("\\", "/")
    return manifest


def resolve_export_directory(relative_dir: str) -> Path:
    exports_root = DEFAULT_EXPORT_DIR.resolve()
    candidate = (ROOT / relative_dir).resolve()
    if candidate != exports_root and exports_root not in candidate.parents:
        raise ValueError("非法导出目录")
    return candidate


if __name__ == "__main__":
    stats = build_database()
    print(json.dumps(stats["audit"], ensure_ascii=False, indent=2))
