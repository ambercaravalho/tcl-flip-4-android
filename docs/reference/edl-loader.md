# EDL loader reference

The [vendored client wrapper](../../tooling/scripts/edl) uses the signed
`tooling/loader/flip-4-edl.bin` programmer (observed build date May 14, 2025).
The [release manifest](../../tooling/releases/v0.1.0.json) pins its SHA-256.
The reference unit reported HWID `0x002980e100420071`, MSM ID `0x002980e1`,
USB `05c6:9008` and 512-byte eMMC sectors.

## Read and write handshakes

- **Reads** (`r`, `rs`, `rf`, `rl`, `printgpt`, `getactiveslot`) require
  `--skipresponse`: the programmer sends raw data without the XML ACK the
  client expects.
- **Writes and erases** (`w`, `ws`, `wf`, `wl`, `e`) must omit `--skipresponse`.
  Skipping the ready-for-data handshake can leave bytes unchanged and
  desynchronize the next command despite a success message.

For `vbmeta_system_b` and `vbmeta_b`, use raw `ws`, not name-based `w`.
Their reference LBAs are `2080768` and `3377152`, respectively; confirm
the connected device's slot and GPT first. Read back the entire written range
and compare it byte-for-byte before reboot. On a mismatch, stay in EDL and
follow [Flash and verify](../runbooks/flash-and-verify.md).

The [vendored read-path fixes](../../tooling/vendor/edlclient/) handle mixed
dict/bytes ACKs, bound USB retries and empty reads, and tolerate missing
trailing response keys. They do not validate writes. See the [archived loader observations](https://github.com/ambercaravalho/tcl-flip-4-android/blob/509a9a584f4197740c0c86a067a3b94ac2af1458/docs/findings/2026-07-17-01-root-project-inheritance.md)
and [raw-LBA verification](https://github.com/ambercaravalho/tcl-flip-4-android/blob/509a9a584f4197740c0c86a067a3b94ac2af1458/docs/findings/2026-10-31-03-first-android-flash.md).

## Where the identity block appears

`HWID` is printed during the Sahara handshake, and `Chip serial num`,
`firehose - serial_num`, `firehose - total_blocks` and `firehose - block_size`
appear in the programmer's startup log. Both appear only on the first client
connection after a fresh EDL entry. A client that reconnects to an
already-running programmer sees `Mode detected: firehose` and no identity
lines. The installer therefore captures the identity on its first connection,
reuses it for the target-backup and flash steps, and passes it to `backup.sh`
through `T440W_IDENTITY_JSON`, so the backup receipt can still be bound when
`rf` runs on a reconnected programmer. A reconnect that does print an identity
must match the captured one.

## Leaving EDL

Software reset is unreliable and the T440W battery is non-removable.
The [verified exit](https://github.com/ambercaravalho/tcl-flip-4-android/blob/509a9a584f4197740c0c86a067a3b94ac2af1458/docs/findings/2026-11-01-08-persistent-client-composition.md)
is to hold Power for about ten seconds until vibration and reboot.
