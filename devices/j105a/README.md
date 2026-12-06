# Apple TV 4K (1st generation), J105a

Hardware identity, the boot method and the feature states are in
[`device.toml`](device.toml). This file records where the board's data comes
from and what its first boots need to show.

## Sources

Apple publishes no restore IPSW for the Apple TV 4K, only OTA updates.
api.ipsw.me lists full (non-delta) OTAs up to tvOS 14.0.2 (18J411); its
`AssetData/boot/` holds the BuildManifest (ApChipID 0x8011, ApBoardID 0x02),
`iBSS.j105a`, `iBEC.j105a`, `DeviceTree.j105aap` and `kernelcache.release.j105a`.
`python -m orchard.apple.remote_ipsw` reads them by byte range from the OTA
URL like from an IPSW, with the `AssetData/boot/` prefix on members.

`firmware.json` pins that OTA (sha256 measured by streaming the whole
file) like an IPSW; it has no outputs yet. There is no `boot.json`:
`checkm8-pongo` needs none, and the catalog generator reads restore IPSWs
from api.ipsw.me, which lists none for this board.

## Wiring, from the J105aAP device tree (18J411)

| Part | ADT | Linux |
| --- | --- | --- |
| Storage | apcie/pci-bridge0/s3e: PERST# GPIO 10, CLKREQ# 13, 8 GT/s | root port 0, as on every A10X board (`t8011-common.dtsi`) |
| Ethernet | apcie/pci-bridge2/lan0: PERST# GPIO 100, CLKREQ# 101, MSI 16-19, 2.5 GT/s | root port 2 |
| Wi-Fi | apcie/pci-bridge3/wlan, `wlan-pcie,bcm4357`, module-instance dory: PERST# GPIO 12, CLKREQ# 15, device wake GPIO 106, MSI 20-23, 5 GT/s; REG_ON D2401 GPIO 0 | root port 3, brcmfmac |
| Bluetooth | uart4/bluetooth: TX GPIO 4, RTS GPIO 6, 3 Mbaud; power D2401 GPIO 3, BT_WAKE GPIO 65 | UART4, hci_bcm (`brcm,bcm4357-bt`) |
| Display | disp0, displayport0, lpdp-phy0, dp2hdmi-gpio (MCDP29xx reset: D2400 GPIO 5) | boot framebuffer |
| PMICs | i2c0: D2400 at 0x3c, D2401 at 0x40 | `t8011-common.dtsi` |
| USB | usb-complex/usb-device (NCM) | dwc2 gadget |

tvOS 14.0.2 drives the Ethernet with `AppleEthernetBroadcomCaesar` and Wi-Fi
with the BCM4357 firmware. The Ethernet chip is a BCM57762 (`14e4:1682`,
ASIC rev 57766), driven by tg3.

## First boots (2026-12-05, RAM, palera1n route)

`hardware-check` on a J105a:

- Storage: `nvme0n1`, 32 GB, 1 GiB read in 2-3 s; PCIe x1 at 8 GT/s.
- Ethernet: tg3 registers `eth0` with the factory MAC (`CONFIG_TIGON3=m`).
  Its coherent DMA mask is 31 bits (57766 rev), so the port 2 DART window
  is 0x40000000-0x7fffefff instead of iOS's 0x80000000; at 0x80000000 the
  DMA test fails with -ENOMEM. Carrier not yet tested with a cable.
- Wi-Fi: with `compatible = "pci14e4,440a"` the Apple Wi-Fi pwrctrl powers
  the module and port 3 trains. brcmfmac runs the C-4357__s-B1 firmware
  (13.10.650.0.0.0.32) with the SCUL NVRAM, scans, associates, gets DHCP and
  pings the gateway.
- Bluetooth: hci0 registers (BCM4349B1 ROM, no Patchram found in the OTA).
- D2401 GPIOs: booted through checkm8, lines 0 (WLAN REG_ON) and 3 (BT
  power) read config 0x40 0x08, not iBoot's 0x80. The driver now claims a
  line in mode 0x40 as an output in mode 0x80; writing 0x80 by hand first
  made Bluetooth answer.
- Not yet: GPU (`apple/gfx-t8011.bin`), HDMI audio, regulatory.db.

### Wi-Fi firmware by hand

tvOS ships only as OTAs, whose system files sit in payloadv2, which the
firmware recipe cannot read yet. Until it can: extract
`usr/share/firmware/wifi/C-4357__s-B1/` from the 18J411 OTA (for example
`ipsw ota extract OTA.zip --confirm --pattern 'firmware/wifi/.*dory'`), name
the files as brcmfmac asks for them (`brcmfmac4357-pcie.apple,dory.bin`,
`.clm_blob`, `.txcap_blob`, `brcmfmac4357-pcie.apple,dory-SCUL-<m|u>-<ver>.txt`)
and `orchard push` them to `/lib/firmware/brcm/` in a RAM session, then
reload brcmfmac. Keep the files out of the repository.

## First boot checklist

1. `orchard devices` in DFU: chip 0x8011, board 0x02.
2. `examples/minimal-boot` from RAM: the HDMI picture (boot framebuffer)
   and the USB serial shell.
3. `lspci -nn`: the NVMe endpoint on bus 1, Ethernet on bus 2 and the
   BCM4357 on bus 3.
4. `examples/hardware-check`: storage read, then Ethernet once its driver is
   in the config.

Wi-Fi and Bluetooth need a firmware recipe. Without a public IPSW, the
installer's `device` sources (the files on the running tvOS) are the way to
it: `C-4357__s-*/dory*` under the BCM WLAN driver extension's firmware
directory.
