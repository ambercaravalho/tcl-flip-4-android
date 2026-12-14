# Partitions, AVB, and `super`

The [v0.1.0 release manifest](../../tooling/releases/v0.1.0.json) is the source for the eight slot-B release images, their SHA-256 hashes, raw LBAs, sector counts and write order. The [rooted release record](../findings/2026-11-01-10-rooted-release-stack.md) predates the [display and keypad correction](../findings/2026-11-01-11-release-display-regression.md); its hashes are historical, not installer inputs.

## Verification tree

- Top-level `vbmeta_{a,b}` chains to `boot`, `recovery`, and `vbmeta_system`; it holds hashes for `init_boot`, `vendor_boot`, and `dtbo`, and hashtrees for vendor-side partitions. `dtbo` has no standalone AVB footer.
- `vbmeta_system_{a,b}` holds the `system`, `system_ext`, and `product` hashtrees.

The [verified AOSP test keys](../../tooling/tools/avb/testkeys/) permit a locked/green boot but are public, not a private production trust anchor. Fingerprints below are SHA-256 of the `.avbpubkey` bytes:

- Top level: `SHA256_RSA4096`, `testkey_rsa4096`, `7728e30f50bfa5cea165f473175a08803f6a8346642b5aa10913e9d9e6defef6`.
- System chain: `SHA256_RSA2048`, `testkey_rsa2048`, `22de3994532196f61c039e90260d78a93a4c57362c7e789be928036e80b77c8c` (historical SHA-1 identifier `cdbb77177f731920bbe0a0f94f84d9038ae0617d`).

Update only the affected descriptors in verified current metadata; compare all others byte-for-byte. See the [archived key identification](https://github.com/ambercaravalho/tcl-flip-4-android/blob/509a9a584f4197740c0c86a067a3b94ac2af1458/docs/findings/2026-10-31-01-repository-reorientation.md).

## Reference layout and stock recovery

The reference unit uses 512-byte sectors. `dtbo_b` begins at LBA `3293184`; `super` begins at `3686400`. Removing unused Virtual A/B copy-on-write extents exposed two regions (capacities, not release image sizes):

- Region A: 1,240,920 sectors starting at in-super sector `12288` (eMMC LBA `3698688`)
- Region B: 3,723,264 sectors starting at in-super sector `2568192` (eMMC LBA `6254592`)

The [first TrebleDroid image](https://github.com/ambercaravalho/tcl-flip-4-android/blob/509a9a584f4197740c0c86a067a3b94ac2af1458/docs/findings/2026-10-31-03-first-android-flash.md) fit entirely in Region B. [Lineage testing](https://github.com/ambercaravalho/tcl-flip-4-android/blob/509a9a584f4197740c0c86a067a3b94ac2af1458/docs/findings/2026-10-31-04-display-experiments.md) overwrote stock system sectors in Region A. **Stock recovery requires the same phone's verified full backup**; restoring only metadata, ODM and vbmeta cannot reconstruct those sectors. See [Backup and restore](../runbooks/backup-and-restore.md).

Confirm the live slot and GPT, source hashes, target backups and rollback ranges before writing. Write payloads and `super` metadata before verification images. Both vbmeta partitions require raw `ws` at verified LBAs; name-based writes have falsely reported success. Reads use `--skipresponse`, writes never do; compare every complete range with the intended bytes before reboot. See [Flash and verify](../runbooks/flash-and-verify.md).
