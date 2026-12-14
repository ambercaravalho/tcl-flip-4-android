# Prepare a slot-B Android 14 GSI

This host-only procedure prepares a base system, ODM, AVB and `super` metadata. It does **not** produce the eight shipped images. To reproduce those, start from the [release builder's pinned intermediates](build-and-release.md).

## Supply the inputs

- Set `GSI` to the real path of an ext4 Android 14 / SDK 34 `a64_bvN` image (`.img`, `.img.xz` or `.img.gz`). This is A/B vanilla with 32-bit ARM userspace and 64-bit Binder, **not** `arm64`. Verify its provenance and SHA-256 before building; the filename does not establish compatibility.
- From a verified T440W backup supply the stock `vendor_b.img`, `vbmeta_b.img` and `vbmeta_system_b.img` under `artifacts/build/`. Use `extract-partition.py` for GPT partitions and `lp_extract.py --slot=1` on the extracted `super` for logical partitions. Supply the prepatched `odm_b-dbg-patched.img` separately; it is not the stock ODM. These four paths can be overridden with `--stock-vendor`, `--stock-vbmeta`, `--stock-vbmeta-system` and `--stock-odm-dbg`.
- Supply `artifacts/build/super_meta_live.img` (the first 524,288 bytes of verified `super`). `prepare_gsi.py` calls `lp_make.py --surgical` without passing `--stock-meta`: if this default file is absent, `lp_make.py` synthesizes metadata instead of preserving the other slots.
- Provide the [host toolchain](build-and-release.md), including the external `t440w-tools:local` container. None of the GSI or device image inputs comes from the APK fetcher or from `setup.sh`.

## Build and inspect

From the repository root, with the input paths above and local temporary space for several copies of system:

```bash
: "${GSI:?Set GSI to the verified local GSI image or archive}"
out=$(mktemp -d)
test -r "$GSI" && test "$(wc -c < artifacts/build/super_meta_live.img)" -eq 524288 &&
  tooling/scripts/build-keypad-cursor.sh "$out/keypad" &&
  tooling/scripts/prepare_gsi.py "$GSI" --out-dir "$out" \
    --keypad-apk "$out/keypad/keypad-cursor.apk" \
    --selinux-mode enforcing --display-profile none
```

The builder unsparses the GSI if needed, strips its old AVB footer, patches `Generic.kl` and installs the signed keypad APK and boot enabler. It merges GSI and vendor SELinux policy in ODM, installs device keylayouts, early mainkeys settings and the persistent client-composition helper. The default profile configures authenticated, non-root ADB and no forced USB fallback. It does not add Magisk, microG, Aurora, C9 or the patched vendor-DLKM. Do not select USB/root diagnostics, permissive policy or experimental fence profiles for a release build.

After a successful run, use the same `out` directory:

```bash
python3 -m json.tool "$out/build-manifest.json"
tooling/tools/avb/avbtool.py info_image --image "$out/vbmeta_b_android.img"
tooling/tools/avb/avbtool.py info_image --image "$out/vbmeta_system_b_android.img"
tooling/scripts/lp_extract.py --slot=1 "$out/super_meta_android.img" --list
shasum -a 256 "$out"/*.img
```

Confirm SDK 34, `/system/bin/init` ELF class 1 / machine 40 (ARM), fingerprint, release, security patch, input hash and selected profile in the manifest. Check the `system` and `odm` AVB descriptors against their generated images; `product_b` and `system_ext_b` must have zero sectors so the GSI supplies both. System uses one or two extents according to signed size. Keep the output hashes with the manifest; these checks establish image contents, not runtime behavior.

The historical `android-lineage21-clean` manifest identifies its **input** as an already prepared system image (SHA-256 `67413fa2ee452cc50603e978eb985b21e0c926a5b27bce58b7bff841b8e0d681`), not the upstream download. [Session 09](../findings/2026-11-01-09-physical-keypad-navigation.md) records the signed clean system, its `vbmeta_system_b`, and the then-installed display ODM/vbmeta used for the keypad build. Today's preparation is not a substitute for those bytes.
