# Glossary

**EDL (Emergency Download mode)**: a Qualcomm boot mode built into the phone's chip. In EDL mode the phone shows up over USB as `05c6:9008` and accepts low-level reads and writes of its storage, even if Android won't boot. The installer uses it for backups, writes and read-back checks. Enter it with `adb reboot edl`, or power off, hold both volume keys and connect USB.

**Firehose loader (programmer)**: a small signed program the computer sends to the phone in EDL mode. It carries out the actual storage commands. This repository uses TCL's signed loader for the T440W, `tooling/loader/flip-4-edl.bin`; see the [loader reference](../reference/edl-loader.md).

**eMMC**: the phone's built-in storage chip. The T440W's is divided into 512-byte sectors.

**Sector and LBA (logical block address)**: a sector is the smallest unit of storage the loader reads or writes (512 bytes here). An LBA is a sector's number, counting from the start of the storage. The installer writes each image to a fixed, verified LBA range instead of trusting partition names.

**GPT (GUID partition table)**: the table at the start of the storage that lists every partition and its LBA range. The installer reads it and refuses to continue unless it matches the reference layout exactly.

**Read-back**: reading a range again after writing it and comparing its SHA-256 hash with the image. EDL write commands can report success without persisting data, so the installer never trusts a write until the read-back matches.

**Slot (A/B)**: Android keeps two copies of most system partitions, slot A and slot B, so an update can go to the inactive copy. Partitions carry a `_a` or `_b` suffix. The installer supports only phones active on slot B and never switches slots.

**super and dynamic partitions**: `super` is one large partition holding the system, vendor and product partitions, whose sizes are described by metadata at its start instead of in the GPT.

**AVB (Android Verified Boot) and vbmeta**: AVB checks at boot that partitions haven't been modified. `vbmeta` partitions hold the hashes and signatures it checks against. The release images are signed with the public AOSP test keys, so they don't offer protection against someone who can write to the phone.

**GSI (Generic System Image)**: a standard Android system image that runs on many devices through Treble. This ROM is based on an Android 14 `a64_bvN` GSI (32-bit userspace, 64-bit binder).

**Client composition**: drawing the whole screen on the GPU into a single frame, instead of letting the display hardware combine layers. The T440W's SPI-connected panel only shows correct output with client composition; see the [display reference](../reference/spi-display-path.md).

**Full backup**: a verified image of the entire eMMC from that physical phone, about 29 GiB. It is the only supported way back to stock, and it contains personal data and device identifiers.
