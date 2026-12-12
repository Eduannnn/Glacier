# Experimental SELinux in Glacier 1.0.0

Disabled is the default for new and upgraded systems. To stage experimental
Permissive mode, run `glss selinux permissive` or choose **Permissive
(experimental)** in the **System** page of Glacier Settings. Both use the
existing settings transaction. Reboot to apply the change. `glss status`
reports the kernel's active mode, and `glss pending` shows the staged mode.
Use `glss selinux disabled` and reboot to turn it off.

Permissive records policy violations without blocking access. Enforcing blocks
those actions. To try Enforcing, choose **Enforcing (experimental)** on the
**System** page or run `glss selinux enforcing`, then reboot once the change
is ready. Experimental activation
requires UEFI because the existing one-shot boot trial keeps the previous
generation as its default. This release candidate is for Glacier Pre-release.

## Policy and data

The opt-in configuration pins SENix and its Reference Policy by source
revision and content hash. It keeps Glacier's NixOS 26.05 lock format,
uses SELinux-capable PAM and OpenSSH recipes, and builds policy and file
contexts into the selected generation. SENix requires its FUSE backport
on the Glacier kernels older than 7.4. Disabled generations continue
using Glacier's ordinary initrd with the latest stable kernel available from the pinned package set.

The SELinux initrd loads the generation's policy before switching root.
SENix uses a per-path labelling overlay for the Nix store and SELinux
extended attributes for persistent writable filesystems. Volatile labels
must be recreated each time the initrd runs. The upstream initrd also
checks persistent paths during boot and saves the active policy marker
so stage two can skip reapplying the same policy. Measure that check on
large home directories before widening availability. Libraries on
separately mounted filesystems need their own validation.

A failed initial policy load blocks switch-root. If the failed generation
matches the pending UEFI trial, the initrd reboots once the one-shot
entry has been consumed. Glacier then reconciles the previous generation
and reports the failed trial on the restored boot. A failure outside a
trial requires selecting a known-good entry from the firmware boot menu.

## Validation before publication

- Build and boot the full-system fixtures in `tests/selinux-full-vm.nix`.
  Check the kernel's mode and GLSS output on the release pin.
- Run `tests/selinux-recovery-vm.nix` from a Disabled checkout. Its
  disposable machine stages actual full-system boot entries and substitutes
  a deliberately invalid initrd policy for the failed trial. It checks the
  recovery report, labels, and the checksums of fixture user and Flatpak
  data before and after rollback. The fixture reuses prebuilt closures.
- Exercise the Glacier Settings control and the RC2.2 signed OTA path
  in an isolated guest. Confirm Disabled remains the default.
- Verify both CAS stores, the signed metadata, and all referenced
  artifacts served by the public Pre-release endpoint.

Physical NVIDIA, Gamescope and Proton coverage requires hardware testing.
