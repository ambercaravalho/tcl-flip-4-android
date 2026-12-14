# GPL source status

The release redistributes Linux kernel modules built by TCL, and the matching kernel source is not public. This page records what is affected, what has been searched, and the source request to TCL. Progress is tracked in [#29](https://github.com/ambercaravalho/tcl-flip-4-android/issues/29).

## What the release redistributes

`vendor_dlkm_b-full-height-client.img` (SHA-256 `ac2f2a35dc3e21f38ba51f8e8076812cbddea7b31ef7959f2d929f94b5bba116`) is a complete copy of the phone's `vendor_dlkm` partition with one module patched. Listing the v0.1.0 image on 2026-12-14 showed:

- 190 kernel modules under `/lib/modules`. Their `license=` tags are `GPL v2` (125), `GPL` (62) and `Dual BSD/GPL` (3); none is proprietary-only.
- `/etc/build.prop` identifies TCL's build: `TCL/gflip5gtmo/pitti_32go:14/UKQ1.241125.001/jenkins12220921:user/test-keys`, incremental `eng.jenkin.20251222.092324`, built 2025-12-22.
- Every module's vermagic is `6.1.78-android14-11-maybe-dirty-gki SMP preempt mod_unload modversions aarch64`.
- `msm_drm.ko` is the patched module, SHA-256 `89febd510f7aa939ce8a20943038f0beab67d1d59a49ce48110dc229b624cf50`. The stock module is `39f972853c5acb061a3964a48cf6bf0ff375b55dc216e537c69e76c290755065`. The release build patches only this module, so the other 189 are TCL's stock binaries.

The release does not redistribute the kernel image itself: `boot_b` and `vendor_boot_b` stay as shipped on the phone. `init_boot_b` carries the phone's generic ramdisk patched by Magisk.

## What has been searched

- TCL publishes GPL source in the [`tcl-mobile` SourceForge project](https://sourceforge.net/projects/tcl-mobile/files/). On 2026-12-14 it listed 111 archives, none for T440W, `gflip5gtmo` or `pitti_32go`.
- The two nearest archives, `OT_T440G_20260324` and `OT_gflip65dish_20260309`, contain generic 5.15 and 4.19 trees, not the 6.1 source of these modules ([SPI driver reconstruction](../findings/2026-10-31-05-spi-driver-reconstruction.md)).
- The T440W user manual refers to the phone's Settings for legal information and does not print a source offer.

## What the repository provides

`tooling/scripts/patch-msm-drm-spi.py` records every instruction replacement in `msm_drm.ko`, and the [SPI driver reconstruction](../findings/2026-10-31-05-spi-driver-reconstruction.md) records the recovered behavior. These describe the change but are not the corresponding source. Until TCL publishes it, redistributing the prebuilt modules is an unresolved GPL compliance risk.

## Source request

Requests go to two channels, because neither has a reliable response record:

- a ticket on the [`tcl-mobile` SourceForge tracker](https://sourceforge.net/p/tcl-mobile/tickets/), where TCL's uploader `tctdeveloper` has answered earlier requests and other GPL kernel requests are open;
- TCL USA customer support at [support.tcl.com](https://support.tcl.com/) or 1-855-224-4228.

| Date | Channel | Status |
| --- | --- | --- |
| Not yet sent | SourceForge ticket | Draft below |
| Not yet sent | TCL USA support | Draft below |

Request text (the sender adds their name and the phone's software version from Settings; an IMEI is not required by the GPL and should not be posted publicly):

> **Subject:** GPL source request: TCL FLIP 4 5G (T440W, T-Mobile), Linux 6.1.78 kernel and modules
>
> Hello,
>
> I own a TCL FLIP 4 5G, model T440W, sold by T-Mobile in the United States (FCC ID 2ACCJH185). Its software includes the Linux kernel and loadable kernel modules licensed under the GNU General Public License version 2. Under section 3 of that license, I am requesting the complete corresponding source code for the kernel and for every GPL-licensed module in this build, including the scripts used to control compilation and installation.
>
> Build details:
>
> - Product and platform: `gflip5gtmo` / `pitti_32go`
> - Build fingerprint: `TCL/gflip5gtmo/pitti_32go:14/UKQ1.241125.001/jenkins12220921:user/test-keys`
> - Incremental version: `eng.jenkin.20251222.092324` (built 2025-12-22)
> - Kernel version: `6.1.78-android14-11-maybe-dirty-gki`
> - The `vendor_dlkm` partition contains 190 modules, all tagged `GPL`, `GPL v2` or `Dual BSD/GPL`, including `msm_drm.ko` with build ID `16a087f90cb9910424c673719e9c575b97d637a4`.
> - Software version shown on the phone: [fill in]
>
> The `tcl-mobile` SourceForge project does not have an archive for this model. The T440G and `gflip65dish` archives there contain 4.19 and 5.15 kernel trees, which do not match this 6.1.78 build.
>
> Please publish the source on SourceForge or send me a download link. Thank you.
>
> [name]
