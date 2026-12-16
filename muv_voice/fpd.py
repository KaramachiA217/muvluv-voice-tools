from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import tempfile
import unicodedata
import xml.etree.ElementTree as ET
import zlib
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Callable, Sequence


SEED = b"11f32b0d98cfe8395fe4deeb75fff578"
KEY_SIGNATURE = bytes.fromhex("c745bf01234567c745c389abcdef")
KEY_TABLE_REFERENCE = re.compile(
    rb"(?:\x30\x84\x3b|\x42\x30\x84\x2b)(.{4})",
    re.S,
)
KEY_LENGTH = 65536
XOR_BLOCK_SIZE = KEY_LENGTH * 16
TE_VALUES_RVA = 0x29A090
TE_VALUES_SIZE = 4168
TE_SALT_RVA = 0x2B4F10
TE_SALT_SIZE = 0x4000
U32_MASK = 0xFFFFFFFF
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
FPD_GROUP_NAMES = {"ガヤ", "群衆", "民衆", "人々", "合成", "声援"}
FPD_AUXILIARY_SCENE_SUFFIXES = ("_dim_dummy", "_dim", "（原作退避）")
PLACEHOLDER_SPEAKER_CHARS = frozenset("―-ー_?？!！.…・ 　()（）[]【】「」『』\"'")


def _crc_table() -> list[int]:
    result = []
    for index in range(256):
        value = index
        for _ in range(8):
            value = (value >> 1) ^ (0xEDB88320 if value & 1 else 0)
        result.append(value & U32_MASK)
    return result


CRC_TABLE = _crc_table()


def _word(index: int) -> int:
    e = (CRC_TABLE[((index ^ 0x41000000) >> 24) & 0xFF] ^ 0x008C0434) & U32_MASK
    r = (
        CRC_TABLE[((index >> 16) ^ e) & 0xFF] ^ (e >> 8)
    ) & U32_MASK
    e = (
        CRC_TABLE[((index >> 8) ^ r) & 0xFF] ^ (r >> 8)
    ) & U32_MASK
    r = (CRC_TABLE[(index ^ e) & 0xFF] ^ (e >> 8)) & U32_MASK
    return (~r) & U32_MASK


MD5_STREAM = b"".join(
    hashlib.md5(SEED + _word(index).to_bytes(4, "big")).digest()
    for index in range(4096)
)


class PeImage:
    def __init__(self, data: bytes) -> None:
        self.data = data
        if len(data) < 0x40 or data[:2] != b"MZ":
            raise ValueError("not a PE image")
        pe_offset = struct.unpack_from("<I", data, 0x3C)[0]
        if data[pe_offset : pe_offset + 4] != b"PE\0\0":
            raise ValueError("missing PE signature")
        coff = pe_offset + 4
        section_count = struct.unpack_from("<H", data, coff + 2)[0]
        optional_size = struct.unpack_from("<H", data, coff + 16)[0]
        optional = coff + 20
        magic = struct.unpack_from("<H", data, optional)[0]
        if magic == 0x10B:
            pass
        elif magic != 0x20B:
            raise ValueError(f"unsupported PE optional-header magic {magic:#x}")
        self.size_of_headers = struct.unpack_from("<I", data, optional + 60)[0]
        section_offset = optional + optional_size
        self.sections: list[tuple[int, int, int, int]] = []
        for index in range(section_count):
            offset = section_offset + index * 40
            if offset + 40 > len(data):
                raise ValueError("truncated PE section table")
            virtual_size, virtual_address, raw_size, raw_offset = struct.unpack_from(
                "<IIII", data, offset + 8
            )
            self.sections.append(
                (virtual_address, virtual_size, raw_size, raw_offset)
            )

    def rva_to_offset(self, rva: int) -> int:
        if 0 <= rva < self.size_of_headers:
            return rva
        for virtual_address, virtual_size, raw_size, raw_offset in self.sections:
            span = max(virtual_size, raw_size)
            if virtual_address <= rva < virtual_address + span:
                delta = rva - virtual_address
                if delta >= raw_size:
                    raise ValueError(f"RVA {rva:#x} is not backed by file data")
                offset = raw_offset + delta
                if offset >= len(self.data):
                    raise ValueError(f"RVA {rva:#x} maps outside the PE file")
                return offset
        raise ValueError(f"unmapped RVA {rva:#x}")

    def read_rva(self, rva: int, size: int) -> bytes:
        offset = self.rva_to_offset(rva)
        if offset + size > len(self.data):
            raise ValueError(f"RVA range {rva:#x}+{size:#x} exceeds the PE file")
        return self.data[offset : offset + size]


class PeriodicXor:
    def __init__(self, key: bytes) -> None:
        if len(key) != KEY_LENGTH:
            raise ValueError(f"expected a {KEY_LENGTH}-byte key")
        self.key = key
        self.block = key * 16
        self.block_int = int.from_bytes(self.block, "big")

    def apply(self, data: bytes) -> bytes:
        if not data:
            return b""
        output = bytearray()
        for offset in range(0, len(data), XOR_BLOCK_SIZE):
            chunk = data[offset : offset + XOR_BLOCK_SIZE]
            key_int = (
                self.block_int
                if len(chunk) == XOR_BLOCK_SIZE
                else int.from_bytes(self.block[: len(chunk)], "big")
            )
            value = int.from_bytes(chunk, "big") ^ key_int
            output.extend(value.to_bytes(len(chunk), "big"))
        return bytes(output)


@dataclass(frozen=True)
class FpdEntry:
    index: int
    name: str
    offset: int
    size: int
    flags: int
    uncompressed_size: int = 0


@dataclass(frozen=True)
class FpdPack:
    pack_path: Path
    data_start: int
    entries: tuple[FpdEntry, ...]
    key: bytes
    version: int = 1


def load_fpd_key(executable_path: Path) -> bytes:
    executable = executable_path.read_bytes()
    search_from = 0
    found_signature = False
    found_reference = False
    image: PeImage | None = None
    while True:
        position = executable.find(KEY_SIGNATURE, search_from)
        if position < 0:
            break
        found_signature = True
        match = KEY_TABLE_REFERENCE.search(
            executable[position : position + 0x300]
        )
        if match is not None:
            found_reference = True
            table_rva = struct.unpack("<I", match.group(1))[0]
            if image is None:
                image = PeImage(executable)
            try:
                static_table = image.read_rva(table_rva, KEY_LENGTH)
            except ValueError:
                static_table = None
            if static_table is not None:
                return bytes(a ^ b for a, b in zip(static_table, MD5_STREAM))
        search_from = position + 1
    if not found_signature:
        raise ValueError(f"FPD key-generator signature not found in {executable_path}")
    if not found_reference:
        raise ValueError(f"FPD key-table reference not found in {executable_path}")
    raise ValueError(f"FPD key table is not mapped in {executable_path}")


def _safe_entry_name(raw_name: str) -> str:
    path = PurePosixPath(raw_name.replace("\\", "/"))
    if path.is_absolute() or ".." in path.parts or not path.parts:
        raise ValueError(f"unsafe FPD entry path: {raw_name!r}")
    return path.as_posix()


def parse_fpd_pack(pack_path: Path, key: bytes) -> FpdPack:
    pack_size = pack_path.stat().st_size
    with pack_path.open("rb") as stream:
        header = stream.read(0x38)
        if len(header) != 0x38 or header[:4] != b"FPD\0":
            raise ValueError(f"bad FPD header in {pack_path}")
        version, count, data_start = struct.unpack_from(">IQQ", header, 4)
        if version not in (1, 2):
            raise ValueError(f"unsupported FPD version {version}")
        if count <= 0 or data_start < 0x38 or data_start > pack_size:
            raise ValueError("invalid FPD directory bounds")
        encrypted_index = stream.read(data_start - 0x38)
    index = PeriodicXor(key).apply(encrypted_index)
    if count * 32 > len(index):
        raise ValueError("FPD entry count exceeds its index area")
    names_blob: bytes | None = None
    if version == 2:
        try:
            names_blob = zlib.decompress(index[count * 32 :])
        except zlib.error as error:
            raise ValueError("invalid FPD v2 compressed name table") from error
        if not names_blob:
            raise ValueError("empty FPD v2 name table")
    entries: list[FpdEntry] = []
    seen: set[str] = set()
    for entry_index in range(count):
        name_field, data_offset, size, flags_or_size = struct.unpack_from(
            ">QQQQ", index, entry_index * 32
        )
        if version == 1:
            flags = flags_or_size
            uncompressed_size = 0
            name_source = index
            relative_name = name_field - 0x38
        else:
            if names_blob is None:
                raise AssertionError("FPD v2 names were not initialized")
            flags = 0
            uncompressed_size = flags_or_size
            name_source = names_blob
            relative_name = name_field
        if relative_name < 0 or relative_name >= len(name_source):
            raise ValueError(f"invalid FPD name offset {name_field:#x}")
        end = name_source.find(
            b"\0",
            relative_name,
            min(len(name_source), relative_name + 4096),
        )
        if end < 0:
            raise ValueError(f"unterminated FPD entry name at {name_field:#x}")
        try:
            raw_name = name_source[relative_name:end].decode("utf-8")
        except UnicodeDecodeError as error:
            raise ValueError("invalid UTF-8 FPD entry name") from error
        name = _safe_entry_name(raw_name)
        if name in seen:
            raise ValueError(f"duplicate FPD entry name: {name}")
        seen.add(name)
        if flags != 0:
            raise ValueError(f"unsupported FPD entry flags {flags:#x} for {name}")
        if data_start + data_offset + size > pack_size:
            raise ValueError(f"FPD entry extends past the archive: {name}")
        entries.append(
            FpdEntry(
                entry_index,
                name,
                data_offset,
                size,
                flags,
                uncompressed_size,
            )
        )
    return FpdPack(pack_path, data_start, tuple(entries), key, version)


def load_pack(profile: Any) -> FpdPack:
    key = load_fpd_key(profile.executable_file)
    return parse_fpd_pack(profile.volumes[0], key)


def read_entry(
    pack: FpdPack,
    stream: Any,
    entry: FpdEntry,
    xor: PeriodicXor | None = None,
) -> bytes:
    stream.seek(pack.data_start + entry.offset)
    encrypted = stream.read(entry.size)
    if len(encrypted) != entry.size:
        raise ValueError(f"short FPD read for {entry.name}")
    plain = (xor or PeriodicXor(pack.key)).apply(encrypted)
    if entry.uncompressed_size:
        try:
            plain = zlib.decompress(plain)
        except zlib.error as error:
            raise ValueError(f"invalid zlib payload for {entry.name}") from error
        if len(plain) != entry.uncompressed_size:
            raise ValueError(
                f"unexpected uncompressed size for {entry.name}: "
                f"{len(plain)} != {entry.uncompressed_size}"
            )
    return plain


def normalize_ogg(data: bytes) -> bytes:
    if data[:4] != b"OggS":
        raise ValueError("decrypted FCD payload is not Ogg")
    offset = 0
    pages = 0
    while offset < len(data) and data[offset : offset + 4] == b"OggS":
        if offset + 27 > len(data):
            raise ValueError("short Ogg page")
        segments = data[offset + 26]
        table_end = offset + 27 + segments
        if table_end > len(data):
            raise ValueError("short Ogg segment table")
        size = 27 + segments + sum(data[offset + 27 : table_end])
        if offset + size > len(data):
            raise ValueError("truncated Ogg page")
        offset += size
        pages += 1
    if pages == 0:
        raise ValueError("no complete Ogg pages")
    if offset == len(data):
        return data
    trailing = data[offset:]
    if len(trailing) < 8 and all(value in (0, 10, 13, 32) for value in trailing):
        return data[:offset]
    raise ValueError(f"unexpected trailing bytes after Ogg: {len(trailing)}")


class TeFcdCipher:
    def __init__(
        self,
        dll_path: Path,
        values_rva: int = TE_VALUES_RVA,
        salt_rva: int = TE_SALT_RVA,
    ) -> None:
        image = PeImage(dll_path.read_bytes())
        self.values = struct.unpack(
            ">1042I", image.read_rva(values_rva, TE_VALUES_SIZE)
        )
        self.salt = image.read_rva(salt_rva, TE_SALT_SIZE)

    def decrypt(self, fcd: bytes) -> bytes:
        if fcd[:4] != b"FCD\0":
            raise ValueError("not an FCD file")
        version, count, body_offset = struct.unpack_from(">HHI", fcd, 4)
        if version != 2 or count != 1 or body_offset != 28:
            raise ValueError(f"unsupported TE FCD header: {version=} {count=} {body_offset=}")
        kind = struct.unpack_from(">I", fcd, 12)[0]
        if kind != 2:
            raise ValueError(f"unsupported TE FCD entry kind {kind}")

        key = hashlib.md5(fcd[16:28] + self.salt).digest()
        p = list(self.values[:18])
        source = self.values[18:]
        table = [0] * 268
        for block in range(4):
            table[block * 4 : block * 4 + 256] = source[
                block * 256 : (block + 1) * 256
            ]
        for index in range(18):
            start = index * 4 % 16
            p[index] ^= int.from_bytes(key[start : start + 4], "big")

        def f(value: int) -> int:
            return (
                (
                    (table[value >> 24] + table[4 + ((value >> 16) & 0xFF)])
                    & U32_MASK
                )
                ^ table[8 + ((value >> 8) & 0xFF)]
                ^ table[12 + (value & 0xFF)]
            ) & U32_MASK

        def encrypt_block(left: int, right: int) -> tuple[int, int]:
            for round_index in range(16):
                left = (left ^ p[round_index]) & U32_MASK
                right = (right ^ f(left)) & U32_MASK
                left, right = right, left
            left, right = right, left
            right = (right ^ p[16]) & U32_MASK
            left = (left ^ p[17]) & U32_MASK
            return left, right

        left = right = 0
        for index in range(0, 18, 2):
            left, right = encrypt_block(left, right)
            p[index], p[index + 1] = left, right
        for block in range(4):
            offset = block * 4
            for index in range(0, 256, 2):
                left, right = encrypt_block(left, right)
                table[offset + index] = left
                table[offset + index + 1] = right

        body = fcd[body_offset:]
        full = len(body) // 8 * 8
        output = bytearray()
        for offset in range(0, full, 8):
            left, right = struct.unpack_from(">II", body, offset)
            for round_index in range(17, 1, -1):
                left = (left ^ p[round_index]) & U32_MASK
                f_value = (
                    ((table[left >> 24] + table[4 + ((left >> 16) & 0xFF)]) & U32_MASK)
                    ^ table[8 + ((left >> 8) & 0xFF)]
                    ^ table[12 + (left & 0xFF)]
                ) & U32_MASK
                right = (right ^ f_value) & U32_MASK
                left, right = right, left
            left, right = right, left
            right = (right ^ p[1]) & U32_MASK
            left = (left ^ p[0]) & U32_MASK
            output.extend(struct.pack(">II", left, right))
        output.extend(body[full:])
        return bytes(output)


def decrypt_fcd(fcd: bytes, te_cipher: TeFcdCipher | None = None) -> bytes:
    if fcd[:4] != b"FCD\0":
        raise ValueError("not an FCD file")
    version, count, body_offset = struct.unpack_from(">HHI", fcd, 4)
    if count == 0:
        if body_offset > len(fcd):
            raise ValueError("FCD body offset exceeds the file")
        return fcd[body_offset:]
    if version != 2 or count != 1 or te_cipher is None:
        raise ValueError(f"unsupported FCD header: {version=} {count=} {body_offset=}")
    return te_cipher.decrypt(fcd)


def classify_audio(name: str) -> str | None:
    normalized = "/" + name.replace("\\", "/")
    if "/voice/" in normalized:
        return "voice"
    if "/bgm/" in normalized:
        return "bgm"
    if "/se/" in normalized:
        return "se"
    return None


def audio_entries(entries: Sequence[FpdEntry]) -> list[FpdEntry]:
    return [
        entry
        for entry in entries
        if entry.name.lower().endswith(".fcd")
        and classify_audio(entry.name) is not None
    ]


def scene_entries(
    entries: Sequence[FpdEntry],
    *,
    active_story_only: bool = False,
) -> list[FpdEntry]:
    selected = []
    for entry in entries:
        if not entry.name.lower().endswith(".xml"):
            continue
        parts = PurePosixPath(entry.name).parts
        if "scr" in parts and "localized" not in parts:
            if active_story_only:
                stem = PurePosixPath(entry.name).stem
                if stem == "__system__" or stem.endswith(
                    FPD_AUXILIARY_SCENE_SUFFIXES
                ):
                    continue
            selected.append(entry)
    return sorted(selected, key=lambda entry: _natural_key(entry.name))


def _natural_key(value: str) -> list[Any]:
    return [
        int(part) if part.isdigit() else part.casefold()
        for part in re.split(r"(\d+)", value)
    ]


def wav_name(profile: Any, entry: FpdEntry) -> str:
    return f"{profile.wav_prefix}{entry.index:05d}.wav"


def wav_rel_path(profile: Any, entry: FpdEntry) -> str:
    return f"{profile.wav_dir}/{wav_name(profile, entry)}"


def wav_path(profile: Any, entry: FpdEntry) -> Path:
    return profile.wav_root / wav_name(profile, entry)


def _progress(message: str, callback: Callable[[str], None] | None) -> None:
    if callback:
        callback(message)
    else:
        print(message, flush=True)


@dataclass
class _WorkerState:
    pack: Any
    key: bytes
    data_start: int
    vgmstream: str
    scratch_dir: Path
    te_cipher: TeFcdCipher | None


_WORKER_STATE: _WorkerState | None = None


def _init_decode_worker(
    pack_path: str,
    key: bytes,
    data_start: int,
    dll_path: str,
    vgmstream_path: str,
    scratch_dir: str,
    values_rva: int = TE_VALUES_RVA,
    salt_rva: int = TE_SALT_RVA,
) -> None:
    global _WORKER_STATE
    _WORKER_STATE = _WorkerState(
        pack=Path(pack_path).open("rb"),
        key=key,
        data_start=data_start,
        vgmstream=vgmstream_path,
        scratch_dir=Path(scratch_dir),
        te_cipher=(
            TeFcdCipher(Path(dll_path), values_rva, salt_rva)
            if dll_path
            else None
        ),
    )


def _looks_like_wav(path: Path) -> bool:
    try:
        if path.stat().st_size < 44:
            return False
        with path.open("rb") as stream:
            header = stream.read(12)
        return header[:4] == b"RIFF" and header[8:12] == b"WAVE"
    except OSError:
        return False


def _decode_fpd_batch(batch: Sequence[tuple[int, int, int, str]]) -> list[tuple[int, str | None]]:
    state = _WORKER_STATE
    if state is None:
        raise RuntimeError("FPD decode worker was not initialized")
    results: list[tuple[int, str | None]] = []
    input_path = state.scratch_dir / f"input_{os.getpid()}.ogg"
    xor = PeriodicXor(state.key)
    for entry_index, entry_offset, entry_size, target_text in batch:
        target = Path(target_text)
        output_path = target.parent / f".{target.name}.{os.getpid()}.tmp"
        try:
            state.pack.seek(state.data_start + entry_offset)
            encrypted = state.pack.read(entry_size)
            if len(encrypted) != entry_size:
                raise ValueError(f"short FPD read for entry {entry_index}")
            raw_fcd = xor.apply(encrypted)
            ogg = normalize_ogg(decrypt_fcd(raw_fcd, state.te_cipher))
            target.parent.mkdir(parents=True, exist_ok=True)
            input_path.write_bytes(ogg)
            if output_path.exists():
                output_path.unlink()
            completed = subprocess.run(
                [state.vgmstream, "-o", str(output_path), str(input_path)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                creationflags=CREATE_NO_WINDOW,
                timeout=180,
            )
            if completed.returncode != 0 or not _looks_like_wav(output_path):
                detail = completed.stderr.decode("utf-8", errors="replace").strip()
                raise RuntimeError(
                    f"vgmstream failed for entry {entry_index}: {detail or completed.returncode}"
                )
            os.replace(output_path, target)
            results.append((entry_index, None))
        except Exception as error:
            results.append((entry_index, f"{type(error).__name__}: {error}"))
        finally:
            for temporary in (input_path, output_path):
                try:
                    temporary.unlink()
                except FileNotFoundError:
                    pass
                except OSError:
                    pass
    return results


def decode_audio_entries(
    profile: Any,
    pack: FpdPack,
    entries: Sequence[FpdEntry],
    vgmstream_path: Path,
    *,
    workers: int,
    cache_dir: Path,
    progress: Callable[[str], None] | None = None,
) -> dict[int, str]:
    if not entries:
        return {}
    workers = max(1, int(workers))
    cache_dir.mkdir(parents=True, exist_ok=True)
    scratch = Path(
        tempfile.mkdtemp(prefix=f"fpd_{profile.game_id}_", dir=str(cache_dir))
    )
    ordered = sorted(entries, key=lambda entry: entry.size, reverse=True)
    batch_count = min(len(ordered), max(workers * 8, 1))
    batches: list[list[tuple[int, int, int, str]]] = [
        [] for _ in range(batch_count)
    ]
    for position, entry in enumerate(ordered):
        batches[position % batch_count].append(
            (
                entry.index,
                entry.offset,
                entry.size,
                str(wav_path(profile, entry)),
            )
        )
    init_args = (
        str(pack.pack_path),
        pack.key,
        pack.data_start,
        str(profile.codec_dll_file) if profile.codec_dll_file else "",
        str(vgmstream_path),
        str(scratch),
        int(getattr(profile, "fcd_values_rva", 0) or TE_VALUES_RVA),
        int(getattr(profile, "fcd_salt_rva", 0) or TE_SALT_RVA),
    )
    errors: dict[int, str] = {}
    completed_count = 0
    total = len(ordered)
    try:
        if workers == 1:
            _init_decode_worker(*init_args)
            results = []
            for batch in batches:
                results.extend(_decode_fpd_batch(batch))
                completed_count += len(batch)
                _progress(
                    f"[{profile.short_title}] decoded {completed_count:,}/{total:,} "
                    f"(failed {len(errors):,})",
                    progress,
                )
        else:
            with ProcessPoolExecutor(
                max_workers=min(workers, len(batches)),
                initializer=_init_decode_worker,
                initargs=init_args,
            ) as executor:
                futures = {
                    executor.submit(_decode_fpd_batch, batch): len(batch)
                    for batch in batches
                }
                results = []
                for future in as_completed(futures):
                    batch_results = future.result()
                    results.extend(batch_results)
                    completed_count += futures[future]
                    for entry_index, error in batch_results:
                        if error:
                            errors[entry_index] = error
                    _progress(
                        f"[{profile.short_title}] decoded {completed_count:,}/{total:,} "
                        f"(failed {len(errors):,})",
                        progress,
                    )
        for entry_index, error in results:
            if error:
                errors[entry_index] = error
    finally:
        state = _WORKER_STATE
        if state is not None:
            try:
                state.pack.close()
            except OSError:
                pass
        shutil.rmtree(scratch, ignore_errors=True)
    return errors


def voice_character_key(voice_id: str) -> str:
    parts = voice_id.split("_", 2)
    prefix = parts[0].strip()
    if prefix and not prefix.isdigit():
        return prefix
    if len(parts) < 2:
        return ""
    name = unicodedata.normalize("NFKC", parts[1]).strip()
    return name if name and not name.isdigit() else ""


def normalize_speaker_label(raw: str) -> str:
    label = re.sub(r"\s+", " ", unicodedata.normalize("NFKC", raw).strip())
    if not label or all(char in PLACEHOLDER_SPEAKER_CHARS for char in label):
        return ""
    return label


def split_speaker_labels(label: str) -> list[str]:
    parts = [part.strip() for part in label.split("・") if part.strip()]
    if len(parts) > 1:
        return list(dict.fromkeys(parts))
    return [label] if label else []


def is_group_speaker(
    label: str,
    canonical_speakers: Sequence[str],
    is_group_label: Callable[[str], bool],
) -> bool:
    return (
        len(canonical_speakers) > 1
        or bool(label)
        and (
            label in FPD_GROUP_NAMES
            or label.endswith(("メンバー", "中隊", "分隊"))
            or is_group_label(label)
        )
    )


def clean_text(raw: str) -> str:
    text = raw.replace("\\n", " ")
    text = re.sub(r"\\[A-Za-z_@][A-Za-z0-9_]*", "", text)
    return re.sub(r"\s+", " ", text).strip()


def _optional_int(value: str | None) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except ValueError:
        return None


def _parse_message_slots(attrs: Any) -> list[dict[str, Any]]:
    slots: list[tuple[str, str, str, str]] = []
    for suffix in ("", "1", "2", "3"):
        speaker = attrs.get(f"speaker{suffix}", "")
        text = attrs.get(f"text{suffix}", "")
        voice = attrs.get(f"voice{suffix}", "").strip()
        if speaker or text or voice:
            slots.append((suffix, speaker, text, voice))
    if not slots:
        return []

    voiced = [slot for slot in slots if slot[3]]
    if len(slots) > 1 and len(voiced) == 1 and voiced[0][0] == "":
        labels: list[str] = []
        for _suffix, speaker, _text, _voice in slots:
            label = normalize_speaker_label(speaker)
            if label and label != "声":
                labels.append(label)
        raw_parts = [text.strip() for _suffix, _speaker, text, _voice in slots if text.strip()]
        clean_parts = [
            cleaned
            for _suffix, _speaker, text, _voice in slots
            if (cleaned := clean_text(text))
        ]
        return [
            {
                "speaker": "・".join(dict.fromkeys(labels)),
                "voice_id": voiced[0][3],
                "text_raw": " / ".join(raw_parts),
                "text_clean": " / ".join(clean_parts),
                "force_group": True,
            }
        ]

    messages: list[dict[str, Any]] = []
    for _suffix, speaker, text, voice in slots:
        if not text and not voice:
            continue
        label = normalize_speaker_label(speaker)
        if label == "声":
            speaker = ""
        messages.append(
            {
                "speaker": speaker,
                "voice_id": voice,
                "text_raw": text,
                "text_clean": clean_text(text),
                "force_group": False,
            }
        )
    return messages


def _parse_scene(
    raw_xml: bytes,
    scene_order: int,
    *,
    multi_slot: bool = False,
) -> tuple[str, list[dict[str, Any]], list[dict[str, Any]]]:
    root = ET.fromstring(raw_xml)
    scene_label = root.attrib.get("label") or ""
    messages: list[dict[str, Any]] = []
    events: list[dict[str, Any]] = []
    element_order = 0
    for element in root.iter():
        attrs = element.attrib
        tag = element.tag
        if tag in ("message", "message_sync"):
            line_no = _optional_int(attrs.get("__line__"))
            if multi_slot:
                for parsed in _parse_message_slots(attrs):
                    messages.append(
                        {
                            "scene_order": scene_order,
                            "scene_label": scene_label,
                            "line_no": line_no,
                            "element_order": element_order,
                            **parsed,
                        }
                    )
                    element_order += 1
            else:
                messages.append(
                    {
                        "scene_order": scene_order,
                        "scene_label": scene_label,
                        "line_no": line_no,
                        "element_order": element_order,
                        "speaker": attrs.get("speaker", ""),
                        "voice_id": attrs.get("voice", ""),
                        "text_raw": attrs.get("text", ""),
                        "text_clean": clean_text(attrs.get("text", "")),
                    }
                )
                element_order += 1
        elif tag.startswith(("bgm_", "se_", "stop_all_")):
            events.append(
                {
                    "scene_order": scene_order,
                    "line_no": _optional_int(attrs.get("__line__")),
                    "element_order": element_order,
                    "event": tag,
                    "asset_key": attrs.get("id", ""),
                    "parameters": dict(attrs),
                }
            )
            element_order += 1
    return scene_label, messages, events


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def populate_database(
    conn: Any,
    profile: Any,
    *,
    progress: Callable[[str], None] | None = None,
    read_wav_info: Callable[[Path], dict[str, int] | None],
    is_group_label: Callable[[str], bool],
) -> dict[str, Any]:
    pack = load_pack(profile)
    warnings: list[str] = []
    asset_base = int(
        conn.execute("SELECT COALESCE(MAX(asset_id), 0) FROM audio_assets").fetchone()[0]
    )
    audio_records: list[dict[str, Any]] = []
    audio_lookup: dict[str, dict[str, dict[str, Any]]] = {
        "voice": {},
        "bgm": {},
        "se": {},
    }
    audio_rows: list[tuple[Any, ...]] = []
    wav_present = 0
    wav_readable = 0
    missing_indices: list[int] = []
    for entry in audio_entries(pack.entries):
        category = classify_audio(entry.name)
        if category is None:
            continue
        stem = PurePosixPath(entry.name).stem
        asset_id = asset_base + len(audio_records) + 1
        name = wav_name(profile, entry)
        rel_path = wav_rel_path(profile, entry)
        absolute_path = profile.wav_root / name
        exists = absolute_path.is_file()
        info = read_wav_info(absolute_path) if exists else None
        if exists:
            wav_present += 1
        else:
            missing_indices.append(entry.index)
        if info is not None:
            wav_readable += 1
        record = {
            "entry": entry,
            "category": category,
            "stem": stem,
            "asset_id": asset_id,
            "wav_name": name,
            "wav_path": rel_path,
            "exists": exists,
            "info": info,
        }
        audio_records.append(record)
        if stem in audio_lookup[category]:
            warnings.append(
                f"{profile.short_title}: duplicate {category} audio id {stem}; "
                f"keeping {audio_lookup[category][stem]['entry'].name}"
            )
        else:
            audio_lookup[category][stem] = record
        audio_rows.append(
            (
                asset_id,
                profile.game_id,
                1,
                entry.offset,
                pack.data_start + entry.offset,
                entry.index,
                name,
                rel_path,
                int(exists),
                info["sample_rate"] if info else None,
                info["channels"] if info else None,
                info["bits"] if info else None,
                info["frames"] if info else None,
                info["duration_ms"] if info else None,
            )
        )
    conn.executemany(
        """
        INSERT INTO audio_assets(
            asset_id, game_id, volume, rel_offset, global_offset, stream_index,
            wav_name, wav_path, exists_flag, sample_rate, channels, bits,
            frames, duration_ms
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        audio_rows,
    )

    active_story_only = bool(
        getattr(profile, "fpd_active_story_only", False)
    )
    scenes = scene_entries(
        pack.entries,
        active_story_only=active_story_only,
    )
    _progress(
        f"[{profile.short_title}] indexing {len(scenes):,} FPD scenes "
        f"and {len(audio_records):,} audio assets",
        progress,
    )
    script_ids: dict[int, int] = {}
    scene_stats: dict[int, dict[str, Any]] = {}
    messages: list[dict[str, Any]] = []
    events: list[dict[str, Any]] = []
    scripts_ok = 0
    scripts_error = 0
    volume_label = profile.volume_labels[0]
    xor = PeriodicXor(pack.key)
    with pack.pack_path.open("rb") as stream:
        for scene_order, entry in enumerate(scenes, 1):
            try:
                raw_xml = read_entry(pack, stream, entry, xor)
                scene_label, scene_messages, scene_events = _parse_scene(
                    raw_xml,
                    scene_order,
                    multi_slot=pack.version >= 2,
                )
            except Exception as error:
                scripts_error += 1
                message = f"{type(error).__name__}: {error}"
                warnings.append(f"{profile.short_title}:{entry.name}: {message}")
                conn.execute(
                    """
                    INSERT INTO scripts(
                        game_id, volume_label, volume_index, block_offset,
                        block_offset_hex, source_kind, overlay_offset, kana_hint,
                        status, error
                    ) VALUES (?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        profile.game_id,
                        volume_label,
                        1,
                        entry.offset,
                        f"{entry.offset:#x}",
                        "fpd",
                        None,
                        0,
                        "error",
                        message,
                    ),
                )
                script_ids[scene_order] = int(conn.execute("SELECT last_insert_rowid()").fetchone()[0])
                continue
            if not scene_label:
                scene_label = PurePosixPath(entry.name).stem
            for message in scene_messages:
                message["scene_label"] = scene_label
                message["scene_name"] = PurePosixPath(entry.name).stem
            for event in scene_events:
                event["scene_label"] = scene_label
                event["scene_name"] = PurePosixPath(entry.name).stem
            messages.extend(scene_messages)
            events.extend(scene_events)
            cursor = conn.execute(
                """
                INSERT INTO scripts(
                    game_id, volume_label, volume_index, block_offset,
                    block_offset_hex, source_kind, overlay_offset, kana_hint,
                    status, error
                ) VALUES (?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    profile.game_id,
                    volume_label,
                    1,
                    entry.offset,
                    f"{entry.offset:#x}",
                    "fpd",
                    None,
                    0,
                    "ok",
                    None,
                ),
            )
            script_ids[scene_order] = int(cursor.lastrowid)
            scene_stats[scene_order] = {
                "scene_name": PurePosixPath(entry.name).stem,
                "scene_label": scene_label,
                "command_count": len(scene_messages) + len(scene_events),
                "dialogue_count": 0,
                "voice_dialogue_count": 0,
                "voice_clip_count": 0,
                "sound_event_count": 0,
                "voice_invariant": True,
            }
            scripts_ok += 1

    aggregate = {
        "scripts_total": len(scenes),
        "scripts_ok": scripts_ok,
        "scripts_error": scripts_error,
        "voice_scripts": 0,
        "dialogues": 0,
        "voice_dialogues": 0,
        "voice_clips": 0,
        "voice_placeholders": 0,
        "sound_events": 0,
        "invariant_failures": 0,
        "unresolved_voice_assets": 0,
        "unresolved_command_assets": 0,
        "overlay_scripts": 0,
        "base_scripts": 0,
        "assets_total": len(audio_records),
        "wav_present": wav_present,
        "wav_readable": wav_readable,
        "missing_stream_indices": missing_indices,
    }
    voice_scripts: set[int] = set()
    for message in messages:
        scene_order = message["scene_order"]
        script_id = script_ids[scene_order]
        voice_id = message["voice_id"]
        raw_speaker = (message["speaker"] or "").strip()
        explicit_speaker = normalize_speaker_label(raw_speaker)
        character = voice_character_key(voice_id) if voice_id else ""
        if explicit_speaker:
            primary = explicit_speaker
            canonical = split_speaker_labels(explicit_speaker)
            source = "explicit"
        elif voice_id and character:
            primary = character
            canonical = [character]
            source = "placeholder_voice_id" if raw_speaker else "voice_id_character"
        elif voice_id:
            prefix = voice_id.split("_", 1)[0]
            primary = f"unknown:{prefix}"
            canonical = [primary]
            source = "unresolved"
        else:
            primary = "(narration)"
            canonical = ["(narration)"]
            source = "untagged"
        aliases = (
            [raw_speaker]
            if raw_speaker and explicit_speaker and raw_speaker != primary
            else []
        )
        dialogue_cursor = conn.execute(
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
                message["element_order"],
                message["line_no"],
                None,
                None,
                message["text_clean"],
                "",
                "",
                primary or None,
                _json(aliases),
                _json(canonical),
                _json([voice_id] if voice_id else []),
                int(bool(voice_id)),
            ),
        )
        dialogue_id = int(dialogue_cursor.lastrowid)
        stats = scene_stats[scene_order]
        stats["dialogue_count"] += 1
        aggregate["dialogues"] += 1
        if not voice_id:
            continue
        stats["voice_dialogue_count"] += 1
        aggregate["voice_dialogues"] += 1
        voice_scripts.add(scene_order)
        voice_record = audio_lookup["voice"].get(voice_id)
        if voice_record is None:
            stats["voice_invariant"] = False
            aggregate["unresolved_voice_assets"] += 1
            continue
        group_clip = bool(message.get("force_group")) or is_group_speaker(
            primary,
            canonical,
            is_group_label,
        )
        if source == "untagged":
            category = "voice_untagged"
            attribution = "untagged"
            safe_single = 0
            canonical_speakers = ["(narration)"]
        elif group_clip:
            category = "voice_group"
            attribution = "group_single_clip"
            safe_single = 0
            canonical_speakers = canonical
        else:
            category = "voice"
            attribution = source
            safe_single = 1
            canonical_speakers = canonical
        clip_cursor = conn.execute(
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
                dialogue_id,
                script_id,
                voice_record["asset_id"],
                0,
                1,
                voice_record["entry"].index,
                0,
                raw_speaker or primary,
                " / ".join(canonical_speakers),
                attribution,
                category,
                safe_single,
                _json(canonical_speakers),
                _json([voice_id]),
            ),
        )
        clip_id = int(clip_cursor.lastrowid)
        conn.executemany(
            "INSERT OR IGNORE INTO clip_characters(clip_id, canonical_speaker) VALUES (?,?)",
            [(clip_id, name) for name in canonical_speakers],
        )
        stats["voice_clip_count"] += 1
        aggregate["voice_clips"] += 1

    shared_safe_clips = conn.execute(
        """
        SELECT vc.clip_id
        FROM voice_clips vc
        JOIN clip_characters cc ON cc.clip_id = vc.clip_id
        WHERE vc.game_id = ? AND vc.safe_single = 1
          AND vc.asset_id IN (
              SELECT vc2.asset_id
              FROM voice_clips vc2
              JOIN clip_characters cc2 ON cc2.clip_id = vc2.clip_id
              WHERE vc2.game_id = ? AND vc2.safe_single = 1
              GROUP BY vc2.asset_id
              HAVING COUNT(DISTINCT cc2.canonical_speaker) > 1
          )
        """,
        (profile.game_id, profile.game_id),
    ).fetchall()
    if shared_safe_clips:
        conn.executemany(
            """
            UPDATE voice_clips
            SET attribution = 'shared_conflict',
                category = 'voice_group',
                safe_single = 0
            WHERE clip_id = ?
            """,
            [(row["clip_id"],) for row in shared_safe_clips],
        )
        warnings.append(
            f"{profile.short_title}: downgraded {len(shared_safe_clips)} "
            "clips reused across explicit speakers"
        )

    for event in events:
        scene_order = event["scene_order"]
        script_id = script_ids[scene_order]
        tag = event["event"]
        asset_key = event["asset_key"]
        category = "bgm" if tag.startswith("bgm_") else "se" if tag.startswith("se_") else None
        match = (
            audio_lookup[category].get(asset_key)
            if category is not None and asset_key
            else None
        )
        asset_id = match["asset_id"] if match else None
        is_play = int(tag.endswith("_play"))
        if category == "bgm":
            role = "bgm" if match else "bgm_control"
        elif category == "se":
            role = "sfx" if match else "sfx_control"
        else:
            role = "sound_control"
        if is_play and asset_id is None:
            aggregate["unresolved_command_assets"] += 1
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
                event["element_order"],
                event["line_no"],
                tag,
                asset_key or None,
                None,
                None,
                _json(event["parameters"]),
                "attributes.id" if asset_key else None,
                None,
                is_play,
                _json(
                    {
                        "scene": event["scene_name"],
                        "line_no": event["line_no"],
                        "element_order": event["element_order"],
                    }
                ),
            ),
        )
        scene_stats[scene_order]["sound_event_count"] += 1
        aggregate["sound_events"] += 1

    for scene_order, stats in scene_stats.items():
        script_id = script_ids[scene_order]
        invariant = bool(stats["voice_invariant"])
        if not invariant:
            aggregate["invariant_failures"] += 1
        conn.execute(
            """
            UPDATE scripts SET
                command_count=?, dialogue_count=?, voice_dialogue_count=?,
                voice_clip_count=?, voice_placeholder_count=0,
                suffix_audio_count=0, sound_event_count=?, voice_invariant=?
            WHERE script_id=?
            """,
            (
                stats["command_count"],
                stats["dialogue_count"],
                stats["voice_dialogue_count"],
                stats["voice_clip_count"],
                stats["sound_event_count"],
                int(invariant),
                script_id,
            ),
        )
    aggregate["voice_scripts"] = len(voice_scripts)
    return {"stats": aggregate, "warnings": warnings}
