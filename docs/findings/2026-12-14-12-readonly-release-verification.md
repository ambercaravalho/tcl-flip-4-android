# 2026-12-14 12: Read-only release verification (v0.1.2)

Status: complete

## Objective

Check, without writing anything, that the reference phone still carries the exact v0.1.0 release images, that the v0.1.1+ installer's read-only path (`--verify-installed`) works on hardware, and that the booted release still passes the post-boot security gates and shows a stable panel.

## Starting state

Recorded 2026-12-14 at about 21:00 UTC over non-root ADB, before any action.

- Device mode and active slot: booted Android, `ro.boot.slot_suffix=_b`, `sys.boot_completed=1`, up about one minute.
- Running OS, build fingerprint, SDK, and ABI: `TCL/gflip5gtmo/pitti_32go:14/UKQ1.241125.001/jenkins12220921:user/test-keys` (runtime and vendor), SDK 34, `armeabi-v7a`, security patch 2025-02-01.
- Exact images currently flashed: expected to be the v0.1.0 release ranges from the [previous session's ending state](2026-11-01-11-release-display-regression.md#ending-state); not yet verified in this session.
- Backup/rollback state: the ignored `artifacts/backups/` holds the full eMMC backup link (`flip4-full-emmc.img`, pointing into the retired research checkout) and the target backups from earlier sessions, the latest being `pre-release-display-persistent-v2/20261101T222731Z/`. Neither was re-verified in this session. This session writes nothing, so no new target backup is needed.
- ADB identity, root state, and required permissions: `uid=2000(shell)`, `context=u:r:shell:s0`. `ro.debuggable=0`, `ro.force.debuggable=0`, `ro.force_debuggable` empty, `service.adb.root=0`. SELinux `Enforcing`. `ro.boot.verifiedbootstate=green`, `ro.boot.vbmeta.device_state=locked`, `ro.boot.veritymode=enforcing`. Non-root shell is enough for every planned check.
- Runtime: `init.svc.t440w_force_client_composition=running`. All five visible SurfaceFlinger layers use `CLIENT` composition. `persist.sys.phh.mainkeys=1`.
- Packages: T440W Key Actions `org.tclflip4.keypadcursor` versionCode 3 (1.2) under `/data/app`; C9 3.0.4 at `/system/app/C9`; microG 0.3.17.252432 at `/system/priv-app/GmsCore`; Aurora Store 4.8.4 at `/system/app/AuroraStore`; Magisk Manager 31.1 (31100) under `/data/app`. Enabled accessibility services: C9 and Key Actions.
- Known unresolved symptoms: none reported.

## Artifacts

- Repository: `main` at `4c6faab`, run from a local git worktree at `/tmp/t440w-verify` so that read-backs are not written into a cloud-synced folder.
- Release manifest: `tooling/releases/v0.1.0.json`.
- Loader: `tooling/loader/flip-4-edl.bin`, SHA-256 `4161aae496c91a584c58542cc539f9538f8ff5281f470eba18dd49b004020e0a`, matching the manifest.
- Host: macOS, adb 37.0.3, libusb 1.0.30, Python 3.14 virtualenv.

## Actions and observations

1. **Observation:** the user reported the panel stable and correct on the home screen while moving with the D-pad: no gray screen, flicker or stale frames.
2. **Action:** with the user's confirmation, `adb reboot edl`. **Observation:** Qualcomm `05c6:9008` appeared after about 8 seconds; `tooling/scripts/check-device.sh` reported it ready.
3. **Action:** `tooling/scripts/install-release.sh --verify-installed` (read-only; every read uses `--skipresponse`; about 75 seconds). **Observation:** live T440W identity and exact GPT geometry accepted; active slot B. Range results:

   | Range | Result | Read-back SHA-256 |
   | --- | --- | --- |
   | `init_boot_b` | match | `2a660a1eaadfcab823f33fa86bb9ed09cbf099bbcaa902286e6093f02ef87efc` |
   | `system_b_extent0` | match | `ab110b2ffbe3677cd41b69ae55d9d164c6a0548f86d7187a9cccc8c6c1991b0e` |
   | `system_b_extent1` | differs | `0588e3523bfa663109ddb0be8c3ebe78e0a2d11a7f308085e939db8579a960f4` |
   | `vendor_dlkm_b` | match | `ac2f2a35dc3e21f38ba51f8e8076812cbddea7b31ef7959f2d929f94b5bba116` |
   | `odm_b` | differs | `dc904909bb63134241653b0edd0fd50bea2e3f8870ac9417268471f28e25631a` |
   | `super_metadata` | match | `730246d306c90aa474eb75e0d346c2ee9eeec49726d9171dc70f51c5ef85eecf` |
   | `vbmeta_system_b` | differs | `852ce9b924b61171900a6acd88700c887b5bf73663f487a82a6afd50821171ea` |
   | `vbmeta_b` | differs | `ffb7c7ac0927042a99db5e5beaf93a75ee9e2943a8c711c9fc091ffa12fd7f06` |

   The installer reported "4 of 8 checked ranges match v0.1.0" and wrote nothing.
4. **Inference:** the reference phone does not carry the published v0.1.0 combination of `system_b_extent1`, `odm_b` and both vbmeta images. **Hypothesis (unverified):** it carries the device-side state of the [2026-11-01 display session](2026-11-01-11-release-display-regression.md), with Key Actions revision 3 installed under `/data`, and the release images were rebuilt afterwards without being flashed back. A search of local build records for the four hashes was started and stopped at the user's direction; it is tracked in [#64](https://github.com/ambercaravalho/tcl-flip-4-android/issues/64).
5. **Action:** at the user's direction, ran the guided installer (`install-release.sh`, answering only the plan prompt and the EDL prompt) to record its behavior on this phone. First attempt: standard input ended at the "press Enter" EDL prompt and Python printed an `EOFError` traceback ([#66](https://github.com/ambercaravalho/tcl-flip-4-android/issues/66)); nothing touched the phone. Second attempt, in the same EDL entry as step 3: "incomplete HWID/storage identity in EDL output; the programmer was already running". Nothing was written.
6. **Action:** the user held Power about 10 seconds; the phone booted Android (slot `_b`, verified boot green). `adb reboot edl`, then the guided installer again in the fresh EDL entry. **Observation:** host tools OK; live identity and exact GPT geometry accepted; slot B; quick check matched `init_boot_b` and `super_metadata` but not `odm_b`, `vbmeta_system_b` or `vbmeta_b`. The installer exited with "part of v0.1.0 is already on this phone, but this computer has no target backups for that install … nothing was downloaded or written." No release download and no backup folder were created ([#65](https://github.com/ambercaravalho/tcl-flip-4-android/issues/65)).
7. **Action:** the user held Power about 10 seconds. **Observation:** the phone stayed in EDL (`QUSB_BULK` still enumerated; no ADB device). The user unplugged USB and held Power about 15 seconds; the phone booted Android.
8. **Action:** `tooling/scripts/verify-post-boot.sh` plus the AGENTS.md gate properties. **Observation:** slot `_b`, SDK 34, `armeabi-v7a`, `ro.debuggable=0`, `ro.force.debuggable=0`, `ro.force_debuggable` empty, `service.adb.root=0`, SELinux Enforcing, `adb shell id` UID 2000 before and after `adb root`, shell `su` denied, expected fingerprint. Verified boot green, locked, verity enforcing. `t440w_force_client_composition` running; all five visible layers `CLIENT` with a `GPU_TARGET`.
9. Panel photos were skipped at the user's direction.

## Conclusions

- The read-only verifier and both installer refusal paths work on hardware and wrote nothing. The guided installer correctly refuses a partially matching phone before any download or backup.
- The reference phone boots, passes every post-boot security gate, and has a stable panel, but it does not carry the published v0.1.0 `system_b_extent1`, `odm_b` and vbmeta images. This session therefore does not establish that the published image set boots on hardware ([#64](https://github.com/ambercaravalho/tcl-flip-4-android/issues/64)).
- Tooling releases after v0.1.0 still have no hardware result for a full guided install.

## Disproven assumptions

- The previous session's ending state described a published release with the persistent-display and keypad-revision-3 images. It was assumed that the reference phone carried exactly those published ranges. Four of eight ranges differ.

## Mistakes and process corrections

- The first guided run piped one answer and hit the EDL "press Enter" prompt, which appears even when EDL is already present. Read every prompt in the code path before scripting input.
- `--verify-installed` followed by a guided run in the same EDL entry cannot recapture identity. Run the guided installer first in a fresh EDL entry, or reset between them.
- A hash search across `artifacts/` inside the cloud-synced checkout was very slow and was stopped. Search only small record files, and keep large read-backs outside synced folders (this session used a `/tmp` worktree for that reason).

## Ending state

- Device mode and active slot: booted Android, slot B, verified boot green, locked, verity enforcing.
- Running OS/build: unchanged from the starting state.
- Partitions or sectors changed: none. Every EDL operation in this session was a read with `--skipresponse`.
- Verified rollback path: unchanged from the [previous session](2026-11-01-11-release-display-regression.md#ending-state); not re-verified.
- ADB/root/trace access: authenticated non-root ADB (UID 2000); shell root denied; no trace access used.
- Uncommitted host artifacts: verification report and installer logs under `/tmp/t440w-verify/artifacts/` and `/tmp/t440w-verify/evidence/logs/` (contain device identifiers; not published).

## Safe next step

Identify the source of the four differing read-back hashes from build records only ([#64](https://github.com/ambercaravalho/tcl-flip-4-android/issues/64)). Then, in a separate gated session with target backups, flash and read back the published v0.1.0 ranges and boot them.
