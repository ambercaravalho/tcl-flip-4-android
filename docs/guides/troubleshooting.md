# Troubleshooting and FAQ

If something here doesn't match what you see, stop and [open a bug report](https://github.com/ambercaravalho/tcl-flip-4-android/issues/new?template=bug-report.yml) with the installer output. Never attach backups or partition dumps, and redact serial and IMEI numbers.

## The installer doesn't see the phone in EDL mode

The installer waits for Qualcomm USB device `05c6:9008`.

- Enter EDL with `adb reboot edl` from a running, ADB-authorized phone. Otherwise power off, hold both volume keys, and connect USB.
- Use a data-capable cable plugged directly into the computer, not through a hub or a charge-only cable.
- Run `tooling/scripts/check-device.sh`. It reports whether `05c6:9008` is visible and whether the problem is libusb or permissions.
- "the libusb library was not found" (or pyusb's "No backend available") means libusb is missing: `brew install libusb` on macOS, or `libusb-1.0-0` (Debian/Ubuntu) or `libusb1` (Fedora) on Linux.
- On Linux, a permission error means the udev rule isn't installed; see [Requirements](install.md#requirements).
- On macOS, `system_profiler SPUSBDataType` often doesn't list the EDL device even when it is connected; trust `check-device.sh`.

## A write, connection or read-back failed

Do not reboot the phone. Keep the installer output and the backup folder. Reconnect in EDL and rerun `tooling/scripts/install-release.sh`: it checks the ranges already written before continuing.

If it fails again, follow [Flash and verify](../runbooks/flash-and-verify.md) and [Backup and restore](../runbooks/backup-and-restore.md), and open a bug report. Do not write vbmeta by partition name, which has falsely reported success during research, and do not change the active slot.

## The installer says the phone is on slot A, or a different model or layout

The installer supports only the exact T440W layout active on slot B, and it stops before writing anything. Slot A support is tracked in [#11](https://github.com/ambercaravalho/tcl-flip-4-android/issues/11). Don't switch slots by hand to get past the check. A different model, HWID, storage size or partition table is not supported; see [Status and supported hardware](status.md).

## The installer says part of the release is already on the phone

The phone carries a different or modified build: some of the release's ranges match and others don't, for example after an earlier test build or a manual flash. When this computer has no target backups for that install, the installer explains the situation and asks you to type `BACK UP MODIFIED PHONE`.

If you continue, the full backup captures the phone as it is now, which is not stock. The installer writes a `.NOTE.txt` file beside the backup saying so. Keep any older stock backup you already have, because it is still the only way back to stock. The installer then backs up the ranges it will replace, so you can return to the current build, and installs the release as usual. If you don't type the phrase, nothing is downloaded or written. See [Backup and restore](../runbooks/backup-and-restore.md#backups-of-a-modified-phone).

## The panel is gray, flickers or shows stale frames

That is a failure even if ADB screenshots look correct: screenshots show Android's framebuffer, not what the panel displays. The release relies on a helper that reasserts client composition once per second ([#20](https://github.com/ambercaravalho/tcl-flip-4-android/issues/20)). Don't change display or composition settings in Developer options.

Run `tooling/scripts/install-release.sh --verify-installed` with the phone in EDL mode to confirm the installed images match the release. Then report the result with the [device report form](https://github.com/ambercaravalho/tcl-flip-4-android/issues/new?template=device-report.yml), including when the problem started and what was on screen.

## The cursor doesn't work, or Contacts opens the Contacts app

The Contacts key should toggle the C9 cursor; see [Controls](using-the-rom.md#controls). In the reference session, Contacts opening the Contacts app and a dead cursor meant Android had kept its cached copy of the older keypad app's manifest after an upgrade; the release ships a corrected revision. Confirm the installed images with `--verify-installed` and report the result.

## Setup is very slow or seems to hang

The repository is probably in a cloud-synced folder (iCloud Drive, Dropbox, OneDrive, Google Drive, Proton Drive or similar). Python runs very slowly from a virtualenv inside one. Clone the repository to a local folder, or let `tooling/scripts/setup.sh` create the virtualenv outside the synced folder when it offers.

## Setup says Python is too old

Python 3.11 or newer is required. Install a newer Python, for example `uv python install 3.12` or from your package manager, and pass it to setup: `tooling/scripts/setup.sh python3.12`.

## Setup says capstone or keystone-engine did not install

They are optional. The installer works without them; the EDL client only prints "library is missing (optional)".

## Can I install from the release's source archive?

No. Clone the repository with git. The source archive deliberately leaves out the proprietary EDL loader, which the installer needs.

## How do I go back to stock?

Restore the full eMMC backup made from that same phone; see [Backup and restore](../runbooks/backup-and-restore.md). Restoring only partition metadata or vbmeta is not enough. A guided restore is planned in [#12](https://github.com/ambercaravalho/tcl-flip-4-android/issues/12).
