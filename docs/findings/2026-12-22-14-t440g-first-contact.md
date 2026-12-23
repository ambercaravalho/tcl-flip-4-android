# 2026-12-22 14: T440G (Jitterbug Flip 3) first contact

Status: complete

Tracking issue: [#75](https://github.com/ambercaravalho/tcl-flip-4-android/issues/75).

## Objective

Without writing anything, find out whether the Jitterbug Flip 3 (T440G) can be reached over USB and EDL, and how its identity, storage geometry and partition layout compare with the T440W reference phone. This is the prerequisite for assessing whether the T440G's stock Android firmware can be adapted to the T440W.

## Starting state

- Device mode and active slot: not yet connected. At 16:14 PST the Mac enumerated no USB devices at all (libusb found none, `check-device.sh` reported no `05c6:9008`, `adb devices` and `fastboot devices` empty).
- Running OS, build fingerprint, SDK, and ABI: unknown; to be captured over ADB if debugging can be enabled.
- Exact images currently flashed: never modified by this project; whether it is otherwise stock is not yet confirmed.
- Backup/rollback state: no backup of this phone exists. This session writes nothing, so no target backup is needed.
- ADB identity, root state, and required permissions: unknown.
- Known unresolved symptoms: none.

## Artifacts

- Repository: branch `docs/75-t440g-first-contact` from `main` at `e5a4855`.
- Loader: `tooling/loader/flip-4-edl.bin`, SHA-256 `4161aae496c91a584c58542cc539f9538f8ff5281f470eba18dd49b004020e0a` (the T440W programmer; not known to be signed for the T440G).
- Host: macOS, adb 1.0.41, Python 3.14.11 virtualenv.
- Captures: ignored `evidence/captures/2026-12-22-14-t440g/`. They contain device serials and are not committed.

## Actions and observations

1. **Action:** read-only USB enumeration before the phone was connected. **Observation:** no USB devices of any kind; no ADB, fastboot or EDL device.
2. **Action:** the user connected the booted T440G; libusb enumeration and `adb devices -l`. **Observation:** one USB device, `1bbb:0c01` (TCL/TCT vendor ID). ADB listed it as an authorized `device` with `product:T440G model:T440G device:GFlip_5G_BBH`. The ADB serial is in the ignored captures.
3. **Action:** `adb shell getprop` and per-property `getprop` reads, then `adb shell id`, `getenforce` and `uname`. **Observation:** every call failed with `error: closed`; no property was read.
4. **Action:** other read-only ADB services: `get-state`, `features`, `exec-out getprop`, `shell echo` (v2, `-T` and legacy `-x`), `ls /system`, `pull /system/build.prop`, `reverse --list`. **Observation:** `get-state` returned `device` and `features` returned the normal Android 14-era list (`shell_v2`, `cmd`, `abb`, `abb_exec`, `ls_v2`, `sendrecv_v2`, `remount_shell`, `devraw` and others). Every service that opens a stream failed with `closed` or `connect failed: closed`. **Inference:** adbd is running and the host key is accepted, but this build refuses to open services, so no identity, ABI, slot or boot-state property could be captured over ADB. The cause (a vendor adbd restriction, a policy or an on-screen state) is not established.
5. **Action:** the user unplugged and reconnected the phone. **Observation:** the USB product ID changed from `0c01` to `0167` (`1bbb:0167`), with manufacturer string `TCL`, product string `Jitterbug flip3`, interface 0 PTP (class `06/01/01`) and interface 1 ADB (class `ff/42/01`). ADB still listed it as `device`; `getprop` still failed with `closed`.
6. **Action:** restarted the host ADB server, then `adb shell getprop ro.product.model` and `adb shell echo ok`. **Observation:** both still `error: closed`. **Inference:** the refusal is on the phone side, not a stale host connection.
7. **Action:** with the user's approval, `adb reboot edl`. **Observation:** `error: closed`, exit 1; the phone stayed booted and enumerated as `1bbb:0167` twelve seconds later. ADB cannot be used to enter EDL on this build.
8. **Action:** the T440W fallback: the user unplugged, powered the phone off, held both volume keys and connected USB. A host loop polled libusb every 2 seconds. **Observation:** the phone showed a static text page with IMEI and model information, no menu. With the cable connected, libusb enumerated no device at all. **Inference:** on the T440G, both volume keys on a USB connection open an info page, not EDL; the T440W entry method does not carry over.
9. **Action:** the user repeated the sequence holding Volume Up only. **Observation:** the same static info page.
10. **Action:** reviewed the full polling log (copied to the ignored captures as `usb-poll.txt`). **Observation:** `05c6:9008` never appeared. During both button attempts the host briefly enumerated `0e8d:2000`, at 16:20:30 to 16:20:38, 16:21:56 to 16:22:07 and 16:22:34 to 16:22:36 PST, with empty polls in between. The poller was stopped at about 16:22:40 without opening the device. **Inference:** `0e8d` is MediaTek's USB vendor ID and `0e8d:2000` is the MediaTek preloader port, which is exposed briefly at power-on. The T440G is therefore very likely a MediaTek SoC, not the Qualcomm platform of the T440W (MSM ID `0x002980e1`, platform `pitti_32go`). The SoC model is not identified.
11. **Action:** the user asked the phone to restart by holding Power; a host loop polled from 16:23:01 to 16:24:33. **Observation:** no USB device enumerated during that window.
12. **Action:** the user powered on holding Volume Down only. **Observation:** Android Recovery, showing the fingerprint `TCL/T440G/GFlip_5G_BBH13/TP1A.220624.014/ATA7user/release-keys` as read by the user from the screen; the separator characters in the fingerprint may not be exact. With recovery's main menu shown, libusb, `adb devices` and `fastboot devices` found nothing. **Inference:** `TP1A.220624.014` is an Android 13 (API 33) build ID, signed with `release-keys`, so the T440G's firmware is one Android version behind the T440W's Android 14 `UKQ1.241125.001` build.

13. **Action:** the user reported the recovery menu entries. **Observation:** only "Reboot system now", "Wipe data/factory reset" and "Power off"; no bootloader, fastboot, ADB sideload or log entries.
14. **Action:** the user selected "Reboot system now"; a host loop polled libusb. **Observation:** `0e8d:2000` at 16:26:33, then `1bbb:0c01` at 16:26:47, then ADB listed the phone as `device` with the same product, model and codename as step 2. This is the third independent appearance of the MediaTek preloader port at power-on.

## Conclusions

- The T440G (`TCL | Jitterbug flip3`, codename `GFlip_5G_BBH`) does not expose Qualcomm EDL by any route tried: ADB reboot, both volume keys, Volume Up, or Volume Down. The T440W programmer was therefore never sent, and the Sahara identity, GPT and slot probes did not run.
- At power-on it exposes `0e8d:2000`, the MediaTek preloader port. The T440G is very likely a MediaTek device, so the T440W's Qualcomm EDL tooling, loader and installer do not apply to it.
- Its stock firmware is Android 13 (`TP1A.220624.014`, `release-keys`), not Android 14.
- Every ADB service is refused on the stock build, and stock recovery offers no fastboot or sideload entry. No software-only path to properties, partitions or images was found.
- For the long-term goal of running T440G firmware on the T440W: the two phones almost certainly differ in SoC, so the T440G's boot chain, kernel, vendor and ODM partitions cannot run on the T440W. At most its hardware-independent parts (Android 13 `system`/`product` apps and the Lively launcher and services) could be studied, and only after the images are obtained. This is an inference; it has not been checked against the images.

## Disproven assumptions

- "The T440G is the same hardware as the T440W and uses the same Qualcomm EDL path." Not supported: no `05c6:9008` appeared, and the MediaTek preloader VID appeared three times at power-on.
- "Both volume keys on USB enter EDL," which holds on the T440W, does not hold on the T440G: it opens an IMEI and model info page.

## Mistakes and process corrections

- The plan assumed a Qualcomm SoC from the model number and outward similarity. Guardrail: before planning an EDL or programmer session on a new model, identify the SoC vendor from a USB enumeration log at power-on, not from appearance or model naming.
- The first draft of this file described the phone as stock based on no evidence; it was corrected before any device action to say this was unconfirmed.

## Ending state

- Device mode and active slot: booted to stock Android, enumerating as `1bbb:0c01` with authorized ADB. Active slot unknown.
- Running OS/build: stock T440G Android 13, `TP1A.220624.014` per the recovery screen; the runtime fingerprint could not be read over ADB.
- Partitions or sectors changed: none. No EDL, preloader, fastboot or recovery command that writes was issued; "Wipe data/factory reset" was not selected.
- Verified rollback path: not needed; nothing was written. No backup of this phone exists.
- ADB/root/trace access: ADB transport authorized, every service refused with `closed`; no shell, no root.
- Uncommitted host artifacts: ignored `evidence/captures/2026-12-22-14-t440g/` (`getprop.txt` and `id.txt`, which hold only ADB error output, `key-props.txt` with empty values, and `usb-poll.txt`).

## Safe next step

Identify the T440G's SoC without writing anything. The candidate is a read-only MediaTek preloader handshake (for example mtkclient's `gettargetconfig`, which reports the hardware code and secure-boot configuration) during the `0e8d:2000` window. That requires adding and reviewing a new tool, so it is a separate decision on [#75](https://github.com/ambercaravalho/tcl-flip-4-android/issues/75). A parallel, no-device option is to look for published Jitterbug Flip 3 or T440G firmware packages or teardown and certification documents that name the SoC.
