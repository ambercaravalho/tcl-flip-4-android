# Changelog

All notable user-visible changes are recorded here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and releases use [semantic versioning](https://semver.org/). Known problems and planned work are tracked in [GitHub issues](https://github.com/ambercaravalho/tcl-flip-4-android/issues).

## [Unreleased]

### Added

- The [2026-12-22 T440G first contact finding](docs/findings/2026-12-22-14-t440g-first-contact.md) records a read-only look at the Jitterbug Flip 3 (T440G). It never exposed Qualcomm EDL, and its power-on USB ID points to a MediaTek chip, so the T440W installer and EDL tools do not apply to it. Its stock firmware is Android 13, and it refuses every ADB command.

## [0.1.3] - 2026-12-14

Hardware confirmation and installer prerelease. The installer still installs the unchanged v0.1.0 images. On the reference phone, the guided installer has now installed that published set, read every range back, and booted it, and the phone passed every post-boot check. A phone already running v0.1.0 does not need to be reflashed.

### Added

- The [2026-12-14 guided install finding](docs/findings/2026-12-14-13-published-set-guided-install.md) records the first full guided install on hardware. It ran from the plan screen through backups, flash with read-back, and post-boot checks, then a fresh read-only check matched all 8 published ranges. The phone booted with verified boot green and locked, SELinux enforcing and non-root ADB, and the panel, keys, Contacts cursor and Messages worked.
- The guided installer can now install over a modified phone, one that already carries part of the release. Before, it refused and wrote nothing. Now it explains that the full backup will capture the modified state rather than stock, tells you to keep any older stock backup, and continues only after you type `BACK UP MODIFIED PHONE`. It writes a `.NOTE.txt` file beside that backup, then backs up the ranges it will replace and installs as usual. See [troubleshooting](docs/guides/troubleshooting.md#the-installer-says-part-of-the-release-is-already-on-the-phone).

### Changed

- [GPL source status](docs/reference/gpl-source-status.md) now sends the source request to TCL by email (`service-us@tcl.com`, copy to `privacy.na@tcl.com`), because SourceForge tickets go unanswered and TCL USA's phone and chat support did not work. It also documents the fallbacks: certified mail to TCL's US and Hong Kong addresses after 30 days without a reply, then a report to the Software Freedom Conservancy.

### Fixed

- The installer no longer asks you to press Enter when the phone is already in EDL mode. It asks only when the phone isn't detected.
- Running `--verify-installed` and then the guided installer in the same EDL session no longer fails the identity check. Each step saves the identity the phone reported. A later step reuses it only when the phone's partition table matches, and otherwise asks you to reset the phone and enter EDL again.
- Closing input or pressing Ctrl-C at a prompt now stops the installer with a plain message instead of a Python traceback. Before anything is written, the message says nothing was changed. After a partial write, it says not to reboot, to keep the phone in EDL and rerun the installer, and names the folder holding the session's read-backs.

### Known issues

- During a guided install, the full backup step ends with a line telling you to hold Power to leave EDL. Ignore it and keep the phone in EDL; the installer continues in the same session ([#72](https://github.com/ambercaravalho/tcl-flip-4-android/issues/72)).
- Phones active on slot A are not supported ([#11](https://github.com/ambercaravalho/tcl-flip-4-android/issues/11)).
- Telephony, cameras, Bluetooth, carrier behavior and broad app compatibility are not release-tested ([#26](https://github.com/ambercaravalho/tcl-flip-4-android/issues/26)).
- The display depends on a helper that reasserts client composition once per second ([#20](https://github.com/ambercaravalho/tcl-flip-4-android/issues/20)).
- There is no guided restore to stock yet ([#12](https://github.com/ambercaravalho/tcl-flip-4-android/issues/12)).
- AVB uses the public AOSP test keys.
- TCL has not published source for the GPL kernel modules in `vendor_dlkm_b`; the source request has not been sent yet ([#29](https://github.com/ambercaravalho/tcl-flip-4-android/issues/29)).

## [0.1.2] - 2026-12-14

Tooling and documentation prerelease. The installer still installs the unchanged v0.1.0 images; a phone already running v0.1.0 does not need to be reflashed.

### Added

- `tooling/scripts/setup.sh` detects a repository in a cloud-synced folder, where Python runs very slowly from the virtualenv. It recommends a local clone and offers to create the virtualenv under `~/.local/share/t440w-android/` with `.venv` linked to it. `T440W_EXTERNAL_VENV=yes|no` answers without a prompt.
- New user guides: [status and supported hardware](docs/guides/status.md), with evidence for each working, untested and unsupported area and the exact phones the installer accepts; [troubleshooting and FAQ](docs/guides/troubleshooting.md); and a [glossary](docs/guides/glossary.md) of EDL, loader, LBA, GPT, AVB, slot and `super` terms.
- The README summarizes which license covers which part of the repository and release images, and notes the project's origin in the retired `tcl-flip-4-root` repository. The installation guide explains why to install from a git clone rather than a source archive.
- [GPL source status](docs/reference/gpl-source-status.md) records that the shipped `vendor_dlkm_b` image carries 190 GPL kernel modules built by TCL, not only the patched `msm_drm.ko`, with no public source for any of them. It also records what has been searched and the source request to TCL. The release's `SOURCE_PROVENANCE.md` now describes the whole gap.

### Changed

- `requirements.txt` lists only the packages the tooling imports. `lxml`, `pylzma`, `pycryptodome`, `requests`, `passlib` and `Exscript` were never used and are gone. `pylzma` had to be compiled from source on every platform. To drop the unused packages from an existing setup, delete `.venv` and run `tooling/scripts/setup.sh` again.
- `capstone` and `keystone-engine` moved to `requirements-optional.txt`, which `setup.sh` installs best-effort. `keystone-engine` has no Apple Silicon wheel and needs CMake and a C compiler there; if it fails to build, setup continues and the EDL client only prints a "library is missing (optional)" notice. Setup no longer needs a compiler.
- Removed the vendored EDL client's unused `Library/cryptutils.py` and its only dependency, `pycryptodomex`. Nothing imported it; its AES-ECB helpers raised five CodeQL alerts.
- Python 3.11 or newer is now required; 3.10 reached end of life in October 2026. On Ubuntu 22.04, which ships 3.10, install a newer Python (for example `uv python install 3.12`) and pass it to `tooling/scripts/setup.sh`.
- The EDL client's command-line parser is now `docopt-ng`, the maintained fork of `docopt` 0.6.2. It parses every command the installer and scripts use identically, and no longer prints SyntaxWarnings on Python 3.14.
- CI installs the requirements on Python 3.11 and the current Python, checks that the EDL client loads, and uses `actions/checkout` v7 and `actions/setup-python` v7. Dependabot now also proposes Python dependency updates.
- GitHub Actions run selectively: CI once per pull request, CodeQL when a release is published, monthly and on demand, and Dependabot monthly.

### Security

- Removed `usb` from `requirements.txt`. That PyPI package is an unrelated browser-history tool, not the USB library (`pyusb` provides the `usb` module). `tooling/scripts/setup.sh` uninstalls it from existing setups.

### Known issues

- The reference phone does not carry the published v0.1.0 `system_b_extent1`, `odm_b` and vbmeta images, so the published image set has not been confirmed booting on hardware ([#64](https://github.com/ambercaravalho/tcl-flip-4-android/issues/64)). The phone itself boots and passes every post-boot check.
- A full guided install with the current installer has not been run on hardware. `--verify-installed`, the phone checks before the download and the partial-install refusal have ([2026-12-14 session](docs/findings/2026-12-14-12-readonly-release-verification.md)).
- The guided installer has no route for a phone with a partial or modified install ([#65](https://github.com/ambercaravalho/tcl-flip-4-android/issues/65)).
- Running the guided installer right after `--verify-installed` in the same EDL session needs a reset, and end of input at a prompt prints a traceback ([#66](https://github.com/ambercaravalho/tcl-flip-4-android/issues/66)).
- Phones active on slot A are not supported ([#11](https://github.com/ambercaravalho/tcl-flip-4-android/issues/11)).
- Telephony, cameras, Bluetooth, carrier behavior and broad app compatibility are not release-tested ([#26](https://github.com/ambercaravalho/tcl-flip-4-android/issues/26)).
- AVB uses the public AOSP test keys.
- TCL has not published source for the 190 GPL kernel modules in `vendor_dlkm_b` ([#29](https://github.com/ambercaravalho/tcl-flip-4-android/issues/29)).

## [0.1.1] - 2026-12-14

Tooling-only prerelease. The installer still installs the unchanged v0.1.0 images; a phone already running v0.1.0 does not need to be reflashed. Run `tooling/scripts/install-release.sh --verify-installed` to check it.

### Added

- Continuous integration runs the tooling tests and shell syntax checks on Linux for every pull request.
- Issue forms for device reports, bugs and feature requests, plus a pull request template.
- `CONTRIBUTING.md`, `SECURITY.md` and this changelog.
- A release policy: tags are never moved or deleted, published releases are immutable, and corrections ship as a new patch release.
- `install-release.sh --verify-installed` compares every release range on the phone with the release without writing anything.
- Rerunning the guided installer after a completed install offers to verify the phone, start a new session (archiving the old session file), or exit.
- Host checks before any device step: Python 3.10 or newer, libusb (with install hints), adb (warning only), USB permissions on Linux (pointing to the udev rule), and free space on each disk computed from the release.
- The guided installer asks where to put the full backup, defaults to `~/T440W-backups` outside the repository, warns about cloud-synced folders, and accepts `--backup-dir`.
- CI also runs the tests on Python 3.10.
- The guided installer starts with a summary of its steps, time estimates, the phrases you will type and the features that are not release-tested, and asks you to continue.
- After the post-boot checks pass, the installer offers to install Magisk Manager. ADB stays non-root and apps stay denied until you grant them.
- A test that checks every EDL command the installer and shell scripts build against the vendored client's usage, including the rule that reads use `--skipresponse` and writes never do.

### Changed

- `main` is protected. Changes land through pull requests with passing CI and are squash-merged.
- The guided installer checks the phone identity, GPT, active slot and installed state before downloading the release, so a wrong phone or slot A fails within seconds. It re-checks the phone after the download.
- A phone that already carries the release is reported as installed instead of being backed up and flashed again.
- Verifying already-downloaded images shows progress.
- The EDL prompt explains both ways to enter EDL mode.
- A wrong phone model, storage layout, partition table or active slot now produces a plain error that says what is wrong and that nothing was written.
- The post-boot checks run unless you decline, and read the expected build fingerprint, SDK, ABI and slot from `tooling/releases/v0.1.0-postboot.json` instead of the script.
- `setup.sh` points to the guided installer, `check-device.sh` points to the install guide, and `backup.sh` sets up its Python environment when needed.

### Fixed

- The guided installer's active-slot read was rejected by the EDL client before reaching the phone, and the dump, target-backup and flash steps failed after reconnecting because the phone only reports its identity on the first connection. The identity captured at the start of the session is now reused. Thanks to @ML-Datascientist ([#1](https://github.com/ambercaravalho/tcl-flip-4-android/pull/1)).
- Installer session files, which include the phone's chip and eMMC serials, are now ignored by Git.
- Removed a stale, unused copy of the release manifest digest from the installer.
- The release source archive now includes `CHANGELOG.md`, `CONTRIBUTING.md` and `SECURITY.md`, which its documentation test reads.

### Removed

- `flash-partition.sh`, which wrote by partition name without identity or GPT checks. The flash-and-verify runbook now describes raw single-range recovery.
- The prototype `install-keypad-cursor.sh` and `rollback-keypad-cursor.sh` scripts, which required root ADB. Releases build the keypad service into the system image.

### Known issues

- The installer changes in this release are covered by unit tests but have not been run on hardware: checking the phone before the download, the installed-release check and `--verify-installed`, and reusing the identity captured at the start of an EDL session.
- Phones active on slot A are not supported ([#11](https://github.com/ambercaravalho/tcl-flip-4-android/issues/11)).
- Telephony, cameras, Bluetooth, carrier behavior and broad app compatibility are not release-tested.
- AVB uses the public AOSP test keys.
- The binary-patched GPL `msm_drm.ko` lacks matching corresponding source.

## [0.1.0] - 2026-11-01

Initial alpha prerelease for the TCL Flip 4 5G / Go Flip 5G (T440W), installed on slot B with the guided installer.

### Added

- Android 14 on the stock kernel and vendor stack.
- Persistent 240x320 client-composed physical display.
- Physical keypad navigation and a toggleable D-pad cursor.
- microG and Aurora Store.
- Enforcing SELinux, authenticated non-root ADB, and Magisk-managed per-app root.
- Guided installer with a device-bound full backup, identity, GPT and slot checks, and read-back of every written range.

### Fixed

- The v0.1.0 prerelease was republished in place on the day of release, before the release policy existed. The replacement images keep the display composition helper running for the life of the system (the first images stopped it after one minute, and the panel later flickered) and ship keypad revision 3, whose changed size prevents Android from reusing a stale package manifest. See the [release display regression finding](docs/findings/2026-11-01-11-release-display-regression.md).

### Known issues

- Telephony, cameras, Bluetooth, carrier behavior and broad app compatibility are not release-tested.
- AVB uses the public AOSP test keys.
- The binary-patched GPL `msm_drm.ko` lacks matching corresponding source.

[Unreleased]: https://github.com/ambercaravalho/tcl-flip-4-android/compare/v0.1.3...HEAD
[0.1.3]: https://github.com/ambercaravalho/tcl-flip-4-android/compare/v0.1.2...v0.1.3
[0.1.2]: https://github.com/ambercaravalho/tcl-flip-4-android/compare/v0.1.1...v0.1.2
[0.1.1]: https://github.com/ambercaravalho/tcl-flip-4-android/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/ambercaravalho/tcl-flip-4-android/releases/tag/v0.1.0
