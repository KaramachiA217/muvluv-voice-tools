from __future__ import annotations

import argparse
import json
import mmap
import os
import re
import shutil
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from . import core, fpd


ROOT = core.ROOT
CACHE_DIR = ROOT / "tools" / "cache"
CRSA_MAGIC = bytes.fromhex("00056e030100")
OOR_LINE_RE = re.compile(
    r"\.oor\s+(\d+)\s+found at offset\s+0x([0-9a-fA-F]+)"
    r"\s+\(size\s+0x([0-9a-fA-F]+)\)"
)
OOR_DONE_RE = re.compile(r"^done:\s+(\d+)\s+files", re.MULTILINE)
STEAM_FOLDER_NAMES = {
    "ml": ("Muv-Luv", "MuvLuv", "muvluv"),
    "mla": ("Muv-Luv Alternative", "MuvLuv Alternative", "muvluv-alternative"),
    "pf": ("Muv-Luv photonflowers", "Muv-Luv Photonflowers"),
    "pm": ("Muv-Luv photonmelodies", "Muv-Luv Photonmelodies"),
    "te": (
        "Muv-Luv Alternative Total Eclipse",
        "MuvLuv Alternative Total Eclipse",
    ),
    "tm": (
        "The Imperial Capital Burns",
        "Muv-Luv Alternative The Imperial Capital Burns",
        "MuvLuv Alternative The Imperial Capital Burns",
    ),
    "tda00": ("Muv-Luv UNLIMITED TDA00", "MuvLuv UNLIMITED TDA00"),
    "tda01": ("Muv-Luv UNLIMITED TDA01", "MuvLuv UNLIMITED TDA01"),
    "tda02": ("Muv-Luv UNLIMITED TDA02", "MuvLuv UNLIMITED TDA02"),
    "tda03": ("Muv-Luv UNLIMITED TDA03", "MuvLuv UNLIMITED TDA03"),
}
DEFAULT_WORKERS = min(8, os.cpu_count() or 4)
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class PrepareError(RuntimeError):
    pass


def _progress(message: str, callback: Callable[[str], None] | None = None) -> None:
    if callback:
        callback(message)
    else:
        print(message, flush=True)


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(path.name + ".tmp")
    tmp_path.write_text(
        json.dumps(value, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    os.replace(tmp_path, path)


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise PrepareError(f"Cannot read {path}: {error}") from error


def _first_tool(
    env_name: str,
    candidates: Sequence[Path],
    description: str,
) -> Path:
    configured = os.environ.get(env_name)
    if configured:
        tool = Path(configured).expanduser()
        if tool.is_file():
            return tool.resolve()
        raise PrepareError(f"{env_name} does not point to a file: {tool}")
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    expected = "\n  ".join(str(path) for path in candidates)
    raise PrepareError(
        f"{description} was not found. Set {env_name} or place it at one of:\n  {expected}"
    )


def find_oor_extractor() -> Path:
    return _first_tool(
        "MUV_VOICE_OOR_EXTRACTOR",
        (
            ROOT / "tools" / "decoders" / "win64" / "oor-extractor.exe",
            ROOT / "tools" / "decoders" / "oor-extractor.exe",
            ROOT
            / "tools"
            / "cache"
            / "bnnm-vgm-tools"
            / "misc"
            / "oor-extractor"
            / "oor-extractor.exe",
        ),
        "oor-extractor",
    )


def find_vgmstream() -> Path:
    return _first_tool(
        "MUV_VOICE_VGMSTREAM",
        (
            ROOT
            / "tools"
            / "decoders"
            / "win64"
            / "vgmstream"
            / "vgmstream-cli.exe",
            ROOT / "tools" / "decoders" / "win64" / "vgmstream-cli.exe",
            ROOT / "tools" / "decoders" / "vgmstream" / "vgmstream-cli.exe",
            ROOT
            / "tools"
            / "cache"
            / "vgmstream-r2168"
            / "win64"
            / "vgmstream-cli.exe",
        ),
        "vgmstream-cli",
    )


def link_games_root(
    games_root: Path,
    progress: Callable[[str], None] | None = None,
) -> list[Path]:
    games_root = Path(games_root).expanduser().resolve()
    if not games_root.is_dir():
        raise PrepareError(f"Games root is not a directory: {games_root}")
    children = {
        entry.name.casefold(): entry
        for entry in games_root.iterdir()
        if entry.is_dir()
    }
    created: list[Path] = []
    for game_id, folder_names in STEAM_FOLDER_NAMES.items():
        profile = core.PROFILES[game_id]
        source = next(
            (
                children[folder_name.casefold()]
                for folder_name in folder_names
                if folder_name.casefold() in children
            ),
            None,
        )
        if source is None:
            continue
        destination = (
            ROOT / profile.game_dir_path
            if profile.game_dir_path
            else (ROOT / profile.volume_paths[0]).parent
        )
        if destination.exists():
            continue
        destination.parent.mkdir(parents=True, exist_ok=True)
        if os.name == "nt":
            result = subprocess.run(
                ["cmd", "/c", "mklink", "/J", str(destination), str(source)],
                capture_output=True,
                text=True,
                errors="replace",
                creationflags=CREATE_NO_WINDOW,
            )
            if result.returncode != 0:
                raise PrepareError(
                    f"Cannot create junction {destination} -> {source}: "
                    f"{result.stderr.strip() or result.stdout.strip()}"
                )
        else:
            destination.symlink_to(source, target_is_directory=True)
        created.append(destination)
        _progress(f"linked {destination.relative_to(ROOT)} -> {source}", progress)
    return created


def validate_profile(profile: core.GameProfile) -> list[int]:
    sizes: list[int] = []
    missing: list[str] = []
    for path in profile.volumes:
        if not path.is_file():
            missing.append(str(path))
        else:
            sizes.append(path.stat().st_size)
    if profile.overlay_path and (
        profile.overlay_file is None or not profile.overlay_file.is_file()
    ):
        missing.append(str(ROOT / profile.overlay_path))
    if profile.executable_file is not None and not profile.executable_file.is_file():
        missing.append(str(profile.executable_file))
    if profile.codec_dll_file is not None and not profile.codec_dll_file.is_file():
        missing.append(str(profile.codec_dll_file))
    if missing:
        listing = "\n  ".join(missing)
        raise PrepareError(
            f"[{profile.short_title}] required game files are missing:\n  {listing}\n"
            "Place the game directory under local/games or pass --games-root."
        )
    return sizes


def scan_crsa_profile(profile: core.GameProfile) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    volume_order = {
        label: index for index, label in enumerate(profile.volume_labels)
    }
    for volume_index, path in enumerate(profile.volumes):
        label = profile.volume_labels[volume_index]
        with path.open("rb") as stream:
            mapping = mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ)
            try:
                cursor = 0
                while True:
                    offset = mapping.find(CRSA_MAGIC, cursor)
                    if offset < 0:
                        break
                    try:
                        record = core.read_crsa_record(path, offset)
                        text = record.plaintext.decode("utf-16-le", errors="ignore")
                        kana = sum(
                            1 for char in text if "\u3041" <= char <= "\u30ff"
                        )
                        brackets = text.count("\u3010") + text.count("\u300c")
                        rows.append(
                            {
                                "vol": label,
                                "off": int(offset),
                                "size": len(record.plaintext),
                                "kana": kana,
                                "brackets": brackets,
                            }
                        )
                    except Exception:
                        pass
                    cursor = offset + 1
            finally:
                mapping.close()
    rows.sort(key=lambda row: (volume_order[row["vol"]], row["off"]))
    if not rows:
        raise PrepareError(
            f"[{profile.short_title}] no CRSA scripts were found in the game volumes"
        )
    return rows


def _scan_sort_key(row: Mapping[str, Any]) -> tuple[str, int, int]:
    match = re.match(r"^(.*)-vol(\d+)$", str(row.get("vol", "")))
    if not match:
        return (str(row.get("vol", "")), 0, int(row.get("off", 0)))
    return (match.group(1), int(match.group(2)), int(row.get("off", 0)))


def ensure_crsa_scan(
    profile: core.GameProfile,
    *,
    refresh: bool = False,
    progress: Callable[[str], None] | None = None,
) -> int:
    scan_path = ROOT / profile.scan_json
    existing: list[dict[str, Any]] = []
    if scan_path.is_file() and not refresh:
        try:
            loaded = json.loads(scan_path.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                existing = [row for row in loaded if isinstance(row, dict)]
        except (OSError, ValueError):
            existing = []
    own_rows = [
        row
        for row in existing
        if str(row.get("vol", "")).startswith(profile.scan_prefix)
    ]
    if own_rows and not refresh:
        _progress(
            f"[{profile.short_title}] reusing CRSA scan ({len(own_rows):,} scripts)",
            progress,
        )
        return len(own_rows)

    _progress(f"[{profile.short_title}] scanning CRSA scripts", progress)
    scanned = scan_crsa_profile(profile)
    kept = [
        row
        for row in existing
        if not str(row.get("vol", "")).startswith(profile.scan_prefix)
    ]
    combined = sorted(kept + scanned, key=_scan_sort_key)
    _write_json(scan_path, combined)
    _progress(
        f"[{profile.short_title}] found {len(scanned):,} CRSA scripts",
        progress,
    )
    return len(scanned)


def parse_oor_output(
    output: str,
    volume_sizes: Sequence[int],
) -> dict[str, dict[str, int]]:
    current_volume = -1
    records: dict[int, dict[str, int]] = {}
    for raw_line in output.splitlines():
        line = raw_line.strip()
        if line.startswith("processing:"):
            current_volume += 1
            continue
        match = OOR_LINE_RE.search(line)
        if not match:
            continue
        if not 0 <= current_volume < len(volume_sizes):
            raise PrepareError("oor-extractor reported an unexpected volume boundary")
        stream_index = int(match.group(1))
        offset = int(match.group(2), 16)
        size = int(match.group(3), 16)
        if offset < 0 or size <= 0 or offset + size > volume_sizes[current_volume]:
            raise PrepareError(
                f"oor-extractor reported out-of-range stream {stream_index} "
                f"in volume {current_volume + 1}"
            )
        if stream_index in records:
            raise PrepareError(f"duplicate OOR stream index {stream_index}")
        records[stream_index] = {
            "vol": current_volume,
            "off": offset,
            "size": size,
        }
    if current_volume + 1 != len(volume_sizes):
        raise PrepareError(
            f"oor-extractor reported {current_volume + 1} volumes; "
            f"expected {len(volume_sizes)}"
        )
    if not records:
        raise PrepareError("oor-extractor found no audio streams")
    expected = set(range(len(records)))
    if set(records) != expected:
        raise PrepareError("OOR stream indexes are not contiguous from zero")
    done_match = OOR_DONE_RE.search(output)
    if done_match and int(done_match.group(1)) != len(records):
        raise PrepareError("oor-extractor completion count does not match parsed streams")
    return {str(index): records[index] for index in sorted(records)}


def scan_oor_profile(
    profile: core.GameProfile,
    oor_extractor: Path,
    progress: Callable[[str], None] | None = None,
) -> dict[str, dict[str, int]]:
    sizes = [path.stat().st_size for path in profile.volumes]
    command = [
        str(oor_extractor),
        "-v",
        "-M",
        "-s",
        "0xffffffff",
        *(str(path) for path in profile.volumes),
    ]
    _progress(f"[{profile.short_title}] scanning OOR streams", progress)
    result = subprocess.run(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        creationflags=CREATE_NO_WINDOW,
    )
    output = result.stdout.decode("ascii", errors="replace")
    if result.returncode != 0:
        lines = output.strip().splitlines()
        detail = lines[-1] if lines else ""
        raise PrepareError(
            f"oor-extractor failed for [{profile.short_title}] "
            f"with exit code {result.returncode}: {detail}"
        )
    manifest = parse_oor_output(output, sizes)
    _progress(
        f"[{profile.short_title}] found {len(manifest):,} OOR streams",
        progress,
    )
    return manifest


def build_offset_map(
    profile: core.GameProfile,
    manifest: Mapping[str, Mapping[str, int]],
) -> dict[str, Any]:
    if profile.offset_map_mode == "flat":
        flat: dict[str, int] = {}
        for index_text in sorted(manifest, key=int):
            record = manifest[index_text]
            offset_text = str(int(record["off"]))
            if offset_text in flat:
                raise PrepareError(
                    f"[{profile.short_title}] duplicate relative OOR offset "
                    f"{record['off']:#x} in flat offset map"
                )
            flat[offset_text] = int(index_text)
        return flat
    per_volume = {str(index): {} for index in range(len(profile.volumes))}
    for index_text in sorted(manifest, key=int):
        record = manifest[index_text]
        volume_index = str(int(record["vol"]))
        offset_text = str(int(record["off"]))
        per_volume[volume_index][offset_text] = int(index_text)
    return per_volume


def _manifest_path(profile: core.GameProfile) -> Path:
    return CACHE_DIR / f"oor_meta_{profile.game_id}.json"


def _normalize_manifest(
    profile: core.GameProfile,
    raw: Any,
) -> dict[str, dict[str, int]]:
    if not isinstance(raw, dict):
        raise PrepareError(f"Unexpected OOR manifest format for [{profile.short_title}]")
    volume_by_name = {
        path.name.casefold(): index for index, path in enumerate(profile.volumes)
    }
    normalized: dict[str, dict[str, int]] = {}
    for index_text, record in raw.items():
        if not isinstance(record, Mapping):
            raise PrepareError(f"Invalid OOR manifest row {index_text}")
        try:
            index = int(index_text)
            offset = int(record["off"])
            size = int(record["size"])
            if "vol" in record:
                volume = int(record["vol"])
            else:
                filename = Path(str(record["file"]).replace("\\", "/")).name.casefold()
                volume = volume_by_name[filename]
        except (KeyError, TypeError, ValueError) as error:
            raise PrepareError(f"Invalid OOR manifest row {index_text}: {error}") from error
        if (
            volume < 0
            or volume >= len(profile.volumes)
            or offset < 0
            or size <= 0
        ):
            raise PrepareError(f"Out-of-range OOR manifest row {index_text}")
        normalized[str(index)] = {
            "vol": volume,
            "off": offset,
            "size": size,
        }
    if set(normalized) != {str(index) for index in range(len(normalized))}:
        raise PrepareError("OOR manifest stream indexes are not contiguous from zero")
    return normalized


def _failure_path(profile: core.GameProfile) -> Path:
    return CACHE_DIR / f"decode_{profile.game_id}_failures.json"


def _load_failures(path: Path) -> dict[int, str]:
    if not path.is_file():
        return {}
    data = _read_json(path)
    if not isinstance(data, list):
        raise PrepareError(f"Unexpected decode failure format: {path}")
    failures: dict[int, str] = {}
    for item in data:
        if isinstance(item, int):
            failures[item] = ""
        elif isinstance(item, Mapping) and "index" in item:
            failures[int(item["index"])] = str(item.get("error", ""))
    return failures


def _indices_from_offset_map(value: Any) -> set[int]:
    indices: set[int] = set()
    if not isinstance(value, dict):
        raise PrepareError("Unexpected OOR offset index format")
    nested = bool(value) and all(isinstance(item, dict) for item in value.values())
    tables = value.values() if nested else (value,)
    for table in tables:
        for stream_index in table.values():
            indices.add(int(stream_index))
    return indices


def _wav_path(profile: core.GameProfile, stream_index: int) -> Path:
    return profile.wav_root / f"{profile.wav_prefix}{stream_index:05d}.wav"


class _BitReader:
    def __init__(self, data: bytes, bit_offset: int = 0) -> None:
        self.data = data
        self.pos = bit_offset

    def read(self, bits: int) -> int:
        if bits < 0 or self.pos + bits > len(self.data) * 8:
            raise ValueError("OOR bitstream ended early")
        value = 0
        for _ in range(bits):
            byte = self.data[self.pos // 8]
            value = (value << 1) | ((byte >> (7 - (self.pos % 8))) & 1)
            self.pos += 1
        return value

    def align(self) -> None:
        remainder = self.pos % 8
        if remainder:
            self.read(8 - remainder)


class _BitWriter:
    def __init__(self) -> None:
        self.bits: list[int] = []

    def write(self, bits: int, value: int) -> None:
        for shift in range(bits - 1, -1, -1):
            self.bits.append((value >> shift) & 1)

    def align(self) -> None:
        while len(self.bits) % 8:
            self.bits.append(0)

    def to_bytes(self) -> bytes:
        self.align()
        output = bytearray(len(self.bits) // 8)
        for index, bit in enumerate(self.bits):
            output[index // 8] |= bit << (7 - (index % 8))
        return bytes(output)


def _read_oor_page_header(
    reader: _BitReader,
) -> tuple[int, int, tuple[int, int, int, int] | None]:
    version = reader.read(2)
    if version not in (0, 1):
        raise ValueError("unsupported OOR page version")
    flags = reader.read(4)
    extra = None
    if version == 1:
        extra = (
            reader.read(2),
            reader.read(32),
            reader.read(32),
            reader.read(6),
        )
    return version, flags, extra


def _read_oor_size_header(reader: _BitReader) -> list[int]:
    vps_bits = reader.read(4)
    reader.read(1)
    packet_count = reader.read(8)
    bps_selector = reader.read(2)
    if bps_selector == 3:
        raise ValueError("unsupported OOR packet size selector")
    base_size = (
        0
        if bps_selector == 0
        else reader.read(8)
        if bps_selector == 1
        else reader.read(11)
    )
    variable = [reader.read(vps_bits) if vps_bits else 0 for _ in range(packet_count)]
    reader.align()
    return [base_size + size for size in variable]


def _encode_oor_audio_page(flags: int, sizes: Sequence[int]) -> bytes | None:
    if not sizes or len(sizes) > 255:
        return None
    vps_bits = max(1, max(sizes).bit_length())
    if vps_bits > 15:
        return None
    writer = _BitWriter()
    writer.write(2, 0)
    writer.write(4, flags)
    writer.write(4, vps_bits)
    writer.write(1, 0)
    writer.write(8, len(sizes))
    writer.write(2, 0)
    for size in sizes:
        writer.write(vps_bits, size)
    return writer.to_bytes()


def repack_oor_for_vgmstream(data: bytes) -> bytes | None:
    """Adapt valid OOR pages that exceed vgmstream's 159-packet or 512-byte page limits."""
    try:
        reader = _BitReader(data)
        first_version, first_flags, _first_extra = _read_oor_page_header(reader)
        if first_flags != 2 or reader.read(2) != 0:
            return None
        header_version = reader.read(2)
        if header_version != first_version or reader.read(3) == 0:
            return None
        sample_rate_selector = reader.read(2)
        if sample_rate_selector == 3:
            reader.read(8)
        if header_version == 1:
            reader.read(1 + 1 + 7 + 32 + 32)
        reader.read(4)
        reader.read(4)
        if reader.read(1) != 1:
            return None
        reader.align()

        setup_version, setup_flags, _setup_extra = _read_oor_page_header(reader)
        if setup_version != header_version or setup_flags != 0:
            return None
        setup_sizes = _read_oor_size_header(reader)
        if len(setup_sizes) != 2 or setup_sizes[0] != 1:
            return None
        audio_start = reader.pos // 8 + sum(setup_sizes)
        if audio_start > len(data):
            return None

        output = bytearray(data[:audio_start])
        cursor = audio_start
        last_page_length = 0
        changed = False
        saw_eos = False
        while cursor < len(data):
            page_start = cursor
            page_reader = _BitReader(data, cursor * 8)
            page_version, page_flags, _page_extra = _read_oor_page_header(page_reader)
            if page_version != header_version:
                return None
            sizes = _read_oor_size_header(page_reader)
            if not sizes:
                return None
            header_end = page_reader.pos // 8
            page_end = header_end + sum(sizes)
            if page_end > len(data):
                return None
            if len(sizes) >= 160:
                if page_version != 0 or page_flags & 0x0C:
                    return None
                packet_offset = header_end
                for start in range(0, len(sizes), 128):
                    chunk = sizes[start : start + 128]
                    final_chunk = start + len(chunk) == len(sizes)
                    chunk_flags = page_flags if final_chunk else (page_flags & ~1)
                    encoded = _encode_oor_audio_page(chunk_flags, chunk)
                    if encoded is None:
                        return None
                    chunk_bytes = sum(chunk)
                    output.extend(encoded)
                    output.extend(data[packet_offset : packet_offset + chunk_bytes])
                    packet_offset += chunk_bytes
                    last_page_length = len(encoded) + chunk_bytes
                changed = True
            else:
                output.extend(data[page_start:page_end])
                last_page_length = page_end - page_start
            cursor = page_end
            if page_flags & 1:
                saw_eos = True
                break
        if not saw_eos or cursor != len(data):
            return None
        if last_page_length < 512:
            output.extend(b"\x00" * (512 - last_page_length))
            changed = True
        return bytes(output) if changed else None
    except (IndexError, ValueError):
        return None


def _decode_streams(
    profile: core.GameProfile,
    manifest: Mapping[str, Mapping[str, int]],
    indices: Sequence[int],
    vgmstream: Path,
    failures_path: Path,
    recorded_failures: dict[int, str],
    *,
    workers: int,
    progress: Callable[[str], None] | None = None,
) -> dict[str, int]:
    if not indices:
        return {"decoded": 0, "failed": 0, "existing": 0, "known_failed": 0}
    profile.wav_root.mkdir(parents=True, exist_ok=True)
    tmp_root = (ROOT / "local" / "tmp").resolve()
    tmp_dir = (tmp_root / f"decode_{profile.game_id}_{os.getpid()}").resolve()
    if tmp_root not in tmp_dir.parents:
        raise PrepareError("Refusing to use a temporary directory outside local/tmp")
    if tmp_dir.exists():
        shutil.rmtree(tmp_dir)
    tmp_dir.mkdir(parents=True)

    thread_state = threading.local()
    opened_handles: list[Any] = []
    handles_lock = threading.Lock()

    def read_slice(volume_index: int, offset: int, size: int) -> bytes:
        handles = getattr(thread_state, "handles", None)
        if handles is None:
            handles = {}
            thread_state.handles = handles
        handle = handles.get(volume_index)
        if handle is None:
            handle = profile.volumes[volume_index].open("rb")
            handles[volume_index] = handle
            with handles_lock:
                opened_handles.append(handle)
        handle.seek(offset)
        data = handle.read(size)
        if len(data) != size:
            raise IOError(
                f"short read at volume {volume_index + 1} offset {offset:#x}"
            )
        return data

    def decode_one(stream_index: int) -> tuple[int, bool, str]:
        record = manifest[str(stream_index)]
        volume_index = int(record["vol"])
        offset = int(record["off"])
        size = int(record["size"])
        oor_path = tmp_dir / f"{stream_index:05d}.oor"
        wav_tmp = tmp_dir / f"{stream_index:05d}.wav"
        try:
            raw_oor = read_slice(volume_index, offset, size)

            def run_decoder(payload: bytes) -> tuple[subprocess.CompletedProcess[str], dict[str, int] | None]:
                oor_path.write_bytes(payload)
                if wav_tmp.exists():
                    wav_tmp.unlink()
                run = subprocess.run(
                    [str(vgmstream), "-o", str(wav_tmp), str(oor_path)],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    errors="replace",
                    creationflags=CREATE_NO_WINDOW,
                )
                info = (
                    core._read_wav_info(wav_tmp)
                    if run.returncode == 0 and wav_tmp.is_file()
                    else None
                )
                return run, info

            result, info = run_decoder(raw_oor)
            if result.returncode != 0 or not info or info.get("frames", 0) <= 0:
                adapted = repack_oor_for_vgmstream(raw_oor)
                if adapted is not None:
                    result, info = run_decoder(adapted)
            if result.returncode != 0 or not info or info.get("frames", 0) <= 0:
                lines = (result.stderr or result.stdout or "").strip().splitlines()
                detail = lines[-1] if lines else "decoder produced no valid WAV"
                return stream_index, False, f"rc={result.returncode}: {detail[:240]}"
            target = _wav_path(profile, stream_index)
            os.replace(wav_tmp, target)
            return stream_index, True, ""
        except Exception as error:
            return stream_index, False, f"{type(error).__name__}: {error}"
        finally:
            for temp_file in (oor_path, wav_tmp):
                try:
                    temp_file.unlink()
                except FileNotFoundError:
                    pass

    decoded = 0
    failed = 0
    current_failures: dict[int, str] = {}
    worker_count = max(1, min(int(workers), 32, len(indices)))
    _progress(
        f"[{profile.short_title}] decoding {len(indices):,} OOR streams "
        f"with {worker_count} workers",
        progress,
    )
    try:
        with ThreadPoolExecutor(max_workers=worker_count) as executor:
            futures = [executor.submit(decode_one, index) for index in indices]
            for completed, future in enumerate(as_completed(futures), 1):
                stream_index, ok, error = future.result()
                if ok:
                    decoded += 1
                else:
                    failed += 1
                    current_failures[stream_index] = error
                if completed % 100 == 0 or completed == len(indices):
                    _progress(
                        f"[{profile.short_title}] decoded {completed:,}/{len(indices):,} "
                        f"(ok {decoded:,}, failed {failed:,})",
                        progress,
                    )
    finally:
        for handle in opened_handles:
            try:
                handle.close()
            except OSError:
                pass
        shutil.rmtree(tmp_dir, ignore_errors=True)

    merged_failures = dict(recorded_failures)
    for index in indices:
        merged_failures.pop(index, None)
    merged_failures.update(current_failures)
    payload = [
        {"index": index, "error": merged_failures[index]}
        for index in sorted(merged_failures)
    ]
    _write_json(failures_path, payload)
    return {
        "decoded": decoded,
        "failed": failed,
        "existing": 0,
        "known_failed": 0,
    }


def _prepare_fpd_profile(
    profile: core.GameProfile,
    *,
    workers: int,
    refresh: bool,
    retry_failed: bool,
    progress: Callable[[str], None] | None,
) -> dict[str, Any]:
    del refresh
    pack = fpd.load_pack(profile)
    audio = fpd.audio_entries(pack.entries)
    script_count = len(
        fpd.scene_entries(
            pack.entries,
            active_story_only=bool(
                getattr(profile, "fpd_active_story_only", False)
            ),
        )
    )
    profile.wav_root.mkdir(parents=True, exist_ok=True)
    missing = [
        entry
        for entry in audio
        if core._read_wav_info(fpd.wav_path(profile, entry)) is None
    ]
    failures_path = _failure_path(profile)
    valid_indices = {entry.index for entry in audio}
    recorded = {
        index: error
        for index, error in _load_failures(failures_path).items()
        if index in valid_indices
    }
    pending = (
        missing
        if retry_failed
        else [entry for entry in missing if entry.index not in recorded]
    )
    decode_errors: dict[int, str] = {}
    if pending:
        vgmstream = find_vgmstream()
        _progress(
            f"[{profile.short_title}] decoding {len(pending):,} FPD audio files "
            f"with {max(1, int(workers))} workers",
            progress,
        )
        decode_errors = fpd.decode_audio_entries(
            profile,
            pack,
            pending,
            vgmstream,
            workers=workers,
            cache_dir=CACHE_DIR,
            progress=progress,
        )
    merged = dict(recorded)
    for entry in pending:
        merged.pop(entry.index, None)
    merged.update(decode_errors)
    _write_json(
        failures_path,
        [{"index": index, "error": merged[index]} for index in sorted(merged)],
    )
    final_missing = [
        entry
        for entry in audio
        if core._read_wav_info(fpd.wav_path(profile, entry)) is None
    ]
    _progress(
        f"[{profile.short_title}] ready: {script_count:,} scripts, "
        f"{len(audio):,} streams, {len(final_missing):,} undecoded",
        progress,
    )
    return {
        "scripts": script_count,
        "streams": len(audio),
        "decoded": len(pending) - len(decode_errors),
        "decode_failed": len(decode_errors),
        "undecoded": len(final_missing),
    }


def prepare_profile(
    game_id: str,
    *,
    workers: int = DEFAULT_WORKERS,
    refresh: bool = False,
    retry_failed: bool = False,
    progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    if game_id not in core.PROFILES:
        raise PrepareError(f"Unknown game profile: {game_id}")
    profile = core.PROFILES[game_id]
    validate_profile(profile)
    if profile.format_kind == "fpd":
        return _prepare_fpd_profile(
            profile,
            workers=workers,
            refresh=refresh,
            retry_failed=retry_failed,
            progress=progress,
        )
    script_count = ensure_crsa_scan(profile, refresh=refresh, progress=progress)

    manifest_path = _manifest_path(profile)
    offset_map_path = ROOT / profile.offset_map_path
    manifest: dict[str, dict[str, int]] | None = None
    offset_map: Any = None
    if manifest_path.is_file() and not refresh:
        manifest = _normalize_manifest(profile, _read_json(manifest_path))
    if offset_map_path.is_file() and not refresh:
        offset_map = _read_json(offset_map_path)

    if offset_map is None:
        indices: set[int] | None = None
        missing_from_index: list[int] = []
    else:
        indices = _indices_from_offset_map(offset_map)
        missing_from_index = [
            index for index in sorted(indices) if not _wav_path(profile, index).is_file()
        ]

    if manifest is None and (offset_map is None or missing_from_index):
        oor_extractor = find_oor_extractor()
        manifest = scan_oor_profile(profile, oor_extractor, progress=progress)
        _write_json(manifest_path, manifest)
    if offset_map is None:
        if manifest is None:
            raise PrepareError(f"[{profile.short_title}] OOR manifest is unavailable")
        offset_map = build_offset_map(profile, manifest)
        _write_json(offset_map_path, offset_map)

    if manifest is not None:
        all_indices = sorted(int(index) for index in manifest)
    else:
        all_indices = sorted(_indices_from_offset_map(offset_map))
    missing_indices = [
        index for index in all_indices if not _wav_path(profile, index).is_file()
    ]
    failures_path = _failure_path(profile)
    recorded_failures = _load_failures(failures_path)
    if retry_failed:
        pending = missing_indices
    else:
        pending = [
            index for index in missing_indices if index not in recorded_failures
        ]
    decode_stats = {"decoded": 0, "failed": 0}
    if pending:
        if manifest is None:
            raise PrepareError(
                f"[{profile.short_title}] cannot decode missing WAV files without "
                f"the OOR manifest; run with --refresh"
            )
        vgmstream = find_vgmstream()
        decode_stats = _decode_streams(
            profile,
            manifest,
            pending,
            vgmstream,
            failures_path,
            recorded_failures,
            workers=workers,
            progress=progress,
        )

    final_missing = [
        index for index in all_indices if not _wav_path(profile, index).is_file()
    ]
    _progress(
        f"[{profile.short_title}] ready: {script_count:,} scripts, "
        f"{len(all_indices):,} streams, {len(final_missing):,} undecoded",
        progress,
    )
    return {
        "scripts": script_count,
        "streams": len(all_indices),
        "decoded": int(decode_stats.get("decoded", 0)),
        "decode_failed": int(decode_stats.get("failed", 0)),
        "undecoded": len(final_missing),
    }


def prepare_all(
    games: Sequence[str] | None = None,
    *,
    workers: int = DEFAULT_WORKERS,
    build: bool = True,
    refresh: bool = False,
    retry_failed: bool = False,
    progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    selected = list(games or core.PROFILES)
    unknown = [game_id for game_id in selected if game_id not in core.PROFILES]
    if unknown:
        raise PrepareError(f"Unknown game profiles: {', '.join(unknown)}")
    if build and set(selected) != set(core.PROFILES):
        raise PrepareError(
            "All profiles must be prepared before building the combined database; "
            "use --skip-build to prepare a subset only."
        )
    profile_stats: dict[str, Any] = {}
    for game_id in selected:
        profile_stats[game_id] = prepare_profile(
            game_id,
            workers=workers,
            refresh=refresh,
            retry_failed=retry_failed,
            progress=progress,
        )
    if not build:
        return {"profiles": profile_stats}
    stats = core.build_database(progress=progress)
    stats["prepare"] = profile_stats
    return stats


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Prepare local rUGP CRSA scans, FPD packs, decoded WAV files, "
            "and the SQLite atlas from read-only game archives."
        )
    )
    parser.add_argument(
        "--games-root",
        type=Path,
        help="Directory containing the supported Steam game folders; creates local/games junctions.",
    )
    parser.add_argument(
        "--games",
        default="all",
        help=(
            "Comma-separated profiles: "
            f"{','.join(core.PROFILES)} (default: all)."
        ),
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=DEFAULT_WORKERS,
        help=f"Parallel decoder workers (default: {DEFAULT_WORKERS}).",
    )
    parser.add_argument(
        "--skip-build",
        action="store_true",
        help="Prepare selected profiles only and skip SQLite/TSV build.",
    )
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="Re-scan CRSA and OOR metadata even when cached tables exist.",
    )
    parser.add_argument(
        "--retry-failed",
        action="store_true",
        help="Retry streams previously recorded in decode_*_failures.json.",
    )
    args = parser.parse_args(argv)
    games = (
        list(core.PROFILES)
        if args.games.strip().lower() == "all"
        else [part.strip() for part in args.games.split(",") if part.strip()]
    )
    try:
        if args.games_root:
            link_games_root(args.games_root)
        stats = prepare_all(
            games,
            workers=args.workers,
            build=not args.skip_build,
            refresh=args.refresh,
            retry_failed=args.retry_failed,
        )
    except PrepareError as error:
        print(f"prepare failed: {error}", file=sys.stderr)
        return 1
    if "audit" in stats:
        audit = stats["audit"]
        print(
            "prepare complete: audit ok="
            f"{audit.get('ok')} placeholders={audit.get('total_voice_placeholders')} "
            f"missing_voice={audit.get('total_missing_voice_assets')}"
        )
        if not audit.get("ok"):
            return 2
    else:
        print(json.dumps(stats, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
