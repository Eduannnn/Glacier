# Verification

The build host was an M2 MacBook Air. Nix builds ran inside an emulated x86-64 Debian guest using UTM's QEMU. The settings tests ran directly on the development host. The nixpkgs pin is `5b31ff946309736077f0c4ee23bb85d0a0a1c181` from NixOS 26.05.

## Source and package checks

| Check | Result |
| --- | --- |
| Full system evaluation | The Mesa and NVIDIA open profiles evaluated. A populated candidate snapshot also evaluated with the NVIDIA 580 profile, Sunshine, automatic updates, a different locale and time zone, and Desktop Mode startup. |
| Settings tests | 15 tests passed. They cover schema validation and migration, a rejected unauthorised request, update and rollback bookkeeping, failed build and boot preparation, interruption and reboot reconciliation, concurrent writes, resetting and cancelling, missing or corrupted JSON, sentinel files for Steam and other user state, and installer partition lookup and mount regression checks. Native generation operations are simulated in these tests. |
| Graphical packages | Both Qt entry points started in an offscreen Linux check. |

## Build and UEFI media

- The final x86-64 image built with both the Mesa and NVIDIA-open system closures. A build-time inspection verified the default preference snapshot in both installed-system outputs.
- SHA-256 agreed between the Linux build guest and the delivered 4.8 GiB ISO. A second checksum verification of the delivered file passed.
- The full ISO booted under OVMF in a QEMU x86-64 machine. The graphical installer opened in Plasma, left the target unselected, showed the disposable virtual NVMe disk's model, capacity and hardware identifier, and required both typed and dialog confirmation before partitioning.

## Hardware checks

A physical GTX 1660 Ti, AMD GPU, Intel GPU, Bluetooth controller, and Moonlight client were unavailable. Gamescope hardware acceleration, NVIDIA flicker or scaling, refresh and frame-limit controls, controller input and Steam PIN behaviour, and Sunshine capture and NVENC require physical validation. Verify Steam's native session and power actions with the installed client before distributing to other users.
