#!/bin/sh
# Run inside the Podman Linux VM with sudo:
#     prepare-vm-linux.sh RELEASE_DIRECTORY
# RELEASE_DIRECTORY holds a distribution release's root.blocks.zst and root.map.json (what
# `orchard install` writes to a partition). Writes ONLY a new file-backed VM disk under
# out/simulator/vm, then does what the installer's finish step does: the root's fstab and the
# account the release declares (password, PIN, this Mac's SSH key), through orchard's own
# install_device code. The system itself is the release's, unchanged.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
RELEASE=$(CDPATH= cd -- "${1:?usage: prepare-vm-linux.sh RELEASE_DIRECTORY}" && pwd)
OUT="$ROOT/out/simulator/vm"
DISK="$OUT/root.raw"
MOUNT="$OUT/mount"
KVER=$(uname -r)
SIZE=${ORCHARD_VM_DISK:-12G}
[ "$(id -u)" = 0 ] || { echo 'Must run as root inside the Podman Linux VM' >&2; exit 1; }
[ "$(uname -m)" = aarch64 ] || { echo 'ARM64 Linux required' >&2; exit 1; }
[ -f "$RELEASE/root.blocks.zst" ] && [ -f "$RELEASE/root.map.json" ] && [ -f "$RELEASE/release.toml" ] || { echo "No root.blocks.zst/root.map.json/release.toml in $RELEASE" >&2; exit 1; }
[ ! -e "$DISK" ] || { echo "Refusing to overwrite $DISK" >&2; exit 1; }
mkdir -p "$OUT" "$MOUNT"
cleanup() { if mountpoint -q "$MOUNT"; then umount "$MOUNT"; fi; }
trap cleanup EXIT INT TERM

# The block stream holds the listed 4 KiB blocks in order; the rest stays a hole.
zstd -dc "$RELEASE/root.blocks.zst" | python3 -c '
import json, os, sys
info = json.load(open(sys.argv[1]))
block, source = info["block_size"], sys.stdin.buffer
with open(sys.argv[2], "wb") as disk:
    disk.truncate(info["blocks"] * block)
    for start, count in info["ranges"]:
        disk.seek(start * block)
        remaining = count * block
        while remaining:
            data = source.read(min(4 << 20, remaining))
            if not data:
                raise SystemExit("block stream ended early")
            disk.write(data)
            remaining -= len(data)
    if source.read(1):
        raise SystemExit("block stream is longer than its map")
' "$RELEASE/root.map.json" "$DISK"
truncate -s "$SIZE" "$DISK"
e2fsck -fy "$DISK" >/dev/null || [ $? -le 1 ]
resize2fs "$DISK" >/dev/null
e2label "$DISK" omarchy-vm

mount -o loop "$DISK" "$MOUNT"
# VM kernel and matching modules are separate from the real iPad kernel.
mkdir -p "$MOUNT/usr/lib/modules"
cp -a "/usr/lib/modules/$KVER" "$MOUNT/usr/lib/modules/"
cp "/usr/lib/modules/$KVER/vmlinuz" "$OUT/vmlinuz"
printf '%s\n' "$KVER" > "$OUT/kernel-version"
# The root as the installer names it on a disk without a boot partition.
printf 'UUID=%s / ext4 rw,relatime 0 1\n' "$(blkid -s UUID -o value "$DISK")" > "$MOUNT/etc/fstab"

# The account exactly as the release declares it ([install.account] of release.toml) and as
# `orchard install` sets it, through orchard's own install_device code. Only the secrets are
# the simulator's: a random password and PIN 123456, kept beside the disk.
umask 077
[ -f "$OUT/credentials" ] || python3 -c 'import secrets; print(f"password={secrets.token_urlsafe(9)}\npin=123456")' > "$OUT/credentials"
umask 022
KEYS=$(awk '{print $1" "$2}' "$OUT"/ssh-keys 2>/dev/null || true)
PYTHONPATH="$ROOT/boot/initramfs/install" python3 - "$MOUNT" "$OUT/credentials" "$KEYS" "$RELEASE/release.toml" <<'PY2'
import sys, tomllib
from pathlib import Path
import install_device as device
root, values = Path(sys.argv[1]), dict(line.split('=', 1) for line in Path(sys.argv[2]).read_text().split())
account = dict(tomllib.loads(Path(sys.argv[4]).read_text())['install']['account'])
account['ssh_keys'] = [k for k in sys.argv[3].splitlines() if k.strip()]
device.set_account(root, account, values['password'], values['pin'])
PY2

# The GPU desktop on Mesa's software OpenGL: the VM has no Apple GPU, so the release would
# pick the software desktop, which has no animations (vm-support/simulator-gpu; a pacman hook
# keeps it across updates). And the session restart simulator/update uses.
install -D -m 0755 "$ROOT/simulator/vm-support/simulator-gpu" "$MOUNT/usr/local/libexec/orchard-simulator-gpu"
install -D -m 0644 "$ROOT/simulator/vm-support/simulator-gpu.hook" "$MOUNT/etc/pacman.d/hooks/orchard-simulator-gpu.hook"
install -D -m 0755 "$ROOT/simulator/vm-support/simulator-restart-session" "$MOUNT/usr/local/libexec/orchard-simulator-restart-session"
sh "$ROOT/simulator/vm-support/simulator-gpu" "$MOUNT"
# Nothing else of the system changes: no sleep or service of the simulator's.
# The VM stands in for the hardware only (kernel, modules, the drivers of vm-support/).
sync
umount "$MOUNT"
rmdir "$MOUNT"
trap - EXIT INT TERM
chown -R "$(stat -c %u:%g "$ROOT")" "$OUT"
printf 'VM disk prepared: %s\n' "$DISK"
