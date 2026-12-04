obj-m += orchard-vm-backlight.o orchard-vm-accel.o
# No ftrace hooks: the toolchain differs from the kernel's, and patching
# them at load oopsed (arch/arm64/kernel/patching.c). The VM drivers need none.
ccflags-remove-y += $(CC_FLAGS_FTRACE)
