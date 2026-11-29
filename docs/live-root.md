# Live root: a system that runs from the computer

Status: plan, nothing built. It turns the "Live" mode in
[platforms-and-builds.md](platforms-and-builds.md#projects-producers-and-boot-planned)
into steps.

## What the user gets

A distribution runs on the device without being installed: no split of the
storage, no Linux partition, iOS untouched. Its whole system lives in one
file on the computer and the device reads and writes it over the USB cable.
What the user changes stays in that file, so the next start carries on where
the last one stopped. Later the same file can be installed onto the device.

Today this doesn't exist: `orchard run` in a distribution folder starts only
the small install system in RAM, and a full system doesn't fit in RAM (2 GB
on most of these devices).

## What is already there

- The design: the boot modes table in platforms-and-builds.md (RAM,
  Recovery, Installed, Live). This plan changes one thing in it: writes go to
  the file, not to a RAM overlay that is lost at shutdown.
- The kernel: network block devices (`BLK_DEV_NBD=y`) and the raw USB
  function (`USB_CONFIGFS_F_FS=y`) are on for every platform.
- The raw USB channel: the install system already talks to the computer over
  FunctionFS with no network and no drivers
  ([install-protocol.md](install-protocol.md)); the computer's side is
  `crates/usb` in OrchardLinux/tools.
- Contributors ran roots over a network block device: the J72 with a
  read-only Mac ext4 image and its writable state in RAM
  ([bring-up/j72.md](bring-up/j72.md)), the J86 with a second, writable Mac
  image for installed apps that passed fsync, detach and fsck checks
  ([bring-up/j86.md](bring-up/j86.md)). Both used their own helpers, over USB
  networking.
- Gone: the 6 November prototype (a disk file served over raw USB, tested
  only in a VM). Its one lesson worth keeping: when the program behind a
  FunctionFS function closes its control endpoint, the whole USB gadget
  unbinds, serial console and all. The device-side program must never exit
  while the gadget is up.

## The parts

### 1. One disk file, laid out like an install

The file is a whole disk image: a GPT with the boot partition and the root
partition, the same layout the installer writes on the device
(`install_plan` in tools). Because of that, the device sees an ordinary
disk, `install_device.py`'s finish step runs on it unchanged, and `launch`
reads its boot entries the way it reads the device's.

- Made by the computer, not the device: `orchard install omarchy-a --disk
  [FILE]` writes the plan, the root image and the platform layer straight into the
  file. No USB transfer, so it takes as long as unpacking the image.
- `FILE` is any path (`--disk ~/Desktop/omarchy.img`). Without it the file
  is `<distribution>-<board>.img` (`omarchy-a-j71b.img`) in Orchard's disks
  folder: `~/Library/Application Support/Orchard/disks` on macOS,
  `~/.local/share/orchard/disks` on Linux. The board is in the name because
  the first start adds that device's firmware and device tree, so a disk
  belongs to one kind of device. The device's ECID is recorded inside the
  disk (on the boot partition) when it is made, not in the name: a readable name, and the
  exact device still known. Not in the cache: the cache may be cleared
  at any time, and this file holds the user's own data. `.img` because it is
  a plain whole-disk image.
- Like every install it needs the device: its board and ECID name and
  record the disk from the start. Once the file is made, `install` goes on
  to start it as `launch --disk` would, so one command takes the device
  from DFU mode to the running system.
- A disk recorded for that device (and distribution) already exists:
  `install` asks whether to replace it or make a second one, which gets
  `-2` (then `-3` …) in its name: `omarchy-a-j71b-2.img`. Replacing erases
  what the user kept on it, so it says so and is never the default; without
  a terminal to ask, `--replace` or `--another` answers. A given `FILE`
  that exists is never overwritten without the same question.
- Sparse, and an APFS clone of the unpacked root where the computer's
  filesystem can, so a second disk file costs almost nothing.
- Grown on demand: the root partition is made large (the file stays sparse)
  and ext4 grows into it on first start.
- The finish step (firmware from the device, the kernel package, the account)
  needs the device, so it runs on the first start, from stage 1, against the
  attached disk, exactly as after an install.

### 2. Serving the file over raw USB

The kernel's network block device takes any connected socket. On the device
a small program (`orchard-live-usb`, in C next to `orchard-install-usb`)
holds the FunctionFS endpoints and one end of a socket pair, hands the other
end to the kernel (`NBD_CMD_CONNECT` over netlink), and copies between the
two. On the computer, `crates/usb` speaks the standard NBD protocol on the
bulk endpoints against the file.

Raw USB rather than USB networking: no network setup on either side, no
driver on macOS or Windows, and it is the channel the installer already
uses.

- Writes are answered only after they are in the file; a flush request is
  answered after the computer's fsync (`F_FULLFSYNC` on macOS). ext4's
  journal then keeps the file consistent through a pulled cable or a killed
  host, as through a power cut.
- The device program locks itself in memory and marks itself as an I/O
  flusher (`PR_SET_IO_FLUSHER`), so the kernel never waits on it to free
  memory it can't get. No swap on the network disk.
- It starts in stage 1 and keeps running after the switch to the real root,
  from RAM.
- On the computer, the server keeps running when the terminal closes (a
  launchd or systemd user job started by `launch`) and asks the device to
  shut down cleanly before it stops.

### 3. Reconnecting after the cable drops

The kernel never sees the drop: the device program keeps its end of the
socket pair open, holds the requests that weren't answered, and the kernel's
request timeout is off for this disk. Programs that touch the disk wait; the
desktop may freeze but nothing is lost.

When the computer comes back (same cable or replugged, same file), the
program checks that it is the same disk (a disk id in the session's first
message), sends the held requests again in their order, and carries on.
Re-sending is safe: a block write writes the same bytes again, and nothing
was answered before it reached the file.

A different computer or file is refused. Pulling the cable for good is like
a power cut: the next start replays the journal.

### 4. Sleep with the root on USB

Suspend-to-idle stops the USB gadget today, so the computer sees the device
disappear on every sleep. Two kernel changes and one rule:

- The dwc2 gadget stays configured over suspend-to-idle (the deferred
  `dwc2.s2idle_keep_gadget` from [integration/j71t.md](integration/j71t.md),
  item 7.3; it isn't in the kernel yet). A short sleep then costs nothing.
- Before sleeping, the system syncs and the device program asks the computer
  to fsync, so a computer that sleeps or is unplugged meanwhile holds
  everything written so far.
- If the link is gone on wake, the reconnect path above takes over: the
  desktop wakes, and whatever needs the disk waits for the cable.

When the computer itself sleeps, the device's disk is gone until it wakes:
the device should stay awake and charging but should not count on the disk.
`launch` keeps the computer from idle-sleeping while it serves a device and
says so.

### 5. Starting it: `launch` treats the file like internal storage

`orchard launch --disk [FILE]` (and the launcher window, picking a disk
file). Without `FILE` it takes the disks folder's disk recorded for the
connected device (its ECID) and distribution (`launch omarchy-a --disk`),
and lists the board's disks when there is none or more than one. A disk
made with another device of the same model starts after a question, since
data read from the first device (calibration, its addresses) may not fit:

1. reads the boot entries from the file's boot partition, the same entries
   m1n1 reads from the device;
2. boots the chosen entry's kernel and device tree through m1n1, with
   orchard's stage 1 as the initramfs (it has the device program; the
   distribution's own initramfs doesn't);
3. stage 1 starts the gadget with `orchard-live-usb`, attaches the disk,
   runs the finish step if the file is fresh, then switches to the root
   partition and starts the distribution's init;
4. the computer keeps serving until the device shuts down.

Serial console and SSH over USB come up as on every boot.

## Order

1. Disk file: `install --disk [FILE]`, with the finish step on first start.
   Checked in the VM, as the prototype was.
2. `orchard-live-usb` and the NBD server in `crates/usb`, read-write, flush
   to fsync. VM first, then the J71b: a full Omarchy desktop from the file.
3. Reconnect. Tested by pulling the cable under load, then fsck.
4. `launch --disk`, then the launcher window.
5. Sleep: the dwc2 change in OrchardLinux/linux, then sleep and wake with
   the cable in and out.

Steps 2 to 4 go to the device as one batch with only bug-fix rounds between,
not one device round per step.

## Open questions

- Which systems: every distribution whose release has the installed layout
  (minimal-linux, Omarchy A, full Omarchy) gets it at once; nothing in the
  plan is per distribution.
- Speed: the J86's Mac image ran a desktop and installed packages; USB 2's
  ~40 MB/s is below the internal storage, so first starts of big programs
  will be slower.
- The 32-bit boards: same plan, with an LwVM-free disk file and their own
  m1n1 path; not sized here.
