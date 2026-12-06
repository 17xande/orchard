# iPad 3 (GSM), J2A

iPad3,3, A5X (S5L8945X), board 0x04. It is the GSM sibling of the [J1](../j1/README.md): the same SoC and the
same peripherals, plus a baseband that Linux leaves unclaimed. The 32 GB unit used here has a different NAND from
both J1 kits and the P105: four Hynix PPN 1.6 packages, CE0 and CE1 on both buses, and **8 KiB pages**.

Brought up by [@Developerr86](https://github.com/Developerr86) (Ashish Tembhekar). His full write-up
(`docs/bring-up/j2a.md`), the boot scripts, host tools and dated lab notes (`devices/j2a/bringup/`) are in
[his fork](https://github.com/Developerr86/orchard/tree/j2a-bringup). The kernel side (device trees, read-only NAND driver, SFTL on 8 KiB pages) is the `j2a-bringup`
branch of [Developerr86/linux](https://github.com/Developerr86/linux/commits/j2a-bringup), imported as
[OrchardLinux/linux#103](https://github.com/OrchardLinux/linux/pull/103).

On 2026-12-03 he booted Omarchy A from this iPad's own flash to a usable touch desktop: the root written from iOS
into LwVM partition 3, read through the read-only NAND driver and the SFTL.

## What ran (2026-12-02, one unit, from RAM)

| Feature | Seen | Needs / notes |
|---|---|---|
| USB serial (`ttyGS0`) | root shell about 3 s after `go` | `earlycon=j1fb`, as on J1 |
| USB network (CDC ECM) | bulk NAND dumps at up to 5.9 MB/s | 169.254/16 link-local on both ends |
| Display | simplefb 2048×1536×32, fbcon rotated to portrait | iBEC teardown NOPed (J1 kit patch) |
| Backlight | PMU WLED 1669/2047, on | |
| Touch | Z2 firmware and the unit's calibration; corners and drag verified | `touchscreen-inverted-y` in the J2A tree (J1's lacks it) |
| Wi-Fi | BCM4330 detected, firmware loaded, `wlan0` up | association not tried yet |
| Charging | PMU input limit 0x02 → 0x4a by the kit's `charge-up` | |
| SMP | both Cortex-A9 cores | no `maxcpus=1` needed |
| NAND read | read-only driver; 16 read-only MTDs | [misc: apple-h2fmi-ro](https://github.com/Developerr86/linux/commit/4d6a65f4e) |
| Storage read | iOS's disk as read-only `applesftl0`, LwVM p1/p2; System HFSX mounts and reads 9.3.6 / 13G37 | SFTL ported to 8 KiB pages ([mtd: apple-sftl](https://github.com/Developerr86/linux/commit/69c0f8aff)) |
| Storage write | none (by design) | the install writes from iOS, as on the P105 |

## Boot

As on J1 (jailbreak + kDFU), from iOS 9.3.6 13G37:
1. Run kloader with the J2A iBSS (verify_shsh patched).
2. Tap the top button once.
3. Send the J2A iBEC (verify_shsh, raw-go at 0x119e, teardown NOPs at 0x1d8b0).
4. `setenv loadaddr 0x80000000`, send the J1 kit's loader with the zImage (GCC 11.4) and the J2A DTB appended, then `go`.

`devices/j2a/bringup/kit/scripts/boot-j2a.sh` in [his fork](https://github.com/Developerr86/orchard/tree/j2a-bringup) does all of it from macOS. The jailbreak is semi-tethered, so returning to iOS
(power + home) means re-jailbreaking.

## NAND facts (measured)

- Each package answers `"PPN" 01 00 06`. Parameters: 2 CAUs, cau_bits 3, 2048 blocks (11 bits), 256 pages (8 bits),
  128 SLC pages, raw page 8224 (2 × (1024 + 16 + 3072)).
- Row = page | block << 8 | CAU << 19; the SLC view sets bit 22. Lane = bus + 2·(2·CE + CAU).
- iBEC leaves both buses in SDR (FMC_ON 1). The driver resets the packages and runs them at IF_CTRL 0x23210.
- VFL: block 2041, SLC page 0, all 8 lanes; 2032 superblocks. Native context: 82 chunks; lpages 7,812,516
  (7,812,500 + 16 hidden).
- iOS reuses a named previous context block for user data. The 8 KiB SFTL geometry allows for it.

## Additional verification (2026-12-04, 64 GB unit, untethered iOS 8.4.1 / 12H321)

Verified by [@alistairreay](https://github.com/alistairreay) on a 64 GB `iPad3,3` booted from untethered iOS 8.4.1
(`12H321`) via `kloader` + kDFU (using the 13G37 patched iBSS/iBEC and `g_serial`, since macOS 27 `AppleUserECM`
stalls EP0 on the composite `g_cdc` gadget):

- **Sensors (`i2c1` & `i2c2`, shared in `s5l8945x-ipad3.dtsi`):**
  - `i2c1` (`0x3300000`, IRQ 19, PMGR `0x3f101138 = 0x2ff`): AKM `AK8975` compass at `0x0e` (`WIA = 0x48`, live ~0.24 G).
  - `i2c2` (`0x3400000`, IRQ 20, PMGR `0x3f10113c = 0x2ff`): ST `LIS331DLH` accelerometer at `0x19` (`WHO_AM_I = 0x32`,
    live ~9.52 m/s²), TAOS `TSL2581` ALS at `0x39` (`ID = 0x93`, proportional raw counts across gain 1/16/111), ST
    `L3G4200D` gyroscope at `0x68` (`WHO_AM_I = 0xd3`, live 3-axis angular velocity; `0x6a` absent on this unit).
- **Audio (`CS42L63`, `i2c0 @ 0x4a`):** ID `42 a6 30` rev `b0`; `speaker-test` 440/880 Hz playback at 48 kHz and
  internal mic loopback capture at 39.1× SNR (`mean_abs` 41.1 quiet → 1608.5 tone, peak 2710).
- **Battery & charging:** `apple-hdq-battery` on UART5 reports live capacity, voltage, current, temp and cycle count;
  with `charge-up` (`0x3e: 0x02 → 0x4a`) and backlight at `200/2047`, status switched to `Charging` at `+242 mA`.
- **Bluetooth (`BCM4330B1` on `UART3`):** `BCM4330B1 37.4 MHz Class 1.5 Olympic Mike Module` (`67030` bytes,
  sha256 `a88eee64768c22de10a2a6644dbb2ebedd9b6a268f202be99fcbe7978118aaf4`) is byte-identical in both `12H321` and
  `13G37` `usr/sbin/BlueTool` (`bluetool-hcd@1`). Loading `lib/firmware/brcm/BCM4330B1.hcd` brings `hci0` UP RUNNING
  (build `1367`), discovers nearby BLE devices, and pairs/bonds a BLE HID remote (`UUID 0x1812`) via BlueZ 5.86 +
  `/dev/uhid`, binding live mouse (`REL_X`/`REL_WHEEL`) and keyboard (typing live on the console) input devices.
- **Firmware recipe (`12H321` IPSW):** All six inputs (`J2a.mtprops`, `mike.trx`, `mike.txt`, `usr/sbin/BlueTool`,
  `kernelcache.release.j2a`, and `gl-event.pds` at byte range `[4647896, 168]` of
  `System/Library/Caches/com.apple.dyld/dyld_shared_cache_armv7`) were verified against the recipe's five outputs
  (`lib/firmware/J2a.mtprops`, `lib/firmware/brcm/brcmfmac4330.bin` via `trx-add-nvram@1` with placeholder MAC
  `02:00:00:00:00:00`, `lib/firmware/brcm/BCM4330B1.hcd` via `bluetool-hcd@1`, `lib/firmware/apple/sgx543.fw` via
  `sgx543-from-kernelcache@1` with `build = "12H321"`, sha256
  `ede4fb4db56c27e2dfad64a038e179b0849fb1ff96b69f39f2e1b4ba96d11542`, and `lib/firmware/apple/sgx543-j2a/gl-event.pds`,
  sha256 `a1b855d41993968b40005e886f7ac11c8c3abb42aa0987e005eec4e6cb2a2285`). `J2a.mtprops`, `mike.trx`, `mike.txt`,
  and the extracted `BCM4330B1.hcd` are byte-identical between `12H321` and `13G37`.
- **64 GB NAND (read-only `/dev/h2fmi-ro` probe):** All four packages (`bus 0/1`, `ce 0/1`, `ce-bitmap = 0x303`)
  answer `"PPN" 01 00 03` (PPN 1.3): 4 CAUs (`cau_bits = 2`, 16 lanes total), 2064 blocks/CAU (`12` bits), 256
  pages/block (128 SLC, `8` bits), 8224 B raw page (8 KiB data + 32 B OOB, 2 chunks).
- **GPU (`SGX543MP4`):** With `sgx543.fw` extracted from `iPad3,3`'s `12H321` `kernelcache.release.j2a` (`IMGSGX543`
  `__data = 0x16094`, `__const = 0x730`) and `gl-event.pds`, `apple-sgx` powered on all 4 cores (`SGX543MP4 rev 1.2.2`,
  `MASTER_CORE_ID = 0x01194401`), booted the microkernel (`host[0] 0x00000001`), passed `bench 20` (20/20 2D fills in
  6822 µs, 341 µs/fill), and passed Cascadia's ARMv7 Gallium SGX Mesa 26.1.8 OpenGL ES 2.0 suite (`glclear` 10/10,
  `gltri` 11/11, `glfs` 40/40, `gltex` 14/14, `glblend` 29/29, `gldepth` 12/12, `glsize` 15/15, `glspeed` 23,713
  draws/s) plus onscreen `2048×1536` KMS/GBM direct scanout (`glkms` 40.3 FPS, `tux-gpudemo` 31.6 FPS with bloom /
  37.9 FPS without, 572/572 zero-copy CLCD layer flips, zero `BIF_FAULT`, zero microkernel lockups).
- **Screen off & `s2idle` sleep/wake:** `apple-pmu-wled` `bl_power` `4 → 0` blanks and restores the panel cleanly (and
  auto-blanks via `BL_CORE_SUSPENDRESUME`). With `linux#161` (`apple_s5l_cpuidle`, 64-bit `apple-aic1-time` nonstop
  clocksource, AIC1/GPIO wake IRQs, `apple-wdt` suspend pause) and `linux#152` (`wakeup-source` on Home/Hold), a
  `294.4 s` dual-core `s2idle` sleep froze `CLOCK_MONOTONIC` (`0.20 s` delta), advanced `CLOCK_BOOTTIME` accurately
  (`39.91 → 359.76 s`), incremented `state1/s2idle/usage` on both cores, and woke cleanly on both Home (IRQ 57) and
  Hold/Power (IRQ 58) with the same `boot_id` and USB (`2400 mA`), Wi-Fi (`brcmfmac`), backlight, battery, and NAND
  returning cleanly.
  `__data = 0x16094`, `__const = 0x730`), `apple-sgx` powered on all 4 cores (`SGX543MP4 rev 1.2.2`,
  `MASTER_CORE_ID = 0x01194401`), booted the microkernel (`host[0] 0x00000001`), and passed `bench 20` (20/20 2D fills
  in 6822 µs, 341 µs/fill, zero `BIF_FAULT`).

## Since the import (2026-12-03 → 12-04, 32 GB unit, Omarchy A from flash)

Measured by [@Developerr86](https://github.com/Developerr86) on the same 32 GB unit, booting Omarchy A from its own
flash (root written from iOS), on [Developerr86/linux `j2a-bringup`](https://github.com/Developerr86/linux/commits/j2a-bringup)
and the image script in [his fork](https://github.com/Developerr86/orchard/tree/j2a-bringup/devices/j2a/bringup/kit/omarchy-build).
His full write-up is section 11 of `docs/bring-up/j2a.md` there; the dated notes are `devices/j2a/bringup/NOTES.md`.

| | At the import | 2026-12-04 |
|---|---|---|
| Boot to the desktop | 1 min 10 s | **45-47 s** |
| L2 cache (1 MiB PL310) | off: iBoot leaves it off | **on**, latency <4 4 2>, prefetch ([linux#162](https://github.com/OrchardLinux/linux/pull/162)) |
| Memory latency / memcpy at 256 KiB | 81-164 ns / ~340 MB/s | **27.6 ns / 1522 MB/s** |
| Resolution | 1536×2048, or half size to stay usable | **native 1536×2048**, scale 2 |
| Full-screen turned copy | 73.6 ms | **28.6 ms** (NEON, [linux#163](https://github.com/OrchardLinux/linux/pull/163)) |
| App drawer open | 9-10 s | **0.35-0.74 s** of shell CPU, first frame 0.6-1.0 s |
| Shell ready after login | 20-29 s | **5.7 s** (QML compiled with the image) |
| Firefox start (CPU in 75 s) | 70-76 s, 11 processes | **53-56 s**, 7 processes; 38-44 s once cached |
| Buttons | none | Home, Power, volume, side switch |
| Wi-Fi | networks listed | **joins WPA2 from Settings, reaches the internet** |
| Rotation | portrait only | **all four orientations** from the accelerometer, side switch as rotation lock |

How (each tried live first, then built into the image):
- **Kernel:** the L2 cache on at latencies proven on this SoC (the ADT's `<2 2 1>` corrupts reads); a NEON 4×4
  transpose for simpledrm's turned copy; simpledrm also offering the scanout's own shape plus a `flip`, so
  rotation is a mode change instead of pixman turning every frame (about 3× the cost per frame on the A5X); the
  buttons from the ADT's `/buttons`.
- **Omarchy A (image script):**
  - boot: pacman's keyring rebuild masked (4 min of CPU every boot on the read-only root) and the
    ConditionNeedsUpdate stamps;
  - process storms removed: a battery script every second, menu guards in login shells, picker pings, Python
    brightness queries;
  - the app drawer laid out from the screen (it re-laid itself out 3-4 times an open from its unmapped window), opaque
    and complete in its first frame;
  - the shell's QML compiled with the image and served through Qt's unit-cache hook (Quickshell's `qs:@` URLs bypass
    Qt's disk cache);
  - Firefox defaults for two A9 cores;
  - the rotation daemon driving simpledrm's modes, with touch turned by a libinput matrix;
  - the lock screen keeping one square wallpaper decode across turns (5.5 s of CPU per turn before);
  - Home as on iOS, Power going dark without a PIN, the Wi-Fi password prompt keeping focus, and Settings' Wi-Fi page
    no longer rebuilding every row on each scan (Settings 40-80 s → 2 s).

## Unmerged code

- **Kernel:** [linux#162](https://github.com/OrchardLinux/linux/pull/162) (L2) and
  [linux#163](https://github.com/OrchardLinux/linux/pull/163) (simpledrm NEON copy and the landscape mode) are in
  orchard's kernel. simpledrm's writable `flip` parameter was left out of linux#163: turning the picture belongs to
  the plane's standard `rotation` property; his version is tagged
  [`contrib/Developerr86-simpledrm-flip`](https://github.com/OrchardLinux/linux/tree/contrib/Developerr86-simpledrm-flip). His buttons
  ([59cc455a](https://github.com/Developerr86/linux/commit/59cc455a1)) are in orchard's kernel as
  [linux#152](https://github.com/OrchardLinux/linux/pull/152), the same pins. Still only in his fork: debugfs counters for the
  copy, touch and the SFTL ([ccf9eeb2](https://github.com/Developerr86/linux/commit/ccf9eeb2b),
  [75f5d946](https://github.com/Developerr86/linux/commit/75f5d9468),
  [96aa8bee](https://github.com/Developerr86/linux/commit/96aa8bee4)), and an `apple-sgx` upright presentation that
  gave no felt gain ([899ef643](https://github.com/Developerr86/linux/commit/899ef643d)).
- **Omarchy A:** the image script's shell, Firefox and rotation changes
  ([his fork](https://github.com/Developerr86/orchard/tree/j2a-bringup/devices/j2a/bringup/kit/omarchy-build)),
  which belong in omarchy-a. Several are written against the J2A image and need a general form first, for example
  the rotation daemon choosing simpledrm modes when they are offered.

## Open work

The iPad 3 is usable for light work now. Still to do:
- **GPU:** the most important. The kernel side is in orchard's kernel since
  [linux#153](https://github.com/OrchardLinux/linux/pull/153) (power, Apple's microkernel, 2D fills, a render node,
  frames shown by pointing the display controller at them), but there is no userspace driver in Omarchy A yet.
  Project Cascadia's SGX Mesa ran the GLES2 suite on a J2A with linux#153 (above); shipping it needs mesa#32 (licence
  and rework open, and the MP4 handled) and an ARMv7 Mesa package. It would speed up the shell (Qt Quick) and video,
  not Firefox (WebRender needs GLES 3). J1 and J2 have no GPU firmware recipe yet: orchard's firmware tool reads
  only IM4P kernelcaches from an IPSW, not the 32-bit IMG3 ones, so their `sgx543.fw` hashes could not be measured
  from their own IPSWs.
- **Sound:** the CS42L63 plays and records (above); the desktop has no audio session on this image yet.
- **Camera:** [linux#140](https://github.com/OrchardLinux/linux/pull/140) and a firmware recipe for the H4ISP.
- **Bluetooth:** the BCM4330B1 patchram scans BLE (above); it needs the recipe and the image path.
- **Writing the flash:** the NAND driver and SFTL only read; the root is written from iOS and runs read-only under a
  RAM overlay, so nothing persists across boots. A writer for 8 KiB pages is proposed in linux#167 (not merged).
- **Upside down without the compositor turning frames:** simpledrm offers portrait and landscape as modes
  (linux#163); the other two orientations need the primary plane's `rotation` property (`DRM_MODE_ROTATE_180`) in
  simpledrm, then the rotation daemon setting it.
- **Performance and battery:** Firefox is still slow (software WebRender, about 40 s of CPU to start); GPU idle power,
  the SoC's die sensor. The USB charge grant (linux#139), sleep and wake (linux#161) and 64 GB flash (linux#155) are
  in orchard's kernel.
