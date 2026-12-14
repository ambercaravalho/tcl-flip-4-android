# Status and supported hardware

This page describes the images the installer currently installs (v0.1.0, unchanged in later tooling releases). "Working" means it was checked on the reference phone and recorded in a finding; "untested" means nobody has recorded a result yet. Results from other phones are welcome through the [device report form](https://github.com/ambercaravalho/tcl-flip-4-android/issues/new?template=device-report.yml) and are tracked in [#26](https://github.com/ambercaravalho/tcl-flip-4-android/issues/26).

## What works

| Area | Status | Evidence |
| --- | --- | --- |
| Android 14 boot on the stock kernel and vendor stack | Working | [release display regression](../findings/2026-11-01-11-release-display-regression.md), [published-set install](../findings/2026-12-14-13-published-set-guided-install.md) |
| 240x320 physical display | Working; needs a helper that reasserts client composition once per second ([#20](https://github.com/ambercaravalho/tcl-flip-4-android/issues/20)) | [release display regression](../findings/2026-11-01-11-release-display-regression.md), [display reference](../reference/spi-display-path.md), [published-set install](../findings/2026-12-14-13-published-set-guided-install.md) |
| Physical navigation keys (Back, Home, Messages, D-pad) | Working | [keypad navigation](../findings/2026-11-01-09-physical-keypad-navigation.md), [published-set install](../findings/2026-12-14-13-published-set-guided-install.md) |
| D-pad cursor (Contacts toggles C9) | Working | [release display regression](../findings/2026-11-01-11-release-display-regression.md) (keypad revision 3), [published-set install](../findings/2026-12-14-13-published-set-guided-install.md) |
| microG Services and Companion | Working; optional legacy GsfProxy/C2DM Self-Check item unchecked | [rooted release stack](../findings/2026-11-01-10-rooted-release-stack.md) |
| Aurora Store (anonymous browse, download, Session Installer) | Working | [rooted release stack](../findings/2026-11-01-10-rooted-release-stack.md) |
| Enforcing SELinux, locked/green verified boot, non-root authenticated ADB | Working | [release display regression](../findings/2026-11-01-11-release-display-regression.md), [published-set install](../findings/2026-12-14-13-published-set-guided-install.md) |
| Magisk per-app root (apps denied by default) | Working | [rooted release stack](../findings/2026-11-01-10-rooted-release-stack.md) |
| Network connection | Not separately recorded; Aurora downloads worked, but the findings don't say whether over Wi-Fi or mobile data | [rooted release stack](../findings/2026-11-01-10-rooted-release-stack.md) |
| Telephony (calls, SMS, mobile data) | Untested | [#26](https://github.com/ambercaravalho/tcl-flip-4-android/issues/26) |
| Cameras | Untested | [#26](https://github.com/ambercaravalho/tcl-flip-4-android/issues/26) |
| Bluetooth | Untested | [#26](https://github.com/ambercaravalho/tcl-flip-4-android/issues/26) |
| Carrier behavior and broad app compatibility | Untested | [#26](https://github.com/ambercaravalho/tcl-flip-4-android/issues/26) |
| Touch input and on-screen navigation bar | Not applicable: the panel is not a touchscreen, and the navigation bar is disabled | [device reference](../reference/device-and-abi.md) |
| Updates | No OTA updater; rerun the guided installer for a newer supported release | [using the ROM](using-the-rom.md) |
| Guided return to stock | Not available yet ([#12](https://github.com/ambercaravalho/tcl-flip-4-android/issues/12)); restore from the same phone's full backup by hand | [backup and restore](../runbooks/backup-and-restore.md) |

## Supported hardware

The installer checks the phone's identity and refuses anything that doesn't match exactly, before it writes anything.

| Property | Supported | Notes |
| --- | --- | --- |
| Model | TCL Flip 4 5G / Go Flip 5G, model T440W | Other TCL flip phones, including other Flip 4 variants, are not supported. |
| Carrier build | T-Mobile (product `gflip5gtmo`, platform `pitti_32go`) | The only tested unit is a T-Mobile phone. Other carrier builds are untested. |
| Chipset ID | HWID `0x002980e100420071` (MSM ID `0x002980e1`) | Checked over EDL. |
| Storage | eMMC with 61,079,552 512-byte sectors (29.12 GiB) and the reference GPT layout | Checked over EDL; a different size or partition layout is refused. |
| Active slot | Slot B only | Phones active on slot A are refused ([#11](https://github.com/ambercaravalho/tcl-flip-4-android/issues/11)). The installer never changes the active slot. |
| Host computer | macOS or Linux with Python 3.11 or newer, libusb and ADB | Windows is not supported yet ([#19](https://github.com/ambercaravalho/tcl-flip-4-android/issues/19)). See the [installation guide](install.md). |

The full device facts are in the [device and ABI reference](../reference/device-and-abi.md).
