#!/bin/sh
# Install the VM's stand-ins for the tablet's backlight and accelerometer (drivers for the VM's
# kernel) into an existing, stopped simulator disk. Nothing else of the system changes.
set -eu
BASE=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
D="$BASE/out/simulator/vm"
MOUNT="$D/mount"
KVER=$(cat "$D/kernel-version")
[ "$(id -u)" = 0 ] || { echo 'Run as root in the Podman Linux VM' >&2; exit 1; }
[ -f "$D/root.raw" ] && [ -f "$D/orchard-vm-backlight.ko" ] && [ -f "$D/orchard-vm-accel.ko" ] || { echo 'VM disk or matching modules missing' >&2; exit 1; }
mkdir -p "$MOUNT"
cleanup() { if mountpoint -q "$MOUNT"; then umount "$MOUNT"; fi; }
trap cleanup EXIT INT TERM
mount -o loop "$D/root.raw" "$MOUNT"
install -D -m 0644 "$D/orchard-vm-backlight.ko" "$MOUNT/usr/lib/modules/$KVER/extra/orchard-vm-backlight.ko"
install -D -m 0644 "$D/orchard-vm-accel.ko" "$MOUNT/usr/lib/modules/$KVER/extra/orchard-vm-accel.ko"
depmod -b "$MOUNT" "$KVER"
printf '%s\n' orchard-vm-backlight > "$MOUNT/etc/modules-load.d/orchard-vm-backlight.conf"
printf '%s\n' industrialio orchard-vm-accel > "$MOUNT/etc/modules-load.d/orchard-vm-accel.conf"
sync
umount "$MOUNT"
rmdir "$MOUNT"
trap - EXIT INT TERM
printf 'Installed VM-only backlight and accelerometer drivers for %s\n' "$KVER"
