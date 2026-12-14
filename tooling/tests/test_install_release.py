from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock


REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = REPO_ROOT / "tooling/scripts"
INSTALLER_SOURCE = SCRIPTS / "install-release.py"
sys.path.insert(0, str(SCRIPTS))

import t440w_install_lib as install_lib

SPEC = importlib.util.spec_from_file_location(
    "install_release", SCRIPTS / "install-release.py"
)
assert SPEC is not None and SPEC.loader is not None
install_release = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(install_release)


class FakeResponse(io.BytesIO):
    status = 200


class InstallerTests(unittest.TestCase):
    def test_tracked_manifest_is_valid_and_ordered(self) -> None:
        manifest, assets = install_lib.load_release()
        self.assertEqual(manifest["release"], install_lib.RELEASE)
        self.assertEqual(len(assets), 8)
        self.assertEqual(assets[-1]["target"], "vbmeta_b")
        kinds = [asset["kind"] for asset in assets]
        self.assertEqual(kinds, sorted(kinds, key=("payload", "metadata", "verification").index))

    def test_manifest_digest_is_pinned_once(self) -> None:
        self.assertEqual(
            install_lib.sha256_file(install_lib.DEFAULT_MANIFEST),
            install_lib.EXPECTED_MANIFEST_SHA256,
        )
        self.assertFalse(hasattr(install_release, "EXPECTED_MANIFEST_SHA256"))

    def test_download_asset_writes_exact_payload(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / "asset.img"
            with mock.patch.object(
                install_release.urllib.request,
                "urlopen",
                return_value=FakeResponse(b"abc"),
            ):
                install_release.download_asset(
                    "https://example.invalid/asset.img", destination, 3
                )
            self.assertEqual(destination.read_bytes(), b"abc")
            self.assertFalse(destination.with_name("asset.img.part").exists())

    def test_guided_session_round_trip_is_version_bound(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with mock.patch.object(install_release, "REPO_ROOT", root):
                session = {
                    "schema": 1,
                    "release": "v-test",
                    "full_backup": "artifacts/backups/full.img",
                }
                install_release.save_guided_session(session)
                self.assertEqual(
                    install_release.load_guided_session("v-test"), session
                )
                wrong_path = install_release.guided_session_path("v-other")
                wrong_path.parent.mkdir(parents=True)
                wrong_path.write_text(
                    json.dumps(session),
                    encoding="utf-8",
                )
                with self.assertRaises(SystemExit):
                    install_release.load_guided_session("v-other")

    def test_backup_protection_is_boolean_and_digest_bound(self) -> None:
        digest = "a" * 64
        self.assertFalse(
            install_release.backup_is_protected(
                {
                    "backup_protected": "false",
                    "protected_backup_sha256": digest,
                },
                digest,
            )
        )
        self.assertFalse(
            install_release.backup_is_protected(
                {
                    "backup_protected": True,
                    "protected_backup_sha256": "b" * 64,
                },
                digest,
            )
        )
        self.assertTrue(
            install_release.backup_is_protected(
                {
                    "backup_protected": True,
                    "protected_backup_sha256": digest,
                },
                digest,
            )
        )

    def test_partial_flash_rechecks_prefix_and_writes_only_remaining(self) -> None:
        first_data = b"a"
        second_data = b"b"
        first_hash = hashlib.sha256(first_data).hexdigest()
        second_hash = hashlib.sha256(second_data).hexdigest()
        assets = [
            {
                "name": "first.img",
                "target": "first",
                "raw_lba": 10,
                "sectors": 1,
                "size": 1,
                "sha256": first_hash,
            },
            {
                "name": "second.img",
                "target": "second",
                "raw_lba": 20,
                "sectors": 1,
                "size": 1,
                "sha256": second_hash,
            },
        ]
        manifest = {"release": "v-test"}

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target_backup = root / "target"
            flash_dir = target_backup / "flash-v-test"
            flash_dir.mkdir(parents=True)
            (flash_dir / "flash-receipt.json").write_text(
                json.dumps(
                    {
                        "schema": 1,
                        "release": "v-test",
                        "complete": False,
                        "verified": [
                            {
                                "target": "first",
                                "raw_lba": 10,
                                "sectors": 1,
                                "sha256": first_hash,
                                "verified_utc": "test",
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            sources = {}
            backups = {}
            for asset, data, backup_data in zip(
                assets,
                (first_data, second_data),
                (b"x", b"z"),
            ):
                source = root / asset["name"]
                source.write_bytes(data)
                sources[asset["name"]] = source
                backup = root / f"{asset['target']}-before.img"
                backup.write_bytes(backup_data)
                backups[asset["target"]] = backup

            commands: list[list[str]] = []
            live_second = b"z"

            def fake_edl(
                args: list[str], loader: Path, log_path: Path, *, capture: bool = False
            ) -> str:
                nonlocal live_second
                del loader, log_path, capture
                commands.append(args)
                if args[0] == "ws" and args[1] == "20":
                    live_second = Path(args[2]).read_bytes()
                if args[0] == "rs":
                    output = Path(args[3])
                    output.parent.mkdir(parents=True, exist_ok=True)
                    output.write_bytes(
                        first_data if args[1] == "10" else live_second
                    )
                return ""

            full_state = {
                "sha256": "0" * 64,
                "device_identity": {},
                "gpt_geometry_sha256": "1" * 64,
            }
            target_state = {
                "live_primary_gpt_sha256": "2" * 64,
                "paths": backups,
                "digests": {
                    target: hashlib.sha256(path.read_bytes()).hexdigest()
                    for target, path in backups.items()
                },
            }
            live_state = {
                "primary_gpt_sha256": "2" * 64,
                "gpt_geometry_sha256": "1" * 64,
            }
            with (
                mock.patch.object(
                    install_release, "verify_full_backup", return_value=full_state
                ),
                mock.patch.object(
                    install_release, "verify_target_backup", return_value=target_state
                ),
                mock.patch.object(
                    install_release, "probe_live", return_value=live_state
                ),
                mock.patch.object(install_release, "require_same_device"),
                mock.patch.object(
                    install_release, "get_active_slot", return_value="b"
                ),
                mock.patch.object(install_release, "confirm_exact") as confirm,
                mock.patch.object(install_release, "run_edl", side_effect=fake_edl),
            ):
                install_release.flash(
                    manifest,
                    assets,
                    sources,
                    root / "loader.bin",
                    root / "full.img",
                    target_backup,
                )

            writes = [command for command in commands if command[0] == "ws"]
            reads = [command for command in commands if command[0] == "rs"]
            self.assertEqual([command[1] for command in writes], ["20"])
            self.assertTrue(all("--skipresponse" not in command for command in writes))
            self.assertTrue(all("--skipresponse" in command for command in reads))
            confirm.assert_called_once()
            receipt = json.loads(
                (flash_dir / "flash-receipt.json").read_text(encoding="utf-8")
            )
            self.assertTrue(receipt["complete"])
            self.assertEqual(
                [entry["target"] for entry in receipt["verified"]],
                ["first", "second"],
            )

    def test_resume_cannot_reuse_a_stale_readback_file(self) -> None:
        data = b"a"
        digest = hashlib.sha256(data).hexdigest()
        asset = {
            "name": "first.img",
            "target": "first",
            "raw_lba": 10,
            "sectors": 1,
            "size": 1,
            "sha256": digest,
        }
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target_backup = root / "target"
            flash_dir = target_backup / "flash-v-test"
            flash_dir.mkdir(parents=True)
            stale = flash_dir / "first-resume-check.img"
            stale.write_bytes(data)
            install_lib.write_json(
                flash_dir / "flash-receipt.json",
                {
                    "schema": 1,
                    "release": "v-test",
                    "complete": True,
                    "verified": [
                        {
                            "target": "first",
                            "raw_lba": 10,
                            "sectors": 1,
                            "sha256": digest,
                        }
                    ],
                },
            )
            source = root / "first.img"
            source.write_bytes(data)
            full_state = {
                "sha256": "0" * 64,
                "device_identity": {},
                "gpt_geometry_sha256": "1" * 64,
            }
            with (
                mock.patch.object(
                    install_release, "verify_full_backup", return_value=full_state
                ),
                mock.patch.object(
                    install_release,
                    "verify_target_backup",
                    return_value={
                        "live_primary_gpt_sha256": "2" * 64,
                        "paths": {},
                        "digests": {},
                    },
                ),
                mock.patch.object(
                    install_release,
                    "probe_live",
                    return_value={
                        "primary_gpt_sha256": "2" * 64,
                        "gpt_geometry_sha256": "1" * 64,
                    },
                ),
                mock.patch.object(install_release, "require_same_device"),
                mock.patch.object(
                    install_release, "get_active_slot", return_value="b"
                ),
                mock.patch.object(install_release, "run_edl", return_value=""),
            ):
                with self.assertRaises(SystemExit):
                    install_release.flash(
                        {"release": "v-test"},
                        [asset],
                        {"first.img": source},
                        root / "loader.bin",
                        root / "full.img",
                        target_backup,
                    )
            self.assertFalse(stale.exists())

    def test_in_progress_write_is_promoted_when_live_bytes_match_release(self) -> None:
        release_data = b"r"
        backup_data = b"b"
        digest = hashlib.sha256(release_data).hexdigest()
        asset = {
            "name": "release.img",
            "target": "target",
            "raw_lba": 10,
            "sectors": 1,
            "size": 1,
            "sha256": digest,
        }
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target_backup = root / "target-backup"
            flash_dir = target_backup / "flash-v-test"
            flash_dir.mkdir(parents=True)
            install_lib.write_json(
                flash_dir / "flash-receipt.json",
                {
                    "schema": 1,
                    "release": "v-test",
                    "complete": False,
                    "in_progress": "target",
                    "verified": [],
                },
            )
            source = root / "release.img"
            source.write_bytes(release_data)
            backup = root / "target-before.img"
            backup.write_bytes(backup_data)
            commands: list[list[str]] = []

            def fake_edl(
                args: list[str], loader: Path, log_path: Path, *, capture: bool = False
            ) -> str:
                del loader, log_path, capture
                commands.append(args)
                if args[0] == "rs":
                    Path(args[3]).write_bytes(release_data)
                return ""

            full_state = {
                "sha256": "0" * 64,
                "device_identity": {},
                "gpt_geometry_sha256": "1" * 64,
            }
            with (
                mock.patch.object(
                    install_release, "verify_full_backup", return_value=full_state
                ),
                mock.patch.object(
                    install_release,
                    "verify_target_backup",
                    return_value={
                        "live_primary_gpt_sha256": "2" * 64,
                        "paths": {"target": backup},
                        "digests": {
                            "target": hashlib.sha256(backup_data).hexdigest()
                        },
                    },
                ),
                mock.patch.object(
                    install_release,
                    "probe_live",
                    return_value={
                        "primary_gpt_sha256": "2" * 64,
                        "gpt_geometry_sha256": "1" * 64,
                    },
                ),
                mock.patch.object(install_release, "require_same_device"),
                mock.patch.object(
                    install_release, "get_active_slot", return_value="b"
                ),
                mock.patch.object(install_release, "confirm_exact") as confirm,
                mock.patch.object(install_release, "run_edl", side_effect=fake_edl),
            ):
                install_release.flash(
                    {"release": "v-test"},
                    [asset],
                    {"release.img": source},
                    root / "loader.bin",
                    root / "full.img",
                    target_backup,
                )

            self.assertFalse(any(command[0] == "ws" for command in commands))
            confirm.assert_not_called()
            receipt = install_lib.load_json(flash_dir / "flash-receipt.json")
            self.assertTrue(receipt["complete"])
            self.assertNotIn("in_progress", receipt)

    def test_device_binding_rejects_serial_mismatch(self) -> None:
        backup = {
            "device_identity": {
                "hwid": "h",
                "chip_serial": "chip",
                "emmc_serial": 1,
                "total_blocks": 2,
                "block_size": 512,
            },
            "gpt_geometry_sha256": "gpt",
        }
        live = {
            **backup["device_identity"],
            "emmc_serial": 2,
            "gpt_geometry_sha256": "gpt",
        }
        with self.assertRaises(SystemExit):
            install_release.require_same_device(backup, live)


IDENTITY = {
    "hwid": "0x002980e100420071",
    "chip_serial": "0xbcbcc701",
    "emmc_serial": 841155977,
    "total_blocks": 61079552,
    "block_size": 512,
}
IDENTITY_LOG = (
    "main - Mode detected: sahara\n"
    "HWID:              0x002980e100420071 (MSM_ID:0x002980e1,OEM_ID:0x0042,"
    "MODEL_ID:0x0071)\n"
    "firehose - INFO: Chip serial num: 3166488321 (0xbcbcc701)\n"
    "firehose - total_blocks:61079552\n"
    "firehose - block_size:512\n"
    "firehose - serial_num:841155977\n"
)
# A reconnect to an already-running programmer prints no identity block.
STALE_LOG = "main - Mode detected: firehose\nParsing Lun 0:\n"
OPTIONAL_NOTICES = (
    "Capstone library is missing (optional).\n"
    "Keystone library is missing (optional).\n"
)


class IdentityReuseTests(unittest.TestCase):
    def _probe(
        self,
        log_text: str,
        *,
        known_identity: dict[str, object] | None,
        cached_identity: dict[str, object] | None = None,
    ) -> dict[str, object]:
        def fake_edl(
            args: list[str], loader: Path, log_path: Path, *, capture: bool = False
        ) -> str:
            del loader, log_path
            if args[0] == "printgpt":
                self.assertTrue(capture)
                return log_text
            Path(args[3]).write_bytes(b"\0" * (34 * 512))
            return ""

        manifest = {
            "device": {
                "hwid": "0x002980e100420071",
                "total_sectors": 61079552,
                "sector_size": 512,
            }
        }
        with tempfile.TemporaryDirectory() as directory:
            with (
                mock.patch.object(
                    install_release, "run_edl", side_effect=fake_edl
                ),
                mock.patch.object(install_release, "read_gpt", return_value=[]),
                mock.patch.object(install_release, "verify_reference_gpt"),
                mock.patch.object(
                    install_release, "sha256_file", return_value="a" * 64
                ),
                mock.patch.object(
                    install_release,
                    "gpt_geometry_sha256",
                    return_value="b" * 64,
                ),
            ):
                return install_release.probe_live(
                    manifest,
                    [],
                    Path(directory) / "loader.bin",
                    Path(directory),
                    known_identity=known_identity,
                    cached_identity=cached_identity,
                )

    def test_reconnect_reuses_identity_captured_at_session_start(self) -> None:
        identity = self._probe(STALE_LOG, known_identity=IDENTITY)
        for field in install_lib.IDENTITY_FIELDS:
            self.assertEqual(identity[field], IDENTITY[field])
        self.assertEqual(identity["primary_gpt_sha256"], "a" * 64)
        self.assertEqual(identity["gpt_geometry_sha256"], "b" * 64)

    def test_stale_log_without_captured_identity_is_rejected(self) -> None:
        with self.assertRaises(SystemExit) as raised:
            self._probe(STALE_LOG, known_identity=None)
        self.assertIn("incomplete HWID/storage identity", str(raised.exception))

    def test_reconnect_rejects_changed_identity(self) -> None:
        changed = {**IDENTITY, "chip_serial": "0xdeadbeef"}
        with self.assertRaises(SystemExit) as raised:
            self._probe(IDENTITY_LOG, known_identity=changed)
        self.assertIn("changed during the install", str(raised.exception))

    def test_missing_optional_package_notices_are_ignored(self) -> None:
        identity = self._probe(
            OPTIONAL_NOTICES + IDENTITY_LOG, known_identity=None
        )
        for field in install_lib.IDENTITY_FIELDS:
            self.assertEqual(identity[field], IDENTITY[field])
        with tempfile.TemporaryDirectory() as directory:
            with mock.patch.object(
                install_release,
                "run_edl",
                return_value=OPTIONAL_NOTICES + "Current active slot: b\n",
            ):
                slot = install_release.get_active_slot(
                    Path(directory) / "loader.bin", Path(directory) / "slot.log"
                )
        self.assertEqual(slot, "b")

    def test_fresh_log_still_parses_with_captured_identity(self) -> None:
        identity = self._probe(IDENTITY_LOG, known_identity=IDENTITY)
        for field in install_lib.IDENTITY_FIELDS:
            self.assertEqual(identity[field], IDENTITY[field])

    def test_running_programmer_reuses_saved_identity_for_same_gpt(self) -> None:
        cached = {**IDENTITY, "primary_gpt_sha256": "a" * 64}
        identity = self._probe(
            STALE_LOG, known_identity=None, cached_identity=cached
        )
        for field in install_lib.IDENTITY_FIELDS:
            self.assertEqual(identity[field], IDENTITY[field])

    def test_saved_identity_for_another_gpt_is_rejected(self) -> None:
        cached = {**IDENTITY, "primary_gpt_sha256": "c" * 64}
        with self.assertRaises(SystemExit) as raised:
            self._probe(STALE_LOG, known_identity=None, cached_identity=cached)
        self.assertIn("partition table does not match", str(raised.exception))
        self.assertIn("Nothing was written", str(raised.exception))

    def test_fresh_identity_wins_over_saved_identity(self) -> None:
        cached = {
            **IDENTITY,
            "chip_serial": "0xdeadbeef",
            "primary_gpt_sha256": "c" * 64,
        }
        identity = self._probe(
            IDENTITY_LOG, known_identity=None, cached_identity=cached
        )
        self.assertEqual(identity["chip_serial"], IDENTITY["chip_serial"])

    def test_saved_identity_round_trips_with_gpt_hash(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with mock.patch.object(
                install_release, "REPO_ROOT", Path(directory)
            ):
                self.assertIsNone(install_release.load_edl_identity())
                install_release.save_edl_identity(
                    {**LIVE_IDENTITY, "gpt_geometry_sha256": "b" * 64}
                )
                loaded = install_release.load_edl_identity()
        self.assertEqual(
            loaded, {**IDENTITY, "primary_gpt_sha256": "2" * 64}
        )

    def test_captured_identity_file_is_validated(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "identity.json"
            path.write_text(json.dumps(IDENTITY), encoding="utf-8")
            self.assertEqual(install_lib.load_identity_file(path), IDENTITY)
            install_lib.check_edl_identity(
                install_lib.load_identity_file(path),
                {
                    "device": {
                        "hwid": "0x002980e100420071",
                        "total_sectors": 61079552,
                        "sector_size": 512,
                    }
                },
            )
            path.write_text(
                json.dumps({**IDENTITY, "hwid": "0x0"}), encoding="utf-8"
            )
            with self.assertRaises(SystemExit):
                install_lib.load_identity_file(path)


RANGE_DATA = {"first": b"a", "second": b"b", "big": b"cccc"}
RANGE_ASSETS = [
    {
        "name": f"{target}.img",
        "target": target,
        "raw_lba": lba,
        "sectors": 1,
        "size": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }
    for lba, (target, data) in zip((10, 20, 30), RANGE_DATA.items())
]
LIVE_IDENTITY = {
    **IDENTITY,
    "gpt_geometry_sha256": "1" * 64,
    "primary_gpt_sha256": "2" * 64,
}


class StopFlow(Exception):
    pass


class MessageTests(unittest.TestCase):
    def test_plan_lists_steps_phrases_times_and_untested_features(self) -> None:
        manifest, assets = install_lib.load_release()
        output = io.StringIO()
        with (
            mock.patch("builtins.input", return_value="y"),
            mock.patch("sys.stdout", output),
        ):
            install_release.confirm_install_plan(manifest, assets)
        text = output.getvalue()
        self.assertIn("BACKUP SAFE", text)
        self.assertIn(install_release.flash_phrase(manifest["release"]), text)
        self.assertIn("about 15 minutes", text)
        self.assertIn("Not release-tested yet: telephony", text)
        with (
            mock.patch("builtins.input", return_value=""),
            mock.patch("sys.stdout", io.StringIO()),
        ):
            with self.assertRaises(SystemExit):
                install_release.confirm_install_plan(manifest, assets)

    def test_flash_asks_for_the_phrase_shown_in_the_plan(self) -> None:
        source = INSTALLER_SOURCE.read_text(encoding="utf-8")
        self.assertEqual(source.count("FLASH T440W"), 1)
        self.assertIn("flash_phrase(release),", source)

    def test_edl_prompt_explains_both_entry_methods(self) -> None:
        self.assertIn("adb reboot edl", install_release.EDL_ENTRY_PROMPT)
        self.assertIn("hold both volume keys", install_release.EDL_ENTRY_PROMPT)

    def test_identity_errors_name_the_problem(self) -> None:
        manifest = {
            "device": {
                "hwid": "0x002980e100420071",
                "total_sectors": 61079552,
                "sector_size": 512,
            }
        }
        cases = {
            "wrong phone model": {**IDENTITY, "hwid": "0x0000000000000000"},
            "unsupported storage layout": {**IDENTITY, "total_blocks": 1},
        }
        for message, identity in cases.items():
            with self.subTest(message=message), self.assertRaises(SystemExit) as raised:
                install_lib.check_edl_identity(identity, manifest)
            self.assertIn(message, str(raised.exception))
            self.assertIn("Nothing was written", str(raised.exception))

    def test_slot_a_error_points_to_the_tracking_issue(self) -> None:
        message = install_release.slot_error("a", "v-test", "Nothing was written.")
        self.assertIn("slot A is active", message)
        self.assertIn("slot B", message)
        self.assertIn("/issues/11", message)


class PostBootTests(unittest.TestCase):
    def _run(self, answers: list[str], *, checks_pass: bool = True) -> mock.Mock:
        run = mock.Mock(
            return_value=mock.Mock(returncode=0 if checks_pass else 1)
        )
        with (
            mock.patch.object(install_release.subprocess, "run", run),
            mock.patch("builtins.input", side_effect=answers),
            mock.patch("sys.stdout", io.StringIO()),
        ):
            install_release.run_post_boot_steps()
        return run

    def test_checks_run_by_default_and_magisk_is_opt_in(self) -> None:
        run = self._run(["", ""])
        self.assertEqual(run.call_count, 1)
        self.assertTrue(run.call_args.args[0][0].endswith("verify-post-boot.sh"))

    def test_magisk_install_uses_the_tracked_apk_path(self) -> None:
        run = self._run(["", "y"])
        apk = install_lib.load_postboot_expectations()["magisk_manager_apk"]
        self.assertEqual(
            run.call_args.args[0], ["adb", "shell", "pm", "install", "-r", "-g", apk]
        )

    def test_declining_checks_skips_everything(self) -> None:
        self.assertEqual(self._run(["n"]).call_count, 0)

    def test_failed_checks_stop_before_magisk(self) -> None:
        with self.assertRaises(SystemExit):
            self._run([""], checks_pass=False)

    def _run_script_with_fake_adb(self, fingerprint: str) -> subprocess.CompletedProcess[str]:
        expected = install_lib.load_postboot_expectations()
        props = {
            "ro.boot.slot_suffix": expected["slot_suffix"],
            "ro.build.version.sdk": expected["sdk"],
            "ro.product.cpu.abi": expected["abi"],
            "ro.debuggable": "0",
            "ro.force_debuggable": "",
            "service.adb.root": "0",
            "ro.build.fingerprint": fingerprint,
        }
        cases = "\n".join(
            f'    "shell getprop {name}") echo "{value}" ;;'
            for name, value in props.items()
        )
        with tempfile.TemporaryDirectory() as directory:
            adb = Path(directory) / "adb"
            adb.write_text(
                "#!/usr/bin/env bash\n"
                'case "$*" in\n'
                f"{cases}\n"
                '    "shell getenforce") echo Enforcing ;;\n'
                '    "shell id") echo "uid=2000(shell)" ;;\n'
                '    "root") exit 1 ;;\n'
                '    shell\\ su*) echo 1 ;;\n'
                "esac\n",
                encoding="utf-8",
            )
            adb.chmod(0o755)
            return subprocess.run(
                ["bash", str(SCRIPTS / "verify-post-boot.sh")],
                env={**os.environ, "PATH": f"{directory}:{os.environ['PATH']}"},
                capture_output=True,
                text=True,
                check=False,
            )

    def test_post_boot_script_reads_tracked_expectations(self) -> None:
        fingerprint = install_lib.load_postboot_expectations()["fingerprint"]
        passed = self._run_script_with_fake_adb(fingerprint)
        self.assertEqual(passed.returncode, 0, passed.stderr)
        self.assertIn(f"OK    fingerprint: {fingerprint}", passed.stdout)
        failed = self._run_script_with_fake_adb("other/build:user/release-keys")
        self.assertEqual(failed.returncode, 1)
        self.assertIn("FAIL  fingerprint", failed.stderr)

    def test_expectations_are_tracked_and_validated(self) -> None:
        expected = install_lib.load_postboot_expectations()
        manifest, _ = install_lib.load_release()
        self.assertIn(manifest["device"]["product"], expected["fingerprint"])
        self.assertEqual(expected["slot_suffix"], f"_{manifest['device']['target_slot']}")
        script = (SCRIPTS / "verify-post-boot.sh").read_text(encoding="utf-8")
        self.assertNotIn(expected["fingerprint"], script)
        good = json.loads(
            install_lib.POSTBOOT_EXPECTATIONS.read_text(encoding="utf-8")
        )
        bad_values = {
            "release": "v9.9.9",
            "magisk_manager_apk": "/system/x.apk; reboot",
            "fingerprint": "",
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "postboot.json"
            for field, value in bad_values.items():
                with self.subTest(field=field):
                    path.write_text(
                        json.dumps({**good, field: value}), encoding="utf-8"
                    )
                    with self.assertRaises(SystemExit):
                        install_lib.load_postboot_expectations(path)


class HostPreflightTests(unittest.TestCase):
    def setUp(self) -> None:
        repo = tempfile.TemporaryDirectory()
        outside = tempfile.TemporaryDirectory()
        self.addCleanup(repo.cleanup)
        self.addCleanup(outside.cleanup)
        self.repo = Path(repo.name).resolve()
        self.outside = Path(outside.name).resolve()
        patcher = mock.patch.object(install_release, "REPO_ROOT", self.repo)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_backup_dir_must_be_absolute_and_outside_repo(self) -> None:
        self.assertEqual(
            install_release.validate_backup_dir(str(self.outside / "b")),
            self.outside / "b",
        )
        for bad in ("relative/backups", str(self.repo / "artifacts/backups")):
            with self.subTest(path=bad), self.assertRaises(SystemExit):
                install_release.validate_backup_dir(bad)
        (self.outside / "file").write_text("x", encoding="utf-8")
        with self.assertRaises(SystemExit):
            install_release.validate_backup_dir(str(self.outside / "file"))

    def test_session_full_backup_accepts_legacy_and_outside_paths(self) -> None:
        self.assertEqual(
            install_release.session_full_backup_path("artifacts/backups/full.img"),
            self.repo / "artifacts/backups/full.img",
        )
        outside = self.outside / "full.img"
        self.assertEqual(
            install_release.session_full_backup_path(str(outside)), outside
        )
        for bad in (
            str(self.repo / "evidence/full.img"),
            str(self.outside / "full.txt"),
            "../full.img",
        ):
            with self.subTest(path=bad), self.assertRaises(SystemExit):
                install_release.session_full_backup_path(bad)

    def test_default_backup_dir_is_outside_repo(self) -> None:
        with (
            mock.patch.object(Path, "home", return_value=self.outside),
            mock.patch("builtins.input", return_value=""),
        ):
            chosen = install_release.choose_backup_dir(None)
        self.assertEqual(chosen, self.outside / "T440W-backups")

    def test_cloud_synced_backup_dir_needs_confirmation(self) -> None:
        synced = self.outside / "Library/CloudStorage/Dropbox/backups"
        self.assertTrue(install_lib.looks_cloud_synced(synced))
        self.assertFalse(install_lib.looks_cloud_synced(self.outside / "b"))
        with mock.patch("builtins.input", return_value="n"):
            with self.assertRaises(SystemExit):
                install_release.choose_backup_dir(synced)
        with mock.patch("builtins.input", return_value="y"):
            self.assertEqual(install_release.choose_backup_dir(synced), synced)

    def test_space_needs_cover_backup_images_and_readbacks(self) -> None:
        manifest = {
            "release": "v-test",
            "device": {"total_sectors": 100, "sector_size": 512},
        }
        release_dir = self.repo / "artifacts/releases/v-test"
        release_dir.mkdir(parents=True)
        (release_dir / "first.img").write_bytes(b"a")
        full = self.outside / "full.img"
        needs = install_release.space_needs(manifest, RANGE_ASSETS, {}, full)
        self.assertEqual(
            [(path, size) for path, size, _ in needs],
            [
                (self.outside, 51200),
                (release_dir, 5),
                (self.repo / "artifacts/backups", 18),
            ],
        )
        full.write_bytes(b"")
        resumed = install_release.space_needs(
            manifest,
            RANGE_ASSETS,
            {"target_backup": "artifacts/backups/pre-v-test/x"},
            full,
        )
        self.assertEqual(
            [size for _, size, _ in resumed], [5, 12]
        )

    def test_free_space_is_summed_per_disk_and_aborts_early(self) -> None:
        usage = mock.Mock(free=install_release.SPACE_MARGIN + 10)
        needs = [(self.outside / "a", 6, "one"), (self.outside / "b", 4, "two")]
        with mock.patch.object(install_release.shutil, "disk_usage", return_value=usage):
            install_release.check_free_space(needs)
            needs.append((self.outside / "c", 1, "three"))
            with self.assertRaises(SystemExit) as raised:
                install_release.check_free_space(needs)
        self.assertIn("one, two, three", str(raised.exception))
        self.assertIn("Nothing was downloaded or written", str(raised.exception))

    def test_host_tools_explain_missing_adb_and_libusb(self) -> None:
        class NoBackendError(Exception):
            pass

        core = mock.Mock(NoBackendError=NoBackendError)
        usb = mock.Mock(core=core)
        output = io.StringIO()
        with (
            mock.patch.dict(sys.modules, {"usb": usb, "usb.core": core}),
            mock.patch.object(install_release.shutil, "which", return_value=None),
            mock.patch("sys.stdout", output),
        ):
            install_release.check_host_tools()
            self.assertIn("adb was not found", output.getvalue())
            core.find.side_effect = NoBackendError()
            with self.assertRaises(SystemExit) as raised:
                install_release.check_host_tools()
        self.assertIn("libusb", str(raised.exception))


class VerifyInstalledTests(unittest.TestCase):
    def _verify(
        self, live: dict[str, bytes], *, quick: bool = False, slot: str = "b"
    ) -> tuple[str, list[list[str]], Path]:
        commands: list[list[str]] = []
        by_lba = {
            str(asset["raw_lba"]): live[asset["target"]] for asset in RANGE_ASSETS
        }

        def fake_edl(
            args: list[str], loader: Path, log_path: Path, *, capture: bool = False
        ) -> str:
            del loader, log_path, capture
            commands.append(args)
            if args[0] == "rs":
                Path(args[3]).write_bytes(by_lba[args[1]])
            return ""

        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        with (
            mock.patch.object(install_release, "REPO_ROOT", root),
            mock.patch.object(install_release, "QUICK_CHECK_MAX_SIZE", 2),
            mock.patch.object(
                install_release, "probe_live", return_value=dict(LIVE_IDENTITY)
            ),
            mock.patch.object(install_release, "get_active_slot", return_value=slot),
            mock.patch.object(install_release, "run_edl", side_effect=fake_edl),
        ):
            state, _ = install_release.verify_installed(
                {"release": "v-test"},
                RANGE_ASSETS,
                root / "loader.bin",
                quick=quick,
            )
        return state, commands, root / "artifacts/verification/v-test"

    def test_full_verify_is_read_only_and_keeps_no_readbacks(self) -> None:
        state, commands, verification = self._verify(RANGE_DATA)
        self.assertEqual(state, "installed")
        self.assertEqual([command[1] for command in commands], ["10", "20", "30"])
        self.assertTrue(all(command[0] == "rs" for command in commands))
        self.assertTrue(all("--skipresponse" in command for command in commands))
        self.assertEqual(list(verification.rglob("*.img")), [])
        (report_path,) = verification.glob("*/report.json")
        report = json.loads(report_path.read_text(encoding="utf-8"))
        self.assertEqual(report["mode"], "full")
        self.assertEqual(report["state"], "installed")
        self.assertNotIn("chip_serial", json.dumps(report))

    def test_quick_check_reads_only_small_ranges(self) -> None:
        state, commands, _ = self._verify(RANGE_DATA, quick=True)
        self.assertEqual(state, "installed")
        self.assertEqual([command[1] for command in commands], ["10", "20"])

    def test_classifies_absent_and_partial_installs(self) -> None:
        stock = {"first": b"x", "second": b"y", "big": b"zzzz"}
        self.assertEqual(self._verify(stock)[0], "absent")
        self.assertEqual(self._verify({**stock, "first": b"a"})[0], "partial")

    def test_slot_a_reads_no_release_range(self) -> None:
        with self.assertRaises(SystemExit) as raised:
            self._verify(RANGE_DATA, slot="a")
        self.assertIn("slot B", str(raised.exception))


class GuidedOrderingTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.calls: list[str] = []
        self.answers: list[str] = []
        self.quick_state = "absent"
        self.slot = "b"
        self.probe = mock.Mock(side_effect=self._probe)
        self.assets = mock.Mock(side_effect=self._assets)
        self.verify = mock.Mock(return_value=("installed", dict(LIVE_IDENTITY)))

        def record(name: str, value: object = None):
            def side_effect(*args: object, **kwargs: object) -> object:
                del args, kwargs
                self.calls.append(name)
                return value() if callable(value) else value

            return side_effect

        backups = tempfile.TemporaryDirectory()
        self.addCleanup(backups.cleanup)
        self.backup_dir = Path(backups.name).resolve()

        for patcher in (
            mock.patch.object(install_release, "REPO_ROOT", self.root),
            mock.patch.object(install_release, "check_host_tools"),
            mock.patch.object(install_release, "confirm_install_plan"),
            mock.patch.object(
                install_release,
                "choose_backup_dir",
                side_effect=record("backup-dir", lambda: self.backup_dir),
            ),
            mock.patch.object(install_release, "space_needs", return_value=[]),
            mock.patch.object(
                install_release, "check_free_space", side_effect=record("space")
            ),
            mock.patch.object(
                install_release, "wait_for_edl", side_effect=record("wait")
            ),
            mock.patch.object(install_release, "edl_present", return_value=True),
            mock.patch.object(install_release, "probe_live", self.probe),
            mock.patch.object(
                install_release,
                "get_active_slot",
                side_effect=record("slot", lambda: self.slot),
            ),
            mock.patch.object(
                install_release,
                "check_installed_ranges",
                side_effect=record("quick", lambda: self.quick_state),
            ),
            mock.patch.object(install_release, "ensure_release_assets", self.assets),
            mock.patch.object(install_release, "verify_installed", self.verify),
            mock.patch("builtins.input", side_effect=lambda *_: self.answers.pop(0)),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def _probe(self, *args: object, **kwargs: object) -> dict[str, object]:
        del args, kwargs
        self.calls.append("probe")
        return dict(LIVE_IDENTITY)

    def _assets(self, *args: object) -> object:
        del args
        self.calls.append("assets")
        raise StopFlow

    def _run(self) -> None:
        install_release.guided_install(
            {"release": "v-test"}, RANGE_ASSETS, self.root / "loader.bin"
        )

    def test_device_checks_run_before_download(self) -> None:
        with self.assertRaises(StopFlow):
            self._run()
        self.assertEqual(
            self.calls,
            ["wait", "probe", "slot", "quick", "backup-dir", "space", "assets"],
        )
        session = install_release.load_guided_session("v-test")
        full_backup = Path(session["full_backup"])
        self.assertTrue(full_backup.is_absolute())
        self.assertEqual(full_backup.parent, self.backup_dir)

    def test_slot_a_fails_before_download(self) -> None:
        self.slot = "a"
        with self.assertRaises(SystemExit) as raised:
            self._run()
        self.assertIn("slot B", str(raised.exception))
        self.assertNotIn("assets", self.calls)
        self.assertNotIn("quick", self.calls)

    def test_wrong_phone_fails_before_download(self) -> None:
        self.probe.side_effect = SystemExit("error: unexpected HWID")
        with self.assertRaises(SystemExit):
            self._run()
        self.assertNotIn("assets", self.calls)

    def test_installed_phone_skips_download_and_backup(self) -> None:
        self.quick_state = "installed"
        self.answers = [""]
        self._run()
        self.assertNotIn("assets", self.calls)
        self.verify.assert_not_called()

    def test_installed_phone_can_run_full_verification(self) -> None:
        self.quick_state = "installed"
        self.answers = ["y"]
        self._run()
        self.verify.assert_called_once()
        self.assertEqual(
            self.verify.call_args.kwargs["known_identity"], LIVE_IDENTITY
        )

    def test_modified_phone_stops_without_the_phrase(self) -> None:
        self.quick_state = "partial"
        for answer in ("y", EOFError()):
            with self.subTest(answer=answer):
                self.calls.clear()
                self.answers = [answer]

                def reply(*_: object) -> str:
                    value = self.answers.pop(0)
                    if isinstance(value, BaseException):
                        raise value
                    return value

                with (
                    mock.patch("builtins.input", side_effect=reply),
                    mock.patch("sys.stdout", io.StringIO()) as output,
                    self.assertRaises(SystemExit),
                ):
                    self._run()
                self.assertIn("not stock", output.getvalue())
                self.assertIn("older stock backup", output.getvalue())
                self.assertNotIn("backup-dir", self.calls)
                self.assertNotIn("assets", self.calls)
                session = install_release.load_guided_session("v-test")
                self.assertNotIn("phone_state", session)

    def test_modified_phone_continues_with_the_phrase(self) -> None:
        self.quick_state = "partial"
        self.answers = [install_release.MODIFIED_PHONE_PHRASE]
        with (
            mock.patch.object(
                install_release, "choose_backup_dir", return_value=self.backup_dir
            ) as choose,
            self.assertRaises(StopFlow),
        ):
            self._run()
        self.assertEqual(choose.call_args.kwargs["modified"], True)
        self.assertEqual(self.calls, ["wait", "probe", "slot", "quick", "space", "assets"])
        session = install_release.load_guided_session("v-test")
        self.assertEqual(session["phone_state"], "modified")

    def test_modified_session_notes_backup_and_does_not_ask_again(self) -> None:
        self.quick_state = "partial"
        full_backup = self.backup_dir / "t440w-full-emmc-x.img"
        full_backup.write_bytes(b"backup")
        install_lib.write_json(
            install_release.backup_receipt_path(full_backup),
            {"sha256": hashlib.sha256(b"backup").hexdigest()},
        )
        install_release.save_guided_session(
            {
                "schema": 1,
                "release": "v-test",
                "phone_state": "modified",
                "full_backup": str(full_backup),
            }
        )
        self.assets.side_effect = lambda *args: (self.root, {})
        self.answers = ["not yet"]
        with (
            mock.patch("sys.stdout", io.StringIO()) as output,
            self.assertRaises(SystemExit) as raised,
        ):
            self._run()
        self.assertIn("did not match", str(raised.exception))
        note = full_backup.with_name(f"{full_backup.name}.NOTE.txt")
        self.assertIn("modified install", note.read_text(encoding="utf-8"))
        self.assertIn(note.name, output.getvalue())
        self.assertIn("second protected location", output.getvalue())
        self.assertNotIn(install_release.MODIFIED_PHONE_PHRASE, output.getvalue())

    def test_resumable_session_skips_installed_check(self) -> None:
        install_release.save_guided_session(
            {
                "schema": 1,
                "release": "v-test",
                "full_backup": "artifacts/backups/full.img",
                "target_backup": "artifacts/backups/pre-v-test/x",
            }
        )
        with self.assertRaises(StopFlow):
            self._run()
        self.assertEqual(self.calls, ["wait", "probe", "slot", "space", "assets"])

    def test_reprobe_after_download_uses_captured_identity(self) -> None:
        self.assets.side_effect = lambda *args: (self.root, {})
        self.probe.side_effect = [dict(LIVE_IDENTITY), StopFlow()]
        with self.assertRaises(StopFlow):
            self._run()
        self.assertIsNone(self.probe.call_args_list[0].kwargs.get("known_identity"))
        self.assertEqual(
            self.probe.call_args_list[1].kwargs["known_identity"], LIVE_IDENTITY
        )

    def _complete_session(self) -> Path:
        install_release.save_guided_session(
            {"schema": 1, "release": "v-test", "flash_complete": True}
        )
        session_path = install_release.guided_session_path("v-test")
        install_lib.write_json(session_path.with_name("identity.json"), IDENTITY)
        return session_path

    def test_completed_session_exit_touches_nothing(self) -> None:
        session_path = self._complete_session()
        self.answers = [""]
        self._run()
        self.assertEqual(self.calls, [])
        self.assertTrue(session_path.is_file())

    def test_completed_session_verify_is_read_only(self) -> None:
        self._complete_session()
        self.answers = ["v"]
        self._run()
        self.verify.assert_called_once()
        self.assertEqual(self.calls, ["wait"])

    def test_completed_session_new_archives_old_session(self) -> None:
        session_path = self._complete_session()
        self.answers = ["n"]
        with self.assertRaises(StopFlow):
            self._run()
        (archive,) = (session_path.parent / "archive").iterdir()
        archived = json.loads((archive / "session.json").read_text(encoding="utf-8"))
        self.assertTrue(archived["flash_complete"])
        self.assertTrue((archive / "identity.json").is_file())
        fresh = json.loads(session_path.read_text(encoding="utf-8"))
        self.assertNotIn("flash_complete", fresh)
        self.assertEqual(
            self.calls,
            ["wait", "probe", "slot", "quick", "backup-dir", "space", "assets"],
        )

    def test_first_probe_offers_and_refreshes_saved_identity(self) -> None:
        saved = {**IDENTITY, "primary_gpt_sha256": "3" * 64}
        install_lib.write_json(install_release.edl_identity_cache(), saved)
        with self.assertRaises(StopFlow):
            self._run()
        self.assertEqual(
            self.probe.call_args_list[0].kwargs["cached_identity"], saved
        )
        self.assertEqual(
            install_release.load_edl_identity()["primary_gpt_sha256"], "2" * 64
        )


class PromptTests(unittest.TestCase):
    def test_end_of_input_aborts_with_a_plain_message(self) -> None:
        for error in (EOFError, KeyboardInterrupt):
            with (
                self.subTest(error=error.__name__),
                mock.patch("builtins.input", side_effect=error),
                mock.patch("sys.stdout", io.StringIO()),
                self.assertRaises(SystemExit) as raised,
            ):
                install_release.ask("Continue? ")
            self.assertEqual(
                str(raised.exception), "aborted: input ended; nothing was changed"
            )

    def test_abort_after_writes_says_keep_the_phone_in_edl(self) -> None:
        flash_dir = Path("/tmp/target-backup/flash-v-test")
        with (
            mock.patch("builtins.input", side_effect=EOFError),
            mock.patch("sys.stdout", io.StringIO()),
            self.assertRaises(SystemExit) as raised,
        ):
            install_release.confirm_exact(
                "Restore first.",
                "RESTORE odm_b",
                on_end=install_release.after_writes_message(flash_dir),
            )
        message = str(raised.exception)
        self.assertIn("DO NOT REBOOT", message)
        self.assertIn("keep the phone in EDL", message)
        self.assertIn(str(flash_dir), message)

    def test_installer_has_no_bare_input_calls(self) -> None:
        source = INSTALLER_SOURCE.read_text(encoding="utf-8")
        self.assertEqual(source.count("input("), 1)

    def test_wait_for_edl_skips_enter_when_phone_is_present(self) -> None:
        with (
            mock.patch.object(install_release, "edl_present", return_value=True),
            mock.patch("builtins.input") as prompt,
            mock.patch("sys.stdout", io.StringIO()),
        ):
            install_release.wait_for_edl()
        prompt.assert_not_called()

    def test_wait_for_edl_asks_for_enter_when_phone_is_absent(self) -> None:
        with (
            mock.patch.object(
                install_release, "edl_present", side_effect=[False, True]
            ),
            mock.patch("builtins.input", return_value="") as prompt,
            mock.patch("sys.stdout", io.StringIO()),
        ):
            install_release.wait_for_edl()
        prompt.assert_called_once()

    def test_verify_installed_saves_identity_for_the_next_step(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with (
                mock.patch.object(install_release, "REPO_ROOT", Path(directory)),
                mock.patch.object(
                    install_release, "probe_live", return_value=dict(LIVE_IDENTITY)
                ) as probe,
                mock.patch.object(
                    install_release, "get_active_slot", return_value="b"
                ),
                mock.patch.object(
                    install_release, "check_installed_ranges", return_value="installed"
                ),
            ):
                install_release.verify_installed(
                    {"release": "v-test"}, RANGE_ASSETS, Path(directory) / "l.bin"
                )
                self.assertIsNone(probe.call_args.kwargs["cached_identity"])
                saved = install_release.load_edl_identity()
        self.assertEqual(saved, {**IDENTITY, "primary_gpt_sha256": "2" * 64})


if __name__ == "__main__":
    unittest.main()
