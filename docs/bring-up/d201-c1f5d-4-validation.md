# D201 hardware validation: C1F5D,4 touch and Omarchy A

Tested 2026-12-01. This report records a custom RAM configuration and its limits.

One iPhone 8 GSM (D201AP, iPhone10,4) booted Linux, displayed Omarchy A, and accepted touchscreen input with Orchard v0.3.18's released apple_z2 module. This validates the custom RAM configuration below. It does **not** validate a stock Orchard installation or internal-storage boot.

## Tested configuration

| Item | Configuration |
| --- | --- |
| Hardware | iPhone 8 GSM, D201AP, A11/T8015 |
| Existing iOS | 14.2, build 18B92; no install or repartition performed in this trial |
| Touch personality | C1F5D,4 from this unit's boot ADT; HBPP 0x103 |
| Kernel | `7.3.0-rc1-orchard-apple-16k`, Orchard v0.3.18 kernel commit `ca76436510e60584bfcd69339c64e101c995a475` |
| Touch module | Released `apple_z2.ko`, manually loaded; SHA-256 `70206848360e899276796f4bc56c05287b7199107086decf2a8a7a1425159722` |
| Device tree | Release D201 tree with a firmware-name override for the private C1F5D,4 container |
| Boot | checkra1n 0.12.4 / PongoOS to a custom bridge, m1n1 and RAM initramfs; not an end-to-end Orchard CLI launch test |
| Touch firmware | Public iOS 14.2 D201 Multitouch source, C1F5D,4 profile; custom container with this unit's private calibration embedded as preconstructed packets |
| Desktop | Omarchy A v0.2.0, Labwc 0.20.2, wlroots 0.20.2, Quickshell; software rendering at 750 × 1334 |
| Root filesystem | Read-only 6 GiB image served by the Mac over USB/NBD; ext4 lower mounted `ro,noload`, writable RAM overlay |

The custom boot image SHA-256 is `9bbbfb8a38e5a4792a03153954304912fa534264796ebd7ce68ee6671521b2e1`. Its full hash and all six component hashes were independently rechecked while preparing this report. The image contains unit-private data and is not a distributable firmware artifact.

## Hardware validation results

| Check | Result and evidence | Limit |
| --- | --- | --- |
| Linux boot | Passed: fresh Linux identity, D201 compatible string and released module/firmware identity verified in the recorded session | One successful boot of this candidate; no repeatability claim |
| Display | Passed: desktop visible; owner confirmed; screenshot retained locally | Software rendering; no GPU acceleration claim |
| USB serial and USB network | Passed: console control and NBD desktop root operated over USB | Disconnect, reconnect and long-duration stability not tested |
| Touch driver startup | Passed: `iPhone10,4 Touchscreen` registered as event1; firmware and four calibration uploads returned `4b c1`; subsequent interrupts reported `booted=1` | Final entry packet logged `00 00`; do not describe every packet as acknowledged successfully |
| Desktop touch | Passed after input discovery repair: udev classified event1 as a touchscreen; owner replied “Touch works now” | Basic interaction confirmed; no quantified evdev capture, full-panel accuracy, multitouch, pressure, palm rejection or soak test for this candidate |
| Foot terminal | Passed after devpts mount repair: ordinary Foot and About Foot processes each had a running interactive Bash shell and allocated PTY | Blur and delayed buffer-release warnings remained; no comprehensive terminal test |
| Firefox | Owner reported Firefox could run before the Foot repair | Not a browser/network conformance test |
| Internal storage / installation | Not tested: only the read-only NBD disk was exposed; writes went to RAM | No internal read/write, resizing, dual boot, recovery or independent boot validation |
| Other hardware | Not tested here | No new claims for Wi-Fi, battery/charging, audio, cameras, buttons, suspend/resume or cellular |

## Touch input discovery repair

The kernel had registered the touchscreen, but the custom BusyBox/chroot environment did not have udev running for the desktop. Starting systemd-udevd inside the desktop root and triggering the input event with `SYSTEMD_IGNORE_CHROOT=1` populated its udev database. The recorded database then contained `ID_INPUT=1` and `ID_INPUT_TOUCHSCREEN=1`. The owner confirmed working touch afterward.

This is evidence for fixing the custom RAM/chroot startup. It does not establish a defect in the released touchscreen driver or prove that a normally booted installation has the same discovery issue. A normal systemd boot should supply input discovery; that expectation still needs verification on this unit's eventual installed image.

## Foot window repair

Foot reported `failed to open PTY: No such device`. The custom desktop root had `/dev` bound into it without the `/dev/pts` submount. Binding the host's devpts mount into the desktop root resolved the failure. The local desktop staging helper now includes that mount. Two Foot/Bash process pairs and PTY devices were recorded after the repair.

This is a chroot mounting issue, with no evidence of a Foot source defect. A normal boot should mount devpts. Carry the repair into any maintained RAM desktop harness; do not propose an unrelated Foot patch.

## Theme and background picker observations

The main Omarchy menu opened, but the Themes and Backgrounds pickers initially did not. The image-list helper was mode 0644 in both the repository and the live desktop, although Quickshell executes it directly. Setting it executable in the RAM overlay restored both pickers; the owner confirmed they opened. Unlike the Foot/devpts issue, this is a packaging/source mode defect and belongs in an Omarchy A PR.

The owner then reported that holding and dragging did not browse the previews. A horizontal drag handler has been added to the shared carousel and deployed in RAM. The 2026-12-01 desktop suite passed (483 tests, 12 platform skips), but physical drag/release behavior remains awaiting confirmation. Keep that result separate from the already confirmed basic touchscreen and menu-opening results.

## What this adds to existing upstream validation

The existing [D201 driver PR](https://github.com/OrchardLinux/linux/pull/40) and [firmware recipe PR](https://github.com/OrchardLinux/orchard/pull/369), incorporated into [Orchard 0.3.18](https://github.com/OrchardLinux/orchard/pull/376), already cover an installed C1F5D,3 setup. Their evdev capture belongs to that earlier upstream test, not this trial.

This report contributes a separate C1F5D,4 / iOS 14.2 result using the released driver with a private firmware override. It should be recorded with that qualification, without replacing the existing C1F5D,3 evidence or declaring all D201 variants/install paths tested. The reviewed catalog's [D201 page](https://github.com/OrchardLinux/orchard/blob/a9083f520e480e5a419293615e9fea4a017654d8/docs/devices/d201.md) is generated; any accepted catalog update should change `devices/d201/device.toml` and regenerate the page.

## Evidence and limits

The accompanying `d201-c1f5d-4-evidence.json` contains a sanitized inventory and hashes of local logs. Original logs, ADT, calibration, screenshots and private firmware remain local; they are not attachments to publish wholesale. Console timestamps are not used to date the test because the phone clock was not established as accurate.

Older offline receipts described the candidate as “not run.” The later 2026-12-01 successful boot, input-discovery logs and owner's response supersede that status only for this exact custom image. No stock C1F5D,3-versus-C1F5D,4 A/B trial was performed on this unit. The public recipe, dynamic calibration and install path remain unvalidated; the coordinated public-firmware changes require a separate RAM validation result.
