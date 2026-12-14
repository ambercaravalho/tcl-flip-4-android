# T440W Android 14

[![CI](https://github.com/ambercaravalho/tcl-flip-4-android/actions/workflows/ci.yml/badge.svg)](https://github.com/ambercaravalho/tcl-flip-4-android/actions/workflows/ci.yml)

An experimental Android ROM for the TCL Flip 4 5G / Go Flip 5G (T440W). It provides a stable physical display, keypad navigation, a D-pad cursor, microG, Aurora Store, and optional per-app root.

It has been tested on one T-Mobile T440W. Do not use it on another model or storage layout. Qualcomm EDL writes can permanently brick a phone, so the installer requires a verified full backup and checks every write before reboot.

## Install

On macOS or Linux, clone this repository and run:

```bash
tooling/scripts/install-release.sh
```

The guided installer downloads the latest supported release, verifies the phone and images, creates rollback backups, flashes slot B, and reads every written range back. You will need Python 3.11 or newer, libusb, ADB, about 40 GiB free (the installer checks), and a data-capable USB cable.

Read the short [installation guide](docs/guides/install.md) before starting.

## Current state

Working:

- Android 14 on the stock kernel and vendor stack
- 240x320 physical display
- physical navigation and toggleable D-pad cursor
- microG and Aurora Store
- enforcing SELinux, non-root ADB, and Magisk-managed app root

Telephony, cameras, Bluetooth, carrier behavior, and broad app compatibility are not yet release-tested. AVB uses public AOSP test keys.

The full [status and supported hardware](docs/guides/status.md) page lists what works, what doesn't and what is untested, with the evidence for each, and the exact phones the installer accepts.

## More

- [Use the ROM](docs/guides/using-the-rom.md)
- [Troubleshooting and FAQ](docs/guides/troubleshooting.md) and [glossary](docs/guides/glossary.md)
- [Recover from a failed install](docs/runbooks/backup-and-restore.md)
- [Research and maintainer documentation](docs/README.md)
- [Changelog](CHANGELOG.md)
- [Report a device result, bug or idea](https://github.com/ambercaravalho/tcl-flip-4-android/issues/new/choose)
- [Contributing](CONTRIBUTING.md) and [security model](SECURITY.md)

## License

The scripts, tests and documentation in this repository are under the BSD 3-Clause [LICENSE](LICENSE). Bundled third-party code keeps its own license, listed in [NOTICE](NOTICE):

- the vendored EDL client in `tooling/vendor/edlclient/` is GPLv3;
- the vendored `avbtool` and AVB test keys in `tooling/tools/avb/` are under the AOSP MIT and Apache 2.0 terms;
- the signed firehose loader `tooling/loader/flip-4-edl.bin` is proprietary to Qualcomm and TCL, is not covered by this repository's license, and is left out of release source archives.

The release images combine AOSP, the phone's stock vendor partitions and third-party apps under their own licenses: Magisk and Aurora Store are GPL-3.0, and C9 and microG are Apache-2.0 (see [release components](docs/reference/release-components.md)). `vendor_dlkm_b` carries TCL's 190 GPL kernel modules, one of them (`msm_drm.ko`) binary-patched, and TCL has not published their source. That compliance gap and the source request to TCL are described in [GPL source status](docs/reference/gpl-source-status.md) and tracked in [#29](https://github.com/ambercaravalho/tcl-flip-4-android/issues/29).

This project grew out of the earlier [`tcl-flip-4-root`](https://github.com/ambercaravalho/tcl-flip-4-root) repository, which is now retired. Its research is included here under this repository's license.
