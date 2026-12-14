# Documentation

- **Install:** [Install the ROM](guides/install.md), then [check the display, keypad and apps](guides/using-the-rom.md).
- **Recover:** [Backup and restore](runbooks/backup-and-restore.md) and [verify each written range](runbooks/flash-and-verify.md). See the [loader protocol](reference/edl-loader.md) and [client patches](PATCHES.md) for why reads and writes need different handshakes.
- **Rebuild:** [Build and verify the release](runbooks/build-and-release.md). [GSI preparation](runbooks/prepare-gsi.md) produces a base, not the finished ROM. See the [device ABI](reference/device-and-abi.md), [partition layout](reference/partitions-and-avb.md) and [release components](reference/release-components.md) for inputs.

## What the bring-up established

- **Display:** The [SPI bridge](findings/2026-10-31-05-spi-driver-reconstruction.md) receives layers but cannot compose them. Freezing the buffer produced stable gray; reducing transfers still gave stale frames. The [full-height driver](findings/2026-11-01-07-spi-full-height-client.md) needs a full client-composed frame. The first release's one-minute helper stopped too early; the [corrected helper](findings/2026-11-01-11-release-display-regression.md) reasserts client composition once per second. A correct screenshot alone does not establish correct panel output. See the [display reference](reference/spi-display-path.md).
- **Keypad:** [Navigation tests](findings/2026-11-01-09-physical-keypad-navigation.md) established the physical key mappings. On upgrade, a new version code alone did not invalidate Android's cached manifest for a same-path, same-size APK with normalized timestamps. The shipped keypad revision also changes byte length.
- **Root:** The [release integration](findings/2026-11-01-10-rooted-release-stack.md) uses Magisk for per-app grants with enforcing SELinux; ADB remains non-root. Its image hashes predate the final display and keypad correction.
- **Stock recovery:** Lineage overwrote stock system sectors in Region A. Restoring only `super` metadata and vbmeta does not restore those bytes; keep the same phone's verified full eMMC backup.

The five linked findings remain verbatim as release provenance. The [complete original session records](https://github.com/ambercaravalho/tcl-flip-4-android/tree/509a9a584f4197740c0c86a067a3b94ac2af1458/docs/findings) and [retired experimental tooling](https://github.com/ambercaravalho/tcl-flip-4-android/tree/509a9a584f4197740c0c86a067a3b94ac2af1458/tooling) are pinned to the pre-cleanup revision. Their commands describe those sessions, not the current install procedure. For new device work, follow [AGENTS.md](../AGENTS.md).
