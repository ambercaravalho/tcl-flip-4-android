# Rebuild and verify the v0.1.0 release

The [release manifest](../../tooling/releases/v0.1.0.json) identifies the eight shipped images by name, size, SHA-256 and source path. These are **output** identities; the six hashes passed to the image builder below are **input** identities. For installation, use the [installation guide](../guides/install.md).

## What must already exist

- The build starts from retained T440W slot-B images, not a clean checkout or an arbitrary SDK-34 GSI. [GSI preparation](prepare-gsi.md) explains the upstream system and stock inputs. In [session 09](../findings/2026-11-01-09-physical-keypad-navigation.md), [`build-keypad-profile.py`](../../tooling/scripts/build-keypad-profile.py) took the signed system, ODM and both vbmetas from the display baseline, each with its expected SHA-256, plus the historical keypad APK. Keep system and `vbmeta_system_b` from that first build; take only ODM and top-level vbmeta from the F1/F2 and early mainkeys correction. Today's keypad APK cannot recreate that starting state.
- [Session 10](../findings/2026-11-01-10-rooted-release-stack.md) produced `init_boot_b-magisk.img` and `vbmeta_b-magisk.img` with [`patch-magisk-init-boot.sh`](../../tooling/scripts/patch-magisk-init-boot.sh). Its `--source` / `--expect-sha256` pair identifies the unpatched `init_boot_b` (`07965eb937d7165a7b609e732d0b56ce9c43fbdb7d8e2e7f3b0859c1570373ec`); `--vbmeta` / `--expect-vbmeta-sha256` identifies the corrected session-09 vbmeta (`e909b1735c3b1f1de342933735921124f7beee4fcfabe2ee06051fedaa574a90`). The patcher runs Magisk 31.1 on a connected `armeabi-v7a` device with root **adbd**, not just application root. For a host-only rebuild, supply the verified pair. The patched init boot ships; its companion vbmeta is a builder input, not the top-level vbmeta to ship.
- Use a local, nonsynchronized build volume. Provide Python 3, Git, `javac`, OpenSSL, `zip`, Android SDK platform 36 and Build Tools 36.0.0, and Docker. C9 uses `linux/amd64` Temurin 17; the ext4/SELinux stages need the external `t440w-tools:local` image with e2fsprogs and `secilc`. Its recipe and the historical partition inputs are not in Git; `setup.sh` provisions neither.

## Build from the accepted inputs

From the repository root, fetch the [pinned components](../../tooling/release-components.json) and build the patched C9 and revision-3 keypad APKs at the builder's default paths:

```bash
tooling/scripts/setup.sh &&
  tooling/scripts/fetch-release-components.py &&
  tooling/scripts/build-c9-t440w.sh &&
  tooling/scripts/build-keypad-cursor.sh artifacts/build/keypad-actions-release-v3-a
```

Build the [session-07 display image](../findings/2026-11-01-07-spi-full-height-client.md) separately. The SPI builder defaults to `artifacts/build/vendor_dlkm_b.img` (stock), `vbmeta_b.img` and `odm_b-dbg-patched.img` in that same directory. It patches only the recognized stock `msm_drm.ko` (`39f972853c5acb061a3964a48cf6bf0ff375b55dc216e537c69e76c290755065`). Use its `vendor_dlkm_b-full-height-client.img`, **not** its test vbmeta. The [driver reconstruction](../findings/2026-10-31-05-spi-driver-reconstruction.md) does not resolve the GPL corresponding-source gap: TCL's matching 6.1 source remains unavailable.

Run the current release builder twice from the same six inputs. It grows system by 256 MiB, embeds the pinned apps, rebuilds enforcing ODM, updates only the system and ODM AVB descriptors, and splits system for the slot-B map.

```bash
set -e
work=$(mktemp -d)
tooling/scripts/build-spi-driver-variant.py full-height-client --out-dir "$work/spi"
for pass in a b; do
  tooling/scripts/build-rooted-release.py \
    --system artifacts/build/keypad-profile-current/system_b-keypad.img \
    --expect-system-sha256 d20e2c86bd2ac4bae24384f9a53ad68f872d5b1cd21a6c2dc5baad534a172112 \
    --odm artifacts/build/keypad-profile-odm-correction/odm_b-keypad.img \
    --expect-odm-sha256 2e66c8535449f239c180947a592434e452e3a979cfc89f8bf0ebe90433100c89 \
    --vendor artifacts/build/vendor_b.img \
    --expect-vendor-sha256 c0f59c061b67559c379c8b51df7e1a30545c30a24591cf436b47fcd557475bdb \
    --vbmeta artifacts/build/rooted-release/magisk/vbmeta_b-magisk.img \
    --expect-vbmeta-sha256 db7fb47c124352a03859e8ad16df17d0c37b54f31d40e031fb275800398dab00 \
    --vbmeta-system artifacts/build/keypad-profile-current/vbmeta_system_b-keypad.img \
    --expect-vbmeta-system-sha256 5bb155cde647c2d275ecdec48587c0e181aab44d9f7b55c4126f5bd39c31b44c \
    --super-meta artifacts/build/android-lineage21-clean/super_meta_android.img \
    --expect-super-meta-sha256 1fc97f04e3f50149295e9a082be9ae1901fa67451d742ab791372c59115ab725 \
    --out-dir "$work/$pass"
done
for image in "$work/a/"*.img; do
  cmp "$image" "$work/b/${image##*/}"
done
```

All seven images must compare equal. The two extents in order must reproduce the monolithic system (SHA-256 `4ff40137ded063ee728f0e1cf1bc4427d47e8f41c814321bf2b3cbd3f1539fcd`). Check each build manifest: only descriptor 12 in `vbmeta_system_b` and 21 in `vbmeta_b` changed. The tracked public AOSP test keys are not private trust anchors.

## Select the shipped replacement, then package

Session 10's `final-release-v2` carried the Manager installer outside scanned app directories and used keypad revision 2. Its display helper stopped after a minute. In [session 11](../findings/2026-11-01-11-release-display-regression.md), [`build-client-composition-odm.py`](../../tooling/scripts/build-client-composition-odm.py) took the session-10 ODM/vbmeta pair and their expected hashes. Its first persistent helper failed to execute; the corrected pass started from that failed pair and restored the `vendor_shell_exec` label. Neither control pair ships or feeds the final build. The full rebuild above embeds the corrected one-second helper and keypad 1.2/code 3, whose changed size avoids reuse of the old package manifest.

Compare all eight payloads with the [manifest](../../tooling/releases/v0.1.0.json) before placing matching bytes at its `source` paths in a staging checkout:

- `magisk/` supplies init boot; `spi-driver-tests/` supplies vendor-DLKM.
- `final-release-v2/` supplies the unchanged system extent 0 and super metadata.
- `replacement-display-v2-keypad-v3/` supplies extent 1, ODM and **both** release vbmetas. Do not package the monolithic system or host build manifests.

Package from the clean source commit. The packager is specific to v0.1.0; its output directory does not select a version. The installer invocation here only verifies staged assets and prints the plan; it does not contact a device.

```bash
stage=$(mktemp -d)
.venv/bin/python tooling/scripts/package-release.py --output "$stage" &&
  .venv/bin/python tooling/scripts/install-release.py "$stage" &&
  (cd "$stage" && shasum -a 256 -c SHA256SUMS)
```

For publication, tag the source commit named in `release-manifest.json`. Stage only the eight images and five generated metadata/source assets in a draft prerelease. Compare remote asset names, sizes and digests against the verified stage before publishing. The [corrected v0.1.0 prerelease](https://github.com/ambercaravalho/tcl-flip-4-android/releases/tag/v0.1.0) already exists; verifying a rebuild does not require replacing it.

## Release policy

v0.1.0 was corrected by moving its tag and replacing its assets in place. Later releases follow these rules instead:

- Never move or delete a release tag. A ruleset on `v*` tags blocks updates and deletion.
- Ship every correction as a new patch release, even on the same day.
- Published releases are immutable; GitHub's immutable releases setting is on.
- Move the `[Unreleased]` entries in [CHANGELOG.md](../../CHANGELOG.md) to the new version, with its date, before tagging. Release notes list known issues.
- Release changes land on `main` through a pull request like any other change.
- Publishing a release runs CodeQL on the tagged commit. Check its result in the Actions tab, and file an issue for any new alert; fixes ship in the next patch release.
- A tooling-only release keeps the image manifest and attaches no images. Its notes, tracked as `tooling/releases/<version>-notes.md`, name the image release it installs.
