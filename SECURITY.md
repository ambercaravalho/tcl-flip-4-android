# Security

## Supported versions

Only the latest prerelease receives fixes. Older releases are not patched;
install the latest release with the guided installer.

## Security model

- **Verified boot uses public keys.** The AVB chain is signed with the public
  AOSP test keys. A locked, green boot state shows that the images match their
  signatures, not that they came from this project. Anyone can build images
  the phone will accept.
- **ADB is never root.** Release builds keep `ro.debuggable=0` and reject
  `adb root`. `adb shell su` is denied.
- **SELinux is enforcing.**
- **App root is opt-in.** Magisk denies root to every app by default. Grant it
  only to apps you choose, in Magisk's Superuser screen.
- **EDL access is physical access.** Anyone who can put the phone into
  Qualcomm EDL mode can read or rewrite its storage.

[`tooling/scripts/verify-post-boot.sh`](tooling/scripts/verify-post-boot.sh)
checks the ADB, root and SELinux properties above after each install.

## Reporting a problem

There is no private reporting channel yet. Open a
[GitHub issue](https://github.com/ambercaravalho/tcl-flip-4-android/issues)
for problems that do not expose personal data.

Never attach eMMC backups, partition dumps, device serials, IMEI numbers, or
logs that contain them. Backups contain personal data and device identifiers.
Redact identifiers from installer output and logcat before posting.
