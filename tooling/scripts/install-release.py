#!/usr/bin/env python3
"""Verify, back up, and flash a frozen T440W Android release."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import zlib
from datetime import datetime, timezone
from typing import Any

import t440w_install_lib as install


REPO_ROOT = Path(__file__).resolve().parents[2]
EDL = REPO_ROOT / "tooling/scripts/edl"
SECTOR_SIZE = 512
GPT_SIGNATURE = b"EFI PART"
READ_GPT_SECTORS = 34
RELEASE_REPOSITORY = "ambercaravalho/tcl-flip-4-android"
QUICK_CHECK_MAX_SIZE = 16 * 1024 * 1024
MIN_PYTHON = (3, 11)
SPACE_MARGIN = 1024 ** 3
DEFAULT_BACKUP_DIR_NAME = "T440W-backups"
EDL_BYTES_PER_SECOND = 35 * 1000 * 1000
UNTESTED_FEATURES = (
    "telephony, cameras, Bluetooth, carrier behavior and broad app compatibility"
)
EDL_ENTRY_PROMPT = (
    "Put the T440W in EDL mode:\n"
    "  - if Android is running and ADB is authorized: adb reboot edl\n"
    "  - otherwise: power off, hold both volume keys, and connect USB\n"
    "Then press Enter."
)
NOTHING_CHANGED = "nothing was changed"
MODIFIED_PHONE_PHRASE = "BACK UP MODIFIED PHONE"


def ask(prompt: str, *, on_end: str = NOTHING_CHANGED) -> str:
    """Read one answer; end of input or Ctrl-C aborts with a plain message."""
    try:
        return input(prompt)
    except (EOFError, KeyboardInterrupt):
        print()
        raise SystemExit(f"aborted: input ended; {on_end}") from None


def format_size(size: int) -> str:
    if size >= 1024 ** 3:
        return f"{size / (1024 ** 3):.2f} GiB"
    return f"{size / (1024 ** 2):.1f} MiB"


def sha256_file(path: Path, *, progress_label: str | None = None) -> str:
    digest = hashlib.sha256()
    processed = 0
    next_report = 1024 * 1024 * 1024
    total = path.stat().st_size
    if progress_label is not None:
        print(f">> Hashing {progress_label}: {format_size(total)}", flush=True)
    with path.open("rb") as source:
        while chunk := source.read(8 * 1024 * 1024):
            digest.update(chunk)
            processed += len(chunk)
            if progress_label is not None and processed >= next_report:
                print(
                    f"   {processed / (1024 ** 3):.1f} / "
                    f"{total / (1024 ** 3):.1f} GiB",
                    flush=True,
                )
                next_report += 1024 * 1024 * 1024
    return digest.hexdigest()


def load_json(path: Path) -> dict[str, Any]:
    # SECURITY-REVIEW: release/receipt JSON is untrusted input; callers validate
    # its schema, allowlisted names, sizes, hashes, and numeric ranges before use.
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SystemExit(f"error: cannot read JSON {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise SystemExit(f"error: expected a JSON object in {path}")
    return value


def require_hex_digest(value: Any, label: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
        raise SystemExit(f"error: {label} must be a lowercase SHA-256")
    return value


def require_positive_int(value: Any, label: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        raise SystemExit(f"error: {label} must be a positive integer")
    return value


def validate_manifest(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    if manifest.get("schema") != 1 or manifest.get("release") != "v0.1.0":
        raise SystemExit("error: unsupported release manifest")
    device = manifest.get("device")
    loader = manifest.get("loader")
    assets = manifest.get("assets")
    if not isinstance(device, dict) or not isinstance(loader, dict):
        raise SystemExit("error: manifest device/loader object missing")
    if not isinstance(assets, list) or len(assets) != 8:
        raise SystemExit("error: v0.1.0 manifest must contain exactly 8 assets")
    if device.get("model") != "T440W":
        raise SystemExit("error: manifest does not target T440W")
    if device.get("hwid") != "0x002980e100420071":
        raise SystemExit("error: unexpected manifest HWID")
    if device.get("target_slot") != "b":
        raise SystemExit("error: v0.1.0 must target slot B")
    if device.get("sector_size") != SECTOR_SIZE:
        raise SystemExit("error: unsupported sector size")
    require_positive_int(device.get("total_sectors"), "device.total_sectors")
    require_positive_int(device.get("super_sectors"), "device.super_sectors")
    require_hex_digest(
        device.get("gpt_geometry_sha256"), "device.gpt_geometry_sha256"
    )
    require_hex_digest(loader.get("sha256"), "loader.sha256")
    if loader.get("path") != "tooling/loader/flip-4-edl.bin":
        raise SystemExit("error: unexpected loader path")

    names: set[str] = set()
    targets: set[str] = set()
    ranges: list[tuple[int, int, str]] = []
    kinds = ("payload", "metadata", "verification")
    seen_kind = 0
    for index, raw in enumerate(assets):
        if not isinstance(raw, dict):
            raise SystemExit(f"error: assets[{index}] is not an object")
        name = raw.get("name")
        source = raw.get("source")
        target = raw.get("target")
        kind = raw.get("kind")
        if (
            not isinstance(name, str)
            or Path(name).name != name
            or name in names
            or not name.endswith(".img")
        ):
            raise SystemExit(f"error: unsafe or duplicate asset name {name!r}")
        if not isinstance(source, str) or Path(source).is_absolute() or ".." in Path(source).parts:
            raise SystemExit(f"error: unsafe source path for {name}")
        if (
            not isinstance(target, str)
            or not re.fullmatch(r"[a-z0-9_]+", target)
            or target in targets
        ):
            raise SystemExit(f"error: unsafe target name for {name}")
        if kind not in kinds:
            raise SystemExit(f"error: unsupported kind for {name}")
        kind_number = kinds.index(kind)
        if kind_number < seen_kind:
            raise SystemExit("error: manifest write order regresses from metadata")
        seen_kind = kind_number
        size = require_positive_int(raw.get("size"), f"{name}.size")
        lba = require_positive_int(raw.get("raw_lba"), f"{name}.raw_lba")
        sectors = require_positive_int(raw.get("sectors"), f"{name}.sectors")
        if size != sectors * SECTOR_SIZE:
            raise SystemExit(f"error: {name} size does not equal its raw range")
        require_hex_digest(raw.get("sha256"), f"{name}.sha256")
        end = lba + sectors
        for other_start, other_end, other_name in ranges:
            if max(lba, other_start) < min(end, other_end):
                raise SystemExit(
                    f"error: {name} overlaps {other_name} in the manifest"
                )
        ranges.append((lba, end, name))
        names.add(name)
        targets.add(target)
    if assets[-1].get("target") != "vbmeta_b":
        raise SystemExit("error: top-level vbmeta must be written last")
    return assets


def resolve_repo_path(relative: str) -> Path:
    path = (REPO_ROOT / relative).resolve()
    try:
        path.relative_to(REPO_ROOT.resolve())
    except ValueError as exc:
        raise SystemExit(f"error: path escapes repository: {relative}") from exc
    return path


def verify_loader(manifest: dict[str, Any]) -> Path:
    loader_info = manifest["loader"]
    loader = resolve_repo_path(loader_info["path"])
    if not loader.is_file():
        raise SystemExit(f"error: missing EDL loader: {loader}")
    actual = sha256_file(loader)
    if actual != loader_info["sha256"]:
        raise SystemExit(
            f"error: EDL loader SHA-256 mismatch: {actual} "
            f"(expected {loader_info['sha256']})"
        )
    return loader


def verify_assets(
    release_dir: Path,
    assets: list[dict[str, Any]],
    *,
    show: bool = True,
) -> dict[str, Path]:
    # SECURITY-REVIEW: release_dir is user-controlled. Asset names are validated
    # basename-only allowlist entries before paths are resolved and opened.
    if not release_dir.is_dir():
        raise SystemExit(f"error: release directory not found: {release_dir}")
    root = release_dir.resolve()
    result: dict[str, Path] = {}
    for asset in assets:
        path = (root / asset["name"]).resolve()
        if path.parent != root:
            raise SystemExit(f"error: asset path escapes release directory: {path}")
        if not path.is_file():
            raise SystemExit(f"error: missing release asset: {asset['name']}")
        size = path.stat().st_size
        if size != asset["size"]:
            raise SystemExit(
                f"error: {asset['name']} size is {size}, expected {asset['size']}"
            )
        digest = sha256_file(path)
        if digest != asset["sha256"]:
            raise SystemExit(
                f"error: {asset['name']} SHA-256 is {digest}, "
                f"expected {asset['sha256']}"
            )
        result[asset["name"]] = path
        if show:
            print(f"OK  {asset['name']}  {digest}")
    return result


def download_asset(url: str, destination: Path, expected_size: int) -> None:
    partial = destination.with_name(f"{destination.name}.part")
    offset = partial.stat().st_size if partial.exists() else 0
    if offset > expected_size:
        partial.write_bytes(b"")
        offset = 0
    request = urllib.request.Request(
        url,
        headers={"Range": f"bytes={offset}-"} if offset else {},
    )
    try:
        response = urllib.request.urlopen(request)
    except urllib.error.HTTPError as exc:
        if exc.code == 416 and offset == expected_size:
            partial.replace(destination)
            return
        raise SystemExit(f"error: download failed for {url}: {exc}") from exc
    append = offset > 0 and getattr(response, "status", 200) == 206
    if not append:
        offset = 0
    mode = "ab" if append else "wb"
    print(f">> Downloading {destination.name}", flush=True)
    with response, partial.open(mode) as output:
        written = offset
        next_report = ((written // (256 * 1024 * 1024)) + 1) * (
            256 * 1024 * 1024
        )
        while chunk := response.read(8 * 1024 * 1024):
            output.write(chunk)
            written += len(chunk)
            if written >= next_report:
                print(
                    f"   {written / (1024 ** 2):.0f} / "
                    f"{expected_size / (1024 ** 2):.0f} MiB",
                    flush=True,
                )
                next_report += 256 * 1024 * 1024
    if partial.stat().st_size != expected_size:
        raise SystemExit(
            f"error: incomplete download for {destination.name}: "
            f"{partial.stat().st_size} of {expected_size} bytes"
        )
    partial.replace(destination)


def ensure_release_assets(
    manifest: dict[str, Any],
    assets: list[dict[str, Any]],
) -> tuple[Path, dict[str, Path]]:
    release = manifest["release"]
    release_dir = REPO_ROOT / "artifacts/releases" / release
    release_dir.mkdir(parents=True, exist_ok=True)
    result: dict[str, Path] = {}
    for asset in assets:
        path = release_dir / asset["name"]
        valid = (
            path.is_file()
            and path.stat().st_size == asset["size"]
            and sha256_file(path, progress_label=f"cached {asset['name']}")
            == asset["sha256"]
        )
        if not valid:
            quoted = urllib.parse.quote(asset["name"])
            url = (
                f"https://github.com/{RELEASE_REPOSITORY}/releases/download/"
                f"{release}/{quoted}"
            )
            download_asset(url, path, asset["size"])
            digest = sha256_file(path, progress_label=asset["name"])
            if digest != asset["sha256"]:
                raise SystemExit(
                    f"error: downloaded {asset['name']} SHA-256 is {digest}, "
                    f"expected {asset['sha256']}"
                )
        print(f"OK  {asset['name']}")
        result[asset["name"]] = path
    return release_dir, result


def read_gpt(
    path: Path, *, header_lba: int = 1
) -> list[tuple[str, int, int]]:
    # SECURITY-REVIEW: path may be user-controlled. Reads are bounded by GPT
    # header values, CRC-checked, with conservative table limits.
    with path.open("rb") as image:
        image.seek(header_lba * SECTOR_SIZE)
        header = image.read(SECTOR_SIZE)
        if header[:8] != GPT_SIGNATURE:
            raise SystemExit(
                f"error: no GPT signature at LBA {header_lba} in {path}"
            )
        current_lba = struct.unpack_from("<Q", header, 24)[0]
        if current_lba != header_lba:
            raise SystemExit(
                f"error: GPT header at LBA {header_lba} claims LBA "
                f"{current_lba} in {path}"
            )
        header_size = struct.unpack_from("<I", header, 12)[0]
        header_crc = struct.unpack_from("<I", header, 16)[0]
        if not (92 <= header_size <= SECTOR_SIZE):
            raise SystemExit(f"error: invalid GPT header size in {path}")
        crc_header = bytearray(header[:header_size])
        crc_header[16:20] = b"\0" * 4
        if zlib.crc32(crc_header) & 0xFFFFFFFF != header_crc:
            raise SystemExit(
                f"error: GPT header CRC mismatch at LBA {header_lba} in {path}"
            )
        entry_lba = struct.unpack_from("<Q", header, 72)[0]
        entry_count = struct.unpack_from("<I", header, 80)[0]
        entry_size = struct.unpack_from("<I", header, 84)[0]
        table_crc = struct.unpack_from("<I", header, 88)[0]
        if not (1 <= entry_count <= 4096 and 128 <= entry_size <= 1024):
            raise SystemExit(f"error: unreasonable GPT table geometry in {path}")
        table_size = entry_count * entry_size
        image.seek(entry_lba * SECTOR_SIZE)
        table = image.read(table_size)
        if len(table) != table_size:
            raise SystemExit(f"error: truncated GPT table in {path}")
        if zlib.crc32(table) & 0xFFFFFFFF != table_crc:
            raise SystemExit(
                f"error: GPT table CRC mismatch at LBA {header_lba} in {path}"
            )

    partitions = []
    for index in range(entry_count):
        entry = table[index * entry_size:(index + 1) * entry_size]
        if entry[:16] == b"\0" * 16:
            continue
        first, last = struct.unpack_from("<QQ", entry, 32)
        if first > last:
            raise SystemExit(f"error: invalid GPT range at entry {index}")
        try:
            name = entry[56:128].decode("utf-16-le").rstrip("\0")
        except UnicodeDecodeError as exc:
            raise SystemExit(f"error: invalid GPT name at entry {index}") from exc
        partitions.append((name, first, last))
    return partitions


def gpt_geometry_sha256(parts: list[tuple[str, int, int]]) -> str:
    geometry = [
        [name, first, last - first + 1] for name, first, last in parts
    ]
    encoded = json.dumps(
        geometry, ensure_ascii=True, separators=(",", ":")
    ).encode("ascii")
    return hashlib.sha256(encoded).hexdigest()


def partition_map(parts: list[tuple[str, int, int]]) -> dict[str, tuple[int, int]]:
    result: dict[str, tuple[int, int]] = {}
    for name, first, last in parts:
        if name in result:
            raise SystemExit(f"error: duplicate GPT partition {name}")
        result[name] = (first, last - first + 1)
    return result


def verify_reference_gpt(
    parts: list[tuple[str, int, int]],
    manifest: dict[str, Any],
    assets: list[dict[str, Any]],
) -> None:
    expected_geometry = manifest["device"]["gpt_geometry_sha256"]
    actual_geometry = gpt_geometry_sha256(parts)
    if actual_geometry != expected_geometry:
        raise SystemExit(
            "error: unsupported partition layout. The partition table does "
            "not match the supported T440W (geometry digest "
            f"{actual_geometry}, expected {expected_geometry}). Nothing was "
            "written."
        )
    mapped = partition_map(parts)
    for target in ("vbmeta_system_b", "init_boot_b", "vbmeta_b"):
        asset = next(item for item in assets if item["target"] == target)
        actual = mapped.get(target)
        expected = (asset["raw_lba"], asset["sectors"])
        if actual != expected:
            raise SystemExit(
                f"error: GPT {target} is {actual}, expected {expected}"
            )
    super_range = mapped.get("super")
    expected_super = (3686400, manifest["device"]["super_sectors"])
    if super_range != expected_super:
        raise SystemExit(
            f"error: GPT super range is {super_range}, expected {expected_super}"
        )
    super_start, super_sectors = super_range
    super_end = super_start + super_sectors
    for asset in assets:
        if asset["target"] in ("vbmeta_system_b", "init_boot_b", "vbmeta_b"):
            continue
        start = asset["raw_lba"]
        end = start + asset["sectors"]
        if start < super_start or end > super_end:
            raise SystemExit(
                f"error: {asset['name']} range is outside GPT super partition"
            )


def backup_receipt_path(backup: Path) -> Path:
    return backup.with_name(f"{backup.name}.receipt.json")


def verify_full_backup(
    backup: Path,
    manifest: dict[str, Any],
    assets: list[dict[str, Any]],
) -> dict[str, Any]:
    # SECURITY-REVIEW: backup is a user-controlled path opened read-only after
    # type/size/GPT checks. The tool never writes to the full backup.
    if not backup.is_file():
        raise SystemExit(f"error: full backup not found: {backup}")
    expected_size = (
        manifest["device"]["total_sectors"] * manifest["device"]["sector_size"]
    )
    if backup.stat().st_size != expected_size:
        raise SystemExit(
            f"error: full backup size is {backup.stat().st_size}, "
            f"expected {expected_size}"
        )
    primary_parts = read_gpt(backup)
    secondary_parts = read_gpt(
        backup, header_lba=manifest["device"]["total_sectors"] - 1
    )
    if primary_parts != secondary_parts:
        raise SystemExit("error: primary and backup GPT geometry differ")
    verify_reference_gpt(primary_parts, manifest, assets)
    geometry_digest = gpt_geometry_sha256(primary_parts)
    receipt_path = backup_receipt_path(backup)
    receipt = load_json(receipt_path)
    if receipt.get("schema") != 1:
        raise SystemExit(f"error: unsupported full-backup receipt: {receipt_path}")
    identity = receipt.get("device_identity")
    if not isinstance(identity, dict):
        raise SystemExit("error: full-backup receipt lacks device identity")
    if identity.get("hwid") != manifest["device"]["hwid"].lower():
        raise SystemExit("error: full-backup receipt has the wrong HWID")
    if identity.get("total_blocks") != manifest["device"]["total_sectors"]:
        raise SystemExit("error: full-backup receipt has the wrong storage size")
    if identity.get("block_size") != manifest["device"]["sector_size"]:
        raise SystemExit("error: full-backup receipt has the wrong block size")
    if not isinstance(identity.get("chip_serial"), str) or not isinstance(
        identity.get("emmc_serial"), int
    ):
        raise SystemExit("error: full-backup receipt has invalid serial identity")
    if receipt.get("gpt_geometry_sha256") != geometry_digest:
        raise SystemExit("error: full-backup receipt GPT identity mismatch")
    if receipt.get("size") != expected_size:
        raise SystemExit("error: full-backup receipt size mismatch")
    digest = sha256_file(backup, progress_label="full eMMC backup")
    if receipt.get("sha256") != digest:
        raise SystemExit("error: full-backup receipt SHA-256 mismatch")
    print(f"OK  full backup  {digest}")
    return {
        "sha256": digest,
        "device_identity": identity,
        "gpt_geometry_sha256": geometry_digest,
    }


def run_edl(
    args: list[str],
    loader: Path,
    log_path: Path,
    *,
    capture: bool = False,
) -> str:
    command = [
        str(EDL),
        *args,
        f"--loader={loader}",
        "--memory=emmc",
    ]
    # SECURITY-REVIEW: subprocess arguments are fixed commands plus manifest-
    # validated integers and repository-contained paths; shell execution is off.
    log_path.parent.mkdir(parents=True, exist_ok=True)
    output_lines: list[str] = []
    with log_path.open("w", encoding="utf-8") as log:
        process = subprocess.Popen(
            command,
            cwd=REPO_ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        assert process.stdout is not None
        for line in process.stdout:
            print(line, end="")
            log.write(line)
            if capture:
                output_lines.append(line)
        status = process.wait()
    if status != 0:
        raise SystemExit(
            f"error: EDL command failed with status {status}; see {log_path}"
        )
    return "".join(output_lines)


def probe_live(
    manifest: dict[str, Any],
    assets: list[dict[str, Any]],
    loader: Path,
    log_dir: Path,
    *,
    known_identity: dict[str, Any] | None = None,
    cached_identity: dict[str, Any] | None = None,
) -> dict[str, Any]:
    log_dir.mkdir(parents=True, exist_ok=True)
    output = run_edl(
        ["printgpt", "--skipresponse"],
        loader,
        log_dir / "printgpt.log",
        capture=True,
    )
    cached_gpt = None
    if known_identity is None:
        captured = install.parse_edl_identity_block(output)
        if captured is None and cached_identity is not None:
            identity = {
                field: cached_identity[field] for field in install.IDENTITY_FIELDS
            }
            install.check_edl_identity(identity, manifest)
            cached_gpt = cached_identity["primary_gpt_sha256"]
        else:
            identity = install.parse_edl_identity(output, manifest)
    else:
        captured = install.parse_edl_identity_block(output)
        if captured is None:
            print(
                "OK  reusing the identity captured at the start of this EDL "
                "session (the programmer was already running)"
            )
            identity = {
                field: known_identity[field] for field in install.IDENTITY_FIELDS
            }
        else:
            install.check_edl_identity(captured, manifest)
            for field in install.IDENTITY_FIELDS:
                if captured[field] != known_identity.get(field):
                    raise SystemExit(
                        f"error: connected phone {field} changed during the "
                        "install; no range was modified"
                    )
            identity = captured

    with tempfile.TemporaryDirectory(prefix="t440w-live-gpt-") as temp:
        gpt_path = Path(temp) / "primary-gpt.img"
        run_edl(
            ["rs", "0", str(READ_GPT_SECTORS), str(gpt_path), "--skipresponse"],
            loader,
            log_dir / "read-primary-gpt.log",
        )
        if gpt_path.stat().st_size != READ_GPT_SECTORS * SECTOR_SIZE:
            raise SystemExit("error: live primary GPT read has unexpected size")
        parts = read_gpt(gpt_path)
        verify_reference_gpt(parts, manifest, assets)
        identity["primary_gpt_sha256"] = sha256_file(gpt_path)
        identity["gpt_geometry_sha256"] = gpt_geometry_sha256(parts)
    if cached_gpt is not None:
        if identity["primary_gpt_sha256"] != cached_gpt:
            raise SystemExit(
                "error: the programmer was already running and this phone's "
                "partition table does not match the identity saved by the "
                "previous step, so its identity cannot be confirmed. Reset the "
                "phone (unplug USB, hold Power for ~10s) and enter EDL again. "
                "Nothing was written."
            )
        print(
            "OK  reusing the identity saved by the previous step in this EDL "
            "session (the programmer was already running; the partition table "
            "matches)"
        )
    print(
        "OK  live T440W identity and exact GPT geometry  "
        f"{identity['gpt_geometry_sha256']}"
    )
    return identity


def edl_identity_cache() -> Path:
    # The last identity the programmer printed, with the primary GPT hash that
    # binds it to one phone. Contains serials, so it stays under artifacts/.
    return REPO_ROOT / "artifacts/install/last-edl-identity.json"


def save_edl_identity(identity: dict[str, Any]) -> None:
    install.write_json(
        edl_identity_cache(),
        {
            **{field: identity[field] for field in install.IDENTITY_FIELDS},
            "primary_gpt_sha256": identity["primary_gpt_sha256"],
        },
    )


def load_edl_identity() -> dict[str, Any] | None:
    path = edl_identity_cache()
    if not path.is_file():
        return None
    identity = install.load_identity_file(path)
    digest = load_json(path).get("primary_gpt_sha256")
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        return None
    identity["primary_gpt_sha256"] = digest
    return identity


def print_plan(manifest: dict[str, Any], assets: list[dict[str, Any]]) -> None:
    print()
    print(f"Release: {manifest['release']}")
    print("Target : T440W slot B")
    print("Mode   : VERIFY/PLAN ONLY (no device access)")
    print()
    print("Write and immediate full read-back order:")
    for number, asset in enumerate(assets, start=1):
        print(
            f" {number}. {asset['target']:<20} "
            f"LBA {asset['raw_lba']:<8} sectors {asset['sectors']:<8} "
            f"{asset['name']}"
        )
    print()
    print("Run with --probe-edl for a read-only live identity/GPT check.")
    print("Run with --verify-installed to compare the phone with the release.")


def target_backup_name(asset: dict[str, Any]) -> str:
    return f"{asset['target']}-before.img"


def require_same_device(
    backup_state: dict[str, Any], live_identity: dict[str, Any]
) -> None:
    backup_identity = backup_state["device_identity"]
    for field in (
        "hwid",
        "chip_serial",
        "emmc_serial",
        "total_blocks",
        "block_size",
    ):
        if backup_identity.get(field) != live_identity.get(field):
            raise SystemExit(
                f"error: connected phone {field} does not match the full "
                "backup receipt"
            )
    if (
        backup_state["gpt_geometry_sha256"]
        != live_identity["gpt_geometry_sha256"]
    ):
        raise SystemExit(
            "error: connected phone GPT does not match the full backup receipt"
        )
    print("OK  full backup receipt belongs to the connected phone")


def backup_targets(
    manifest: dict[str, Any],
    assets: list[dict[str, Any]],
    loader: Path,
    full_backup: Path,
    output: Path | None,
    *,
    known_identity: dict[str, Any] | None = None,
) -> Path:
    full_state = verify_full_backup(full_backup, manifest, assets)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    release = manifest["release"]
    backup_dir = (
        output
        if output is not None
        else REPO_ROOT / "artifacts/backups" / f"pre-{release}" / stamp
    )
    # SECURITY-REVIEW: output is user-controlled. Existing/non-empty
    # directories are rejected to prevent overwriting rollback material.
    if backup_dir.exists() and (
        not backup_dir.is_dir() or any(backup_dir.iterdir())
    ):
        raise SystemExit(f"error: target backup path is not empty: {backup_dir}")
    backup_dir.mkdir(parents=True, exist_ok=True)
    live_identity = probe_live(
        manifest, assets, loader, backup_dir / "logs", known_identity=known_identity
    )
    require_same_device(full_state, live_identity)
    slot = get_active_slot(loader, backup_dir / "logs" / "get-active-slot.log")
    if slot != "b":
        raise SystemExit(
            slot_error(slot, release, "No release range was written.")
        )
    print("OK  active slot is B")

    files = []
    for asset in assets:
        destination = backup_dir / target_backup_name(asset)
        print(f">> Backing up {asset['target']} to {destination}")
        run_edl(
            [
                "rs",
                str(asset["raw_lba"]),
                str(asset["sectors"]),
                str(destination),
                "--skipresponse",
            ],
            loader,
            backup_dir / "logs" / f"backup-{asset['target']}.log",
        )
        if destination.stat().st_size != asset["size"]:
            raise SystemExit(
                f"error: backup of {asset['target']} has unexpected size"
            )
        files.append(
            {
                "target": asset["target"],
                "name": destination.name,
                "raw_lba": asset["raw_lba"],
                "sectors": asset["sectors"],
                "size": destination.stat().st_size,
                "sha256": sha256_file(destination),
            }
        )

    receipt = {
        "schema": 1,
        "release": manifest["release"],
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "full_backup_sha256": full_state["sha256"],
        "device_identity": full_state["device_identity"],
        "gpt_geometry_sha256": full_state["gpt_geometry_sha256"],
        "live_primary_gpt_sha256": live_identity["primary_gpt_sha256"],
        "active_slot": slot,
        "files": files,
    }
    (backup_dir / "backup-receipt.json").write_text(
        json.dumps(receipt, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(f"OK  target backups and receipt: {backup_dir}")
    return backup_dir


def verify_target_backup(
    backup_dir: Path,
    manifest: dict[str, Any],
    assets: list[dict[str, Any]],
    full_backup_state: dict[str, Any],
) -> dict[str, Any]:
    receipt = load_json(backup_dir / "backup-receipt.json")
    if receipt.get("schema") != 1 or receipt.get("release") != manifest["release"]:
        raise SystemExit("error: target backup receipt is for another release")
    if receipt.get("full_backup_sha256") != full_backup_state["sha256"]:
        raise SystemExit("error: target backups reference a different full backup")
    if receipt.get("device_identity") != full_backup_state["device_identity"]:
        raise SystemExit("error: target backups reference a different phone")
    if (
        receipt.get("gpt_geometry_sha256")
        != full_backup_state["gpt_geometry_sha256"]
    ):
        raise SystemExit("error: target backups reference a different GPT")
    if receipt.get("active_slot") != "b":
        raise SystemExit("error: target backups were not captured on active slot B")
    live_gpt_digest = require_hex_digest(
        receipt.get("live_primary_gpt_sha256"),
        "target backup live_primary_gpt_sha256",
    )
    entries = receipt.get("files")
    if not isinstance(entries, list) or len(entries) != len(assets):
        raise SystemExit("error: incomplete target backup receipt")
    by_target = {
        item.get("target"): item for item in entries if isinstance(item, dict)
    }
    result: dict[str, Path] = {}
    digests: dict[str, str] = {}
    for asset in assets:
        entry = by_target.get(asset["target"])
        expected_name = target_backup_name(asset)
        if (
            not isinstance(entry, dict)
            or entry.get("name") != expected_name
            or entry.get("raw_lba") != asset["raw_lba"]
            or entry.get("sectors") != asset["sectors"]
            or entry.get("size") != asset["size"]
        ):
            raise SystemExit(
                f"error: invalid target backup receipt for {asset['target']}"
            )
        digest = require_hex_digest(
            entry.get("sha256"), f"backup {asset['target']}.sha256"
        )
        path = (backup_dir / expected_name).resolve()
        if path.parent != backup_dir.resolve() or not path.is_file():
            raise SystemExit(f"error: missing target backup {expected_name}")
        if path.stat().st_size != asset["size"] or sha256_file(path) != digest:
            raise SystemExit(f"error: target backup mismatch for {asset['target']}")
        result[asset["target"]] = path
        digests[asset["target"]] = digest
    print(f"OK  verified rollback set: {backup_dir}")
    return {
        "paths": result,
        "digests": digests,
        "live_primary_gpt_sha256": live_gpt_digest,
    }


def flash_phrase(release: str) -> str:
    return f"FLASH T440W {release}"


def estimate_minutes(size: int) -> int:
    return max(1, math.ceil(size / EDL_BYTES_PER_SECOND / 60))


def confirm_install_plan(
    manifest: dict[str, Any], assets: list[dict[str, Any]]
) -> None:
    release = manifest["release"]
    device = manifest["device"]
    full = device["total_sectors"] * device["sector_size"]
    ranges = sum(asset["size"] for asset in assets)
    print()
    print("What this installer does:")
    print(
        "  1. Checks this computer, then the phone in EDL mode: model, "
        "storage, partition table and slot B. This takes seconds and writes "
        "nothing."
    )
    print(f"  2. Downloads and verifies the release images ({format_size(ranges)}).")
    print(
        f"  3. Copies the phone's whole storage to a full backup "
        f"({format_size(full)}, about {estimate_minutes(full)} minutes)."
    )
    print(
        f"  4. Backs up the {len(assets)} ranges it will replace "
        f"({format_size(ranges)}, about {estimate_minutes(ranges)} minutes)."
    )
    print(
        "  5. Writes the release to slot B and reads every range back "
        f"(about {estimate_minutes(3 * ranges)} minutes)."
    )
    print("  6. After you boot the phone, runs security checks over ADB.")
    print("  Times assume about 35 MB/s over EDL.")
    print()
    print("You will be asked to type:")
    print(
        f"  {MODIFIED_PHONE_PHRASE}  only if the phone already carries part "
        "of this release, before the full backup"
    )
    print("  BACKUP SAFE  after copying the full backup to a second safe place")
    print(f"  {flash_phrase(release)}  right before anything is written")
    print()
    print(f"Not release-tested yet: {UNTESTED_FEATURES}.")
    answer = ask("Continue with these limits? [y/N] ").strip().lower()
    if answer not in ("y", "yes"):
        raise SystemExit("aborted: nothing was changed")


def offer_magisk_manager() -> None:
    apk = install.load_postboot_expectations()["magisk_manager_apk"]
    print()
    print(
        "Magisk Manager is the app for granting root to apps you choose. "
        "Installing it leaves ADB non-root, and every app stays denied until "
        "you grant it in Magisk's Superuser screen."
    )
    answer = ask(
        "Install Magisk Manager now? [y/N] ",
        on_end="the release is installed; Magisk Manager was not installed",
    ).strip().lower()
    if answer not in ("y", "yes"):
        print("Skipped. To install it later, see docs/guides/using-the-rom.md.")
        return
    # SECURITY-REVIEW: fixed adb arguments; load_postboot_expectations limits
    # the APK path to /system/...apk with no shell metacharacters.
    status = subprocess.run(
        ["adb", "shell", "pm", "install", "-r", "-g", apk], check=False
    )
    if status.returncode != 0:
        raise SystemExit(
            "error: Magisk Manager was not installed; see the adb output above "
            "and docs/guides/using-the-rom.md"
        )
    print("OK  Magisk Manager installed. Grant root only to apps you trust.")


def run_post_boot_steps() -> None:
    print()
    print("Boot the phone, wait for Android, and allow USB debugging if asked.")
    answer = ask(
        "Run the post-boot security checks now? [Y/n] ",
        on_end="the release is installed and verified; run "
        "tooling/scripts/verify-post-boot.sh after booting",
    ).strip().lower()
    if answer not in ("", "y", "yes"):
        print("Skipped. Run tooling/scripts/verify-post-boot.sh after booting.")
        return
    status = subprocess.run(
        [str(REPO_ROOT / "tooling/scripts/verify-post-boot.sh")],
        cwd=REPO_ROOT,
        check=False,
    )
    if status.returncode != 0:
        raise SystemExit(
            "error: post-boot checks failed. Do not install Magisk Manager or "
            "grant root. Rerun tooling/scripts/verify-post-boot.sh, and file a "
            "device report if it still fails."
        )
    offer_magisk_manager()


def after_writes_message(flash_dir: Path) -> str:
    return (
        "part of the release is already written. DO NOT REBOOT: keep the "
        "phone in EDL and rerun the installer to resume. Session and "
        f"read-backs: {flash_dir}"
    )


def confirm_exact(
    prompt: str, phrase: str, *, on_end: str = NOTHING_CHANGED
) -> None:
    print()
    print(prompt)
    answer = ask(f"Type exactly '{phrase}' to continue: ", on_end=on_end)
    if answer != phrase:
        raise SystemExit("aborted: confirmation did not match")


def write_flash_receipt(
    path: Path,
    release: str,
    completed: list[dict[str, Any]],
    total: int,
    *,
    in_progress: str | None = None,
) -> None:
    receipt: dict[str, Any] = {
        "schema": 1,
        "release": release,
        "complete": len(completed) == total and in_progress is None,
        "verified": completed,
    }
    if in_progress is not None:
        receipt["in_progress"] = in_progress
    install.write_json(path, receipt)


def slot_error(slot: str, release: str, outcome: str) -> str:
    return (
        f"error: slot {slot.upper()} is active. {release} installs only to slot "
        "B, and phones on slot A are not supported yet (see "
        f"https://github.com/{RELEASE_REPOSITORY}/issues/11). {outcome} This "
        "installer never changes the active slot."
    )


def get_active_slot(loader: Path, log_path: Path) -> str:
    output = run_edl(
        ["getactiveslot", "--skipresponse"],
        loader,
        log_path,
        capture=True,
    )
    matches = re.findall(r"(?i)(?:active\s*slot|slot)[^ab]*\b([ab])\b", output)
    if not matches:
        raise SystemExit(
            f"error: could not parse active slot; inspect {log_path} and "
            "do not change slots manually without confirming the result"
        )
    unique = {item.lower() for item in matches}
    if len(unique) != 1:
        raise SystemExit(f"error: contradictory active-slot output in {log_path}")
    return unique.pop()


def check_installed_ranges(
    manifest: dict[str, Any],
    assets: list[dict[str, Any]],
    loader: Path,
    identity: dict[str, Any],
    slot: str,
    *,
    quick: bool,
) -> str:
    """Read release ranges back and classify them as installed, absent or partial."""
    release = manifest["release"]
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    work_dir = REPO_ROOT / "artifacts/verification" / release / stamp
    work_dir.mkdir(parents=True, exist_ok=False)
    checked = [
        asset
        for asset in assets
        if not quick or asset["size"] <= QUICK_CHECK_MAX_SIZE
    ]
    results = []
    for asset in checked:
        target = asset["target"]
        readback = work_dir / f"{target}-installed.img"
        print(f">> Reading {target} ({format_size(asset['size'])})", flush=True)
        run_edl(
            [
                "rs",
                str(asset["raw_lba"]),
                str(asset["sectors"]),
                str(readback),
                "--skipresponse",
            ],
            loader,
            work_dir / "logs" / f"read-{target}.log",
        )
        try:
            if not readback.is_file() or readback.stat().st_size != asset["size"]:
                raise SystemExit(
                    f"error: read of {target} returned an unexpected size; "
                    "nothing was written"
                )
            actual = sha256_file(readback)
        finally:
            readback.unlink(missing_ok=True)
        matches = actual == asset["sha256"]
        print(f"{'MATCH' if matches else 'DIFFERS'}  {target}")
        results.append(
            {
                "target": target,
                "raw_lba": asset["raw_lba"],
                "sectors": asset["sectors"],
                "expected_sha256": asset["sha256"],
                "actual_sha256": actual,
                "matches": matches,
            }
        )

    matched = sum(1 for result in results if result["matches"])
    if matched == len(results):
        state = "installed"
    elif matched == 0:
        state = "absent"
    else:
        state = "partial"
    install.write_json(
        work_dir / "report.json",
        {
            "schema": 1,
            "release": release,
            "created_utc": datetime.now(timezone.utc).isoformat(),
            "mode": "quick" if quick else "full",
            "active_slot": slot,
            "gpt_geometry_sha256": identity["gpt_geometry_sha256"],
            "state": state,
            "ranges": results,
        },
    )
    if state == "installed" and not quick:
        print(
            f"OK  all {len(results)} {release} ranges on slot B match the "
            "release. Nothing was written."
        )
    elif state == "installed":
        print(f"OK  the {len(results)} small {release} ranges match the release")
    elif state == "absent":
        print(f"{release} is not installed on slot B; no checked range matches")
    else:
        print(
            f"WARNING  {matched} of {len(results)} checked ranges match "
            f"{release}. The phone may carry an interrupted or modified install."
        )
    print(f"Report: {work_dir / 'report.json'}")
    return state


def verify_installed(
    manifest: dict[str, Any],
    assets: list[dict[str, Any]],
    loader: Path,
    *,
    known_identity: dict[str, Any] | None = None,
    quick: bool = False,
) -> tuple[str, dict[str, Any]]:
    """Check identity, GPT and slot, then compare release ranges read-only."""
    release = manifest["release"]
    log_dir = REPO_ROOT / "evidence/logs" / f"verify-{release}"
    identity = probe_live(
        manifest,
        assets,
        loader,
        log_dir,
        known_identity=known_identity,
        cached_identity=None if known_identity else load_edl_identity(),
    )
    save_edl_identity(identity)
    slot = get_active_slot(loader, log_dir / "get-active-slot.log")
    if slot != "b":
        raise SystemExit(
            slot_error(slot, release, "No release range was read or written.")
        )
    print("OK  active slot is B")
    state = check_installed_ranges(
        manifest, assets, loader, identity, slot, quick=quick
    )
    return state, identity


def flash(
    manifest: dict[str, Any],
    assets: list[dict[str, Any]],
    asset_paths: dict[str, Path],
    loader: Path,
    full_backup: Path,
    target_backup: Path,
    *,
    known_identity: dict[str, Any] | None = None,
) -> None:
    release = manifest["release"]
    full_state = verify_full_backup(full_backup, manifest, assets)
    target_state = verify_target_backup(
        target_backup.resolve(), manifest, assets, full_state
    )
    flash_dir = target_backup / f"flash-{release}"
    if flash_dir.exists() and not flash_dir.is_dir():
        raise SystemExit(f"error: flash path is not a directory: {flash_dir}")
    preflight_logs = target_backup / f"preflight-{release}"
    live_identity = probe_live(
        manifest, assets, loader, preflight_logs, known_identity=known_identity
    )
    require_same_device(full_state, live_identity)
    if (
        live_identity["primary_gpt_sha256"]
        != target_state["live_primary_gpt_sha256"]
    ):
        raise SystemExit(
            "error: live primary GPT bytes changed since target backups"
        )
    slot = get_active_slot(loader, preflight_logs / "get-active-slot.log")
    if slot != "b":
        raise SystemExit(slot_error(slot, release, "No range was modified."))
    print("OK  active slot is B")
    flash_dir.mkdir(exist_ok=True)
    receipt_path = flash_dir / "flash-receipt.json"
    completed: list[dict[str, Any]] = []
    in_progress: str | None = None
    if receipt_path.exists():
        receipt = load_json(receipt_path)
        entries = receipt.get("verified")
        if (
            receipt.get("schema") != 1
            or receipt.get("release") != release
            or not isinstance(entries, list)
            or len(entries) > len(assets)
        ):
            raise SystemExit("error: invalid partial flash receipt")
        raw_in_progress = receipt.get("in_progress")
        if raw_in_progress is not None:
            if (
                not isinstance(raw_in_progress, str)
                or len(entries) >= len(assets)
                or raw_in_progress != assets[len(entries)]["target"]
            ):
                raise SystemExit("error: invalid in-progress flash receipt")
            in_progress = raw_in_progress
        for index, entry in enumerate(entries):
            asset = assets[index]
            if (
                not isinstance(entry, dict)
                or entry.get("target") != asset["target"]
                or entry.get("raw_lba") != asset["raw_lba"]
                or entry.get("sectors") != asset["sectors"]
                or entry.get("sha256") != asset["sha256"]
            ):
                raise SystemExit("error: partial flash receipt is not a valid prefix")
            readback = flash_dir / f"{asset['target']}-resume-check.img"
            if readback.exists():
                if not readback.is_file():
                    raise SystemExit(f"error: unsafe read-back path: {readback}")
                readback.unlink()
            print(f">> Rechecking previously verified {asset['target']}")
            run_edl(
                [
                    "rs",
                    str(asset["raw_lba"]),
                    str(asset["sectors"]),
                    str(readback),
                    "--skipresponse",
                ],
                loader,
                flash_dir / "logs" / f"resume-{asset['target']}.log",
            )
            if (
                not readback.is_file()
                or readback.stat().st_size != asset["size"]
                or sha256_file(readback) != asset["sha256"]
            ):
                raise SystemExit(
                    f"error: {asset['target']} changed after its prior read-back; "
                    "DO NOT REBOOT. Restore it from the target backup."
                )
            completed.append(entry)
        print(f"OK  resumed after {len(completed)} verified range(s)")

    for asset in assets[len(completed):]:
        target = asset["target"]
        current = flash_dir / f"{target}-before-write-check.img"
        if current.exists():
            if not current.is_file():
                raise SystemExit(f"error: unsafe pre-write check path: {current}")
            current.unlink()
        print(f">> Confirming live {target} still matches its rollback backup")
        run_edl(
            [
                "rs",
                str(asset["raw_lba"]),
                str(asset["sectors"]),
                str(current),
                "--skipresponse",
            ],
            loader,
            flash_dir / "logs" / f"pre-write-{target}.log",
        )
        if not current.is_file() or current.stat().st_size != asset["size"]:
            raise SystemExit(
                f"error: live pre-write read failed for {target}; no range was written"
            )
        backup_path = target_state["paths"][target]
        backup_digest = target_state["digests"][target]
        if sha256_file(backup_path) != backup_digest:
            raise SystemExit(f"error: rollback image changed: {backup_path}")
        current_digest = sha256_file(current)
        if target == in_progress and current_digest == asset["sha256"]:
            completed.append(
                {
                    "target": target,
                    "raw_lba": asset["raw_lba"],
                    "sectors": asset["sectors"],
                    "sha256": current_digest,
                    "verified_utc": datetime.now(timezone.utc).isoformat(),
                }
            )
            write_flash_receipt(
                receipt_path, release, completed, len(assets)
            )
            in_progress = None
            print(f"VERIFIED  {target}  {current_digest} (recovered receipt)")
            continue
        if (
            target == in_progress
            and current_digest not in (backup_digest, asset["sha256"])
        ):
            confirm_exact(
                f"The interrupted write to {target} is partial. Restore its "
                "verified rollback image before continuing.",
                f"RESTORE {target}",
                on_end=after_writes_message(flash_dir),
            )
            if sha256_file(backup_path) != backup_digest:
                raise SystemExit(f"error: rollback image changed: {backup_path}")
            run_edl(
                ["ws", str(asset["raw_lba"]), str(backup_path)],
                loader,
                flash_dir / "logs" / f"restore-{target}.log",
            )
            restored = flash_dir / f"{target}-restore-check.img"
            if restored.exists():
                if not restored.is_file():
                    raise SystemExit(f"error: unsafe restore check path: {restored}")
                restored.unlink()
            run_edl(
                [
                    "rs",
                    str(asset["raw_lba"]),
                    str(asset["sectors"]),
                    str(restored),
                    "--skipresponse",
                ],
                loader,
                flash_dir / "logs" / f"verify-restore-{target}.log",
            )
            if (
                not restored.is_file()
                or restored.stat().st_size != asset["size"]
                or sha256_file(restored) != backup_digest
            ):
                raise SystemExit(
                    f"error: rollback read-back mismatch for {target}; DO NOT REBOOT"
                )
            current_digest = backup_digest
            write_flash_receipt(
                receipt_path, release, completed, len(assets)
            )
            in_progress = None
            print(f"RESTORED  {target}  {backup_digest}")
        if (
            current_digest != backup_digest
        ):
            raise SystemExit(
                f"error: live {target} no longer matches its rollback backup; "
                "no further range was written"
            )

    remaining = assets[len(completed):]
    if remaining:
        confirm_exact(
            f"This will overwrite {len(remaining)} raw slot-B range(s) on "
            "the connected phone.",
            flash_phrase(release),
            on_end=(
                after_writes_message(flash_dir) if completed else NOTHING_CHANGED
            ),
        )

    for asset in remaining:
        source = asset_paths[asset["name"]]
        target = asset["target"]
        if (
            source.stat().st_size != asset["size"]
            or sha256_file(source) != asset["sha256"]
        ):
            raise SystemExit(
                f"error: release asset changed before write: {source.name}"
            )
        write_flash_receipt(
            receipt_path,
            release,
            completed,
            len(assets),
            in_progress=target,
        )
        print(f">> Writing {source.name} to raw LBA {asset['raw_lba']}")
        run_edl(
            ["ws", str(asset["raw_lba"]), str(source)],
            loader,
            flash_dir / "logs" / f"write-{target}.log",
        )
        readback = flash_dir / f"{target}-after.img"
        if readback.exists():
            if not readback.is_file():
                raise SystemExit(f"error: unsafe read-back path: {readback}")
            readback.unlink()
        print(f">> Reading the complete {target} range back")
        run_edl(
            [
                "rs",
                str(asset["raw_lba"]),
                str(asset["sectors"]),
                str(readback),
                "--skipresponse",
            ],
            loader,
            flash_dir / "logs" / f"verify-{target}.log",
        )
        actual_size = readback.stat().st_size if readback.is_file() else -1
        actual_digest = sha256_file(readback) if readback.is_file() else ""
        if (
            not readback.is_file()
            or actual_size != asset["size"]
            or actual_digest != asset["sha256"]
        ):
            raise SystemExit(
                f"error: {target} read-back mismatch; DO NOT REBOOT. "
                f"Restore {target_backup / target_backup_name(asset)} to "
                f"LBA {asset['raw_lba']} and verify it."
            )
        completed.append(
            {
                "target": target,
                "raw_lba": asset["raw_lba"],
                "sectors": asset["sectors"],
                "sha256": actual_digest,
                "verified_utc": datetime.now(timezone.utc).isoformat(),
            }
        )
        write_flash_receipt(
            receipt_path,
            release,
            completed,
            len(assets),
        )
        print(f"VERIFIED  {target}  {actual_digest}")

    print("OK  every release range was written and read back exactly")
    final_slot = get_active_slot(
        loader, flash_dir / "logs" / "verify-active-slot.log"
    )
    if final_slot != "b":
        raise SystemExit("error: active slot changed unexpectedly; do not reboot")
    print("OK  slot B remained active")
    print("Hold Power for roughly 10 seconds until the phone vibrates/reboots.")
    print("Then run tooling/scripts/verify-post-boot.sh.")


def guided_session_path(release: str) -> Path:
    return REPO_ROOT / "artifacts/install" / release / "session.json"


def load_guided_session(release: str) -> dict[str, Any]:
    path = guided_session_path(release)
    if not path.exists():
        return {"schema": 1, "release": release}
    session = load_json(path)
    if session.get("schema") != 1 or session.get("release") != release:
        raise SystemExit(f"error: invalid guided install session: {path}")
    return session


def save_guided_session(session: dict[str, Any]) -> None:
    install.write_json(guided_session_path(session["release"]), session)


def backup_is_protected(session: dict[str, Any], digest: str) -> bool:
    return (
        session.get("backup_protected") is True
        and session.get("protected_backup_sha256") == digest
    )


def repo_artifact_path(value: Any, label: str) -> Path:
    if not isinstance(value, str):
        raise SystemExit(f"error: invalid {label} in guided session")
    raw = Path(value)
    path = (raw if raw.is_absolute() else REPO_ROOT / raw).resolve()
    artifacts = (REPO_ROOT / "artifacts").resolve()
    try:
        path.relative_to(artifacts)
    except ValueError as exc:
        raise SystemExit(f"error: {label} escapes artifacts/: {path}") from exc
    return path


def libusb_hint() -> str:
    if sys.platform == "darwin":
        return (
            "Install it with `brew install libusb`. On Apple silicon, if it is "
            "installed but still not found, run with "
            "DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib."
        )
    return (
        "Install it with `sudo apt install libusb-1.0-0` (Debian/Ubuntu) or "
        "`sudo dnf install libusb1` (Fedora)."
    )


def check_host_tools() -> None:
    if shutil.which("adb") is None:
        print(
            "WARNING  adb was not found. It is only needed for `adb reboot edl` "
            "and the post-boot checks. Install Android platform-tools "
            "(`brew install --cask android-platform-tools` on macOS, "
            "`sudo apt install adb` on Debian/Ubuntu)."
        )
    try:
        import usb.core
    except ImportError as exc:
        raise SystemExit(
            "error: pyusb is not installed for this Python. Start the installer "
            "with tooling/scripts/install-release.sh, which sets it up."
        ) from exc
    try:
        usb.core.find(idVendor=0x05C6, idProduct=0x9008)
    except usb.core.NoBackendError as exc:
        raise SystemExit(
            f"error: the libusb library was not found. {libusb_hint()}"
        ) from exc
    print("OK  host tools")


def validate_backup_dir(raw: str) -> Path:
    # SECURITY-REVIEW: user-controlled path. It must be absolute and outside
    # the repository; the installer only creates a new image there (backup.sh
    # refuses to overwrite) and then opens it read-only for verification.
    path = Path(raw).expanduser()
    if not path.is_absolute():
        raise SystemExit(f"error: use an absolute backup folder path: {raw}")
    path = path.resolve()
    try:
        path.relative_to(REPO_ROOT.resolve())
    except ValueError:
        pass
    else:
        raise SystemExit(
            f"error: keep the full backup outside this repository: {path}"
        )
    if path.exists() and not path.is_dir():
        raise SystemExit(f"error: backup folder is not a directory: {path}")
    return path


def session_full_backup_path(value: Any) -> Path:
    if not isinstance(value, str):
        raise SystemExit("error: invalid full backup in guided session")
    if not Path(value).is_absolute():
        return repo_artifact_path(value, "full backup")
    path = Path(value)
    if path.suffix != ".img":
        raise SystemExit(f"error: invalid full backup in guided session: {path}")
    return validate_backup_dir(str(path.parent)) / path.name


def write_modified_backup_note(full_backup: Path, release: str) -> Path:
    note = full_backup.with_name(f"{full_backup.name}.NOTE.txt")
    if not note.exists():
        note.write_text(
            f"{full_backup.name} is a full backup of a T440W that carried a "
            f"modified install (part of {release} plus other images), not "
            "stock firmware. Restoring it returns the phone to that modified "
            "state. Keep a stock backup separately; this one cannot replace "
            f"it. Written by the {release} guided installer on "
            f"{datetime.now(timezone.utc).strftime('%Y-%m-%d')}.\n",
            encoding="utf-8",
        )
    return note


def choose_backup_dir(cli_value: Path | None, *, modified: bool = False) -> Path:
    default = Path.home() / DEFAULT_BACKUP_DIR_NAME
    if cli_value is not None:
        backup_dir = validate_backup_dir(str(cli_value))
    else:
        print()
        if modified:
            print(
                "The full backup (about 29 GiB) captures this phone's current "
                "modified state, not stock."
            )
        else:
            print("The full backup (about 29 GiB) is the only way back to stock.")
        answer = ask(f"Backup folder [{default}]: ").strip()
        backup_dir = validate_backup_dir(answer or str(default))
    if install.looks_cloud_synced(backup_dir):
        print(
            f"WARNING  {backup_dir} looks like a cloud-synced folder. The "
            "backup holds your personal data and phone identifiers, and "
            "syncing 29 GiB can be slow or incomplete."
        )
        answer = ask("Use it anyway? [y/N] ").strip().lower()
        if answer not in ("y", "yes"):
            raise SystemExit("aborted: choose a local backup folder")
    print(f"OK  full backup folder: {backup_dir}")
    return backup_dir


def space_needs(
    manifest: dict[str, Any],
    assets: list[dict[str, Any]],
    session: dict[str, Any],
    full_backup: Path,
) -> list[tuple[Path, int, str]]:
    device = manifest["device"]
    release_dir = REPO_ROOT / "artifacts/releases" / manifest["release"]
    ranges = sum(asset["size"] for asset in assets)
    needs = []
    if not full_backup.exists():
        needs.append(
            (
                full_backup.parent,
                device["total_sectors"] * device["sector_size"],
                "full backup",
            )
        )
    missing = sum(
        asset["size"]
        for asset in assets
        if not (release_dir / asset["name"]).is_file()
        or (release_dir / asset["name"]).stat().st_size != asset["size"]
    )
    needs.append((release_dir, missing, "release images"))
    # Target backups plus the pre-write and post-write read-backs that
    # flash() keeps beside them.
    if "target_backup" in session:
        target_dir = repo_artifact_path(session["target_backup"], "target backup")
        needs.append((target_dir, 2 * ranges, "flash read-backs"))
    else:
        needs.append(
            (REPO_ROOT / "artifacts/backups", 3 * ranges, "target backups")
        )
    return needs


def nearest_existing(path: Path) -> Path:
    while not path.exists() and path != path.parent:
        path = path.parent
    return path


def check_free_space(needs: list[tuple[Path, int, str]]) -> None:
    volumes: dict[int, tuple[Path, int, list[str]]] = {}
    for path, size, label in needs:
        if size <= 0:
            continue
        existing = nearest_existing(path)
        key = existing.stat().st_dev
        first, total, labels = volumes.get(key, (existing, 0, []))
        volumes[key] = (first, total + size, [*labels, label])
    for path, total, labels in volumes.values():
        required = total + SPACE_MARGIN
        free = shutil.disk_usage(path).free
        if free < required:
            raise SystemExit(
                f"error: the disk holding {path} has {format_size(free)} free; "
                f"{format_size(required)} is needed for {', '.join(labels)}. "
                "Free some space and rerun. Nothing was downloaded or written."
            )
        print(
            f"OK  {format_size(free)} free on the disk holding {path} "
            f"({format_size(required)} needed)"
        )


def edl_present() -> bool:
    checker = REPO_ROOT / "tooling/scripts/check-device.sh"
    # SECURITY-REVIEW: fixed repository script with no arguments.
    status = subprocess.run([str(checker)], cwd=REPO_ROOT, check=False)
    return status.returncode == 0


def wait_for_edl(prompt: str = EDL_ENTRY_PROMPT) -> None:
    if edl_present():
        print("OK  the phone is already in EDL mode")
        return
    while True:
        print()
        print(prompt)
        ask("")
        if edl_present():
            return
        answer = ask("EDL was not detected. Retry? [Y/n] ").strip().lower()
        if answer in ("", "y", "yes"):
            continue
        raise SystemExit("aborted: no EDL device detected")


def archive_guided_session(release: str) -> Path:
    session_path = guided_session_path(release)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    archive = session_path.parent / "archive" / stamp
    archive.mkdir(parents=True, exist_ok=False)
    for name in ("session.json", "identity.json"):
        path = session_path.with_name(name)
        if path.is_file():
            path.replace(archive / name)
    return archive


def choose_completed_session_action(
    release: str, assets: list[dict[str, Any]]
) -> str:
    total = sum(asset["size"] for asset in assets)
    print()
    print(f"This computer already completed a {release} install.")
    print(f"  v  verify the installed release (read-only; reads {format_size(total)})")
    print("  n  start a new install session (archives the old session file;")
    print("     backups stay where they are)")
    print("  e  exit without touching the phone")
    answer = ask("Choose [v/n/E]: ").strip().lower()
    return {"v": "verify", "n": "new"}.get(answer, "exit")


def require_slot_b(loader: Path, log_path: Path, release: str) -> None:
    slot = get_active_slot(loader, log_path)
    if slot != "b":
        raise SystemExit(
            slot_error(slot, release, "Nothing was downloaded or written.")
        )
    print("OK  active slot is B")


def guided_install(
    manifest: dict[str, Any],
    assets: list[dict[str, Any]],
    loader: Path,
    *,
    backup_dir: Path | None = None,
) -> None:
    release = manifest["release"]
    session = load_guided_session(release)
    print(f"T440W Android installer ({release}, latest supported release)")
    print("This supports only the exact T440W hardware and slot-B layout.")
    check_host_tools()
    if install.looks_cloud_synced(REPO_ROOT):
        print(
            f"WARNING  this repository is in a cloud-synced folder ({REPO_ROOT}). "
            "Target backups, logs and the session's phone identifiers are "
            "stored under artifacts/ and evidence/ here."
        )

    if session.get("flash_complete") is True:
        action = choose_completed_session_action(release, assets)
        if action == "exit":
            print("No changes were made.")
            return
        if action == "verify":
            wait_for_edl()
            state, _ = verify_installed(manifest, assets, loader)
            if state != "installed":
                raise SystemExit(
                    f"error: the phone does not carry the complete {release}. "
                    "Do not reboot into a modified install; see "
                    "docs/runbooks/backup-and-restore.md."
                )
            return
        archive = archive_guided_session(release)
        print(f"OK  archived the previous session to {archive}")
        print("    Its full and target backups were not moved or deleted.")
        session = {"schema": 1, "release": release}

    confirm_install_plan(manifest, assets)

    # Identity, GPT and slot checks take seconds, so run them before the
    # multi-gigabyte download.
    wait_for_edl()
    probe_dir = REPO_ROOT / "evidence/logs" / f"install-{release}-probe"
    identity = probe_live(
        manifest, assets, loader, probe_dir, cached_identity=load_edl_identity()
    )
    save_edl_identity(identity)
    # The programmer only prints the identity block on the first client
    # connection after a fresh EDL entry, so persist it for the backup script
    # and reuse it for the later, reconnecting steps of this session.
    identity_path = guided_session_path(release).with_name("identity.json")
    install.write_json(
        identity_path,
        {field: identity[field] for field in install.IDENTITY_FIELDS},
    )
    require_slot_b(loader, probe_dir / "get-active-slot.log", release)

    if "target_backup" not in session:
        state = check_installed_ranges(
            manifest, assets, loader, identity, "b", quick=True
        )
        if state == "installed":
            print(
                f"{release} already appears to be installed on this phone. "
                "Nothing needs to be downloaded, backed up or written."
            )
            total = sum(asset["size"] for asset in assets)
            answer = ask(
                "Read every release range to confirm (read-only, "
                f"{format_size(total)})? [y/N] "
            ).strip().lower()
            if answer in ("y", "yes"):
                verify_installed(
                    manifest, assets, loader, known_identity=identity
                )
            return
        if state == "partial" and session.get("phone_state") != "modified":
            confirm_exact(
                f"Part of {release} is already on this phone and the rest "
                "differs, so it carries a different or modified build, and "
                "this computer has no target backups for it. If you continue, "
                "the full backup captures this modified state, not stock. Keep "
                "any older stock backup you have; it is the only way back to "
                "stock. The target backups taken next become the rollback to "
                "the current build. See docs/runbooks/backup-and-restore.md.",
                MODIFIED_PHONE_PHRASE,
                on_end="nothing was downloaded or written",
            )
            session["phone_state"] = "modified"
            save_guided_session(session)

    if "full_backup" in session:
        full_backup = session_full_backup_path(session["full_backup"])
    else:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        full_backup = (
            choose_backup_dir(
                backup_dir, modified=session.get("phone_state") == "modified"
            )
            / f"t440w-full-emmc-{stamp}.img"
        )
        session["full_backup"] = str(full_backup)
        save_guided_session(session)
    check_free_space(space_needs(manifest, assets, session, full_backup))

    _, asset_paths = ensure_release_assets(manifest, assets)
    session["assets_verified"] = True
    save_guided_session(session)

    wait_for_edl(
        "The phone is no longer in EDL mode. Put it back in EDL mode, "
        "then press Enter."
    )
    recheck_dir = probe_dir / "after-download"
    identity = probe_live(
        manifest, assets, loader, recheck_dir, known_identity=identity
    )
    require_slot_b(loader, recheck_dir / "get-active-slot.log", release)

    receipt = backup_receipt_path(full_backup)
    if not full_backup.exists() and not receipt.exists():
        full_backup.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [str(REPO_ROOT / "tooling/scripts/backup.sh"), str(full_backup)],
            cwd=REPO_ROOT,
            check=True,
            env={**os.environ, "T440W_IDENTITY_JSON": str(identity_path)},
        )
    elif not full_backup.is_file() or not receipt.is_file():
        raise SystemExit(
            "error: the prior full backup is incomplete. Preserve it for "
            f"diagnosis, remove the session at {guided_session_path(release)}, "
            "and restart with a fresh output path."
        )
    copy_names = receipt.name
    if session.get("phone_state") == "modified":
        note = write_modified_backup_note(full_backup, release)
        copy_names = f"{receipt.name} and {note.name}"

    backup_receipt = load_json(receipt)
    backup_digest = require_hex_digest(
        backup_receipt.get("sha256"), "full backup receipt sha256"
    )
    if not backup_is_protected(session, backup_digest):
        confirm_exact(
            f"Copy {full_backup} with {copy_names} to a second protected "
            "location, such as an external drive, before continuing.",
            "BACKUP SAFE",
            on_end="nothing was written to the phone; rerun the installer to "
            "continue with the saved backup",
        )
        session["backup_protected"] = True
        session["protected_backup_sha256"] = backup_digest
        save_guided_session(session)

    if "target_backup" in session:
        target_backup = repo_artifact_path(
            session["target_backup"], "target backup"
        )
        if not (target_backup / "backup-receipt.json").is_file():
            raise SystemExit(
                f"error: incomplete target backup in session: {target_backup}"
            )
    else:
        target_backup = backup_targets(
            manifest,
            assets,
            loader,
            full_backup,
            None,
            known_identity=identity,
        )
        session["target_backup"] = str(target_backup.relative_to(REPO_ROOT))
        save_guided_session(session)

    flash(
        manifest,
        assets,
        asset_paths,
        loader,
        full_backup,
        target_backup,
        known_identity=identity,
    )
    session["flash_complete"] = True
    save_guided_session(session)

    run_post_boot_steps()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release_dir", type=Path, nargs="?")
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument(
        "--guided",
        action="store_true",
        help="download and safely install the latest supported release",
    )
    actions.add_argument(
        "--probe-edl",
        action="store_true",
        help="read and verify live EDL identity/GPT; perform no writes",
    )
    actions.add_argument(
        "--verify-installed",
        action="store_true",
        help="compare every release range on the phone with the release; "
        "perform no writes",
    )
    actions.add_argument(
        "--backup-targets",
        action="store_true",
        help="read all target ranges into a fresh rollback directory",
    )
    actions.add_argument(
        "--flash",
        action="store_true",
        help="write and read back the release after interactive confirmation",
    )
    parser.add_argument(
        "--backup-dir",
        type=Path,
        help="folder outside the repository for the guided full backup "
        f"(default: ~/{DEFAULT_BACKUP_DIR_NAME}, asked interactively)",
    )
    parser.add_argument("--full-backup", type=Path)
    parser.add_argument(
        "--target-backup",
        type=Path,
        help="existing backup receipt for --flash, or output for --backup-targets",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if sys.version_info < MIN_PYTHON:
        raise SystemExit(
            f"error: Python {'.'.join(map(str, MIN_PYTHON))} or newer is "
            f"required; this is {sys.version.split()[0]}. Install a newer "
            "Python, delete .venv, and rerun tooling/scripts/install-release.sh."
        )
    manifest, assets = install.load_release()
    loader = verify_loader(manifest)
    if args.backup_dir is not None and not args.guided:
        raise SystemExit("error: --backup-dir is only used with --guided")
    if args.guided:
        if args.release_dir is not None:
            raise SystemExit("error: --guided does not accept release_dir")
        guided_install(manifest, assets, loader, backup_dir=args.backup_dir)
        return 0
    if args.verify_installed:
        if args.release_dir is not None:
            raise SystemExit("error: --verify-installed does not accept release_dir")
        state, _ = verify_installed(manifest, assets, loader)
        return 0 if state == "installed" else 1
    if args.release_dir is None:
        raise SystemExit(
            "error: release_dir is required unless using --guided or "
            "--verify-installed"
        )
    asset_paths = verify_assets(args.release_dir.resolve(), assets)

    if args.probe_edl:
        release = manifest["release"]
        probe_logs = REPO_ROOT / "evidence/logs" / f"install-{release}-probe"
        save_edl_identity(
            probe_live(
                manifest,
                assets,
                loader,
                probe_logs,
                cached_identity=load_edl_identity(),
            )
        )
        slot = get_active_slot(loader, probe_logs / "get-active-slot.log")
        if slot != "b":
            raise SystemExit(slot_error(slot, release, "Nothing was written."))
        print("OK  active slot is B")
    elif args.backup_targets:
        if args.full_backup is None:
            raise SystemExit("error: --backup-targets requires --full-backup")
        backup_targets(
            manifest,
            assets,
            loader,
            args.full_backup.resolve(),
            args.target_backup.resolve() if args.target_backup else None,
        )
    elif args.flash:
        if args.full_backup is None or args.target_backup is None:
            raise SystemExit(
                "error: --flash requires --full-backup and --target-backup"
            )
        flash(
            manifest,
            assets,
            asset_paths,
            loader,
            args.full_backup.resolve(),
            args.target_backup.resolve(),
        )
    else:
        print_plan(manifest, assets)
    return 0


if __name__ == "__main__":
    sys.exit(main())
