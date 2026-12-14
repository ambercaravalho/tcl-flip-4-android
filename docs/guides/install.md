# Install T440W Android

This installs the latest supported release on slot B of the TCL Flip 4 5G / Go Flip 5G model T440W.

EDL writes can permanently brick a phone. Stop if the installer reports a different model, HWID, storage layout, active slot, image hash, or read-back. Returning to stock requires the same phone's full verified eMMC backup.

## Requirements

- a T440W already active on slot B
- macOS or Linux with Python 3.11 or newer, libusb, and ADB. Ubuntu 22.04 ships Python 3.10; install a newer one, for example with `uv python install 3.12`, and pass it to setup: `tooling/scripts/setup.sh python3.12`.
- about 40 GiB free if everything is on one disk; the installer checks each disk before downloading or backing anything up
- a direct, data-capable USB connection
- a second protected location, such as an external drive, for a copy of the backup

On macOS, install libusb with `brew install libusb`. On Linux, install `libusb-1.0-0` (Debian/Ubuntu) or `libusb1` (Fedora), and let your user open the EDL device:

```bash
sudo cp tooling/linux/51-edl.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules && sudo udevadm trigger
```

ADB is only needed for `adb reboot edl` and the post-boot checks; the installer warns if it is missing.

Install from a git clone, not from a release's source archive: the archive deliberately leaves out the proprietary EDL loader that the installer needs. Clone the repository into a local folder, not one synced by iCloud Drive, Dropbox, OneDrive, Google Drive, Proton Drive or similar. Python runs very slowly from a virtualenv inside a synced folder, and setup can appear to hang. If the clone is already in one, `tooling/scripts/setup.sh` warns and offers to create the virtualenv under `~/.local/share/t440w-android/` (or `$XDG_DATA_HOME/t440w-android/`), with `.venv` as a link to it. Set `T440W_EXTERNAL_VENV=yes` or `no` to answer without the prompt.

## Backup location

The installer asks where to put the full backup (about 29 GiB) and suggests `~/T440W-backups`. It must be outside this repository, and the installer warns if the folder looks cloud-synced. Pass `--backup-dir /path/to/folder` to skip the question. Smaller target backups stay under `artifacts/backups/` in the repository.

## Run

From the repository root:

```bash
tooling/scripts/install-release.sh
```

The installer:

1. sets up its local tools and asks you to put the phone in EDL mode;
2. checks the phone identity, GPT, and active slot, and whether the release is already installed, before downloading anything;
3. downloads the latest supported release and verifies every image;
4. creates a full device-bound backup and asks you to protect it;
5. backs up every target range;
6. asks for typed confirmation, flashes in safe order, and reads every range back before allowing reboot; and
7. after you boot the phone, runs the post-boot security checks unless you decline, and offers to install Magisk Manager.

Before starting, it lists these steps with time estimates, the phrases you will type (`BACKUP SAFE` and `FLASH T440W` followed by the release), and the features that are not release-tested yet, and asks you to continue.

Rerun the same command after an interruption. It revalidates saved state and the connected phone before resuming.

## Run it again or check an install

The installer keeps its progress in `artifacts/install/<release>/session.json`. After a completed install, rerunning it offers three choices: verify the installed release, start a new session, or exit. A new session moves the old session file to `artifacts/install/<release>/archive/`. Your backups stay where they are, and their paths remain in the archived session file.

If a phone without a saved session already carries the release, the installer says so and stops before downloading or backing anything up. If it carries only part of the release, the installer asks you to type `BACK UP MODIFIED PHONE` before continuing, because the full backup will then capture a modified phone rather than stock; see [troubleshooting](troubleshooting.md#the-installer-says-part-of-the-release-is-already-on-the-phone).

To compare the phone with the release without writing anything, put it in EDL mode and run:

```bash
tooling/scripts/install-release.sh --verify-installed
```

It reads every release range (about 2.2 GiB) and writes a report under `artifacts/verification/`.

## Enter EDL when prompted

Use `adb reboot edl` if authorized ADB works. Otherwise power off, hold both volume keys, and connect USB. The installer continues only when Qualcomm `05c6:9008` is visible.

After a successful flash, hold Power for about ten seconds to boot.

## Stop or recover

If a write, connection, or read-back fails, do not reboot. Preserve the installer output and backup directory. Reconnect in EDL and rerun the installer; it checks already-written ranges before continuing.

For manual recovery, use [Backup and restore](../runbooks/backup-and-restore.md) and [Flash and verify](../runbooks/flash-and-verify.md). Do not improvise name-based vbmeta writes or change slot metadata.
