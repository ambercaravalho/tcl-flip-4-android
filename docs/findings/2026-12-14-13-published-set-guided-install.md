# 2026-12-14 13: Guided install of the published image set

Status: complete

## Objective

Does the published v0.1.0 image set, installed by the guided installer with backups and read-back, boot on the reference phone and pass the post-boot gates ([#64](https://github.com/ambercaravalho/tcl-flip-4-android/issues/64))? This is also the first full guided install on hardware, and the first use of the modified-phone route ([#65](https://github.com/ambercaravalho/tcl-flip-4-android/issues/65)).

## Starting state

Recorded 2026-12-14 at about 21:50 UTC over non-root ADB, before any action.

- Device mode and active slot: booted Android, `ro.boot.slot_suffix=_b`, `sys.boot_completed=1`, up about 35 minutes.
- Running OS, build fingerprint, SDK, and ABI: `TCL/gflip5gtmo/pitti_32go:14/UKQ1.241125.001/jenkins12220921:user/test-keys` (runtime and vendor), SDK 34, `armeabi-v7a`, security patch 2025-02-01.
- Exact images currently flashed: verified read-only in the [previous session](2026-12-14-12-readonly-release-verification.md#actions-and-observations); nothing has been written since. Four ranges match the published set (`init_boot_b`, `system_b_extent0`, `vendor_dlkm_b`, `super_metadata`). The other four come from earlier builds, identified by hashing local build outputs:

  | Range | On the phone | Source of the phone's bytes | Published |
  | --- | --- | --- | --- |
  | `system_b_extent1` | `0588e3523bfa663109ddb0be8c3ebe78e0a2d11a7f308085e939db8579a960f4` | `artifacts/build/rooted-release/final-release-v2/` (`system_extent1` in its `build-manifest.json`) | `6ecb7197023b17f6335bbdd31a36713f3fc82b0b48118a4e77df0183cb891b20` |
  | `odm_b` | `dc904909bb63134241653b0edd0fd50bea2e3f8870ac9417268471f28e25631a` | `artifacts/build/release-display-persistent-v2/` | `59567885eac61689223d51621c55c81ede1d4ea809963aaa006f5b5fef621192` |
  | `vbmeta_system_b` | `852ce9b924b61171900a6acd88700c887b5bf73663f487a82a6afd50821171ea` | `artifacts/build/rooted-release/final-release-v2/` (`vbmeta_system`) | `05368c1b7f94cdc311518754e8837b74fbace2552621dd89e6c75f15d933effa` |
  | `vbmeta_b` | `ffb7c7ac0927042a99db5e5beaf93a75ee9e2943a8c711c9fc091ffa12fd7f06` | `artifacts/build/release-display-persistent-v2/` | `3b0862bc419f837067a7fbd5f7c4587fc55bd7ee2d16b42ca4fd522419905af7` |

  The published set was built in `artifacts/build/rooted-release/replacement-display-v2-keypad-v3/`, whose system image carries Key Actions revision 3. The phone's `system_b_extent1` predates that build. The device-side Key Actions revision 3 (versionCode 3) is installed as an update under `/data/app`, over the older `/system/app/T440WKeypadCursor`.
- Backup/rollback state: an older full eMMC backup taken before the phone was modified (31 GiB, July 2026, no receipt) is kept in the retired research checkout, linked from `artifacts/backups/flip4-full-emmc.img`. It was not re-verified here. Target backups from earlier sessions are under `artifacts/backups/`, the latest being `pre-release-display-persistent-v2/20261101T222731Z/`. This session's guided installer takes a fresh full backup to `~/T440W-backups` (111 GiB free) and fresh target backups before writing.
- ADB identity, root state, and required permissions: `uid=2000(shell)`, `context=u:r:shell:s0`. `ro.debuggable=0`, `ro.force.debuggable=0`, `ro.force_debuggable` empty, `service.adb.root=0`. SELinux `Enforcing`. `ro.boot.verifiedbootstate=green`, `ro.boot.vbmeta.device_state=locked`, `ro.boot.veritymode=enforcing`. Non-root shell is enough for every planned check.
- Runtime: `init.svc.t440w_force_client_composition=running`, `persist.sys.phh.mainkeys=1`.
- Known unresolved symptoms: none reported.

## Artifacts

- Repository: `main` at `e709828` (includes [#70](https://github.com/ambercaravalho/tcl-flip-4-android/pull/70) and [#71](https://github.com/ambercaravalho/tcl-flip-4-android/pull/71)), run from a local git worktree at `/tmp/t440w-install` with the external Python 3.14 virtualenv linked, so downloads, logs and read-backs stay out of the cloud-synced checkout.
- Release manifest: `tooling/releases/v0.1.0.json`.
- Loader: `tooling/loader/flip-4-edl.bin`, SHA-256 `4161aae496c91a584c58542cc539f9538f8ff5281f470eba18dd49b004020e0a`, matching the manifest.
- Host: macOS, adb 37.0.3, libusb 1.0.30.

## Actions and observations

The guided installer (`tooling/scripts/install-release.sh`, no arguments) ran in the background with its standard input fed from a file. I relayed each prompt to the user and typed each answer only after the user confirmed it.

1. **Action:** started the installer with standard input on a FIFO. **Observation:** it printed the plan, including the new conditional `BACK UP MODIFIED PHONE` phrase, and waited at "Continue with these limits?". After the user approved, my shell call returned and the installer process ended with it, before it read the answer. The answer write then blocked on the FIFO. The installer had not reached the EDL step, so nothing touched the phone. Meanwhile the phone entered EDL; the user confirmed it.
2. **Action:** restarted the installer as a managed background job reading answers through `tail -f` from a plain file, and answered `y` to the plan. **Observation:** "OK the phone is already in EDL mode", with no Enter prompt ([#66](https://github.com/ambercaravalho/tcl-flip-4-android/issues/66) fix). Live T440W identity and exact GPT geometry accepted (geometry hash `57330275a169bc94209b72ee5c1902153d57c6225b4e8d78ead999a4f2a88a97`); slot B. Quick check: `init_boot_b` and `super_metadata` match; `odm_b`, `vbmeta_system_b` and `vbmeta_b` differ, as in the previous session.
3. **Observation:** the installer explained that the phone carries a modified build, that the full backup would capture that state rather than stock, and that an older stock backup must be kept, then asked for `BACK UP MODIFIED PHONE` ([#65](https://github.com/ambercaravalho/tcl-flip-4-android/issues/65)). **Action:** with the user's approval, typed the phrase and accepted the default backup folder. **Observation:** the folder prompt said the backup captures the modified state; 110.72 GiB free, 39.10 GiB needed.
4. **Observation:** downloaded and hash-verified the eight release images (2.24 GiB). A re-probe after the download reused the identity captured at the start of the EDL session and accepted the same GPT geometry and slot B.
5. **Observation:** full eMMC backup `~/T440W-backups/t440w-full-emmc-20261214T215244Z.img`, 29.12 GiB at about 35 MB/s, SHA-256 `ae82148cfbc143838742474a094dfdb464b861eeda08c59661f63fcd3edac444`, with its receipt and a `.NOTE.txt` sidecar saying it is a backup of a modified install. `backup.sh` ended with its standalone line "To leave EDL mode, hold Power for ~10s", which is wrong mid-install ([#72](https://github.com/ambercaravalho/tcl-flip-4-android/issues/72)). The `BACKUP SAFE` prompt named all three files.
6. **Action:** the user copied the image, receipt and note to a second protected location; I then typed `BACKUP SAFE`. **Observation:** the installer confirmed the full backup receipt belongs to the connected phone, read the eight target ranges into `artifacts/backups/pre-v0.1.0/20261214T220948Z/` (read with `--skipresponse`), re-hashed the full backup, and accepted the rollback set. Target backup hashes equal the starting-state hashes above: `init_boot_b`, `system_b_extent0`, `vendor_dlkm_b` and `super_metadata` match the published images, and the other four are `0588e352…`, `dc904909…`, `852ce9b9…` and `ffb7c7ac…`. It then re-read every live range and confirmed each still matched its backup.
7. **Action:** with the user's approval, typed `FLASH T440W v0.1.0`. **Observation:** each range was written by raw LBA (without `--skipresponse`) and read back in full. Every read-back equals the manifest hash:

   | Range | Raw LBA | Sectors | Verified read-back SHA-256 |
   | --- | --- | --- | --- |
   | `init_boot_b` | 3350528 | 16384 | `2a660a1eaadfcab823f33fa86bb9ed09cbf099bbcaa902286e6093f02ef87efc` |
   | `system_b_extent0` | 3698688 | 1240920 | `ab110b2ffbe3677cd41b69ae55d9d164c6a0548f86d7187a9cccc8c6c1991b0e` |
   | `system_b_extent1` | 6254592 | 3338408 | `6ecb7197023b17f6335bbdd31a36713f3fc82b0b48118a4e77df0183cb891b20` |
   | `vendor_dlkm_b` | 6137856 | 105072 | `ac2f2a35dc3e21f38ba51f8e8076812cbddea7b31ef7959f2d929f94b5bba116` |
   | `odm_b` | 3688448 | 2872 | `59567885eac61689223d51621c55c81ede1d4ea809963aaa006f5b5fef621192` |
   | `super_metadata` | 3686400 | 1024 | `730246d306c90aa474eb75e0d346c2ee9eeec49726d9171dc70f51c5ef85eecf` |
   | `vbmeta_system_b` | 2080768 | 128 | `05368c1b7f94cdc311518754e8837b74fbace2552621dd89e6c75f15d933effa` |
   | `vbmeta_b` | 3377152 | 128 | `3b0862bc419f837067a7fbd5f7c4587fc55bd7ee2d16b42ca4fd522419905af7` |

   "OK every release range was written and read back exactly", "OK slot B remained active". The flash receipt records 8 of 8 verified.
8. **Action:** the user held Power about 10 seconds. **Observation:** the phone booted Android; the user reported the panel stable and correct.
9. **Observation:** gate properties over non-root ADB about one minute after boot: slot `_b`, `sys.boot_completed=1`, same fingerprint, SDK 34, `armeabi-v7a`, `ro.debuggable=0`, `ro.force.debuggable=0`, `ro.force_debuggable` empty, `service.adb.root=0`, `uid=2000(shell)`, SELinux Enforcing, verified boot green, locked, verity enforcing, `t440w_force_client_composition` running, `persist.sys.phh.mainkeys=1`. SurfaceFlinger: the five visible layers use `CLIENT` composition. Enabled accessibility services: C9 and Key Actions.
10. **Observation:** `dumpsys package org.tclflip4.keypadcursor` lists the `/system/app/T440WKeypadCursor` copy as versionCode 1, versionName 1.0, with a 1969 timestamp, while the `/data/app` update is versionCode 3. The APK on `/system` has SHA-256 `fa95e366d2d572e5ccd6f1798df9d2b587ab9e8972b7bdf45196c7b520e6f88e`, which is the `keypad_actions` input (`keypad-actions-release-v3-a/keypad-cursor.apk`) in the published build's `build-manifest.json`. **Inference:** the package manager kept its cached record of the old system APK because the image's file timestamps did not change, so it did not rescan; the bytes on `/system` are revision 3. This is the same caching behavior noted for the keypad upgrade ([#26](https://github.com/ambercaravalho/tcl-flip-4-android/issues/26)).
11. **Action:** answered `Y` to the installer's post-boot checks. **Observation:** `verify-post-boot.sh` passed every check, including `adb root` leaving the shell at UID 2000 and shell `su` denied. Answered `n` to the Magisk Manager offer, since Magisk Manager 31.1 was already installed under `/data/app`. The guided session recorded `flash_complete: true` and `phone_state: modified`.
12. **Observation:** user checks on the running phone: panel stable while navigating, all physical keys work, the Contacts key toggles the C9 cursor, Messages opens and works.
13. **Action:** with the user's approval, `adb reboot edl` (EDL after about 8 seconds), then `install-release.sh --verify-installed` in that fresh EDL entry. **Observation:** fresh identity and the same GPT geometry accepted; slot B; all eight ranges MATCH; "OK all 8 v0.1.0 ranges on slot B match the release. Nothing was written."
14. **Action:** the user booted the phone back to Android. **Observation:** after ADB came up, slot `_b`, `sys.boot_completed=1`, `ro.debuggable=0`, `ro.force.debuggable=0`, `ro.force_debuggable` empty, `service.adb.root=0`, verified boot green, locked, verity enforcing; `adb shell id` UID 2000 before and after `adb root`; `su` denied; SELinux Enforcing; composition helper running.
15. Panel photos ([#14](https://github.com/ambercaravalho/tcl-flip-4-android/issues/14)) were dropped at the user's direction: the property under test is stability in motion, which still photos cannot show.

## Conclusions

- The published v0.1.0 image set, as listed in `tooling/releases/v0.1.0.json`, boots on the reference phone and passes every post-boot security gate. The panel, keys, Contacts cursor toggle and Messages work. This closes the gap left by the [previous session](2026-12-14-12-readonly-release-verification.md#conclusions) ([#64](https://github.com/ambercaravalho/tcl-flip-4-android/issues/64)).
- The guided installer completed a full install on hardware for the first time: plan, EDL detection, identity and GPT checks, the modified-phone route, download, full backup with receipt and note, target backups, pre-write checks, flash with read-back, post-boot checks and a fresh-entry 8 of 8 verification.
- The #66 and #65 changes behaved as designed on hardware: no Enter prompt with EDL present, identity reuse across reconnects in one EDL session, and the modified-phone phrase, note and messages.

## Disproven assumptions

- None in this session. The starting-state assumption that the four differing ranges came from the earlier builds was confirmed by the target backup hashes.

## Mistakes and process corrections

- The first installer process was started from a shell call that ended, which ended the process before it read the first answer, and the answer write blocked on the FIFO. No device step had run. For a long interactive run, start the process as a managed background job and feed answers from a plain file through `tail -f`, not a FIFO whose writer can block.
- `backup.sh` printed its standalone leave-EDL instruction in the middle of the guided install. Filed as [#72](https://github.com/ambercaravalho/tcl-flip-4-android/issues/72); during this session the user was told to keep the phone in EDL.

## Ending state

- Device mode and active slot: booted Android, slot B, verified boot green, locked, verity enforcing.
- Running OS/build: `TCL/gflip5gtmo/pitti_32go:14/UKQ1.241125.001/jenkins12220921:user/test-keys`, SDK 34, with the published v0.1.0 ranges verified 8 of 8 on slot B.
- Partitions or sectors changed: the eight raw slot-B ranges in the table in step 7. `init_boot_b`, `system_b_extent0`, `vendor_dlkm_b` and `super_metadata` were rewritten with identical bytes; `system_b_extent1`, `odm_b`, `vbmeta_system_b` and `vbmeta_b` changed. Nothing else was written.
- Verified rollback path: the target backups `pre-v0.1.0/20261214T220948Z/`, verified by the installer against the full backup and the live phone before writing, restore the previous build range by range (write by raw LBA, read back, compare; see [Backup and restore](../runbooks/backup-and-restore.md)). A copy is kept at `~/T440W-backups/target-backups/`, re-hashed against its receipt after copying. The full backup `t440w-full-emmc-20261214T215244Z.img` (`ae82148c…`) restores the whole pre-session modified state; the user holds a second copy. Stock recovery still needs the older July 2026 full backup.
- ADB/root/trace access: authenticated non-root ADB (UID 2000); shell root denied; no trace access used.
- Uncommitted host artifacts: the `/tmp/t440w-install` worktree (downloads, target backups, flash read-backs, verification reports, logs). Session logs, the guided session file and verification reports are copied to `~/T440W-backups/session-2026-12-14-13/`. These contain device identifiers and are not published.

## Safe next step

Observation-only hardware validation of the confirmed release ([#26](https://github.com/ambercaravalho/tcl-flip-4-android/issues/26), v0.2.0), starting from this verified state, with no new images.

## Addendum 2026-12-14: package-manager inference in step 10

The inference in step 10 is incomplete. The [release display regression finding](2026-11-01-11-release-display-regression.md#actions-and-observations) (steps 41 to 42) attributes the earlier stale record to revisions 1 and 2 having the same path, byte length and normalized timestamp, and revision 3 has a different byte length. Unchanged timestamps alone therefore do not explain why the package manager still lists the `/system` copy as revision 1 after the published system image put revision 3 there. **Hypothesis (unverified):** while a higher-version `/data/app` update is installed, the package manager keeps its old record of the superseded system package and does not refresh it from the new system APK. Removing the `/data` update would test this, but it changes device state and is out of scope for this session; it belongs to the observation work in [#26](https://github.com/ambercaravalho/tcl-flip-4-android/issues/26). The observation in step 10 and the APK hash are unchanged.
