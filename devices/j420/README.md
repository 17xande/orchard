# iPad Pro 4 (12.9-inch, Wi-Fi), J420

Hardware identity is in [`device.toml`](device.toml). This file records
privacy-safe public evidence for a future T8027 bring-up and the questions
that evidence does not answer yet.

The J420 is **not supported** by Orchard: it has no boot method, kernel
build, device tree, firmware recipe, or install support. Nothing here is a
boot result, and compiling any future scaffolding will not be evidence that
Linux runs on the board.

## Public device-tree evidence

Apple's public iPadOS 18.6.2 (22G100) restore image is already referenced
by [`boot.json`](boot.json). Only the public member
`Firmware/all_flash/DeviceTree.j420ap.im4p` is needed for this inventory;
its SHA-256 is
`207d1b3a82a93055145ff28c90ffcb7910cd48b151e385fc7bdf3b78f8d1db8b`.
The IM4P payload is LZFSE-compressed, not encrypted, and decompresses to a
210,776-byte Apple device tree. The raw artifact is not committed here.

One reproduction path with blacktop/ipsw v3.1.749 is:

```sh
ipsw extract --remote \
  --pattern '^Firmware/all_flash/DeviceTree[.]j420ap[.]im4p$' \
  --output j420-extract '<IPSW URL from boot.json>'
ipsw img4 im4p extract \
  --output DeviceTree.j420ap.bin \
  j420-extract/22G100__*/Firmware/all_flash/DeviceTree.j420ap.im4p
```

The table below uses these meanings:

- **Confirmed**: the node or compatible is present in the public device
  tree. This confirms hardware identity only, not Linux driver support.
- **Inferred**: reuse of an existing T8020 or Apple driver/binding looks
  plausible from the compatible or subsystem family, but register layout,
  power sequencing and integration still need T8027 evidence.
- **Unknown**: the public evidence is insufficient to describe or enable
  the hardware safely.

| Area | Public evidence | Assessment | Bring-up consequence |
| --- | --- | --- | --- |
| CPU topology | Four `apple,tempest` nodes and four `apple,vortex` nodes | Confirmed | T8027 needs an eight-core 4+4 CPU description; do not copy the smaller T8020 phone topology. |
| SoC identity | `arm-io,t8027`, `pmgr1,t8027`, `mcc,t8027` | Confirmed | J420 is a T8027 SoC bring-up, not an N841 board derivative. |
| Interrupt and bus infrastructure | `aic,1`, plus T8020-style GPIO/I2C/SPI/UART compatibles | Inferred | Existing Apple infrastructure is the reference, but instance layout and power dependencies need T8027 data. |
| DART/SART | Multiple `dart,t8020` instances and `sart,coastguard` | Inferred | The driver family may be reusable; instance addresses, streams, power domains and mappings are not interchangeable. |
| PCIe | `apcie,t8027` | Confirmed identity, implementation Unknown | Needs T8027-specific validation before storage or Wi-Fi probing. |
| Internal storage | ANS is present through an `iop,ascwrap-v2` wrapper | Confirmed wrapper only, implementation Unknown | No storage writes until read-only probing and the NVMe/ANS path are reviewed. |
| USB device/host path | `usb3-phy,t8027`, `atc-phy,t8027`, `usb-drd,t8027` | Confirmed identity, implementation Unknown | USB serial/networking is an early goal, but T8027 PHY/control differences must be described first. |
| Wi-Fi | `wlan-pcie,bcm4378` behind PCIe | Confirmed hardware identity | This differs from N841's BCM4357 target; driver compatibility and the firmware recipe are open. |
| Bluetooth | `bluetooth,n88` | Confirmed hardware identity | Transport, firmware patchram and power sequencing are open. |
| Touch | `/arm-io/spi3/multi-touch` with `hid-transport,spi` | Confirmed transport | Power/reset/regulator sequencing is Unknown and must not be copied from a phone board. |
| Internal display | `displayport,t8027`, `disp0,t8027`, `parade,DP825` LCD bridge | Confirmed hardware identity | This is not the phone-style N841 DSI arrangement; the display pipeline is Unknown. |
| USB-C and charging | `usbc,cd3217` and `orion,bellatrix` | Confirmed hardware identity | Charging and power-control writes are unsafe until the Bellatrix/CD3217 path is reviewed. |
| Audio | T8027 MCA/ALC blocks and CS35L91/CS37L90 audio parts | Confirmed hardware identity | Later peripheral work, after core boot and power management. |
| GPU | `gpu,t8027` | Confirmed hardware presence | No acceleration claim; initial bring-up should use a simple framebuffer if one is safely available. |

## Reuse boundary

T8020/N841 is useful as a structural reference for the 16 KiB platform,
Orchard integration, Apple device-tree conventions and existing driver
families. It is not evidence that T8027 shares the same PMGR domains, MCC
layout, GPIO/regulator wiring, DART instances, PCIe topology, USB PHY
control, display sequencing or charging behavior.

The first implementation work should therefore be limited to compile-only,
clearly marked scaffolding:

1. minimal T8027/Aruba CPU recognition in m1n1 where current source lacks
   it;
2. a T8027 SoC DTSI and J420 board DTS with uncertain peripherals disabled;
3. no boot-method declaration, firmware-recipe claim, support-state change,
   storage write or install integration.

RAM validation waits for a documented CPID `0x8027` boot transport. The
current public usbliter8 documentation says A12X/Z are theoretically
supportable but not implemented. Its documented wiring examples are
Lightning-oriented, while J420 is USB-C; no USB-C fixture or wiring recipe
should be published until an electrically reviewed design exists.

## Open questions

- Is a documented T8027-capable boot transport available or in progress?
- Which T8020 DART/PCIe/NVMe/USB compatibles are architecturally valid on
  T8027, and which need new match data?
- Does T8027 use the same PMGR CPU-start layout as T8020, the T8030-style
  layout, or a different layout?
- Which clock and power domains are required for a safe USB console?
- Can simple-framebuffer handoff be used before the T8027 display pipeline
  is understood?
- Which BCM4378 firmware, NVRAM, CLM and txcap artifacts belong in a public
  recipe, and what exact IPSW members provide them?
- Which Bellatrix/CD3217 operations are safe for charging during early
  bring-up, and which must remain untouched?

Coordination: issue #328.
