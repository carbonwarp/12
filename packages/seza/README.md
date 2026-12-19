<div align=center> <img src="../../assets/seza/seza_wordmark.svg" width=200 /> </div>

# SEZA

## Security Enhanced Z Architecture

SEZA is Carbonwarp's security hardening layer. It combines kernel boot arguments, sysctl settings, and a systemd service that enforces SELinux at boot, and it shuts the system down if any of that fails.

SELinux labels are wrong in _live_iso_mode_, so that mode is kept as an exception. SEZA alone can't provide what isn't possible by itself: users still have to set up the rest according to their own preferences and practices.

---

## Status

**v2 (Current)**

- Bootc kargs and sysctl configuration to enable lockdown, Yama, and other protections.
- A systemd service that enforces SELinux and enables _secure_mode_policyload_ (if not already enabled).
- The system shuts down if the service fails.

**WIP**

- Deny tampering vectors via SELinux policy.
- Randomly generate the GRUB password at every boot, as atomically as possible (optional add-in).
- Block PAM login if SEZA fails.

> [!IMPORTANT] Carbonwarp currently uses Fedora's kernel and components (F44). It doesn't ship additional kernel modules such as NVIDIA's, since they would need to be signed with a key that Secure Boot trusts, and by default only Microsoft-signed shims are trusted. Having users enroll our key manually would hurt the user experience, so we're waiting until we can obtain a Microsoft-signed shim. Until then, SEZA can't work to its full potential, and some measures are relaxed (e.g. `kernel.kexec_load_disabled`).

---

## How it works

SEZA is layered into the OS image at build time. The kargs, sysctl settings, and systemd service are baked into the image itself rather than installed or configured at runtime.

|Layer|Mechanism|Purpose|
|---|---|---|
|Boot|Bootc kargs|Kernel lockdown, memory hardening, CPU mitigations, strict IOMMU|
|Runtime|sysctl|Restrict kernel pointer and log exposure, BPF, and ptrace|
|Enforcement|systemd service|Enforce SELinux, enable `secure_mode_policyload`, shut down on failure|

### systemd service

At boot, the SEZA service:

1. Verifies SELinux is enforcing, and enforces it if it isn't.
2. Enables `secure_mode_policyload` if it isn't already on.
3. Shuts the system down if either step fails.

---

## Kernel arguments (kargs) [`kargs.d/`](rootfs/usr/lib/bootc/kargs.d)

Bootc Kargs are split into a common set and per-architecture sets Some notable ones:

| Karg                       | Effect                                                                                   |
| -------------------------- | ---------------------------------------------------------------------------------------- |
| `lockdown=confidentiality` | Strongest kernel lockdown mode; blocks userspace from reading or modifying kernel memory |
| `enforcing=1`              | Boot SELinux in enforcing mode                                                           |
| `audit=1`                  | Enable auditing from early boot                                                          |
| `init_on_alloc=1`          | Zero memory on allocation                                                                |
| `slab_nomerge`             | Prevent slab cache merging, making heap exploitation harder                              |
| `debugfs=off`              | Disable debugfs                                                                          |
| `iommu.strict=1`           | Strict IOMMU invalidation                                                                |

Architecture-specific kargs cover CPU mitigations and IOMMU settings:

- **x86_64**: Spectre/L1TF/GDS/RFDS mitigations, `pti=on`, `vsyscall=none`, `tsx=off`, and forced IOMMU for Intel and AMD.
- **aarch64**: `kpti=on`, `ssbd=force-on`, `rodata=full`, and SMMU bypass disabled.

---

## sysctl [`sysctl.d/`](rootfs/usr/lib/sysctl.d)

| Setting                                | Effect                                    |
| -------------------------------------- | ----------------------------------------- |
| `kernel.kptr_restrict = 2`             | Hide kernel pointers from all users       |
| `kernel.dmesg_restrict = 1`            | Restrict `dmesg` to privileged users      |
| `kernel.unprivileged_bpf_disabled = 1` | Disallow unprivileged BPF                 |
| `net.core.bpf_jit_harden = 2`          | Harden the BPF JIT for all users          |
| `kernel.yama.ptrace_scope = 1`         | Restrict `ptrace` to descendant processes |

---

- `live_iso_mode` is an exception because SELinux labels are incorrect there.
- Without a Microsoft-signed shim, some measures (such as `kernel.kexec_load_disabled`) are relaxed.
- SEZA is a baseline, not a complete security posture. Users are responsible for configuring the rest of their system which aren't possible from SEZA's side.
- SEZA is built only for Carbonwarp operating systems. Using SEZA on other operating systems is unsupported, and any issues that result are out-of-scope.