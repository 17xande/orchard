# Bringing up Debian on the iPhone 7 (D101)

December 7, 2026

Between November 11 and 17, we brought an Intel-modem iPhone 7 (D101, A10/T8010, iPhone9,3) from a working RAM Linux rescue image to native Debian 13.7. We first booted Debian over USB NCM and NFS, then moved the root filesystem onto the phone's internal NVMe storage. The final system had working Wi-Fi, SSH, GCC, ccache and Icecream. Cold boot still needs a host; once Linux is running from internal storage, the root filesystem no longer depends on the USB network.

Much of the work went into getting the transition from the rescue environment to systemd right. Several unrelated problems looked like a failed kernel boot from the outside. This report describes what we encountered, how we fixed it, and which tests might be useful for Orchard today.

We built on Hoolock, Orchard, Pomme, Pauli1Go and other contributors' work. Orchard now has its own installed D101 support and experimental NFSv4 runtime. The results below come from our November implementation.

## What worked

| Date | Result |
|---|---|
| Nov 12 | Debian 13.7 ARM64 over USB NCM/NFSv3, systemd 257, physical LCD login and authenticated SSH |
| Nov 13 | Battery telemetry; 32,323 s uptime on the battery kernel |
| Nov 15 | Dual-band Wi-Fi scan, WPA2 association, IPv4/IPv6 connectivity, DNS and SSH over Wi-Fi |
| Nov 15 | NVMe controller and namespace enumerated; read-only storage test |
| Nov 16 | Native compiler toolchain and Icecream worker provisioned |
| Nov 17 | Debian on a 29.8 GiB internal ext4 root; Wi-Fi and iceccd active |

The final November 17 baseline recorded:

```text
kernel      7.0.12-g6ee5a225cce0
root        /dev/nvme0n1p1 ext4
compiler    GCC 14.2.0
Wi-Fi       active
iceccd      active
GCC         0.151 s (hello-world build)
Linux startup: 22.337 s
```

## Getting from the rescue shell to Debian

Our first obstacle was the USB network interface. The host created the gadget interface under one name, and udev renamed it between the launcher's link and address commands. An original host journal shows how little time was available:

| Host event | Time since device creation |
|---|---:|
| New network device | 0 ms |
| Interface rename | 16.9 ms |
| Carrier detected | 173.5 ms |
| DHCP activation begins | 175.2 ms |

We stopped relying on the temporary interface name. Instead, the launcher found the device by its physical USB location, retried transient rename failures and checked the resulting address. The next physical attach and ping succeeded. We wrote regression cases for renaming during address setup, renaming before confirmation, ambiguous interfaces, foreign devices and unrelated configuration errors.

Once the link worked, we ran into a series of problems getting the real root filesystem mounted and keeping it available:

| Problem | What helped |
|---|---|
| mount.nfs could not find the TCP protocol | Include the native NFS helper's library dependencies and the libtirpc/NSS databases, including /etc/netconfig, protocols, services, nsswitch.conf and rpc. |
| systemd died with SIGBUS after a guest interface rename | Preserve the root transport's identity across udev and network-manager startup. |
| SIGBUS persisted with the interface fixed | Replace the soft verification mount with a fresh hard NFS root. A failed demand-page read from the soft mount could kill PID 1. |
| The host lost its static address | Prevent network management from taking over the identified gadget interface. Our original enx* rule was too broad for general use. |
| The launcher reported a successful hard remount when the mount had failed | Check the command's exit status and resulting mount. The kernel also rejected changes to the existing mount's options. |
| The rescue shell disappeared | Start the ACM shell before moving /dev. |
| systemd was starved after switch_root | Retire diagnostic processes before their initramfs dependencies disappear. |
| A server stall appeared to last nearly an hour | Correct the timezone interpretation before comparing timestamps. |

The eventual handoff kept the USB link intact, mounted the intended root, checked the executable and moved the required mount trees. PID 1 then performed switch_root. Orchard already implements many of these safeguards in its [NFS runtime](https://github.com/OrchardLinux/orchard/tree/c02f8632d30f190a65857ce69ad1176191395c36/boot/initramfs/nfs). We'd like to carry the historical regression cases into that implementation where they add coverage.

### The eight-byte boot log

On a later November 15 UTC run, our serial capture collected just eight bytes. Meanwhile, the phone had successfully booted Debian and accepted authenticated SSH. The console audit explained why:

| Producer | Output destination |
|---|---|
| m1n1 and early Linux console | Physical UART |
| Initramfs rescue shell | USB ACM |
| Debian readiness check | SSH over USB NCM |

The capture utility was listening to the USB rescue shell. The early boot messages were going elsewhere. The launcher's recorded status was `D101_LIVE_DEBIAN_SSH_PASS`.

In the host timeline, NCM attached 24 s after the capture waiter started, and the launcher finished another 341 s later. The serial reader had a configured 150 s read window after acquisition. The archive recovery on December 7 located the original eight-byte log.

This changed how we approached diagnostics: before interpreting silence, find out which producer the channel actually covers.

### A watcher that outlived its tools

Our initramfs watcher made three explicit writes to the kernel log per iteration, then slept for two seconds. While sleep worked, the intended long-run rate was at most 1.5 write attempts/s.

The historical root transition left the watcher running after the helper executables disappeared. Its delay vanished, and the rapid fork loop interfered with systemd. The source also contained paths that treated empty error output as mount success, continued after failed mount moves and signaled the watcher without waiting for it to exit.

The operator's December archive recovery reports a typical healthy watcher interval of about 2.078 s, with a baseline range of 2.073–2.108 s. Three attempts per iteration would give about 1.444 attempts/s, consistent with the intended two-second delay. The original rapid-loop capture has not been located. Future handoff tests should check process retirement, including descendants, as well as the mount and link state.

## Kernel and payload assembly

We initially had a working rescue payload but several complete rebuilds failed. The accepted image's m1n1 segment was 933,888 bytes; the unsuccessful assemblies used a different 1,146,880-byte segment. The known-good image also carried a larger DTB set, and a battery build omitted required gadget modules while including a large unstripped module closure.

We returned to the accepted boot prefix and changed the intended board DTB and kernel/initramfs components. That restored boot. It also gave us a more useful method for subsequent experiments: retain the working loader and image structure and change one boundary at a time where possible.

A release-only kernel rebuild later produced a new lib/modules directory containing old module objects. The kernel rejected their embedded vermagic, including modules needed for NCM and NFS. We added a check of the embedded kernel release and rebuilt the stale objects. Checking that field is a straightforward way to catch this particular failure before staging an image. A separate shared-tooling contribution is being prepared for Orchard.

## Battery, Wi-Fi and storage

The battery investigation separated the SN2400 mux, HDQ transport and fuel-gauge property cache. Some properties in the generic cache profile returned unsupported values. We adapted the iPhone 7 Plus-derived property set and remaining-capacity handling, corrected cycle-count error propagation and included a 10 ms mux-settling delay.

The November 13 sample reported Charging, 4.282 V, +74 mA and 25.9 °C with a 500 mA input limit. An initial voltage-read error cleared on a later cache refresh. The battery kernel ran for 32,323 s; systemd shutdown and filesystem unmount completed, although the device remained powered on.

The timing question is interesting in its own right. If a 10–12 ms settling delay avoids an approximately 500 ms timeout, one delay per operation breaks even when the timeout probability improves by 2–2.4 percentage points. The historical collector only retained the final 120 trace lines. We would need complete paired transaction counts to calculate the actual benefit.

For Wi-Fi, we checked each layer in turn: PCIe enumeration, driver and DMA setup, radio scan (11 BSS records across 2.4 and 5 GHz), WPA2 association, IPv6 SLAAC, IPv4 addressing and routing, DNS, then authenticated SSH. The framebuffer appeared frozen during part of this work because the console and debug settings had changed; the radio and SSH were still functioning. Large wireless transfers could stall, so we kept the host-backed root during the initial provisioning.

Storage bring-up started with the H9P/NVMMU host-memory buffer. A static device-tree inspection led us to expect an empty HMB region. The actual bootloader filled it with 18 MiB, so our fallback was never used. With the live handoff understood, we adapted the existing upstream ANS FlatDMA work and enabled NVMe PCI support. The controller bound and the namespace and partition appeared in a read-only test on November 15.

On November 17 we moved Debian to the internal ext4 partition, retaining the working boot prefix, ANS kernel and USB rescue paths. That historical conversion reformatted the main data filesystem after backup and owner approval. It is not a dual-boot installation procedure; for a new deployment we would use Orchard's supported installer.

## Startup timing

The original local-root boot spent most of its time in a deliberate handoff window. Removing 110 seconds from that window made the system much quicker to reach userspace.

| | Original | Trimmed |
|---|---:|---:|
| Kernel/initramfs | 124.590 s | 13.892 s |
| Userspace | 8.436 s | 8.444 s |
| Linux startup | 133.026 s (sum) | 22.337 s (reported) |
| Configured hold | 120 s | 10 s |

The reported improvement was 110.689 s. Under the simple assumption that the full configured hold was realized on the startup path, 110 s comes from the hold change, leaving a 0.689 s residual. The initramfs also changed, including removal of NFS modules, so we leave that residual unattributed.

These measurements are Linux startup times. Host upload, USB discovery and operator intervention are separate intervals. Orchard's manual NFS handoff currently polls once a second until requested, without a configured maximum wait. The initial mount command's 60 s timeout is a command policy, rather than a guarantee of completion if the underlying I/O remains blocked.

## Bring-up Timing Qualification (BTQ)

These experiences led us to organize measurement review into five questions. We call the resulting framework Bring-up Timing Qualification (BTQ).

| Obligation | Question |
|---|---|
| Coverage | Which producer, event, channel and clock does the observer cover, and during what interval? |
| Retention | Are the records and loss estimates sufficient for the question being asked? |
| Feasibility | Can we afford the instrumentation, and how much does it change the workload? |
| Lifetime | Do the channel, identity and dependencies remain valid through the relevant state changes? |
| Qualification | What conclusion follows for the stated workload, configuration and model, given the available evidence and uncertainty? |

The first four questions establish whether an observation is usable for a particular claim. They can be investigated in parallel, and should be revisited when the environment changes. If a prerequisite fails or remains unknown, set aside the affected inference while keeping any usable evidence from the experiment. The target result can still be inconclusive after the observer checks pass.

For example, an event rate r and incremental CPU cost c seconds per event imply an ideal additive demand of r × c CPU equivalents. With a diagnostic budget B, the permissible per-event cost is c ≤ B/r. We can use that calculation to plan matched instrumented and uninstrumented measurements, then record actual CPU time, elapsed time, event counts, drops and cleanup.

The ideas behind this method are well established. Software tool qualification in RTCA DO-330 [1] and measurement-process characterization [2] provide precedents for checking the instrument. Probe effects and performance measurement bias [3–5], timed instrumentation [6,7] and low-impact LTTng tracing [8] inform the resource budget. Three-valued runtime verification and uncertainty in incomplete traces [9,10] explain why a monitor may have to withhold a verdict. Linux boot-time tracing, ftrace and console documentation [11–13] address when channels become available, clock selection, retained events and the retirement of boot consoles.

Our contribution is the practical combination of these ideas across the loader, kernel, USB enumeration and root-filesystem transition, illustrated by the D101 failures and regression cases above. We use the prior work as engineering guidance, not as a certification or priority claim.

## Evidence and next steps

The milestone figures come from the November physical campaign. The November 12 SSH/LCD milestone was recorded by the operator; the adjacent automation status remained `BOOT_IN_PROGRESS`. November 15 has a separate recorded SSH PASS. The December archive recovery reported the original ACM capture and healthy watcher logs; their raw files and full per-log inventory are still awaiting an independent review. The original rapid-loop trace, full HDQ transactions and systemd-analyze summaries were not found in that archive. The systemd message timestamps that were recovered describe log spans, not startup times.

The November 17 report is the source of the startup figures; its trimmed components round to 22.336 s while its reported total is 22.337 s. The local GCC observation was 0.149 s on the first local-root run and 0.151 s in the final baseline. Earlier NFS-root compilation took roughly a second, under different conditions. Sustained wireless throughput, paired battery tests and a portable end-to-end distributed compile remain follow-up work.

Since our November work, Orchard has [added A10 die-temperature reporting and thermal throttling](https://github.com/OrchardLinux/orchard/pull/646), starting at 80 °C with a critical threshold of 105 °C. The upstream five-minute load test was on the iPad 7 (J171); D101 remains untested in that report. We'll include the new thermal telemetry in sustained compilation tests.

For Orchard, we propose the following independently scoped work: port the USB rename regression cases to the current host path; exercise the current NFS handoff with a Debian root; review the shared module-release guard and diagnostic timing fixes; and discuss a native Debian compute profile. A reproduction should use the normal Orchard build and boot workflow, record exact source and image revisions, and capture root, PID 1, network and workload readiness separately. This documentation PR changes no driver, feature flag, boot default or installer behavior. Current Orchard unit and device tests have not been run for this contribution.

## Source lineage

The November 11 source inventory recorded these public bases:

| Component | Base revision |
|---|---|
| Hoolock Linux | [dfa4d4208131](https://github.com/HoolockLinux/linux/commit/dfa4d42081312dd34ec33ee8d23174309f683188), locally modified |
| Hoolock m1n1 | [bd117d710e1c](https://github.com/HoolockLinux/m1n1/commit/bd117d710e1c88a2cba45d47a030334bf74f212e) |
| Pomme | [8a7780b8824d](https://github.com/xenoaitham/pomme/commit/8a7780b8824dcad7a21730251782b5a5a4acf6e6), locally modified |
| Hoolock remote_boot | [e254a58b7d7c](https://github.com/HoolockLinux/remote_boot/commit/e254a58b7d7c68c9e34a407a0beb0aab4861a6b6) |
| NFS helper | Debian trixie arm64 nfs-common 2.8.3-1 |

The first Debian boot used the Hoolock-derived 7.0.12 rescue lineage; a separate offline Orchard 7.3.0-rc1 graft incorporated 382 upstream patches. These base pins identify the starting point, not a complete reconstruction of our later local changes. We credit the original upstream contributors for the platform and driver work. Our contribution here is the integration history and lessons from testing. The report was reviewed against Orchard [c02f8632](https://github.com/OrchardLinux/orchard/commit/c02f8632d30f190a65857ce69ad1176191395c36).

## References

1. RTCA, DO-330, *Software Tool Qualification Considerations*, 13 December 2011. [RTCA overview](https://www.rtca.org/do-178/); [FAA AC 20-115D recognition and date](https://www.faa.gov/regulations_policies/advisory_circulars/index.cfm/go/document.information/documentID/1032046).
2. C. M. Croarkin, *NIST/SEMATECH Engineering Statistics Handbook, Chapter 2: Measurement Process Characterization*, 2003. [NIST record](https://www.nist.gov/publications/nistsematech-engineering-statistics-handbook-chapter-2-measurement-process).
3. J. Gait, "A probe effect in concurrent programs," *Software: Practice and Experience* 16(3), 225–233, 1986. [DOI: 10.1002/spe.4380160304](https://doi.org/10.1002/spe.4380160304).
4. T. Mytkowicz, A. Diwan, M. Hauswirth, and P. F. Sweeney, "Producing wrong data without doing anything obviously wrong!," ASPLOS, 265–276, 2009. [DOI: 10.1145/1508244.1508275](https://doi.org/10.1145/1508244.1508275).
5. T. Mytkowicz, A. Diwan, M. Hauswirth, and P. F. Sweeney, "Evaluating the accuracy of Java profilers," PLDI, 187–197, 2010. [DOI: 10.1145/1806596.1806618](https://doi.org/10.1145/1806596.1806618).
6. S. Fischmeister and P. Lam, "On Time-Aware Instrumentation of Programs," RTAS, 305–314, 2009. [DOI: 10.1109/RTAS.2009.26](https://doi.org/10.1109/RTAS.2009.26).
7. S. Fischmeister and P. Lam, "Time-Aware Instrumentation of Embedded Software," *IEEE Transactions on Industrial Informatics* 6, 652–663, 2010. [DOI: 10.1109/TII.2010.2068304](https://doi.org/10.1109/TII.2010.2068304).
8. M. Desnoyers and M. Dagenais, "The LTTng tracer: A low impact performance and behavior monitor for GNU/Linux," Ottawa Linux Symposium, 2006. [Polytechnique Montréal publication record](https://publications.polymtl.ca/23165/).
9. A. Bauer, M. Leucker, and C. Schallhart, "Runtime Verification for LTL and TLTL," *ACM Transactions on Software Engineering and Methodology* 20(4), article 14, 2011. [DOI: 10.1145/2000799.2000800](https://doi.org/10.1145/2000799.2000800).
10. R. Taleb, S. Hallé, and R. Khoury, "Uncertainty in runtime verification: A survey," *Computer Science Review* 50, 100594, 2023. [DOI: 10.1016/j.cosrev.2023.100594](https://doi.org/10.1016/j.cosrev.2023.100594).
11. Linux kernel documentation, [Boot-time tracing (v5.10)](https://docs.kernel.org/5.10/trace/boottime-trace.html).
12. Linux kernel documentation, [ftrace: function tracer](https://docs.kernel.org/trace/ftrace.html), trace_clock and per-CPU ring-buffer statistics.
13. Linux kernel documentation, [Console (v6.13)](https://docs.kernel.org/6.13/driver-api/tty/console.html), CON_BOOT and boot-console retirement.
