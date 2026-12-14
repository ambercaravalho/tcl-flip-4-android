# Device and userspace ABI reference

## Release target and ABI

The TCL Flip 4 5G / Go Flip 5G (T440W) needs an **Android 14 / SDK 34 vanilla
A/B `a64_bvN` GSI** (`arm32_binder64`), not `arm64`. The kernel is ARM64 with
32-bit compatibility, but first-stage init and the vendor/ODM userspace are
32-bit ARM; vendor VNDK and board API are 34.

The [v0.1.0 target](../../tooling/releases/v0.1.0.json) is product `gflip5gtmo`,
platform `pitti_32go`, HWID `0x002980e100420071` (MSM ID `0x002980e1`), USB EDL
`05c6:9008`. The reference unit has 61,079,552 512-byte eMMC sectors (29.12 GiB),
Virtual A/B dynamic partitions in `super`, and active slot B.

## What stays device-specific

The GSI supplies `system`, including `system_ext` and `product`. Keep
`system_ext_b` and `product_b` zero-length in `super` metadata: otherwise
first-stage init mounts stock KaiOS partitions over those directories.
`boot`, `init_boot`, `vendor_boot`, `dtbo`, `vendor`, `odm`, `vendor_dlkm` and
`system_dlkm` remain device-specific, not necessarily stock bytes: the release
patches `init_boot_b` for Magisk and `odm_b`/`vendor_dlkm_b` for the T440W.

Stock vendor policy references KaiOS/QTI `_34_0` types absent from the GSI.
Preparation merges their policies with [T440W compatibility declarations](../../device/t440w/selinux/t440w_compat.cil)
and supplies ODM `precompiled_sepolicy` with matching hashes. The research
bringup used a permissive map in that policy because a kernel-command-line
switch did not work; the release runs **enforcing**.
See the [archived ABI and partition analysis](https://github.com/ambercaravalho/tcl-flip-4-android/blob/509a9a584f4197740c0c86a067a3b94ac2af1458/docs/findings/2026-10-31-02-offline-groundwork.md).

## Physical input

Stock KaiOS key names are not all valid in AOSP. The release supplies ODM
device keylayouts and corrects `Generic.kl`. The validated mappings are:

- `352` → `DPAD_CENTER`, `48` → `BACK`, `30` → `ENVELOPE`, `138` → `CONTACTS`.
- Matrix and PMIC `116` → `HOME WAKE`; softkeys `139`/`158` → inert `F1`/`F2`;
  `231` stays `CALL`.

The `org.tclflip4.keypadcursor` accessibility service opens Messaging for
`ENVELOPE` and delegates the `CONTACTS` cursor toggle to C9. C9 handles D-pad
movement, center click and conditional page up/down. The [revision 3 fix](../findings/2026-11-01-11-release-display-regression.md)
changed the APK's size as well as its version: PackageManager had reused a
stale manifest at the same path, size and normalized timestamp.

The service is built into `system_b` at release build time (see
[build and release](../runbooks/build-and-release.md)); a release install has
no separate keypad step. The prototype install and rollback scripts needed root
adbd and are only in the
[pinned archive](https://github.com/ambercaravalho/tcl-flip-4-android/tree/509a9a584f4197740c0c86a067a3b94ac2af1458/tooling/scripts).

Before framework startup, ODM sets `persist.sys.phh.mainkeys` and
`qemu.hw.mainkeys` to `1` to omit the navigation bar. The latter property was
absent after startup even though the inset was gone. Check the inset and the
physical keypad, as in the [keypad validation](../findings/2026-11-01-09-physical-keypad-navigation.md).

## Release versus research debugging

The [rooted release](../findings/2026-11-01-10-rooted-release-stack.md) uses
Magisk 31.1 in `init_boot_b`, not root adbd. ADB is authenticated, shell runs
as UID 2000, and trace collection is off. Shell and unknown apps are denied
root by default; an app needs an explicit Manager grant. Manager must be
installed under `/data/app`, not as a system app.

[ODM properties did not enable root ADB](https://github.com/ambercaravalho/tcl-flip-4-android/blob/509a9a584f4197740c0c86a067a3b94ac2af1458/docs/findings/2026-11-01-02-clean-gsi-debugging.md):
`ro.debuggable` was already read-only. Stock `init_boot_b`'s ramdisk
`system/etc/ramdisk/build.prop` contains identity, not debug settings, and
AOSP's `/force_debuggable` marker requires an unlocked/orange boot state.
On the [research Lineage/crDroid GSI](https://github.com/ambercaravalho/tcl-flip-4-android/blob/509a9a584f4197740c0c86a067a3b94ac2af1458/docs/findings/2026-11-01-03-gsi-adb-root.md),
only a system-UID caller such as Settings could enable `adbroot_service`.
With **Rooted debugging** on, adbd was root, `service.adb.root=1` and tracefs
was writable even with `ro.debuggable=0` and `ro.force.debuggable=0`. Verify
the live shell identity, `adb root` result and required permissions on each boot.
