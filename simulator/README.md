# Orchard Simulator

An iPad 6 frame on your desktop, running the published Omarchy A system in a
virtual machine. Use it to work on the desktop: the greeter, the shell, the
on-screen keyboard, apps and touch gestures, without a tablet in DFU mode.

## Start

On an Apple Silicon Mac:

```sh
glu install qemu
podman machine start          # builds the VM disk
simulator/setup               # newest Omarchy A nightly → out/simulator/vm
simulator/run                 # opens the simulator
```

Sign in with PIN **123456**. `simulator/setup` downloads about 700 MB once and
builds a 12 GB sparse disk (about 4 GB used). The account is the one the
release declares, set as the installer sets it: user `tablet`, PIN 123456, a
random password in `out/simulator/vm/credentials` (admin actions ask for it, as
on a tablet), and your `~/.ssh/id_*.pub` keys for SSH.

## What it runs, and what it does not

- **Real:** everything above the kernel is the release, as an install puts
  it on a tablet: the release's root image, the account it declares, and the
  boot options of an installed system
  (`quiet fbcon=map:9 vt.global_cursor_default=0`). One setting is the
  simulator's: the tablets' GPU desktop (Labwc on GLES2, the shell and apps
  on OpenGL, with their animations) on Mesa's software OpenGL, since the VM
  has no Apple GPU and the release would otherwise start the software
  desktop. A pacman hook keeps it across updates (`vm-support/simulator-gpu`).
- **Not real:** the hardware. The kernel is the Podman machine's Fedora
  kernel, not orchard's; the Apple drivers cannot run in a VM. The GPU desktop
  draws in software, slower than on a tablet; QEMU's virtual multitouch
  stands in for the Apple touch controller, and two VM-only drivers stand in
  for the panel's backlight and the accelerometer (see How it works).
  Hardware behaviour still needs the tablet.

`simulator/run` brings the simulator to the newest nightly the way a tablet
updates, with pacman in the guest (`simulator/update` does the same while it
runs): usually only the omarchy-a package, under a minute. A new disk is only
for one that is broken:

```sh
simulator/vm stop && simulator/setup --replace     # or: simulator/setup --replace v0.3.1
```

Replacing throws the old disk away, with anything you changed in it.

### From a local build

`simulator/setup` also takes a release that `orchard build` made in an
omarchy-a checkout or worktree. Nothing is downloaded; the disk is written
straight from the build:

```sh
simulator/vm stop && simulator/setup --replace ~/projects/OrchardLinux/omarchy-a/out/releases/VERSION
```

## Using it

- Click and drag on the screen are touches (one finger). A drag that starts
  on the inner half of the bezel slides onto the screen from its edge (the
  keyboard from the bottom, panels from the sides and the top), also in mouse
  mode; the outer half moves the frame. **Orchard Simulator →
  Mouse Input** switches to an ordinary mouse with right-click and wheel.
- The Mac keyboard types into the guest after you click the screen.
- The frame's buttons are the tablet's: Power, Home, Volume up and down.
  Power and Home wake the system from sleep, as on a tablet; the window goes
  dark whenever the system turns the screen off.
- Drag the frame to move it, its corners to resize.
- Quitting shuts the VM down; Option-Cmd-Q quits and leaves it running.

## For agents and scripts

- `ssh -p 2228 tablet@127.0.0.1`: a shell in the guest.
- `simulator/qmp shot FILE.png`: the guest screen as the guest draws it.
- `simulator/qmp key 1`, `simulator/qmp type TEXT`, `simulator/qmp tap X Y`:
  input, in the screen's points (768 × 1024; the screen is the iPad 6's
  1536 × 2048 at 2×, as on the tablet).
- `simulator/vm status|start|stop`: the VM without the window; `stop` powers it
  off at once, as nothing of the simulator's runs inside to ask for a shutdown.

A change to a package can be tried by copying the built files in over SSH and
restarting the session; the disk is disposable, `setup --replace` restores it.

## How it works

QEMU runs the VM (HVF on macOS; KVM on Linux). The window gets the screen
from QEMU's D-Bus display, peer to peer over a private socket (no D-Bus daemon):
each frame is in memory shared with QEMU, drawn as soon as the guest draws it
(`display/qemu-display.c`, plain GLib, so a Linux viewer can use the same
code). Touch, keys and the hardware buttons go in through QMP. QMP sockets:
`qmp.sock` (the window's input), `viewer.sock` (the window's display),
`panel.sock` (the window's brightness reading), `agent.sock` (scripts).

The tablet's hardware, in the VM: Power is the machine's GPIO Power key,
marked a wakeup source in the device tree `simulator/vm` passes to the
kernel. Home and the volume keys come from their own virtio keyboard behind a
PCIe port (`buttons`), apart from the typing keyboard (tied to the screen);
QEMU keeps it up across sleep and the VM driver arms its interrupt line as a
wakeup source. The backlight driver writes its brightness into a page of RAM
the device tree reserves (`orchard,vm-panel`), which the window reads.

`simulator/setup` also builds the VM-only backlight and accelerometer drivers
for the disk's kernel (`simulator/build-vm-backlight`, in the Podman machine)
and installs them with `vm-support/install-linux.sh`: the system then finds a
backlight to dim and an accelerometer, as on a tablet; they are built without
ftrace hooks (their toolchain differs from the kernel's). If that build fails,
setup says so.

Orchard Simulator is not made or endorsed by Apple. iPad is a trademark of
Apple Inc.; the frame only shows which device the display size and buttons
model.
